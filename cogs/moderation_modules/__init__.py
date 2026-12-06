from .cog import SentinelGuard


async def setup(bot):
    await bot.add_cog(SentinelGuard(bot))
