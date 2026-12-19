import atexit
import logging
import os
import signal
import sys
import threading
import time
import uuid
from typing import Optional, Dict, Any
from pymongo import errors as pymongo_errors

log = logging.getLogger("LeaderElection")

class LeaderElectionManager:
    """
    Manages distributed leader lease for multi-account Railway rotation.
    Guarantees exactly one active bot instance processes events across clusters.
    """

    def __init__(
        self,
        mongo_client=None,
        account_index: Optional[int] = None,
        lease_ttl: int = 90,
        heartbeat_interval: int = 25,
    ):
        raw_idx = account_index or os.getenv("ACCOUNT_INDEX", "1")
        try:
            self.account_index = int(raw_idx)
        except (ValueError, TypeError):
            self.account_index = 1

        self.instance_id = f"inst_acc{self.account_index}_{uuid.uuid4().hex[:8]}"
        self.service_identity = self._resolve_service_identity()
        self.lease_ttl = lease_ttl
        self.heartbeat_interval = heartbeat_interval
        self.mongo_client = mongo_client
        self.is_leader = False
        self.maintenance_mode: Optional[bool] = None
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._standby_start_time: Optional[float] = None
        self._start_time = time.time()
        self._collection = None

    @staticmethod
    def _resolve_service_identity() -> str:
        project_id = (os.getenv("RAILWAY_PROJECT_ID") or "").strip()
        service_id = (os.getenv("RAILWAY_SERVICE_ID") or "").strip()
        if project_id or service_id:
            return f"{project_id}:{service_id}"
        public_domain = (os.getenv("RAILWAY_PUBLIC_DOMAIN") or os.getenv("RAILWAY_STATIC_URL") or "").strip().lower()
        return public_domain

    def _get_collection(self):
        if self._collection is not None:
            return self._collection
        if self.mongo_client is not None:
            try:
                db = self.mongo_client["reSwan"]
                self._collection = db["cluster_control"]
                return self._collection
            except Exception as e:
                log.error(f"Failed to access cluster_control collection: {e}")
                return None
        return None

    def start(self):
        col = self._get_collection()
        if col is None:
            log.warning("MongoDB client unavailable. Defaulting to standalone leader mode.")
            self.is_leader = True
            return

        self.acquire_or_renew()
        self._thread = threading.Thread(target=self._worker, daemon=True, name="LeaderHeartbeatWorker")
        self._thread.start()

        atexit.register(self.release_lock)
        try:
            signal.signal(signal.SIGTERM, self._signal_handler)
            signal.signal(signal.SIGINT, self._signal_handler)
        except (ValueError, AttributeError):
            pass

        log.info(f"LeaderElectionManager started. Instance: {self.instance_id}, Account: {self.account_index}, Initial Leader: {self.is_leader}")

    def _signal_handler(self, signum, frame):
        log.info(f"Received termination signal {signum}. Releasing leader lease...")
        self.release_lock()
        sys.exit(0)

    def _worker(self):
        while not self._stop_event.is_set():
            try:
                self.acquire_or_renew()
                if not self.is_leader:
                    if self._standby_start_time is None:
                        self._standby_start_time = time.time()
                    elapsed = time.time() - self._standby_start_time
                    if elapsed > 65:
                        col = self._get_collection()
                        if col is not None:
                            doc = col.find_one({"_id": "cluster_state"})
                            if doc:
                                claim = doc.get("failover_claim") if isinstance(doc.get("failover_claim"), dict) else {}
                                claim_active_for_me = (
                                    claim.get("account_index") == self.account_index
                                    and isinstance(claim.get("expires_at"), (int, float))
                                    and float(claim.get("expires_at")) > time.time()
                                )
                                if claim_active_for_me:
                                    self._stop_event.wait(min(5, self.heartbeat_interval))
                                    continue
                                lock = doc.get("leader_lock") if isinstance(doc.get("leader_lock"), dict) else {}
                                holder = lock.get("holder_instance_id")
                                hb = lock.get("last_heartbeat")
                                active_other = (
                                    holder
                                    and holder != self.instance_id
                                    and isinstance(hb, (int, float))
                                    and hb > (self._start_time + 20)
                                    and (time.time() - float(hb)) < self.lease_ttl
                                )
                                if active_other or (elapsed > 180 and doc.get("active_account_index") != self.account_index):
                                    log.warning(
                                        f"Standby termination triggered ({int(elapsed)}s) on account {self.account_index}: "
                                        f"active leader {holder} still heartbeating. Exiting to preserve Railway credit."
                                    )
                                    os._exit(0)
                else:
                    self._standby_start_time = None
            except Exception as e:
                log.error(f"Error in leader election worker: {e}")

            wait_sec = self.heartbeat_interval if self.is_leader else min(10, self.heartbeat_interval)
            self._stop_event.wait(wait_sec)

    def _sync_maintenance_from_db(self) -> Optional[bool]:
        if self.mongo_client is None:
            return self.maintenance_mode
        try:
            doc = self.mongo_client["reSwan"]["moderation_status"].find_one({"_id": "data/status.json"})
            if doc and isinstance(doc.get("data"), dict):
                raw = str(doc["data"].get("status", "online")).strip().lower()
                self.maintenance_mode = raw in ("dnd", "offline")
        except Exception:
            pass
        return self.maintenance_mode

    def acquire_or_renew(self) -> bool:
        col = self._get_collection()
        if col is None:
            return self.is_leader

        self._sync_maintenance_from_db()
        now = time.time()
        try:
            try:
                col.update_one(
                    {"_id": "cluster_state"},
                    {"$setOnInsert": {"created_at": now}},
                    upsert=True
                )
            except Exception:
                pass

            if self.is_leader:
                res = col.find_one_and_update(
                    {
                        "_id": "cluster_state",
                        "leader_lock.holder_instance_id": self.instance_id,
                        "$or": [
                            {"failover_claim": {"$exists": False}},
                            {"failover_claim": None},
                            {"failover_claim.account_index": self.account_index},
                            {"failover_claim.expires_at": {"$lt": now}},
                        ],
                    },
                    {
                        "$set": {
                            "leader_lock.last_heartbeat": now,
                            "leader_lock.account_index": self.account_index,
                            "leader_lock.service_identity": self.service_identity,
                            "leader_lock.ttl_seconds": self.lease_ttl,
                            "active_account_index": self.account_index,
                            "updated_at": now
                        },
                        "$unset": {"failover_claim": ""},
                    }
                )
                if res is None:
                    log.warning("Lost existing leader lease or lock was usurped.")
                    self.is_leader = False
                else:
                    self.is_leader = True
            else:
                threshold = now - self.lease_ttl
                same_account_clause: Dict[str, Any] = {"leader_lock.account_index": self.account_index}
                if self.service_identity:
                    same_account_clause = {
                        "leader_lock.account_index": self.account_index,
                        "$or": [
                            {"leader_lock.service_identity": self.service_identity},
                            {"leader_lock.service_identity": {"$exists": False}},
                            {"leader_lock.service_identity": ""},
                        ],
                    }
                res = col.find_one_and_update(
                    {
                        "_id": "cluster_state",
                        "$and": [
                            {
                                "$or": [
                                    {"failover_claim": {"$exists": False}},
                                    {"failover_claim": None},
                                    {"failover_claim.account_index": self.account_index},
                                    {"failover_claim.expires_at": {"$lt": now}},
                                ]
                            },
                            {
                                "$or": [
                                    {"leader_lock.holder_instance_id": self.instance_id},
                                    {"leader_lock.last_heartbeat": {"$lte": 0}},
                                    {"leader_lock.last_heartbeat": {"$lt": threshold}},
                                    {"leader_lock.last_heartbeat": None},
                                    {"leader_lock": {"$exists": False}},
                                    {"failover_claim.account_index": self.account_index},
                                    same_account_clause,
                                ]
                            },
                        ],
                    },
                    {
                        "$set": {
                            "leader_lock.holder_instance_id": self.instance_id,
                            "leader_lock.account_index": self.account_index,
                            "leader_lock.service_identity": self.service_identity,
                            "leader_lock.last_heartbeat": now,
                            "leader_lock.ttl_seconds": self.lease_ttl,
                            "active_account_index": self.account_index,
                            "updated_at": now
                        },
                        "$unset": {"failover_claim": ""},
                    },
                    upsert=False
                )
                if res is not None:
                    self.is_leader = True
                    log.info(f"Successfully acquired leader lease for account {self.account_index} (Instance: {self.instance_id})")
                else:
                    self.is_leader = False
        except pymongo_errors.DuplicateKeyError:
            self.is_leader = False
        except Exception as e:
            log.error(f"Failed to acquire or renew leader lease: {e}")

        return self.is_leader

    def release_lock(self):
        if not self.is_leader:
            return
        col = self._get_collection()
        if col is None:
            return
        try:
            col.update_one(
                {
                    "_id": "cluster_state",
                    "leader_lock.holder_instance_id": self.instance_id
                },
                {
                    "$set": {
                        "leader_lock.last_heartbeat": 0,
                        "updated_at": time.time()
                    }
                }
            )
            log.info("Leader lease released gracefully.")
        except Exception as e:
            log.error(f"Error releasing leader lease: {e}")
        finally:
            self.is_leader = False

    def get_diagnostics(self) -> Dict[str, Any]:
        return {
            "is_leader": self.is_leader,
            "account_index": self.account_index,
            "instance_id": self.instance_id,
            "uptime_seconds": int(time.time() - self._start_time),
            "lease_ttl": self.lease_ttl
        }
