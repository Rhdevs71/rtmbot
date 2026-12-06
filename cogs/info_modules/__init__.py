from .common import *
from .views import *
from .cog import InsightHub


async def setup(bot):
    await bot.add_cog(InsightHub(bot))
