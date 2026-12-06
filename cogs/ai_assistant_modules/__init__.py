from .cog import AIAssistant


async def setup(bot):
    await bot.add_cog(AIAssistant(bot))
