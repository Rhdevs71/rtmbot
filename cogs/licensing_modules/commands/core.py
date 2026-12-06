from ..common import *
from ..engine import LicensingEngine
from ..views import *




class LicensingCoreMixin:
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.engine = LicensingEngine(bot)
        self.bot.licensing_engine = self.engine

    async def cog_load(self):
        await self.engine.initialize()
        self.bot.add_view(PublicLicenseActionView(self.bot, self.engine, target_user_id=0))
        self.bot.add_view(OwnerDashboardView(self.bot, self.engine))
        self.bot.add_view(ServerManagerView(self.bot, self.engine, None))
