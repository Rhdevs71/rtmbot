from ..common import *
from .announcements import WelcomeMessageModal


class AutoRoleSetupView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author

        role_select = discord.ui.RoleSelect(
            placeholder="Pilih role untuk member baru (Auto Role)...",
            row=0
        )
        role_select.callback = self.on_role_select
        self.add_item(role_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    async def on_role_select(self, interaction: discord.Interaction):
        role_id_str = interaction.data.get("values", [None])[0]
        if role_id_str:
            role = self.guild.get_role(int(role_id_str))
            if role:
                if role >= self.guild.me.top_role:
                    return await interaction.response.send_message("❌ Role tersebut berada di atas atau sejajar dengan role bot! Pindahkan posisi role bot lebih tinggi.", ephemeral=True)
                settings = self.cog.get_guild_settings(self.guild.id)
                settings["auto_role_id"] = role.id
                self.cog.save_settings()
                await interaction.response.send_message(f"✅ Auto Role berhasil diatur ke **{role.name}** ({role.mention})!", ephemeral=True)

    @discord.ui.button(label="Hapus / Matikan Auto Role", style=discord.ButtonStyle.danger, emoji="❌", row=1)
    async def disable_auto_role(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        settings["auto_role_id"] = None
        self.cog.save_settings()
        await interaction.response.send_message("🔴 Auto Role berhasil dimatikan/dihapus.", ephemeral=True)

class LogChannelSetupView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author

        ch_select = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text],
            placeholder="Pilih kanal audit log bot...",
            row=0
        )
        ch_select.callback = self.on_channel_select
        self.add_item(ch_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    async def on_channel_select(self, interaction: discord.Interaction):
        ch_id = interaction.data.get("values", [None])[0]
        if ch_id:
            ch = self.guild.get_channel(int(ch_id))
            settings = self.cog.get_guild_settings(self.guild.id)
            settings["log_channel_id"] = ch.id
            self.cog.save_settings()
            await interaction.response.send_message(f"✅ Log Channel diatur ke {ch.mention}!", ephemeral=True)

    @discord.ui.button(label="Nonaktifkan Log Channel", style=discord.ButtonStyle.danger, emoji="❌", row=1)
    async def disable_log(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        settings["log_channel_id"] = None
        self.cog.save_settings()
        await interaction.response.send_message("🔴 Log Channel dinonaktifkan.", ephemeral=True)

class WelcomeChannelSetupView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author

        ch_select = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text],
            placeholder="Pilih kanal pesan selamat datang...",
            row=0
        )
        ch_select.callback = self.on_channel_select
        self.add_item(ch_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    async def on_channel_select(self, interaction: discord.Interaction):
        ch_id = interaction.data.get("values", [None])[0]
        if ch_id:
            ch = self.guild.get_channel(int(ch_id))
            settings = self.cog.get_guild_settings(self.guild.id)
            settings["welcome_channel_id"] = ch.id
            self.cog.save_settings()
            await interaction.response.send_message(f"✅ Welcome Channel diatur ke {ch.mention}!", ephemeral=True)

    @discord.ui.button(label="Edit Teks & Banner Welcome", style=discord.ButtonStyle.primary, emoji="✏️", row=1)
    async def edit_welcome_msg(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        await interaction.response.send_modal(WelcomeMessageModal(self.cog, self.guild.id, settings))

    @discord.ui.button(label="Nonaktifkan Welcome", style=discord.ButtonStyle.danger, emoji="❌", row=1)
    async def disable_welcome(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        settings["welcome_channel_id"] = None
        self.cog.save_settings()
        await interaction.response.send_message("🔴 Welcome Channel dinonaktifkan.", ephemeral=True)

class BaseSettingsSubView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    @discord.ui.button(label="Auto Role", style=discord.ButtonStyle.primary, emoji="👤")
    async def auto_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        current_r = self.guild.get_role(settings.get("auto_role_id")) if settings.get("auto_role_id") else None
        card = build_v2_card(
            title="👤 Atur Auto Role Member Baru",
            description="Berikan role otomatis secara instan kepada setiap anggota baru yang bergabung ke server.",
            fields=[
                {"name": "🎭 Role Saat Ini", "value": current_r.mention if current_r else "`Belum diatur`"}
            ],
            color=0x5865F2,
            footer="Pilih role dari menu di bawah atau klik tombol untuk mematikan."
        )
        await send_v2_interaction(self.cog.bot, interaction, card, AutoRoleSetupView(self.cog, self.guild, self.author), ephemeral=True)

    @discord.ui.button(label="Welcome Channel", style=discord.ButtonStyle.primary, emoji="💬")
    async def welcome_ch_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        current_ch = self.guild.get_channel(settings.get("welcome_channel_id")) if settings.get("welcome_channel_id") else None
        card = build_v2_card(
            title="💬 Atur Kanal Selamat Datang",
            description="Kirim pesan sambutan otomatis saat ada member baru bergabung ke server.",
            fields=[
                {"name": "📢 Kanal Saat Ini", "value": current_ch.mention if current_ch else "`Belum diatur`"}
            ],
            color=self.cog.color_info,
            footer="Pilih kanal selamat datang dari dropdown di bawah."
        )
        await send_v2_interaction(self.cog.bot, interaction, card, WelcomeChannelSetupView(self.cog, self.guild, self.author), ephemeral=True)

    @discord.ui.button(label="Log Channel", style=discord.ButtonStyle.primary, emoji="📝")
    async def log_ch_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        current_ch = self.guild.get_channel(settings.get("log_channel_id")) if settings.get("log_channel_id") else None
        card = build_v2_card(
            title="📝 Atur Kanal Audit Log",
            description="Catat seluruh aktivitas moderasi, filter kata, dan event server secara otomatis.",
            fields=[
                {"name": "📋 Kanal Saat Ini", "value": current_ch.mention if current_ch else "`Belum diatur`"}
            ],
            color=self.cog.color_info,
            footer="Pilih kanal audit log dari dropdown di bawah."
        )
        await send_v2_interaction(self.cog.bot, interaction, card, LogChannelSetupView(self.cog, self.guild, self.author), ephemeral=True)
