from ..common import *


class ExpertSelect(discord.ui.Select):
    def __init__(self, cog):
        self.cog = cog
        personas = load_json_file(PERSONAS_FILE_PATH, {})
        options = []
        for key, data in personas.items():
            options.append(discord.SelectOption(label=data["label"], value=key, emoji=data.get("emoji", "\U0001F4AC")))
        if not options:
            options = [discord.SelectOption(label="Default Persona", value="default")]
        super().__init__(placeholder="Pilih bidang keahlian spesifik...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        selected_persona = self.values[0]
        personas = load_json_file(PERSONAS_FILE_PATH, {})
        if selected_persona in personas:
            uid_str = str(interaction.user.id)
            expiry = time.time() + 86400
            self.cog.auto_config.setdefault("custom_personas", {})[uid_str] = {
                "expiry": expiry,
                "persona": personas[selected_persona]["prompt"]
            }
            save_json_file(AUTO_CONFIG_PATH, self.cog.auto_config)
            await interaction.response.send_message(
                f"Sistem Override Diterima.\nAI sekarang beroperasi dalam mode **{personas[selected_persona]['label']}** untukmu.\nKirim pesan seperti biasa di channel ini. Ketik `/stop_expert` untuk menormalkan sistem.",
                ephemeral=False
            )
        else:
            await interaction.response.send_message("Database persona tidak ditemukan.", ephemeral=True)

class ExpertView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=180)
        self.add_item(ExpertSelect(cog))

class KeywordModal(discord.ui.Modal, title='Tambah Kamus Jarkasih'):
    keyword_input = discord.ui.TextInput(label='Kata Kunci', placeholder='Contoh: Peraturan Server', max_length=50)
    content_input = discord.ui.TextInput(label='Jawaban Singkat', style=discord.TextStyle.paragraph, max_length=1000)

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        keyword = self.keyword_input.value.lower().strip()
        content = self.content_input.value.strip()
        self.cog.brain.setdefault('keywords', {})[keyword] = content
        save_json_file(BRAIN_FILE_PATH, self.cog.brain)
        await interaction.response.send_message(f"Kamus diupdate: `{keyword}`", ephemeral=True)

class ArticleModal(discord.ui.Modal, title='Tambah Pengetahuan'):
    title_input = discord.ui.TextInput(label='Judul Topik', placeholder='Contoh: Guide Verifikasi', max_length=100)
    content_input = discord.ui.TextInput(label='Isi Materi', style=discord.TextStyle.paragraph, max_length=3500)

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        title = self.title_input.value.strip()
        content = self.content_input.value.strip()
        new_article = {"title": title, "content": content, "added_at": str(datetime.now())}
        self.cog.brain.setdefault('articles', []).append(new_article)
        save_json_file(BRAIN_FILE_PATH, self.cog.brain)
        await interaction.response.send_message(f"Artikel tersimpan: **{title}**", ephemeral=True)

class TrainView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=60)
        self.cog = cog

    @discord.ui.button(label="Tambah Keyword", style=discord.ButtonStyle.green, emoji="\U0001F511")
    async def keyword_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.cog.bot.is_owner(interaction.user):
            return await interaction.response.send_message("Khusus Owner Bot.", ephemeral=True)
        await interaction.response.send_modal(KeywordModal(self.cog))

    @discord.ui.button(label="Tambah Artikel", style=discord.ButtonStyle.blurple, emoji="\U0001F4DA")
    async def article_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.cog.bot.is_owner(interaction.user):
            return await interaction.response.send_message("Khusus Owner Bot.", ephemeral=True)
        await interaction.response.send_modal(ArticleModal(self.cog))

class AILearnChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, cog, current_channel_ids):
        self.cog = cog
        super().__init__(
            placeholder="Pilih Channel (Teks, Voice, Stage, Thread) untuk Belajar AI...",
            min_values=1,
            max_values=5,
            channel_types=[
                discord.ChannelType.text,
                discord.ChannelType.voice,
                discord.ChannelType.stage_voice,
                discord.ChannelType.public_thread,
                discord.ChannelType.private_thread,
                discord.ChannelType.news
            ]
        )

    async def callback(self, interaction: discord.Interaction):
        guild_id_str = str(interaction.guild.id)
        current = self.cog.learn_config.setdefault(guild_id_str, [])
        added = []
        removed = []
        for ch in self.values:
            if ch.id in current:
                current.remove(ch.id)
                removed.append(ch.mention)
            else:
                current.append(ch.id)
                added.append(ch.mention)
        save_json_file(LEARN_CONFIG_PATH, self.cog.learn_config)
        msg_parts = []
        if added:
            msg_parts.append(f"✅ Ditambahkan: {', '.join(added)}")
        if removed:
            msg_parts.append(f"🗑️ Dihapus: {', '.join(removed)}")
        embed = self.cog._build_learn_dashboard_embed(interaction.guild)
        view = AILearnDashboardView(self.cog, interaction.guild)
        await interaction.response.edit_message(embed=embed, view=view)
        if msg_parts:
            await interaction.followup.send("\n".join(msg_parts), ephemeral=True)

class AILearnDashboardView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        guild_id_str = str(guild.id)
        current_channels = cog.learn_config.get(guild_id_str, [])
        self.add_item(AILearnChannelSelect(cog, current_channels))

    @discord.ui.button(label="Pelajari Sekarang", style=discord.ButtonStyle.primary, emoji="⚡", row=1)
    async def btn_learn_now(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        success, summary = await self.cog._execute_learning_pipeline(self.guild)
        if success:
            embed = self.cog._build_learn_dashboard_embed(self.guild)
            await interaction.edit_original_response(content="✅ Proses belajar selesai! Otak AI telah diperbarui dengan log percakapan terbaru.", embed=embed, view=self)
        else:
            await interaction.followup.send(f"⚠️ Gagal belajar: {summary}", ephemeral=True)

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.secondary, emoji="🔄", row=1)
    async def btn_refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = self.cog._build_learn_dashboard_embed(self.guild)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Lihat Memori", style=discord.ButtonStyle.success, emoji="📖", row=1)
    async def btn_view_memory(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild_learned = load_json_file(get_learned_path(self.guild.id), {"summary": ""})
        mem = guild_learned.get("summary", "Belum ada memori yang dipelajari.")
        if len(mem) > 1900:
            mem = mem[:1900] + "... (terpotong)"
        await interaction.response.send_message(f"🧠 **Memori Terpelajari Server:**\n\n{mem}", ephemeral=True)

    @discord.ui.button(label="Reset Memori", style=discord.ButtonStyle.danger, emoji="🗑️", row=1)
    async def btn_reset_memory(self, interaction: discord.Interaction, button: discord.ui.Button):
        save_json_file(get_learned_path(self.guild.id), {"summary": ""})
        embed = self.cog._build_learn_dashboard_embed(self.guild)
        await interaction.response.edit_message(embed=embed, view=self)
        await interaction.followup.send("🗑️ Memori belajar AI untuk server ini telah direset bersih.", ephemeral=True)
