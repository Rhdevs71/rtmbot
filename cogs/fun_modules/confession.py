from .common import *
from .views import *


class ConfessionCommandsMixin:
    @app_commands.command(name="setcurhat", description="Set channel untuk menampung curhatan anonim.")
    @app_commands.describe(channel="Channel text tujuan")
    @app_commands.default_permissions(administrator=True)
    async def set_confess_channel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild_id_str = str(interaction.guild_id)
        self.confess_col.update_one(
            {"_id": guild_id_str},
            {"$set": {"channel_id": str(channel.id)}, "$setOnInsert": {"counter": 0}},
            upsert=True
        )
        await interaction.response.send_message(f"✅ Channel pengakuan anonim berhasil diset ke {channel.mention}!", ephemeral=True)

    @app_commands.command(name="confess_setup", description="Kirim pesan instruksi dengan tombol curhat anonim di channel ini.")
    @app_commands.default_permissions(administrator=True)
    async def confess_setup(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="🤫 Bilik Rahasia - Kirim Curhatan Anonim",
            description=(
                "Punya rahasia, kekesalan, kesedihan, atau curhatan yang ingin dikeluarkan tanpa ada orang yang tahu siapa kamu? \n\n"
                "Klik tombol **Kirim Curhat Anonim** di bawah ini untuk menulis curhatmu secara rahasia. \n"
                "Curhatan kamu akan diproses dan dibalas oleh **Raka (AI Psychologist)** secara otomatis di channel ini."
            ),
            color=discord.Color.from_rgb(88, 101, 242)
        )
        await interaction.channel.send(embed=embed, view=ConfessionSetupView(self))
        await interaction.response.send_message("✅ Pesan setup berhasil dikirim!", ephemeral=True)

    @app_commands.command(name="confess", description="Kirim curhatan anonim lewat modal.")
    async def confess_slash(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ConfessionModal(self))
