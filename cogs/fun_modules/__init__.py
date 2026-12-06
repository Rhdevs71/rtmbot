from .common import *
from .views import *
from .cog import EntertainmentArcade


async def setup(bot):
    await bot.add_cog(EntertainmentArcade(bot))
