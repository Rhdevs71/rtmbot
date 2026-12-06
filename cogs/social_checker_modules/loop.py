import time
from .common import *
from .views import *


class SocialCheckerLoopMixin:
    async def _run_platform_cycle(self, platform: str):
        targets = [
            t for t in self.config.get("targets", [])
            if t.get("enabled", True) and t.get("platform") == platform
        ]
        if not targets:
            return

        sem = asyncio.Semaphore(4)
        started_at = time.monotonic()

        async def _guarded_target(target_item):
            async with sem:
                return await asyncio.wait_for(self._process_single_target(target_item), timeout=90.0)

        results = await asyncio.gather(*[_guarded_target(t) for t in targets], return_exceptions=True)
        for res, t in zip(results, targets):
            if isinstance(res, Exception):
                print(f"[SocialChecker] Error processing {t.get('platform')} {t.get('identifier')}: {res}")

        elapsed = time.monotonic() - started_at
        if elapsed > 15.0:
            print(f"[SocialChecker] [timing] Platform {platform} cycle took {elapsed:.1f}s ({len(targets)} targets)")

    @tasks.loop(seconds=30)
    async def checker_loop(self):
        if hasattr(self.bot, "leader_manager") and not self.bot.leader_manager.is_leader:
            return
        targets = [t for t in self.config.get("targets", []) if t.get("enabled", True)]
        if not targets:
            return

        if not hasattr(self, "_platform_tasks") or self._platform_tasks is None:
            self._platform_tasks = {}

        platforms = list(dict.fromkeys(t.get("platform") for t in targets if t.get("platform")))
        for platform in platforms:
            existing = self._platform_tasks.get(platform)
            if existing and not existing.done():
                continue
            self._platform_tasks[platform] = asyncio.create_task(self._run_platform_cycle(platform))

    @checker_loop.before_loop
    async def before_checker_loop(self):
        await self.bot.wait_until_ready()

    @checker_loop.error
    async def on_checker_loop_error(self, error):
        print(f"[SocialChecker] Error in checker loop: {error}")
