from .components import *
from .editor import *
from ..common import *


class ScheduleTimeModal(discord.ui.Modal, title='Tentukan Jadwal & Kanal'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.date_input = discord.ui.TextInput(
            label='Tanggal (YYYY-MM-DD)',
            placeholder=datetime.now().strftime('%Y-%m-%d'),
            style=discord.TextStyle.short,
            required=True
        )
        self.add_item(self.date_input)

        self.time_input = discord.ui.TextInput(
            label='Waktu (HH:MM WIB)',
            placeholder='15:30',
            style=discord.TextStyle.short,
            required=True
        )
        self.add_item(self.time_input)

        self.rec_input = discord.ui.TextInput(
            label='Ulang Jadwal (none/daily/weekly)',
            placeholder='none',
            default='none',
            style=discord.TextStyle.short,
            required=False
        )
        self.add_item(self.rec_input)

        self.channel_input = discord.ui.TextInput(
            label='ID Kanal Tujuan (Bisa banyak dipisah koma)',
            placeholder='123456789, 987654321',
            style=discord.TextStyle.paragraph,
            required=True
        )
        self.add_item(self.channel_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            scheduled_time_str = f"{self.date_input.value} {self.time_input.value}"
            wib_timezone = pytz.timezone('Asia/Jakarta')
            scheduled_datetime_wib = wib_timezone.localize(datetime.strptime(scheduled_time_str, "%Y-%m-%d %H:%M"))

            now_wib = datetime.now(wib_timezone)
            if scheduled_datetime_wib < now_wib - timedelta(minutes=5):
                return await interaction.response.send_message("Waktu harus di masa mendatang.", ephemeral=True)

            self.config['scheduled_time'] = scheduled_datetime_wib.isoformat()
            self.config['recurring'] = self.rec_input.value.strip().lower()

            cids = [re.sub(r'\D', '', c) for c in self.channel_input.value.split(',') if re.sub(r'\D', '', c)]
            if not cids:
                return await interaction.response.send_message("Tidak ada ID kanal yang valid.", ephemeral=True)
            self.config['channels'] = cids

            await interaction.response.edit_message(embed=self.view.build_embed())
        except ValueError:
            await interaction.response.send_message("Format tanggal atau waktu tidak valid.", ephemeral=True)

class ScheduleConfigView(discord.ui.View):
    def __init__(self, bot, initial_config=None):
        super().__init__(timeout=600)
        self.bot = bot
        self.config = initial_config or {}

    def build_embed(self):
        embed = discord.Embed(
            title="Konfigurasi Pengumuman Berjadwal",
            description="Atur pesan dan jadwal pengumuman di sini.",
            color=0x2b2d31
        )

        sch_time = self.config.get('scheduled_time')
        sch_display = datetime.fromisoformat(sch_time).astimezone(pytz.timezone('Asia/Jakarta')).strftime('%d %B %Y, %H:%M WIB') if sch_time else "Belum diatur"

        ch_len = len(self.config.get('channels', []))
        ch_display = f"{ch_len} Kanal Target" if ch_len else "Belum diatur"

        embed.add_field(name="Waktu Terjadwal", value=f"`{sch_display}` | Ulang: `{self.config.get('recurring', 'none')}`", inline=False)
        embed.add_field(name="Kanal Tujuan", value=ch_display, inline=False)
        embed.add_field(name="Judul Embed", value=f"`{truncate_text(self.config.get('title'))}`", inline=False)
        embed.add_field(name="Deskripsi Embed", value=f"`{truncate_text(self.config.get('desc'))}`", inline=False)
        embed.add_field(name="Warna", value=f"`{truncate_text(self.config.get('color'))}`", inline=False)
        embed.add_field(name="Pesan Teks", value=f"`{truncate_text(self.config.get('content'))}`", inline=False)
        embed.add_field(name="Media (URL)", value=f"`{truncate_text(self.config.get('media_url'))}`", inline=False)

        return embed

    @discord.ui.button(label="Tentukan Jadwal & Kanal", style=discord.ButtonStyle.primary, row=0)
    async def schedule_time_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ScheduleTimeModal(self.config, self))

    @discord.ui.button(label="Judul & Deskripsi", style=discord.ButtonStyle.blurple, row=1)
    async def title_desc_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        class TitleDescModal(discord.ui.Modal, title="Judul & Deskripsi"):
            def __init__(self, config, view):
                super().__init__()
                self.config = config
                self.view = view
                self.title_input = discord.ui.TextInput(label="Judul Embed", default=config.get('title', ''), required=False, max_length=256)
                self.desc_input = discord.ui.TextInput(label="Deskripsi Embed", style=discord.TextStyle.paragraph, default=config.get('desc', ''), required=False, max_length=4000)
                self.add_item(self.title_input)
                self.add_item(self.desc_input)

            async def on_submit(self, interaction: discord.Interaction):
                self.config['title'] = self.title_input.value or None
                self.config['desc'] = self.desc_input.value or None
                await interaction.response.edit_message(embed=self.view.build_embed())

        await interaction.response.send_modal(TitleDescModal(self.config, self))

    @discord.ui.button(label="Pesan Teks Biasa", style=discord.ButtonStyle.blurple, row=1)
    async def content_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        class ContentModal(discord.ui.Modal, title='Teks Pesan'):
            def __init__(self, config, view):
                super().__init__()
                self.config = config
                self.view = view
                self.text_input = discord.ui.TextInput(label='Teks Pesan Biasa', style=discord.TextStyle.paragraph, default=config.get('content', ''), required=False, max_length=4000)
                self.add_item(self.text_input)

            async def on_submit(self, interaction: discord.Interaction):
                self.config['content'] = self.text_input.value or None
                await interaction.response.edit_message(embed=self.view.build_embed())

        await interaction.response.send_modal(ContentModal(self.config, self))

    @discord.ui.button(label="Media URL", style=discord.ButtonStyle.blurple, row=1)
    async def media_url_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        class MediaUrlModal(discord.ui.Modal, title='URL Media'):
            def __init__(self, config, view):
                super().__init__()
                self.config = config
                self.view = view
                self.url_input = discord.ui.TextInput(label='URL', placeholder='https://...', default=config.get('media_url', ''), required=False)
                self.add_item(self.url_input)

            async def on_submit(self, interaction: discord.Interaction):
                self.config['media_url'] = self.url_input.value or None
                await interaction.response.edit_message(embed=self.view.build_embed())

        await interaction.response.send_modal(MediaUrlModal(self.config, self))

    @discord.ui.button(label="Warna", style=discord.ButtonStyle.blurple, row=1)
    async def color_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(view=ColorView(self.config, self))

    @discord.ui.button(label="Jadwalkan", style=discord.ButtonStyle.green, row=2)
    async def schedule_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if not self.config.get('scheduled_time') or not self.config.get('channels'):
            return await interaction.followup.send("Tentukan jadwal dan kanal tujuan terlebih dahulu.", ephemeral=True)

        cog = self.bot.get_cog('BroadcastNexus') or self.bot.get_cog('Broadcast & Webhooks')
        if not cog:
            return await interaction.followup.send("Modul broadcast tidak ditemukan.", ephemeral=True)
        scheduled_announcements = cog.load_scheduled_announcements()
        job_id = str(uuid.uuid4())
        scheduled_announcements[job_id] = self.config
        cog.save_scheduled_announcements(scheduled_announcements)

        dt_wib = datetime.fromisoformat(self.config['scheduled_time']).astimezone(pytz.timezone('Asia/Jakarta'))
        await interaction.followup.send(f"Pengumuman dijadwalkan ke {len(self.config['channels'])} kanal pada **{dt_wib.strftime('%d %B %Y pukul %H:%M WIB')}**.", ephemeral=True)
        try: await interaction.message.delete()
        except: pass

    @discord.ui.button(label="Batal", style=discord.ButtonStyle.red, row=2)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        self.stop()
        try:
            await interaction.message.delete()
        except discord.NotFound:
            return
        except discord.HTTPException:
            log.exception("Failed to remove canceled announcement configuration")
            await interaction.followup.send("Pengaturan dibatalkan, tetapi pesannya tidak dapat dihapus.", ephemeral=True)

class AnnouncementConfigView(WebhookConfigView):
    def __init__(self, bot, channel: discord.TextChannel, initial_config=None):
        super().__init__(bot, [channel], initial_config)
