import random
import time
from .common import *
from .views import *


_PLATFORM_COOLDOWNS = {
    "youtube": 0.0,
    "tiktok": 22.0,
}

_STARTUP_GRACE_SECONDS = 20.0


class SocialCheckerLoopMixin:
    async def _run_platform_cycle(self, platform: str):
        if self._is_social_blocked():
            return
        targets = [
            t for t in self.config.get("targets", [])
            if t.get("enabled", True) and t.get("platform") == platform
        ]
        if not targets:
            return

        if platform == "instagram" and time.monotonic() < getattr(self, "_ig_backoff_until", 0.0):
            return

        sem = asyncio.Semaphore(1 if platform == "instagram" else 4)
        started_at = time.monotonic()

        async def _guarded_target(idx: int, target_item):
            if self._is_social_blocked():
                return 0
            async with sem:
                if self._is_social_blocked():
                    return 0
                if platform == "instagram":
                    if time.monotonic() < getattr(self, "_ig_backoff_until", 0.0):
                        return 0
                    if idx > 0:
                        await asyncio.sleep(random.uniform(2.5, 4.5))
                    if time.monotonic() < getattr(self, "_ig_backoff_until", 0.0):
                        return 0
                if self._is_social_blocked():
                    return 0
                return await asyncio.wait_for(self._process_single_target(target_item), timeout=90.0)

        results = await asyncio.gather(
            *[_guarded_target(i, t) for i, t in enumerate(targets)],
            return_exceptions=True,
        )
        for res, t in zip(results, targets):
            if isinstance(res, Exception):
                print(f"[SocialChecker] Error processing {t.get('platform')} {t.get('identifier')}: {res}")

        elapsed = time.monotonic() - started_at
        if elapsed > 15.0:
            print(f"[SocialChecker] [timing] Platform {platform} cycle took {elapsed:.1f}s ({len(targets)} targets)")


    async def _process_social_queue(self, platform: str = None) -> int:
        """Baca antrean Mongo dari fetcher (IG/Threads). Railway tidak menembak IG/Threads untuk deteksi."""
        if self._is_social_blocked():
            return 0
        self._ensure_mongo()
        if getattr(self, "queue_col", None) is None:
            return 0
        now = time.time()
        # Heartbeat fetcher: peringatan saja, tidak ada polling darurat dari Railway.
        try:
            hb = await self._run_blocking(lambda: self.fetcher_state_col.find_one({"_id": "heartbeat"})) if getattr(self, "fetcher_state_col", None) is not None else None
            last_run = float((hb or {}).get("last_run_at") or 0)
            if last_run and (now - last_run) > 900 and (now - getattr(self, "_fetcher_stale_warned_at", 0)) > 3600:
                self._fetcher_stale_warned_at = now
                print(f"[SocialChecker] PERINGATAN: fetcher IG/Threads tidak jalan sejak {self._jeda_until_text(last_run)}; cek cron-job/GitHub Actions.")
        except Exception:
            pass
        sent = 0
        for _ in range(10):
            if self._is_social_blocked():
                break
            query = {
                "$or": [
                    {"status": "pending", "next_retry_at": {"$lte": now}},
                    {"status": "processing", "claimed_at": {"$lte": now - 180}},
                ]
            }
            if platform:
                query["platform"] = platform
            def _claim(q=query):
                try:
                    return self.queue_col.find_one_and_update(
                        q, {"$set": {"status": "processing", "claimed_at": time.time()}},
                        sort=[("detected_at", 1)])
                except Exception:
                    return None
            doc = await self._run_blocking(_claim)
            if not isinstance(doc, dict):
                break
            content = dict(doc.get("content") or {})
            target = dict(doc.get("target") or {})
            # Sinkronkan target dengan config terbaru (channel/enabled/template)
            doc_platform = str(doc.get("platform") or target.get("platform") or "").lower()
            doc_tid = str(target.get("id") or "")
            doc_ident = str(target.get("identifier") or "").lstrip("@").strip().lower()
            matched_cfg = None
            for cfg_t in self.config.get("targets", []):
                if str(cfg_t.get("platform") or "").lower() != doc_platform:
                    continue
                if doc_tid and str(cfg_t.get("id") or "") == doc_tid:
                    matched_cfg = cfg_t
                    break
                if doc_ident and str(cfg_t.get("identifier") or "").lstrip("@").strip().lower() == doc_ident:
                    matched_cfg = cfg_t
            if matched_cfg is not None:
                if not matched_cfg.get("enabled", True):
                    await self._run_blocking(
                        lambda did=doc.get("_id"): self.queue_col.update_one(
                            {"_id": did}, {"$set": {"status": "done", "done_at": time.time(), "note": "target_disabled"}}
                        )
                    )
                    continue
                target = dict(matched_cfg)

            vid = str(content.get("video_id") or doc.get("video_id") or "")
            ts = float(content.get("timestamp") or doc.get("detected_at") or now)
            def _finish(fields, doc_id=doc.get("_id")):
                try:
                    self.queue_col.update_one({"_id": doc_id}, {"$set": fields})
                except Exception:
                    pass
            if vid and self._is_id_posted(vid):
                await self._run_blocking(_finish, {"status": "done", "done_at": time.time(), "note": "already_posted"})
                continue
            too_old = (
                self._is_too_old_for_queue(ts, now)
                if hasattr(self, "_is_too_old_for_queue")
                else self._is_too_old_to_publish(ts, now)
            )
            before_reset = self._is_before_reset_cutoff(ts) if hasattr(self, "_is_before_reset_cutoff") else False
            should_sync_notif = doc_platform not in ("instagram", "threads")
            if too_old or before_reset:
                # Lewat jendela antrean / sebelum batas reset cache: dicatat lewat, tidak diterbitkan.
                if vid:
                    self._mark_posted_id_mem(vid, sync_notif=should_sync_notif)
                await self._run_blocking(_finish, {"status": "done", "done_at": time.time(), "note": "skipped_old"})
                continue
            content["_from_queue"] = True
            if doc.get("platform") == "instagram" and not (content.get("is_reel") and not content.get("video_url")):
                content["_ig_enriched"] = True
            ok = False
            try:
                ok = await self._send_content_card(target, content)
            except Exception as e:
                print(f"[SocialChecker] Antrean {doc.get('platform')} {vid} gagal kirim: {e}")
            if ok:
                if vid:
                    self._mark_posted_id_mem(vid, sync_notif=should_sync_notif)
                await self._run_blocking(_finish, {"status": "done", "done_at": time.time()})
                sent += 1
                await asyncio.sleep(2)
            else:
                attempts = int(doc.get("attempts") or 0) + 1
                if attempts >= 3:
                    await self._run_blocking(_finish, {"status": "failed", "attempts": attempts, "done_at": time.time()})
                else:
                    delay = (300, 900, 2700)[attempts - 1]
                    await self._run_blocking(_finish, {"status": "pending", "attempts": attempts, "next_retry_at": time.time() + delay})
        if sent or getattr(self, "_cache_dirty", False):
            await self._flush_cache_async()
        return sent

    @tasks.loop(seconds=15)
    async def checker_loop(self):
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        if hasattr(self.bot, "leader_manager") and not self.bot.leader_manager.is_leader:
            return
        targets = [t for t in self.config.get("targets", []) if t.get("enabled", True)]
        if not targets:
            return

        if not hasattr(self, "_platform_tasks") or self._platform_tasks is None:
            self._platform_tasks = {}
        if not hasattr(self, "_platform_last_run") or self._platform_last_run is None:
            self._platform_last_run = {}

        now_m = time.monotonic()
        started_m = getattr(self, "_loop_started_at", None)
        if started_m is None:
            started_m = now_m
            self._loop_started_at = started_m

        yt_websub_due = False
        if hasattr(self, "_sync_youtube_websub") and (now_m - getattr(self, "_yt_websub_last_sync", 0.0)) >= 259200.0:
            yt_websub_due = True

        # IG/Threads: baca antrean Mongo tiap ~45 detik, tanpa polling langsung.
        if (now_m - getattr(self, "_queue_last_run", 0.0)) >= 45.0 and (now_m - started_m) >= _STARTUP_GRACE_SECONDS:
            self._queue_last_run = now_m
            existing_q = self._platform_tasks.get("_social_queue")
            if not existing_q or existing_q.done():
                self._platform_tasks["_social_queue"] = asyncio.create_task(self._process_social_queue())

        platforms = list(dict.fromkeys(t.get("platform") for t in targets if t.get("platform") and t.get("platform") not in ("instagram", "threads")))
        for platform in platforms:
            existing = self._platform_tasks.get(platform)
            if existing and not existing.done():
                continue
            if platform != "youtube" and (now_m - started_m) < _STARTUP_GRACE_SECONDS:
                continue
            if platform == "instagram" and now_m < getattr(self, "_ig_backoff_until", 0.0):
                continue
            min_cd = _PLATFORM_COOLDOWNS.get(platform, 22.0)
            if platform == "instagram":
                min_cd *= random.uniform(0.9, 1.15)
            last_run = self._platform_last_run.get(platform, 0.0)
            if min_cd > 0 and (now_m - last_run) < min_cd:
                continue
            self._platform_last_run[platform] = now_m
            self._platform_tasks[platform] = asyncio.create_task(self._run_platform_cycle(platform))

        if yt_websub_due and (now_m - started_m) >= _STARTUP_GRACE_SECONDS:
            self._yt_websub_last_sync = now_m
            asyncio.create_task(self._sync_youtube_websub())

    @checker_loop.before_loop
    async def before_checker_loop(self):
        await self.bot.wait_until_ready()
        if hasattr(self, "_handle_youtube_websub_push"):
            try:
                from keep_alive import set_youtube_websub_handler
                set_youtube_websub_handler(asyncio.get_running_loop(), self._handle_youtube_websub_push)
            except Exception:
                pass

    @checker_loop.error
    async def on_checker_loop_error(self, error):
        print(f"[SocialChecker] Error in checker loop: {error}")
