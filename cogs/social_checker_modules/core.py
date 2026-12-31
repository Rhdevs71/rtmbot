import concurrent.futures
import copy
import functools
import random
import threading
import time
from .common import *
from .views import *


def _match_cache_id(target_id: str, id_list: list) -> bool:
    if not target_id or not id_list:
        return False
    if target_id in id_list:
        return True
    clean = str(target_id).strip()
    for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
        if clean.startswith(pfx):
            clean = clean[len(pfx):]
            break
    if clean in id_list:
        return True
    for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
        if f"{pfx}{clean}" in id_list:
            return True
    return False


class SocialCheckerCoreMixin:
    def _is_social_blocked(self) -> bool:
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return True
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return True
        return False

    def __init__(self, bot):
        self.bot = bot
        self.config_file = "data/social_checker_config.json"
        self.cache_file = "data/social_checker_cache.json"

        self.mongo_client = getattr(bot, "mongo_client", None)
        self.config_col = None
        self.cache_col = None
        self.queue_col = None
        self.meta_col = None
        self.breaker_col = None
        self.fetcher_state_col = None
        self._breaker_mem = {}
        self._meta_mem = {}
        self._mem_lock = threading.Lock()
        self._ensure_mongo()

        self.config = self._load_config()
        self.cache = self._load_cache()
        self.live_states = {}
        self._live_offline_misses = {}
        self._live_dispatch_inflight = set()
        self.ig_story_states = {}

        self.http_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        }

        self._blocking_executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=16,
            thread_name_prefix="sc_worker",
        )
        self._io_thread_lock = threading.Lock()
        self._cache_dirty = False
        self._notif_cache_dirty = False
        self._platform_tasks = {}
        self._platform_last_run = {}
        self._shared_http_session = None

        interval = min(15, max(5, int(self.config.get("check_interval", 15) or 15)))
        self.checker_loop.change_interval(seconds=interval)
        self.checker_loop.start()

    def _get_shared_http_session(self) -> aiohttp.ClientSession:
        sess = getattr(self, "_shared_http_session", None)
        if sess is None or sess.closed:
            connector = aiohttp.TCPConnector(limit=30, ttl_dns_cache=300)
            sess = aiohttp.ClientSession(connector=connector)
            self._shared_http_session = sess
        return sess

    def cog_unload(self):
        self.checker_loop.cancel()
        for task in getattr(self, "_platform_tasks", {}).values():
            if task and not task.done():
                task.cancel()
        sess = getattr(self, "_shared_http_session", None)
        if sess and not sess.closed:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(sess.close())
            except Exception:
                pass
        executor = getattr(self, "_blocking_executor", None)
        if executor:
            try:
                executor.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass

    async def _run_blocking(self, func, *args):
        executor = getattr(self, "_blocking_executor", None)
        if executor:
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(executor, functools.partial(func, *args))
        return await asyncio.to_thread(func, *args)

    def _ensure_mongo(self):
        if not self.mongo_client:
            self.mongo_client = getattr(self.bot, "mongo_client", None)
        if not self.mongo_client:
            mongo_uri = os.getenv("MONGO_URI") or os.getenv("MONGODB_URI")
            if mongo_uri:
                try:
                    import pymongo
                    self.mongo_client = pymongo.MongoClient(mongo_uri)
                except Exception:
                    pass
        if self.mongo_client and self.config_col is None:
            try:
                db = self.mongo_client["reSwan"]
                self.config_col = db["social_checker_config"]
                self.cache_col = db["social_checker_cache"]
                self.queue_col = db["social_post_queue"]
                self.meta_col = db["social_meta_cache"]
                self.breaker_col = db["social_circuit_breakers"]
                self.fetcher_state_col = db["social_fetcher_state"]
            except Exception:
                pass


    # --- Social fix: jendela terbit, cache metadata, circuit breaker, antrean ---
    PUBLISH_WINDOW_SEC = 1800  # jendela batas pasca reset / default pendek
    QUEUE_WINDOW_SEC = 7200  # jendela antrean IG/Threads (toleransi jeda breaker hingga 60 menit)

    def _is_too_old_to_publish(self, ts, now=None) -> bool:
        try:
            val = float(ts or 0)
        except (TypeError, ValueError):
            return False
        if val <= 0:
            return False
        return ((now if now is not None else time.time()) - val) > self.PUBLISH_WINDOW_SEC

    def _is_too_old_for_queue(self, ts, now=None) -> bool:
        try:
            val = float(ts or 0)
        except (TypeError, ValueError):
            return False
        if val <= 0:
            return False
        return ((now if now is not None else time.time()) - val) > self.QUEUE_WINDOW_SEC

    def _is_within_publish_window(self, ts, now=None) -> bool:
        try:
            val = float(ts or 0)
        except (TypeError, ValueError):
            return False
        if val <= 0:
            return False
        return ((now if now is not None else time.time()) - val) <= self.PUBLISH_WINDOW_SEC

    def _jeda_until_text(self, until_epoch) -> str:
        try:
            return datetime.fromtimestamp(float(until_epoch), tz=WIB_TZ).strftime("%H:%M WIB")
        except Exception:
            return "nanti"

    def _breaker_doc(self, lane: str) -> dict:
        self._ensure_mongo()
        if getattr(self, "breaker_col", None) is not None:
            try:
                doc = self.breaker_col.find_one({"_id": lane})
                if isinstance(doc, dict):
                    return doc
            except Exception:
                pass
        lock = getattr(self, "_mem_lock", None)
        if lock:
            with lock:
                return dict((getattr(self, "_breaker_mem", None) or {}).get(lane) or {})
        return dict((getattr(self, "_breaker_mem", None) or {}).get(lane) or {})

    def _breaker_save(self, lane: str, doc: dict):
        doc = {"_id": lane, **{k: v for k, v in doc.items() if k != "_id"}}
        lock = getattr(self, "_mem_lock", None)
        if lock:
            with lock:
                if not hasattr(self, "_breaker_mem") or self._breaker_mem is None:
                    self._breaker_mem = {}
                self._breaker_mem[lane] = doc
        else:
            if not hasattr(self, "_breaker_mem") or self._breaker_mem is None:
                self._breaker_mem = {}
            self._breaker_mem[lane] = doc
        self._ensure_mongo()
        if getattr(self, "breaker_col", None) is not None:
            try:
                self.breaker_col.replace_one({"_id": lane}, doc, upsert=True)
            except Exception:
                pass

    def _breaker_remaining(self, lane: str) -> float:
        doc = self._breaker_doc(lane)
        return max(0.0, float(doc.get("open_until") or 0) - time.time())

    def _breaker_is_open(self, lane: str) -> bool:
        return self._breaker_remaining(lane) > 0

    def _record_lane_429(self, lane: str, immediate: bool = False) -> float:
        """3x 429 beruntun (atau immediate) -> tutup jalur 15, lalu 30, lalu 60 menit."""
        doc = self._breaker_doc(lane)
        failures = int(doc.get("failures") or 0) + 1
        step = int(doc.get("step") or 0)
        open_until = float(doc.get("open_until") or 0)
        if immediate or failures >= 3:
            delay = (900.0, 1800.0, 3600.0)[min(step, 2)] * random.uniform(0.8, 1.2)
            open_until = max(open_until, time.time() + delay)
            step = min(step + 1, 2)
            failures = 0
            print(f"[SocialChecker] Circuit breaker '{lane}' terbuka, jeda sampai {self._jeda_until_text(open_until)}")
        self._breaker_save(lane, {"failures": failures, "step": step, "open_until": open_until, "last_429_at": time.time()})
        return open_until

    def _record_lane_success(self, lane: str):
        doc = self._breaker_doc(lane)
        if doc.get("failures") or doc.get("step") or float(doc.get("open_until") or 0) > time.time():
            self._breaker_save(lane, {"failures": 0, "step": 0, "open_until": 0, "last_ok_at": time.time()})

    def _meta_cache_get(self, key: str):
        self._ensure_mongo()
        doc = None
        if getattr(self, "meta_col", None) is not None:
            try:
                doc = self.meta_col.find_one({"_id": key})
            except Exception:
                doc = None
        if not isinstance(doc, dict):
            lock = getattr(self, "_mem_lock", None)
            if lock:
                with lock:
                    doc = (getattr(self, "_meta_mem", None) or {}).get(key)
            else:
                doc = (getattr(self, "_meta_mem", None) or {}).get(key)
        if not isinstance(doc, dict):
            return None
        if float(doc.get("expires_at") or 0) <= time.time():
            return None
        meta = doc.get("meta")
        return dict(meta) if isinstance(meta, dict) and meta else None

    def _meta_negative_until(self, key: str) -> float:
        self._ensure_mongo()
        doc = None
        if getattr(self, "meta_col", None) is not None:
            try:
                doc = self.meta_col.find_one({"_id": key})
            except Exception:
                doc = None
        if not isinstance(doc, dict):
            lock = getattr(self, "_mem_lock", None)
            if lock:
                with lock:
                    doc = (getattr(self, "_meta_mem", None) or {}).get(key)
            else:
                doc = (getattr(self, "_meta_mem", None) or {}).get(key)
        if not isinstance(doc, dict):
            return 0.0
        until = float(doc.get("negative_until") or 0)
        return until if until > time.time() else 0.0

    def _meta_cache_put(self, key: str, meta: dict, ttl_sec: int = 7 * 24 * 3600):
        if not key or not isinstance(meta, dict) or not meta:
            return
        clean = {k: v for k, v in meta.items() if not str(k).startswith("_")}
        doc = {"_id": key, "meta": clean, "expires_at": time.time() + ttl_sec, "negative_until": 0}
        lock = getattr(self, "_mem_lock", None)
        if lock:
            with lock:
                if not hasattr(self, "_meta_mem") or self._meta_mem is None:
                    self._meta_mem = {}
                self._meta_mem[key] = doc
        else:
            if not hasattr(self, "_meta_mem") or self._meta_mem is None:
                self._meta_mem = {}
            self._meta_mem[key] = doc
        self._ensure_mongo()
        if getattr(self, "meta_col", None) is not None:
            try:
                self.meta_col.replace_one({"_id": key}, doc, upsert=True)
            except Exception:
                pass

    def _meta_negative_put(self, key: str, minutes: int = 45):
        if not key:
            return
        doc = {"_id": key, "meta": None, "expires_at": 0, "negative_until": time.time() + minutes * 60}
        lock = getattr(self, "_mem_lock", None)
        if lock:
            with lock:
                if not hasattr(self, "_meta_mem") or self._meta_mem is None:
                    self._meta_mem = {}
                self._meta_mem[key] = doc
        else:
            if not hasattr(self, "_meta_mem") or self._meta_mem is None:
                self._meta_mem = {}
            self._meta_mem[key] = doc
        self._ensure_mongo()
        if getattr(self, "meta_col", None) is not None:
            try:
                self.meta_col.replace_one({"_id": key}, doc, upsert=True)
            except Exception:
                pass

    def _load_config(self):
        default_config = {
            "check_interval": 30,
            "targets": [],
            "clipper_guilds": {},
            "clipper_requests": [],
        }
        self._ensure_mongo()
        loaded = None
        if self.config_col is not None:
            try:
                doc = self.config_col.find_one({"_id": "social_checker_config"})
                if doc and "data" in doc and isinstance(doc["data"], dict):
                    loaded = {**default_config, **doc["data"]}
            except Exception:
                pass

        if not loaded and os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if data.get("targets"):
                        loaded = {**default_config, **data}
            except Exception:
                pass

        if not loaded:
            loaded = default_config

        if not loaded.get("targets") and self.mongo_client:
            try:
                db = self.mongo_client["reSwan"]
                old_doc = db["yt_test_config"].find_one({"_id": "yt_test_config"})
                if old_doc and "data" in old_doc and "channels" in old_doc["data"]:
                    migrated_targets = []
                    for ch in old_doc["data"]["channels"]:
                        migrated_targets.append({
                            "id": str(uuid.uuid4())[:8],
                            "platform": "youtube",
                            "identifier": ch.get("channel_id"),
                            "display_name": ch.get("channel_name", "YouTube Channel"),
                            "target_guild_id": None,
                            "target_channel_id": ch.get("target_discord_channel_id"),
                            "mention_role": ch.get("mention_role", "@everyone"),
                            "message_mode": "ai",
                            "custom_template": None,
                            "enabled": ch.get("enabled", True),
                            "added_at": ch.get("added_at") or datetime.now(timezone.utc).isoformat(),
                        })
                    if migrated_targets:
                        loaded["targets"] = migrated_targets
                        self.config = loaded
                        self._save_config()
            except Exception:
                pass

        return loaded

    def _save_config(self, snapshot: Optional[dict] = None):
        data_to_save = snapshot if snapshot is not None else copy.deepcopy(self.config)
        lock = getattr(self, "_io_thread_lock", None)
        if lock:
            with lock:
                self._write_config_unlocked(data_to_save)
        else:
            self._write_config_unlocked(data_to_save)

    def _write_config_unlocked(self, data_to_save: dict):
        try:
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data_to_save, f, indent=4)
        except Exception:
            pass

        self._ensure_mongo()
        if self.config_col is not None:
            try:
                self.config_col.replace_one(
                    {"_id": "social_checker_config"},
                    {"_id": "social_checker_config", "data": data_to_save},
                    upsert=True,
                )
            except Exception:
                pass

    async def _save_config_async(self):
        snapshot = copy.deepcopy(self.config)
        await self._run_blocking(self._save_config, snapshot)

    def _load_cache(self):
        default_cache = {
            "posted_ids": [],
            "active_premieres": {},
            "premiere_announced_ids": [],
            "tiktok_live_history": {},
            "cache_reset_at": 0,
        }
        self._ensure_mongo()
        if self.cache_col is not None:
            try:
                doc = self.cache_col.find_one({"_id": "social_checker_cache"})
                if doc and "data" in doc:
                    cdata = doc["data"]
                    merged = list(set(default_cache["posted_ids"] + cdata.get("posted_ids", [])))
                    active_prem = cdata.get("active_premieres", {})
                    if not isinstance(active_prem, dict):
                        active_prem = {}
                    prem_announced = list(set(cdata.get("premiere_announced_ids", [])))
                    tt_live_hist = cdata.get("tiktok_live_history", {})
                    if not isinstance(tt_live_hist, dict):
                        tt_live_hist = {}
                    reset_at = cdata.get("cache_reset_at") or 0
                    return {
                        "posted_ids": merged,
                        "active_premieres": active_prem,
                        "premiere_announced_ids": prem_announced,
                        "tiktok_live_history": tt_live_hist,
                        "cache_reset_at": float(reset_at) if isinstance(reset_at, (int, float)) else 0,
                    }
            except Exception:
                pass

        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return {**default_cache, **data}
            except Exception:
                pass

        os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
        with open(self.cache_file, "w", encoding="utf-8") as f:
            json.dump(default_cache, f, indent=4)
        return default_cache

    def _is_id_posted(self, vid: str) -> bool:
        if not vid:
            return False
        clean_vid = str(vid).strip()
        if _match_cache_id(clean_vid, self.cache.get("posted_ids", [])):
            return True
        if _match_cache_id(clean_vid, self.cache.get("premiere_announced_ids", [])):
            return True
        if clean_vid in self.cache.get("active_premieres", {}):
            return True

        notif_cog = getattr(self.bot, "get_cog", lambda _: None)("Content Radar & Feed") or getattr(self.bot, "get_cog", lambda _: None)("ContentRadar")
        if notif_cog and hasattr(notif_cog, "config"):
            notif_cached_ids = notif_cog.config.get("recent_video_ids", [])
            if _match_cache_id(clean_vid, notif_cached_ids):
                if clean_vid not in self.cache.setdefault("posted_ids", []):
                    self.cache["posted_ids"].append(clean_vid)
                    self._cache_dirty = True
                return True
        else:
            notif_file = "data/notif.json"
            if os.path.exists(notif_file):
                try:
                    with open(notif_file, "r", encoding="utf-8") as f:
                        notif_data = json.load(f)
                    if _match_cache_id(clean_vid, notif_data.get("recent_video_ids", [])):
                        if clean_vid not in self.cache.setdefault("posted_ids", []):
                            self.cache["posted_ids"].append(clean_vid)
                            self._cache_dirty = True
                        return True
                except Exception:
                    pass
        return False

    def _mark_posted_id_mem(self, vid: str, sync_notif: bool = True) -> bool:
        if not vid:
            return False
        clean_vid = str(vid).strip()
        if not clean_vid:
            return False
        changed = False
        posted_ids = self.cache.setdefault("posted_ids", [])
        if clean_vid not in posted_ids:
            posted_ids.append(clean_vid)
            changed = True
        if len(posted_ids) > 1000:
            self.cache["posted_ids"] = posted_ids[-1000:]
        prem_ids = self.cache.setdefault("premiere_announced_ids", [])
        if len(prem_ids) > 500:
            self.cache["premiere_announced_ids"] = prem_ids[-500:]
        if changed:
            self._cache_dirty = True

        if sync_notif and not clean_vid.startswith(("ig_", "ig_live_", "story_", "th_")):
            try:
                notif_cog = getattr(self.bot, "get_cog", lambda _: None)("Content Radar & Feed") or getattr(self.bot, "get_cog", lambda _: None)("ContentRadar")
                if notif_cog and hasattr(notif_cog, "config"):
                    notif_recent = notif_cog.config.setdefault("recent_video_ids", [])
                    pfx_id = f"yt_{clean_vid}" if len(clean_vid) == 11 and clean_vid.isalnum() else clean_vid
                    if not _match_cache_id(clean_vid, notif_recent):
                        notif_recent.append(pfx_id)
                        if len(notif_recent) > 50:
                            notif_recent.pop(0)
                        self._notif_cache_dirty = True
            except Exception:
                pass
        return changed

    def _record_posted_id(self, vid: str, persist: bool = True, sync_notif: bool = True):
        if not vid:
            return
        self._mark_posted_id_mem(vid, sync_notif=sync_notif)
        if not persist:
            return
        self._save_cache()
        if sync_notif:
            try:
                notif_cog = getattr(self.bot, "get_cog", lambda _: None)("Content Radar & Feed") or getattr(self.bot, "get_cog", lambda _: None)("ContentRadar")
                if notif_cog and hasattr(notif_cog, "save_config"):
                    notif_cog.save_config()
            except Exception:
                pass

    def _is_before_reset_cutoff(self, ts, max_lookback_sec: int = 1800) -> bool:
        """Skip VODs older than (cache_reset_at - 30 min) after a global cache reset."""
        reset_at = self.cache.get("cache_reset_at") or 0
        if not isinstance(reset_at, (int, float)) or reset_at <= 0:
            return False
        if not ts:
            return False
        try:
            val = float(ts)
        except (TypeError, ValueError):
            return False
        return val > 0 and val < (float(reset_at) - max_lookback_sec)

    def _is_tiktok_live_blocked(self, target_id: str, clean_user: str, room_id: str, cooldown_sec: int = 2700) -> bool:
        """Check persistent TikTok live history to prevent duplicate notifications while a stream is live or flickering."""
        hist = self.cache.get("tiktok_live_history", {})
        if not isinstance(hist, dict):
            return False
        key = f"{target_id}:{clean_user}" if target_id else clean_user
        entry = hist.get(key)
        if not isinstance(entry, dict):
            return False
        rid = str(room_id or "").strip()
        recent_rids = entry.get("recent_room_ids") or []
        if rid and rid != "active" and (rid == str(entry.get("room_id") or "") or rid in recent_rids):
            return True
        sent_at = entry.get("sent_at") or 0
        if isinstance(sent_at, (int, float)) and (time.time() - float(sent_at)) < cooldown_sec:
            return True
        return False

    def _mark_tiktok_live_sent(self, target_id: str, clean_user: str, room_id: str):
        hist = self.cache.setdefault("tiktok_live_history", {})
        key = f"{target_id}:{clean_user}" if target_id else clean_user
        entry = hist.get(key)
        if not isinstance(entry, dict):
            entry = {}
        rid = str(room_id or "").strip()
        recent_rids = list(entry.get("recent_room_ids") or [])
        if rid and rid != "active" and rid not in recent_rids:
            recent_rids.append(rid)
        if len(recent_rids) > 20:
            recent_rids = recent_rids[-20:]
        hist[key] = {
            "room_id": rid or entry.get("room_id", ""),
            "sent_at": time.time(),
            "recent_room_ids": recent_rids,
        }
        self._cache_dirty = True

    def _save_cache(self, snapshot: Optional[dict] = None):
        if snapshot is None:
            if len(self.cache.get("posted_ids", [])) > 1000:
                self.cache["posted_ids"] = self.cache["posted_ids"][-1000:]
            if len(self.cache.get("premiere_announced_ids", [])) > 500:
                self.cache["premiere_announced_ids"] = self.cache["premiere_announced_ids"][-500:]
            data_to_save = copy.deepcopy(self.cache)
        else:
            data_to_save = snapshot

        lock = getattr(self, "_io_thread_lock", None)
        if lock:
            with lock:
                self._write_cache_unlocked(data_to_save)
        else:
            self._write_cache_unlocked(data_to_save)

    def _write_cache_unlocked(self, data_to_save: dict):
        try:
            os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(data_to_save, f, indent=4)
        except Exception:
            pass

        self._ensure_mongo()
        if self.cache_col is not None:
            try:
                self.cache_col.update_one(
                    {"_id": "social_checker_cache"},
                    {"$set": {
                        "data.posted_ids": data_to_save.get("posted_ids", []),
                        "data.active_premieres": data_to_save.get("active_premieres", {}),
                        "data.premiere_announced_ids": data_to_save.get("premiere_announced_ids", []),
                        "data.tiktok_live_history": data_to_save.get("tiktok_live_history", {}),
                        "data.cache_reset_at": data_to_save.get("cache_reset_at", 0),
                    }},
                    upsert=True,
                )
            except Exception:
                pass

    async def _save_cache_async(self):
        if len(self.cache.get("posted_ids", [])) > 1000:
            self.cache["posted_ids"] = self.cache["posted_ids"][-1000:]
        if len(self.cache.get("premiere_announced_ids", [])) > 500:
            self.cache["premiere_announced_ids"] = self.cache["premiere_announced_ids"][-500:]
        snapshot = copy.deepcopy(self.cache)
        self._cache_dirty = False
        await self._run_blocking(self._save_cache, snapshot)

    async def _flush_cache_async(self, force: bool = False):
        if force or getattr(self, "_cache_dirty", False):
            await self._save_cache_async()
        if getattr(self, "_notif_cache_dirty", False):
            self._notif_cache_dirty = False
            try:
                notif_cog = getattr(self.bot, "get_cog", lambda _: None)("Content Radar & Feed") or getattr(self.bot, "get_cog", lambda _: None)("ContentRadar")
                if notif_cog:
                    if hasattr(notif_cog, "save_config_async"):
                        await notif_cog.save_config_async()
                    elif hasattr(notif_cog, "save_config"):
                        await self._run_blocking(notif_cog.save_config)
            except Exception:
                pass

    async def _clear_target_cache(self, platform: Optional[str] = None, identifier: Optional[str] = None) -> int:
        removals = set()

        if platform == "instagram":
            if identifier:
                clean_user = normalize_instagram_username(identifier)
                if clean_user in self.ig_story_states:
                    self.ig_story_states.pop(clean_user, None)
                for vid in list(self.cache.get("posted_ids", [])):
                    if vid.startswith(f"ig_story_{clean_user}_"):
                        removals.add(vid)
                try:
                    breaker_open = await self._run_blocking(self._breaker_is_open, "instagram")
                    items = [] if breaker_open else await self._fetch_instagram_content(clean_user)
                    for item in items:
                        vid = item.get("video_id")
                        if vid and vid in self.cache.get("posted_ids", []):
                            removals.add(vid)
                except Exception:
                    pass
                if not removals:
                    ig_targets = [t for t in self.config.get("targets", []) if t.get("platform") == "instagram"]
                    if len(ig_targets) <= 1:
                        for vid in list(self.cache.get("posted_ids", [])):
                            if vid.startswith("ig_"):
                                removals.add(vid)
            else:
                for vid in list(self.cache.get("posted_ids", [])):
                    if vid.startswith("ig_"):
                        removals.add(vid)
                self.ig_story_states.clear()

        elif platform == "tiktok":
            if identifier:
                clean_user = normalize_tiktok_username(identifier)
                if clean_user in self.live_states:
                    self.live_states.pop(clean_user, None)
                if hasattr(self, "_live_offline_misses"):
                    self._live_offline_misses.pop(clean_user, None)
                tt_hist = self.cache.get("tiktok_live_history")
                if isinstance(tt_hist, dict):
                    for hk in [k for k in list(tt_hist.keys()) if k == clean_user or k.endswith(f":{clean_user}")]:
                        tt_hist.pop(hk, None)
                        self._cache_dirty = True
                for vid in list(self.cache.get("posted_ids", [])):
                    if vid.startswith(f"tt_{clean_user}_"):
                        removals.add(vid)
                try:
                    items = await self._fetch_tiktok_content(clean_user)
                    for item in items:
                        vid = item.get("video_id")
                        if vid and vid in self.cache.get("posted_ids", []):
                            removals.add(vid)
                except Exception:
                    pass
                if not removals:
                    tt_targets = [t for t in self.config.get("targets", []) if t.get("platform") == "tiktok"]
                    if len(tt_targets) <= 1:
                        for vid in list(self.cache.get("posted_ids", [])):
                            if vid.startswith("tt_") or (vid.isdigit() and len(vid) >= 15):
                                removals.add(vid)
            else:
                for vid in list(self.cache.get("posted_ids", [])):
                    if vid.startswith("tt_") or (vid.isdigit() and len(vid) >= 15):
                        removals.add(vid)
                self.live_states.clear()
                if hasattr(self, "_live_offline_misses"):
                    self._live_offline_misses.clear()
                if isinstance(self.cache.get("tiktok_live_history"), dict):
                    self.cache["tiktok_live_history"] = {}
                    self._cache_dirty = True

        elif platform == "youtube":
            if identifier:
                clean_user = identifier.strip()
                if clean_user in self.live_states:
                    self.live_states.pop(clean_user, None)
                if hasattr(self, "_live_offline_misses"):
                    self._live_offline_misses.pop(clean_user, None)
                tt_hist = self.cache.get("tiktok_live_history")
                if isinstance(tt_hist, dict):
                    for hk in [k for k in list(tt_hist.keys()) if k == clean_user or k.endswith(f":{clean_user}")]:
                        tt_hist.pop(hk, None)
                        self._cache_dirty = True
                try:
                    items = await self._fetch_youtube_content(clean_user)
                    for item in items:
                        vid = item.get("video_id")
                        if vid and vid in self.cache.get("posted_ids", []):
                            removals.add(vid)
                except Exception:
                    pass
                if not removals:
                    yt_targets = [t for t in self.config.get("targets", []) if t.get("platform") == "youtube"]
                    if len(yt_targets) <= 1:
                        for vid in list(self.cache.get("posted_ids", [])):
                            if not vid.startswith("ig_") and not vid.startswith("tt_") and not (vid.isdigit() and len(vid) >= 15):
                                removals.add(vid)
            else:
                for vid in list(self.cache.get("posted_ids", [])):
                    if not vid.startswith("ig_") and not vid.startswith("tt_") and not (vid.isdigit() and len(vid) >= 15):
                        removals.add(vid)
                self.live_states.clear()
                if hasattr(self, "_live_offline_misses"):
                    self._live_offline_misses.clear()
                if isinstance(self.cache.get("tiktok_live_history"), dict):
                    self.cache["tiktok_live_history"] = {}
                    self._cache_dirty = True

        elif platform == "threads":
            if identifier:
                clean_user = identifier.strip().lstrip("@").lower()
                for vid in list(self.cache.get("posted_ids", [])):
                    if vid.startswith(f"threads_{clean_user}_") or vid.startswith("threads_"):
                        removals.add(vid)
            else:
                for vid in list(self.cache.get("posted_ids", [])):
                    if vid.startswith("threads_"):
                        removals.add(vid)

        else:
            for vid in list(self.cache.get("posted_ids", [])):
                removals.add(vid)
            self.ig_story_states.clear()
            self.live_states.clear()

        removed_count = len(removals)
        if removals:
            self.cache["posted_ids"] = [x for x in self.cache.get("posted_ids", []) if x not in removals]
            try:
                os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
                with open(self.cache_file, "w", encoding="utf-8") as f:
                    json.dump(self.cache, f, indent=4)
            except Exception:
                pass

            self._ensure_mongo()
            if self.cache_col is not None:
                try:
                    self.cache_col.update_one(
                        {"_id": "social_checker_cache"},
                        {"$pull": {"data.posted_ids": {"$in": list(removals)}}}
                    )
                except Exception:
                    pass

        return removed_count
