from .common import *
from .engine import LicensingEngine
from .views import *
from .cards import build_license_reject_card
from .access import global_check_command_access, global_check_interaction_access
from .cog import LicensingCog
from discord.ext import commands


async def setup(bot: commands.Bot):
    cog = LicensingCog(bot)
    await bot.add_cog(cog)
