from .cog import ArcadeMinigames


async def setup(bot):
    await bot.add_cog(ArcadeMinigames(bot))
