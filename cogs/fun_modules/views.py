from .common import *


class ConfessionModal(discord.ui.Modal, title="Kirim Curhatan Anonim"):
    confess_title = discord.ui.TextInput(
        label="Judul Curhatan (Opsional)",
        placeholder="Misal: Patah Hati, Capek Kuliah, dll...",
        required=False,
        max_length=100
    )
    confess_content = discord.ui.TextInput(
        label="Isi Curhatan",
        style=discord.TextStyle.long,
        placeholder="Tulis curhatan kamu di sini secara anonim...",
        required=True,
        max_length=1500
    )

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild_id_str = str(interaction.guild_id)
        settings = self.cog.confess_col.find_one({"_id": guild_id_str})
        if not settings or not settings.get("channel_id"):
            await interaction.followup.send("❌ Channel pengakuan belum diset oleh Admin. Minta admin menjalankan `/setcurhat` terlebih dahulu.", ephemeral=True)
            return

        content = self.confess_content.value
        title_val = self.confess_title.value or "Curhatan Anonim"

        moderation_prompt = (
            "Lu adalah sistem moderasi untuk curhatan anonim. Tugas lu adalah menilai apakah pesan di bawah ini layak diposting. "
            "Kriteria REJECTED jika mengandung: doxxing (menyebar info pribadi orang), ancaman kekerasan nyata, ajakan bunuh diri/self-harm parah, atau spam kasar. "
            "Selain itu, jika layak, balas dengan 'SAFE'. Jika tidak layak, balas dengan 'REJECTED: [alasan singkat dalam bahasa Indonesia]'.\n\n"
            f"Pesan: {content}"
        )

        try:
            mod_response = await generate_smart_response(moderation_prompt)
            mod_result = mod_response.text.strip()
        except Exception:
            mod_result = "SAFE"

        if mod_result.startswith("REJECTED"):
            reason = mod_result.replace("REJECTED:", "").strip()
            await interaction.followup.send(f"❌ Curhatan kamu ditolak oleh filter AI karena: {reason}", ephemeral=True)
            return

        raka_prompt = (
            "Lu adalah Raka, seorang sahabat dan psikolog AI yang suportif namun realistis dan tidak ragu memberikan kritik membangun (tidak bermuka dua/palsu). "
            f"User mengirimkan curhatan anonim dengan judul '{title_val}' dan isi: '{content}'. "
            "Berikan tanggapan singkat, padat (maksimal 3-4 kalimat). "
            "Tanggapan lu harus terasa seperti teman dekat sekaligus psikolog yang peduli: berikan kata penyemangat, "
            "tapi jika ada kesalahan atau pola pikir dari user yang keliru, beri kritik/saran jujur secara sopan namun tajam (jangan halu/palsu). "
            "Gunakan gaya bahasa santai gaul Indonesia (lu/gue) tapi tetap sopan."
        )

        try:
            raka_response = await generate_smart_response(raka_prompt)
            raka_advice = raka_response.text.strip()
        except Exception:
            raka_advice = "Raka lagi sibuk merenung, tapi intinya tetap semangat ya! Lu pasti bisa ngelewatin ini."

        counter = settings.get("counter", 0) + 1
        self.cog.confess_col.update_one({"_id": guild_id_str}, {"$set": {"counter": counter}})

        channel = interaction.guild.get_channel(int(settings["channel_id"]))
        if not channel:
            await interaction.followup.send("❌ Channel pengakuan tidak ditemukan di server ini. Hubungi admin.", ephemeral=True)
            return

        embed = discord.Embed(
            title=f"🤫 Bilik Rahasia #Confess-{counter}",
            color=discord.Color.from_rgb(88, 101, 242),
            timestamp=datetime.now()
        )
        embed.add_field(name=f"📌 {title_val}", value=content, inline=False)
        embed.add_field(name="💬 Catatan Sahabat & Psikolog (Raka AI)", value=raka_advice, inline=False)
        embed.set_footer(text="Ingin curhat juga secara anonim? Klik tombol di pesan panduan channel ini.")

        await channel.send(embed=embed)
        await interaction.followup.send("✅ Curhatan anonim kamu berhasil diposting di channel pengakuan!", ephemeral=True)

