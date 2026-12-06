from .cog import TavernPartyGames


async def setup(bot):
    await bot.add_cog(TavernPartyGames(bot))
