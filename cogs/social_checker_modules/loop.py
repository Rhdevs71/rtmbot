import random
import time
from .common import *
from .views import *


_PLATFORM_COOLDOWNS = {
    "youtube": 0.0,
    "tiktok": 22.0,
    "threads": 22.0,
    "instagram": 90.0,
}

_STARTUP_GRACE_SECONDS = 20.0


class SocialCheckerLoopMixin:
    async def _run_platform_cycle(self, platform: str):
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
            async with sem:
                if platform == "instagram":
                    if time.monotonic() < getattr(self, "_ig_backoff_until", 0.0):
                        return 0
                    if idx > 0:
                        await asyncio.sleep(random.uniform(2.5, 4.5))
                    if time.monotonic() < getattr(self, "_ig_backoff_until", 0.0):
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

        platforms = list(dict.fromkeys(t.get("platform") for t in targets if t.get("platform")))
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
