from .common import *
from .views import *
from .cog import ContentRadar


async def setup(bot):
    os.makedirs('data', exist_ok=True)
    await bot.add_cog(ContentRadar(bot))
