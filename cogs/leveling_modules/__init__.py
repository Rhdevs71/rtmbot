from .cog import ProgressionSystem


async def setup(bot):
    await bot.add_cog(ProgressionSystem(bot))
