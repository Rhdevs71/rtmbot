from ..common import *


class BoosterMessageModal(discord.ui.Modal, title="Atur Pesan Sambutan Booster"):
    def __init__(self, cog_instance, guild_id, current_settings):
        super().__init__()
        self.cog = cog_instance
        self.guild_id = guild_id

        default_msg = (
            "🎉 **BOOSTER BARU!** Terima kasih banyak {user_mention} telah mem-boost **{server}**! 💜\n"
            "Berkat dukunganmu, server kita sekarang memiliki **{boost_count} Boosts** ({tier})! Nikmati role dan fasilitas eksklusifmu! 🚀"
        )
        self.message_input = discord.ui.TextInput(
            label="Isi Pesan Booster",
            placeholder="Gunakan {user}, {user_mention}, {server}, {boost_count}, {tier}",
            default=current_settings.get("boost_message") or default_msg,
            max_length=2000,
            required=True,
            style=discord.TextStyle.paragraph
        )
        self.banner_input = discord.ui.TextInput(
            label="URL Gambar Banner (Opsional)",
            placeholder="Contoh: https://example.com/nitro_banner.png",
            default=current_settings.get("boost_image_url") or "",
            max_length=1000,
            required=False
        )
        self.add_item(self.message_input)
        self.add_item(self.banner_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        banner_url = self.banner_input.value.strip() or None
        if banner_url and not (banner_url.startswith("http://") or banner_url.startswith("https://")):
            return await interaction.followup.send(embed=self.cog._create_embed(description="❌ URL Banner tidak valid. Harus dimulai dengan `http://` atau `https://`.", color=self.cog.color_error), ephemeral=True)

        guild_settings = self.cog.get_guild_settings(self.guild_id)
        guild_settings["boost_message"] = self.message_input.value.strip()
        guild_settings["boost_image_url"] = banner_url
        self.cog.save_settings()

        await interaction.followup.send(embed=self.cog._create_embed(description="✅ Format pesan booster berhasil disimpan!", color=self.cog.color_success), ephemeral=True)

class BoosterInteractionView(discord.ui.View):
    def __init__(self, booster_member: discord.Member = None, guild: discord.Guild = None):
        super().__init__(timeout=None)
        self.booster_id = booster_member.id if booster_member else 0
        self.booster_name = booster_member.display_name if booster_member else "Booster"
        self.guild = guild
        self.wished_users = set()

    @discord.ui.button(label="Ucapkan Selamat", style=discord.ButtonStyle.primary, emoji="🎉", custom_id="booster_wish_btn")
    async def wish_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.wished_users:
            return await interaction.response.send_message("Kamu sudah memberikan ucapan selamat kepada booster ini!", ephemeral=True)
        if self.booster_id and interaction.user.id == self.booster_id:
            return await interaction.response.send_message("Terima kasih atas boost-mu! Kamu adalah booster kehormatan server ini! 💜", ephemeral=True)
        self.wished_users.add(interaction.user.id)
        target = f"**{self.booster_name}**" if self.booster_name != "Booster" else "booster"
        await interaction.response.send_message(
            f"🎉 Kamu ({interaction.user.mention}) telah mengucapkan selamat dan terima kasih kepada {target} atas dukungannya!",
            ephemeral=True
        )

    @discord.ui.button(label="Fasilitas Booster", style=discord.ButtonStyle.secondary, emoji="💎", custom_id="booster_perks_btn")
    async def perks_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild or self.guild
        tier_map = {0: "Level 0", 1: "Tier 1", 2: "Tier 2", 3: "Tier 3"}
        curr_tier = tier_map.get(guild.premium_tier, f"Tier {guild.premium_tier}") if guild else "Level 0"
        guild_name = guild.name if guild else "Server"
        boost_count = (guild.premium_subscription_count or 0) if guild else 0
        embed = discord.Embed(
            title=f"💎 Keuntungan & Fasilitas Server Booster • {guild_name}",
            description=(
                f"Status Server saat ini: **{curr_tier}** ({boost_count} Boosts)\n\n"
                "✨ **Keuntungan Eksklusif Server Booster:**\n"
                "• **Role Khusus & Badge Nitro**: Warna nama istimewa dan ikon kristal di profil server.\n"
                "• **Kualitas Audio HD**: Saluran suara jernih hingga 128 - 384 Kbps.\n"
                "• **Batas Upload Lebih Besar**: Kemampuan berbagi file lebih leluasa.\n"
                "• **Slot Custom Emoji & Stiker**: Membuka hingga 250+ emoji & stiker server eksklusif.\n"
                "• **Akses Channel Privat**: Akses ke lounge dan ruang obrolan rahasia para booster.\n\n"
                "*Terima kasih atas setiap dukunganmu untuk kemajuan komunitas ini!*"
            ),
            color=0xF47FFF
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

class BoosterSetupView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author

        ch_select = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text],
            placeholder="Pilih kanal untuk pengumuman booster...",
            row=0
        )
        ch_select.callback = self.on_channel_select
        self.add_item(ch_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    async def on_channel_select(self, interaction: discord.Interaction):
        ch = interaction.data.get("values", [None])[0]
        if ch:
            target_ch = self.guild.get_channel(int(ch))
            settings = self.cog.get_guild_settings(self.guild.id)
            settings["boost_channel_id"] = target_ch.id
            settings["boost_enabled"] = True
            self.cog.save_settings()
            await interaction.response.send_message(f"✅ Kanal booster diatur ke {target_ch.mention}!", ephemeral=True)

    @discord.ui.button(label="Edit Teks Pesan", style=discord.ButtonStyle.primary, emoji="✏️", row=1)
    async def edit_msg_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        await interaction.response.send_modal(BoosterMessageModal(self.cog, self.guild.id, settings))

    @discord.ui.button(label="Test Kirim Pesan", style=discord.ButtonStyle.success, emoji="🧪", row=1)
    async def test_send_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        if not settings.get("boost_channel_id"):
            return await interaction.response.send_message("❌ Kanal booster belum diatur! Pilih kanal terlebih dahulu.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await self.cog.send_booster_announcement(self.guild, interaction.user, is_test=True)
        target_ch = self.guild.get_channel(settings["boost_channel_id"])
        await interaction.followup.send(f"✅ Pesan simulasi booster berhasil dikirim ke {target_ch.mention if target_ch else 'kanal'}!", ephemeral=True)

    @discord.ui.button(label="Toggle Status Booster", style=discord.ButtonStyle.secondary, emoji="🔄", row=1)
    async def toggle_booster_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        current = settings.get("boost_enabled", True)
        settings["boost_enabled"] = not current
        self.cog.save_settings()
        status_str = "🟢 Diaktifkan" if settings["boost_enabled"] else "🔴 Dinonaktifkan"
        await interaction.response.send_message(f"Status pesan booster kini: **{status_str}**", ephemeral=True)

    @discord.ui.button(label="Toggle AI Shoutout", style=discord.ButtonStyle.secondary, emoji="🤖", row=2)
    async def toggle_ai_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        current = settings.get("boost_ai_greeting", True)
        settings["boost_ai_greeting"] = not current
        self.cog.save_settings()
        status_str = "🟢 Aktif (Ucapan Dinamis Raka)" if settings["boost_ai_greeting"] else "🔴 Nonaktif (Hanya Template Statis)"
        await interaction.response.send_message(f"AI Booster Shoutout kini: **{status_str}**", ephemeral=True)

    @discord.ui.button(label="Ganti Mode Tampilan", style=discord.ButtonStyle.secondary, emoji="🖼️", row=2)
    async def mode_display_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        modes = ["card_and_message", "card_only", "message_only"]
        current = settings.get("boost_display_mode", "card_and_message")
        next_mode = modes[(modes.index(current) + 1) % len(modes)] if current in modes else "card_and_message"
        settings["boost_display_mode"] = next_mode
        self.cog.save_settings()
        mode_labels = {
            "card_and_message": "Card HD + Pesan V2 (Paling Lengkap & Mewah)",
            "card_only": "Card Gambar HD Saja",
            "message_only": "Pesan Teks / Embed Saja"
        }
        await interaction.response.send_message(f"Mode tampilan booster kini: **{mode_labels.get(next_mode)}**", ephemeral=True)