class ConfessionSetupView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Kirim Curhat Anonim", style=discord.ButtonStyle.blurple, custom_id="send_confess_button", emoji="🤫")
    async def send_confess(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ConfessionModal(self.cog))


class TarotPickButton(discord.ui.Button):
    def __init__(self, index: int):
        super().__init__(
            style=discord.ButtonStyle.secondary,
            label="Kartu " + TAROT_ROMAN[index],
            emoji="🎴",
            custom_id=f"tarot:pick:{index}",
            row=index // 3
        )
        self.slot_index = index

    async def callback(self, interaction: discord.Interaction):
        await self.view.handle_pick(interaction, self.slot_index)


class TarotPickView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog
        for index in range(6):
            self.add_item(TarotPickButton(index))

    async def handle_pick(self, interaction: discord.Interaction, slot_index: int):
        await interaction.response.defer()
        await self.cog.handle_tarot_pick(interaction, slot_index)


class PersonalityReflectionModal(discord.ui.Modal, title="Catatan Refleksi Pribadi (Opsional)"):
    reflection_note = discord.ui.TextInput(
        label="Konteks atau tantanganmu saat ini",
        style=discord.TextStyle.long,
        placeholder="Misal: Lagi bingung menentukan arah karir, mudah burnout saat kerja tim, atau ingin lebih tenang...",
        required=False,
        max_length=400,
    )

    def __init__(self, cog, channel_id: int, message_id: int, initial_value: str = "", lang: str = "id"):
        super().__init__(
            title="Personal Reflection Note (Optional)" if lang == "en" else "Catatan Refleksi Pribadi (Opsional)"
        )
        self.cog = cog
        self.channel_id = channel_id
        self.message_id = message_id
        if lang == "en":
            self.reflection_note.label = "Current context or challenge (optional)"
            self.reflection_note.placeholder = "E.g. Navigating a big decision, feeling drained in groups, or wanting better balance..."
        if initial_value:
            self.reflection_note.default = initial_value[:400]

    async def on_submit(self, interaction: discord.Interaction):
        await self.cog.handle_personality_reflection_submit(
            interaction,
            self.channel_id,
            self.message_id,
            self.reflection_note.value or "",
        )


class _PersonalityActionButton(discord.ui.Button):
    def __init__(self, custom_id: str, label: str, row: int):
        super().__init__(
            style=discord.ButtonStyle.secondary,
            label=label,
            custom_id=custom_id,
            row=row,
        )
        self.action_id = custom_id

    async def callback(self, interaction: discord.Interaction):
        await self.view.dispatch_action(interaction, self.action_id)


class PersonalityQuizView(discord.ui.View):
    _BUTTON_SPECS = (
        ("personality:lang:id", "Bahasa Indonesia", 0),
        ("personality:lang:en", "English", 0),
        ("personality:history", "Hasil Terakhir", 0),
        ("personality:opt:A", "Opsi A", 1),
        ("personality:opt:B", "Opsi B", 1),
        ("personality:opt:C", "Opsi C", 1),
        ("personality:opt:D", "Opsi D", 1),
        ("personality:back", "Sebelumnya", 2),
        ("personality:cancel", "Batalkan", 2),
        ("personality:reflect", "Refleksi", 2),
        ("personality:finish", "Mulai Penilaian", 2),
        ("personality:dm", "Kirim ke DM", 3),
        ("personality:retry", "Tes Ulang", 3),
        ("personality:delete", "Hapus Data", 3),
    )

    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog
        for cid, label, row in self._BUTTON_SPECS:
            self.add_item(_PersonalityActionButton(cid, label, row))

    async def dispatch_action(self, interaction: discord.Interaction, custom_id: str):
        await self.cog.handle_personality_action(interaction, custom_id)
