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
from .views.clipper import (
    get_clipper_guild_config,
    handle_clipper_component_interaction,
    refresh_all_clipper_panels,
    schedule_clipper_panel_reposition,
)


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

    @commands.Cog.listener("on_message")
    async def on_clipper_panel_message(self, message: discord.Message):
        if not message.guild:
            return
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        if self._is_social_blocked():
            return
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return
        cfg = get_clipper_guild_config(self, message.guild.id)
        if not cfg.get("sticky_bottom", True):
            return
        panel_ch_id = cfg.get("panel_channel_id")
        if not panel_ch_id or int(message.channel.id) != int(panel_ch_id):
            return
        if int(message.channel.id) in getattr(self, "_clipper_panel_posting", set()):
            return
        panel_msg_id = cfg.get("panel_message_id")
        if panel_msg_id and int(message.id) == int(panel_msg_id):
            return
        schedule_clipper_panel_reposition(self, message.guild, message.channel, delay=2.5)
