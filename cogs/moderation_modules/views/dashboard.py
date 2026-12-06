from ..common import *

from .boosters import BoosterSetupView

from .filters import FilterManageView

from .roles import BaseSettingsSubView, RolePanelCreateView

from .tickets import TicketSetupView


class MasterSetupDashboardView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author

        menu = discord.ui.Select(
            custom_id="rtm_master_setup_dropdown",
            placeholder="Pilih Modul Pengaturan Server...",
            options=[
                discord.SelectOption(label="Pengaturan Dasar", value="base", emoji="⚙️", description="Auto Role, Welcome & Log Channel"),
                discord.SelectOption(label="Pesan Server Booster", value="booster", emoji="🚀", description="Pengumuman otomatis member yang boost"),
                discord.SelectOption(label="Sistem Tiket Bantuan", value="ticket", emoji="🎫", description="Setup kategori & pasang panel tiket"),
                discord.SelectOption(label="Panel Ambil Role (Self-Role)", value="roles", emoji="🎭", description="Wizard buat panel role dropdown / tombol"),
                discord.SelectOption(label="Keamanan & Trap", value="security", emoji="🛡️", description="Kelola filter kata kasar & trap"),
                discord.SelectOption(label="Ringkasan Konfigurasi", value="summary", emoji="📋", description="Lihat seluruh konfigurasi server aktif")
            ]
        )

        menu.callback = self.on_menu_select
        self.add_item(menu)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.author:
            await interaction.response.send_message("Hanya pengguna yang memulai setup yang dapat berinteraksi.", ephemeral=True)
            return False
        return True

    async def on_menu_select(self, interaction: discord.Interaction):
        val = interaction.data.get("values", [""])[0]
        if val == "base":
            settings = self.cog.get_guild_settings(self.guild.id)
            auto_r = self.guild.get_role(settings.get("auto_role_id")) if settings.get("auto_role_id") else None
            welcome_c = self.guild.get_channel(settings.get("welcome_channel_id")) if settings.get("welcome_channel_id") else None
            log_c = self.guild.get_channel(settings.get("log_channel_id")) if settings.get("log_channel_id") else None
            card = build_v2_card(
                title="⚙️ Pengaturan Dasar Server",
                description="Kelola fitur otomatisasi dasar server Anda:",
                fields=[
                    {"name": "👤 Auto Role", "value": auto_r.mention if auto_r else "`Belum diatur`"},
                    {"name": "💬 Welcome Channel", "value": welcome_c.mention if welcome_c else "`Belum diatur`"},
                    {"name": "📝 Log Channel", "value": log_c.mention if log_c else "`Belum diatur`"}
                ],
                color=self.cog.color_info,
                footer="Pilih tombol di bawah untuk mengatur komponen dasar."
            )
            await send_v2_interaction(self.cog.bot, interaction, card, BaseSettingsSubView(self.cog, self.guild, self.author), ephemeral=True)
        elif val == "booster":
            settings = self.cog.get_guild_settings(self.guild.id)
            ch = self.guild.get_channel(settings.get("boost_channel_id")) if settings.get("boost_channel_id") else None
            status_txt = "🟢 Aktif" if settings.get("boost_enabled", True) else "🔴 Nonaktif"
            default_preview = "🎉 Terima kasih telah mem-boost server kami!"
            preview_msg = settings.get("boost_message") or default_preview
            if len(preview_msg) > 120:
                preview_msg = preview_msg[:117] + "..."
            card = build_v2_card(
                title="🚀 Pengaturan Pesan Sambutan Booster",
                description="Fitur pengumuman otomatis saat ada member yang melakukan Server Boost.",
                fields=[
                    {"name": "📊 Status", "value": status_txt},
                    {"name": "📢 Kanal Saat Ini", "value": ch.mention if ch else "`Belum diatur`"},
                    {"name": "💬 Cuplikan Pesan", "value": f"> {preview_msg}"}
                ],
                color=0xF47FFF,
                footer="Atur kanal, edit teks pesan, atau jalankan simulasi uji coba di bawah."
            )
            await send_v2_interaction(self.cog.bot, interaction, card, BoosterSetupView(self.cog, self.guild, self.author), ephemeral=True)
        elif val == "ticket":
            settings = self.cog.get_guild_settings(self.guild.id)
            cat = self.guild.get_channel(settings.get("ticket_category_id")) if settings.get("ticket_category_id") else None
            role = self.guild.get_role(settings.get("ticket_support_role_id")) if settings.get("ticket_support_role_id") else None
            card = build_v2_card(
                title="🎫 Pengaturan Sistem Tiket Bantuan",
                description="Sistem tiket bantuan privat untuk mempermudah anggota menghubungi tim staf.",
                fields=[
                    {"name": "📁 Kategori Kanal", "value": cat.name if cat else "`Belum diatur`"},
                    {"name": "🛡️ Role Tim Staf", "value": role.mention if role else "`Belum diatur`"}
                ],
                color=0x2ECC71,
                footer="Pilih kategori, role staf, lalu pasang panel tiket ke channel target."
            )
            await send_v2_interaction(self.cog.bot, interaction, card, TicketSetupView(self.cog, self.guild, self.author), ephemeral=True)
        elif val == "roles":
            create_view = RolePanelCreateView(self.cog, self.guild, self.author)
            embed = create_view.build_embed()
            await interaction.response.send_message(embed=embed, view=create_view, ephemeral=True)
        elif val == "security":
            filters = self.cog.get_guild_filters(self.guild.id)
            bad_words = filters.get('bad_words', [])
            link_patterns = filters.get('link_patterns', [])
            card = build_v2_card(
                title="🛡️ Keamanan & Filter Server",
                description="Perlindungan otomatis dari spam, kata-kata kasar, dan tautan berbahaya.",
                fields=[
                    {"name": "🚫 Sensor Kata Kasar", "value": f"`{len(bad_words)} kata dilarang`"},
                    {"name": "🔗 Proteksi Tautan", "value": f"`{len(link_patterns)} pola terdeteksi`"}
                ],
                color=self.cog.color_info,
                footer="Gunakan tombol di bawah untuk menambah atau menghapus filter."
            )
            await send_v2_interaction(self.cog.bot, interaction, card, FilterManageView(self.cog, self.author), ephemeral=True)
        elif val == "summary":
            settings = self.cog.get_guild_settings(self.guild.id)
            filters = self.cog.get_guild_filters(self.guild.id)
            auto_role = self.guild.get_role(settings.get('auto_role_id')) if settings.get('auto_role_id') else "Tidak diatur"
            welcome_ch = self.guild.get_channel(settings.get('welcome_channel_id')) if settings.get('welcome_channel_id') else "Tidak diatur"
            log_ch = self.guild.get_channel(settings.get('log_channel_id')) if settings.get('log_channel_id') else "Tidak diatur"
            boost_ch = self.guild.get_channel(settings.get('boost_channel_id')) if settings.get('boost_channel_id') else "Tidak diatur"
            boost_status = "🟢 Aktif" if settings.get("boost_enabled", True) else "🔴 Nonaktif"
            cat = self.guild.get_channel(settings.get("ticket_category_id")) if settings.get("ticket_category_id") else "Tidak diatur"
            role = self.guild.get_role(settings.get("ticket_support_role_id")) if settings.get("ticket_support_role_id") else "Tidak diatur"
            active_panels = len(settings.get("role_panels", {}))
            bad_words = filters.get('bad_words', [])
            link_patterns = filters.get('link_patterns', [])

            auto_role_str = auto_role.mention if isinstance(auto_role, discord.Role) else f"`{auto_role}`"
            welcome_str = welcome_ch.mention if isinstance(welcome_ch, discord.TextChannel) else f"`{welcome_ch}`"
            log_str = log_ch.mention if isinstance(log_ch, discord.TextChannel) else f"`{log_ch}`"
            boost_str = boost_ch.mention if isinstance(boost_ch, discord.TextChannel) else f"`{boost_ch}`"
            cat_str = cat.name if isinstance(cat, discord.CategoryChannel) else f"`{cat}`"
            role_str = role.mention if isinstance(role, discord.Role) else f"`{role}`"

            card = build_v2_card(
                title=f"📋 Ringkasan Konfigurasi • {self.guild.name}",
                description="Seluruh konfigurasi otomatisasi server yang sedang aktif saat ini:",
                fields=[
                    {
                        "name": "⚙️ Pengaturan Dasar",
                        "value": (
                            f"• **Auto Role**: {auto_role_str}\n"
                            f"• **Welcome Channel**: {welcome_str}\n"
                            f"• **Log Channel**: {log_str}"
                        )
                    },
                    {
                        "name": "🚀 Booster & Tiket",
                        "value": (
                            f"• **Booster Channel**: {boost_str} ({boost_status})\n"
                            f"• **Kategori Tiket**: {cat_str}\n"
                            f"• **Role Staf Tiket**: {role_str}\n"
                            f"• **Panel Role Aktif**: `{active_panels}` panel"
                        )
                    },
                    {
                        "name": "🛡️ Filter Keamanan",
                        "value": (
                            f"• Total Filter Kata: `{len(bad_words)}` kata\n"
                            f"• Total Filter Link: `{len(link_patterns)}` pola"
                        )
                    }
                ],
                color=self.cog.color_info,
                footer=f"Ringkasan Konfigurasi Server • {self.cog.bot.user.name if self.cog.bot.user else 'Bot'}"
            )
            await send_v2_interaction(self.cog.bot, interaction, card, ephemeral=True)
