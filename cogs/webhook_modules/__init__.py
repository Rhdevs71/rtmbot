from .common import *
from .views import *
from .cog import BroadcastNexus


async def setup(bot):
    await bot.add_cog(BroadcastNexus(bot))
