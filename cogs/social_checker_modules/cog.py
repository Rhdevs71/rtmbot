import discord
from discord.ext import commands
from .core import SocialCheckerCoreMixin
from .content import SocialCheckerContentMixin
from .publisher import SocialCheckerPublishingMixin
from .loop import SocialCheckerLoopMixin
from .social_commands import SocialCheckerCommandsMixin
from .youtube import YouTubeMixin
from .tiktok import TikTokMixin
from .instagram import InstagramMixin
from .threads import ThreadsMixin
from .views.clipper import handle_clipper_component_interaction, refresh_all_clipper_panels


class SocialChecker(
    SocialCheckerCoreMixin,
    SocialCheckerContentMixin,
    SocialCheckerPublishingMixin,
    SocialCheckerLoopMixin,
    SocialCheckerCommandsMixin,
    YouTubeMixin,
    TikTokMixin,
    InstagramMixin,
    ThreadsMixin,
    commands.Cog,
):
    async def _is_owner_ctx(self, user) -> bool:
        fn = getattr(self.bot, "is_bot_owner", None)
        if callable(fn) and fn(user):
            return True
        try:
            return await self.bot.is_owner(user)
        except Exception:
            return False

    async def cog_check(self, ctx):
        cmd_name = ctx.command.qualified_name if ctx.command else ""
        if cmd_name in ("reqclipper", "clipperreq"):
            return ctx.guild is not None
        if cmd_name in ("social", "socialtest", "clipperstudio", "clipperpanel", "clipperchannel", "clipperlink"):
            if await self._is_owner_ctx(ctx.author):
                return True
            perms = getattr(ctx.author, "guild_permissions", None)
            if ctx.guild and perms and (getattr(perms, "administrator", False) or getattr(perms, "manage_guild", False)):
                return True
            return False
        return await self._is_owner_ctx(ctx.author)

    @commands.Cog.listener("on_ready")
    async def on_clipper_ready_sync(self):
        if getattr(self, "_clipper_panels_synced_on_boot", False):
            return
        if self._is_social_blocked():
            return
        self._clipper_panels_synced_on_boot = True
        try:
            await refresh_all_clipper_panels(self)
        except Exception:
            pass

    @commands.Cog.listener("on_interaction")
    async def on_clipper_interaction(self, interaction: discord.Interaction):
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = str((interaction.data or {}).get("custom_id") or "")
        if not custom_id.startswith("clipper_"):
            return
        await handle_clipper_component_interaction(self, interaction, custom_id)
