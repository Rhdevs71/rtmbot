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
    async def cog_check(self, ctx):
        return await self.bot.is_owner(ctx.author)
