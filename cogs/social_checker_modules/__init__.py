from .cog import SocialChecker


async def setup(bot):
    await bot.add_cog(SocialChecker(bot))
