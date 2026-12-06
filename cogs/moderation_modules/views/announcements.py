from ..common import *


class PollModal(discord.ui.Modal, title="Atur Polling (Jajak Pendapat)"):
    poll_question = discord.ui.TextInput(
        label="Pertanyaan Polling",
        placeholder="Contoh: Bagaimana pendapat kalian?",
        max_length=256,
        required=True,
        row=0
    )
    poll_opt1 = discord.ui.TextInput(label="Opsi 1", max_length=50, required=True, row=1)
    poll_opt2 = discord.ui.TextInput(label="Opsi 2", max_length=50, required=True, row=2)
    poll_opt3 = discord.ui.TextInput(label="Opsi 3 (Kosongkan jika tak perlu)", max_length=50, required=False, row=3)
    poll_opt4 = discord.ui.TextInput(label="Opsi 4 (Kosongkan jika tak perlu)", max_length=50, required=False, row=4)

    def __init__(self, cog, original_ctx, target_channel_obj, ping_everyone, title, content, username, profile_url, image_url, github_raw_url=None):
        super().__init__()
        self.cog = cog
        self.original_ctx = original_ctx
        self.target_channel_obj = target_channel_obj
        self.ping_everyone = ping_everyone
        self.announcement_title = title
        self.announcement_content = content
        self.username = username
        self.profile_url = profile_url
        self.image_url = image_url
        self.github_raw_url = github_raw_url

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        question = self.poll_question.value.strip()
        answers = [self.poll_opt1.value.strip(), self.poll_opt2.value.strip()]
        if self.poll_opt3.value.strip(): answers.append(self.poll_opt3.value.strip())
        if self.poll_opt4.value.strip(): answers.append(self.poll_opt4.value.strip())

        from datetime import timedelta
        import discord
        poll_obj = discord.Poll(question=question, duration=timedelta(days=1))
        for answer in answers:
            poll_obj.add_answer(text=answer)

        await process_and_send_announcement(
            self.cog, interaction, self.original_ctx, self.target_channel_obj,
            self.announcement_title, self.announcement_content, self.username, self.profile_url, self.image_url,
            self.ping_everyone, poll_obj, self.github_raw_url
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if not interaction.response.is_done():
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan saat memproses polling: {error}", color=self.cog.color_error), ephemeral=True)
        else:
            await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan saat memproses polling: {error}", color=self.cog.color_error), ephemeral=True)

class AnnouncementModalGlobal(discord.ui.Modal, title="Buat Pengumuman"):
    announcement_title = discord.ui.TextInput(
        label="Judul Pengumuman",
        placeholder="Contoh: Pembaruan Server Penting!",
        max_length=256,
        required=True,
        row=0
    )
    announcement_content = discord.ui.TextInput(
        label="Isi Pengumuman / Pesan",
        placeholder="Tuliskan isi pesan pengumuman di sini...",
        style=discord.TextStyle.paragraph,
        max_length=4000,
        required=True,
        row=1
    )
    custom_username = discord.ui.TextInput(
        label="Nama Pengirim (Webhook)",
        placeholder="Contoh: Pengumuman Resmi / Tim Admin",
        max_length=80,
        default="Pengumuman Resmi",
        required=False,
        row=2
    )
    announcement_image_url = discord.ui.TextInput(
        label="URL Banner / Gambar (Opsional)",
        placeholder="Contoh: https://example.com/banner.png",
        max_length=2000,
        required=False,
        row=3
    )
    custom_profile_url = discord.ui.TextInput(
        label="URL Avatar Pengirim (Opsional)",
        placeholder="Contoh: https://example.com/avatar.png",
        max_length=2000,
        required=False,
        row=4
    )

    def __init__(self, cog_instance, original_ctx, target_channel_obj, ping_everyone, include_poll, github_raw_url=None):
        super().__init__()
        self.cog = cog_instance
        self.original_ctx = original_ctx
        self.target_channel_obj = target_channel_obj
        self.ping_everyone = ping_everyone
        self.include_poll = include_poll
        self.github_raw_url = github_raw_url
        self.title = f"Pengumuman #{target_channel_obj.name}"[:45]

    async def on_submit(self, interaction: discord.Interaction):
        title = self.announcement_title.value.strip()
        content = self.announcement_content.value.strip()
        username = self.custom_username.value.strip() or "Pengumuman Resmi"
        profile_url = self.custom_profile_url.value.strip()
        image_url = self.announcement_image_url.value.strip()

        if profile_url and not (profile_url.startswith("http://") or profile_url.startswith("https://")):
            await interaction.response.send_message(embed=self.cog._create_embed(description="❌ URL Avatar Pengirim tidak valid. Harus dimulai dengan `http://` atau `https://`.", color=self.cog.color_error), ephemeral=True); return
        if image_url and not (image_url.startswith("http://") or image_url.startswith("https://")):
            await interaction.response.send_message(embed=self.cog._create_embed(description="❌ URL Gambar Pengumuman tidak valid. Harus dimulai dengan `http://` atau `https://`.", color=self.cog.color_error), ephemeral=True); return

        if self.include_poll:
            class ContinuePollView(discord.ui.View):
                def __init__(self, cog, original_ctx, target_channel_obj, ping_everyone, title, content, username, profile_url, image_url, github_raw_url=None):
                    super().__init__(timeout=300)
                    self.cog = cog
                    self.original_ctx = original_ctx
                    self.target_channel_obj = target_channel_obj
                    self.ping_everyone = ping_everyone
                    self.announcement_title = title
                    self.announcement_content = content
                    self.username = username
                    self.profile_url = profile_url
                    self.image_url = image_url
                    self.github_raw_url = github_raw_url

                @discord.ui.button(label="Lanjut: Isi Polling", style=discord.ButtonStyle.primary, emoji="📋")
                async def open_poll_modal(self, btn_interaction: discord.Interaction, button: discord.ui.Button):
                    poll_modal = PollModal(
                        self.cog, self.original_ctx, self.target_channel_obj,
                        self.ping_everyone, self.announcement_title, self.announcement_content, self.username, self.profile_url, self.image_url, self.github_raw_url
                    )
                    await btn_interaction.response.send_modal(poll_modal)
                    button.disabled = True
                    try:
                        await btn_interaction.message.edit(view=self)
                    except:
                        pass

            view = ContinuePollView(
                self.cog, self.original_ctx, self.target_channel_obj,
                self.ping_everyone, title, content, username, profile_url, image_url, self.github_raw_url
            )
            await interaction.response.send_message(
                embed=self.cog._create_embed(description="✅ Data pengumuman disimpan! Klik tombol di bawah untuk mengisi opsi Polling.", color=self.cog.color_info),
                view=view,
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        await process_and_send_announcement(
            self.cog, interaction, self.original_ctx, self.target_channel_obj,
            title, content, username, profile_url, image_url, self.ping_everyone, None, self.github_raw_url
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if not interaction.response.is_done():
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan tak terduga saat memproses formulir: {error}", color=self.cog.color_error), ephemeral=True)
        else:
            await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan tak terduga saat memproses formulir: {error}", color=self.cog.color_error), ephemeral=True)

class WelcomeMessageModal(discord.ui.Modal, title="Atur Pesan Selamat Datang"):
    welcome_title = discord.ui.TextInput(
        label="Judul Pesan Selamat Datang",
        placeholder="Contoh: Selamat Datang Anggota Baru!",
        max_length=256,
        required=True,
        row=0
    )
    custom_sender_name = discord.ui.TextInput(
        label="Pengirim (Contoh: Tim Admin)",
        placeholder="Contoh: Tim Admin / Bot Resmi",
        max_length=256,
        required=True,
        row=1
    )
    welcome_content = discord.ui.TextInput(
        label="Isi Pesan (Gunakan {user}, {guild_name})",
        placeholder="Contoh: Halo {user}, selamat datang di {guild_name}!",
        max_length=4000,
        required=True,
        style=discord.TextStyle.paragraph,
        row=2
    )
    welcome_banner_url = discord.ui.TextInput(
        label="URL Banner (Opsional)",
        placeholder="Contoh: https://example.com/welcome_banner.png",
        max_length=2000,
        required=False,
        row=3
    )

    def __init__(self, cog_instance, guild_id, current_settings):
        super().__init__()
        self.cog = cog_instance
        self.guild_id = guild_id
        self.welcome_title.default = current_settings.get("welcome_embed_title", "")
        self.custom_sender_name.default = current_settings.get("welcome_sender_name", "")
        self.welcome_content.default = current_settings.get("welcome_message", "Selamat datang di **{guild_name}**, {user}! 🎉")
        self.welcome_banner_url.default = current_settings.get("welcome_banner_url", "")

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        banner_url = self.welcome_banner_url.value.strip()
        if banner_url and not (banner_url.startswith("http://") or banner_url.startswith("https://")):
            await interaction.followup.send(embed=self.cog._create_embed(description="❌ URL Banner tidak valid. Harus dimulai dengan `http://` atau `https://`.", color=self.cog.color_error), ephemeral=True); return

        guild_settings = self.cog.get_guild_settings(self.guild_id)

        guild_settings["welcome_embed_title"] = self.welcome_title.value.strip()
        guild_settings["welcome_sender_name"] = self.custom_sender_name.value.strip()
        guild_settings["welcome_message"] = self.welcome_content.value.strip()
        guild_settings["welcome_banner_url"] = banner_url

        self.cog.save_settings()

        await interaction.followup.send(embed=self.cog._create_embed(description="✅ Pengaturan pesan selamat datang berhasil diperbarui!", color=self.cog.color_success), ephemeral=True)

        await self.cog.log_action(
            interaction.guild,
            "🎉 Pengaturan Selamat Datang Diperbarui",
            {
                "Moderator": interaction.user.mention,
                "Judul Embed": guild_settings["welcome_embed_title"],
                "Nama Pengirim": guild_settings["welcome_sender_name"],
                "Isi Pesan": f"```{guild_settings['welcome_message']}```",
                "URL Banner": guild_settings["welcome_banner_url"] if guild_settings["welcome_banner_url"] else "Tidak diatur"
            },
            self.cog.color_welcome
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if not interaction.response.is_done():
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan tak terduga saat memproses formulir: {error}", color=self.cog.color_error), ephemeral=True)
        else:
            await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan tak terduga saat memproses formulir: {error}", color=self.cog.color_error), ephemeral=True)

class AnnounceButtonView(discord.ui.View):
    def __init__(self, bot_instance, cog_instance, original_ctx, target_channel_obj, github_raw_url=None):
        super().__init__(timeout=60)
        self.bot = bot_instance
        self.cog = cog_instance
        self.original_ctx = original_ctx
        self.target_channel_obj = target_channel_obj
        self.github_raw_url = github_raw_url
        self.message = None
        self.ping_everyone = False
        self.include_poll = False
        self._update_buttons()

    def _update_buttons(self):
        self.toggle_ping_btn.label = "Ping @everyone: ON" if self.ping_everyone else "Ping @everyone: OFF"
        self.toggle_ping_btn.style = discord.ButtonStyle.green if self.ping_everyone else discord.ButtonStyle.secondary

        self.toggle_poll_btn.label = "Polling: ON" if self.include_poll else "Polling: OFF"
        self.toggle_poll_btn.style = discord.ButtonStyle.green if self.include_poll else discord.ButtonStyle.secondary

    @discord.ui.button(label="Ping @everyone: OFF", style=discord.ButtonStyle.secondary, emoji="🔔", row=0)
    async def toggle_ping_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.original_ctx.author.id: return await interaction.response.send_message("Bukan pesananmu.", ephemeral=True)
        self.ping_everyone = not self.ping_everyone
        self._update_buttons()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(label="Polling: OFF", style=discord.ButtonStyle.secondary, emoji="📊", row=0)
    async def toggle_poll_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.original_ctx.author.id: return await interaction.response.send_message("Bukan pesananmu.", ephemeral=True)
        self.include_poll = not self.include_poll
        self._update_buttons()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(label="Lanjut: Buka Formulir", style=discord.ButtonStyle.primary, emoji="📣", row=1)
    async def open_announcement_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.original_ctx.author.id:
            return await interaction.response.send_message("Hanya orang yang memulai perintah yang dapat membuat pengumuman ini.", ephemeral=True)

        if not self.original_ctx.author.guild_permissions.manage_guild:
            return await interaction.response.send_message("Anda tidak memiliki izin `Manage Server` untuk membuat pengumuman.", ephemeral=True)

        modal = AnnouncementModalGlobal(self.cog, self.original_ctx, self.target_channel_obj, self.ping_everyone, self.include_poll, self.github_raw_url)
        try:
            await interaction.response.send_modal(modal)
        except discord.Forbidden:
            await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Bot tidak memiliki izin untuk mengirim modal.", color=self.cog.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Terjadi kesalahan saat menampilkan formulir: {e}", color=self.cog.color_error), ephemeral=True)

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True
        try:
            if self.message:
                await self.message.edit(view=self)
        except:
            pass
