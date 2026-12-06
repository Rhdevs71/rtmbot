from ..common import *
from ..engine import LicensingEngine

class ConfirmLeaveView(discord.ui.View):
    def __init__(self, bot: commands.Bot, guild: discord.Guild):
        super().__init__(timeout=900)
        self.bot = bot
        self.guild = guild

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_bot_owner(self.bot, interaction.user):
            await interaction.response.send_message("❌ Khusus Owner Bot.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Ya, Paksa Keluar", style=discord.ButtonStyle.danger, emoji="🚪")
    async def confirm_leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_bot_owner(self.bot, interaction.user):
            return await interaction.response.send_message("❌ Khusus Owner Bot.", ephemeral=True)
        g_name = self.guild.name
        g_id = self.guild.id
        await interaction.response.defer()
        try:
            await self.guild.leave()
            await interaction.edit_original_response(
                content=f"✅ Bot telah berhasil keluar dari server **{g_name}** (`{g_id}`).",
                view=None
            )
        except discord.HTTPException:
            log.exception("Failed to leave guild %s", g_id)
            await interaction.edit_original_response(
                content=f"❌ Bot gagal keluar dari server **{g_name}** (`{g_id}`).",
                view=None
            )

    @discord.ui.button(label="Batal", style=discord.ButtonStyle.secondary)
    async def cancel_leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Dibatalkan.", view=None)

class BotGuildsView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, page: int = 0):
        super().__init__(timeout=900)
        self.bot = bot
        self.engine = engine
        self.page = page
        self.per_page = 6
        self.guilds = sorted(self.bot.guilds, key=lambda g: g.member_count or 0, reverse=True)
        self.total_pages = max(1, (len(self.guilds) + self.per_page - 1) // self.per_page)
        self.update_buttons()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_bot_owner(self.bot, interaction.user):
            await interaction.response.send_message("❌ Khusus Owner Bot.", ephemeral=True)
            return False
        return True

    def update_buttons(self):
        for item in self.children:
            if getattr(item, "custom_id", None) == "guilds_prev":
                item.disabled = (self.page <= 0)
            elif getattr(item, "custom_id", None) == "guilds_next":
                item.disabled = (self.page >= self.total_pages - 1)
            elif getattr(item, "custom_id", None) == "guilds_indicator":
                item.label = f"Halaman {self.page + 1}/{self.total_pages}"

    async def build_embed(self) -> discord.Embed:
        start = self.page * self.per_page
        current_page_guilds = self.guilds[start:start + self.per_page]

        embed = discord.Embed(
            title=f"🧭 Direktori Server {get_bot_display_name(self.bot)} ({len(self.guilds)} Server)",
            description="Daftar seluruh server tempat bot bergabung beserta status lisensi riilnya.\nGunakan tombol di bawah untuk navigasi atau paksa bot keluar dari server target.",
            color=0x2B2D31,
            timestamp=datetime.now(timezone.utc)
        )

        for g in current_page_guilds:
            is_lic, g_info = await self.engine.check_guild_licensed(g.id)
            if is_lic and g_info:
                exp = g_info.get("expires_at") or "Permanen"
                tier = g_info.get("tier", "Premium")
                lic_badge = f"✅ **VIP / Berlisensi** (`{tier}` — Exp: `{exp}`)"
            else:
                lic_badge = "❌ **Reguler (Belum Berlisensi)**"

            owner_str = f"{g.owner} (`{g.owner_id}`)" if g.owner else f"ID `{g.owner_id}`"
            field_val = f"🆔 **ID Server:** `{g.id}`\n👥 **Member:** `{g.member_count or 0:,}` anggota\n👑 **Pemilik Server:** {owner_str}\n📋 **Status Lisensi:** {lic_badge}"
            embed.add_field(name=f"🏠 {g.name}", value=field_val, inline=False)

        embed.set_footer(text=f"Total: {len(self.guilds)} server {get_bot_display_name(self.bot)}")
        return embed

    @discord.ui.button(label="Sebelumnya", style=discord.ButtonStyle.secondary, emoji="⬅️", custom_id="guilds_prev")
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.page > 0:
            await interaction.response.defer()
            previous_page = self.page
            self.page -= 1
            self.update_buttons()
            try:
                embed = await self.build_embed()
                await interaction.edit_original_response(embed=embed, view=self)
            except Exception:
                self.page = previous_page
                self.update_buttons()
                log.exception("Could not display previous bot guild directory page")
                await interaction.followup.send("❌ Daftar server gagal diperbarui. Silakan coba lagi.", ephemeral=True)

    @discord.ui.button(label="Halaman 1/1", style=discord.ButtonStyle.primary, disabled=True, custom_id="guilds_indicator")
    async def page_indicator(self, interaction: discord.Interaction, button: discord.ui.Button):
        pass

    @discord.ui.button(label="Berikutnya", style=discord.ButtonStyle.secondary, emoji="➡️", custom_id="guilds_next")
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.page < self.total_pages - 1:
            await interaction.response.defer()
            previous_page = self.page
            self.page += 1
            self.update_buttons()
            try:
                embed = await self.build_embed()
                await interaction.edit_original_response(embed=embed, view=self)
            except Exception:
                self.page = previous_page
                self.update_buttons()
                log.exception("Could not display next bot guild directory page")
                await interaction.followup.send("❌ Daftar server gagal diperbarui. Silakan coba lagi.", ephemeral=True)

    @discord.ui.button(label="Paksa Keluar Server", style=discord.ButtonStyle.danger, emoji="🚪")
    async def leave_server_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        class LeaveServerModal(discord.ui.Modal, title="Paksa Bot Keluar Server"):
            def __init__(self, parent_view: BotGuildsView):
                super().__init__()
                self.parent_view = parent_view
                self.guild_id_input = discord.ui.TextInput(
                    label="ID Server Target",
                    placeholder="Contoh: 123456789012345678",
                    required=True,
                    max_length=30
                )
                self.add_item(self.guild_id_input)

            async def on_submit(self, modal_interaction: discord.Interaction):
                try:
                    gid = int(self.guild_id_input.value.strip())
                except ValueError:
                    return await modal_interaction.response.send_message("❌ ID server harus berupa angka.", ephemeral=True)

                target_guild = self.parent_view.bot.get_guild(gid)
                if not target_guild:
                    return await modal_interaction.response.send_message(f"❌ Bot tidak berada di server dengan ID `{gid}`.", ephemeral=True)

                confirm_view = ConfirmLeaveView(self.parent_view.bot, target_guild)
                await modal_interaction.response.send_message(
                    f"⚠️ **Konfirmasi:** Bot akan keluar dari server **{target_guild.name}** (`{target_guild.id}`) dengan total **{target_guild.member_count or 0}** member. Lanjutkan?",
                    view=confirm_view,
                    ephemeral=True
                )

        await interaction.response.send_modal(LeaveServerModal(self))

class OwnerDashboardView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine):
        super().__init__(timeout=None)
        self.bot = bot
        self.engine = engine
        self.panel_message = None
        self.update_buttons()

    async def refresh_dashboard(self):
        if not self.panel_message:
            raise RuntimeError("The licensing panel message is unavailable")
        await self.panel_message.edit(embed=self.build_dashboard_embed(), view=self)

    def update_buttons(self):
        for item in self.children:
            if getattr(item, "custom_id", None) == "dash_toggle_paywall":
                if self.engine.paywall_enabled:
                    item.label = "Mode Berbayar: Aktif"
                    item.style = discord.ButtonStyle.danger
                else:
                    item.label = "Mode Berbayar: Nonaktif"
                    item.style = discord.ButtonStyle.success

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_bot_owner(self.bot, interaction.user):
            await interaction.response.send_message("❌ Akses ditolak. Panel ini hanya untuk pemilik bot.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Mode Berbayar", style=discord.ButtonStyle.success, custom_id="dash_toggle_paywall", row=0)
    async def toggle_paywall(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        try:
            new_state = not self.engine.paywall_enabled
            await self.engine.set_paywall_status(new_state, updated_by=str(interaction.user.id))
        except Exception:
            log.exception("Could not update licensing access mode")
            return await interaction.followup.send(
                "❌ Perubahan mode lisensi gagal disimpan. Silakan coba lagi.",
                ephemeral=True
            )
        self.update_buttons()
        embed = self.build_dashboard_embed()
        await interaction.edit_original_response(embed=embed, view=self)

    @discord.ui.button(label="Tambah / Edit Paket", style=discord.ButtonStyle.primary, emoji="📦", custom_id="dash_add_package", row=1)
    async def add_package_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.panel_message = interaction.message
        await interaction.response.send_modal(PackageModal(self.bot, self.engine, self))

    @discord.ui.button(label="Aktivasi Cepat", style=discord.ButtonStyle.primary, emoji="⚡", custom_id="dash_quick_activate", row=1)
    async def quick_activate_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.panel_message = interaction.message
        await interaction.response.send_modal(QuickLicenseModal(self.bot, self.engine, self))

    @discord.ui.button(label="Daftar Lisensi Aktif", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="dash_list_licenses", row=2)
    async def list_licenses_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild_count = len(self.engine.whitelisted_guilds)
        user_count = len(self.engine.premium_users)

        lines = [f"**Server Berlisensi Langsung ({guild_count}):**"]
        for gid, info in list(self.engine.whitelisted_guilds.items())[:15]:
            g_obj = self.bot.get_guild(int(gid))
            g_name = g_obj.name if g_obj else "Unknown Server"
            exp = info.get("expires_at") or "Lifetime"
            lines.append(f"• `{gid}` ({g_name}) — Exp: `{exp}`")

        lines.append(f"\n**User VIP ({user_count}):**")
        for uid, info in list(self.engine.premium_users.items())[:15]:
            u_obj = self.bot.get_user(int(uid))
            u_name = str(u_obj) if u_obj else "Unknown User"
            exp = info.get("expires_at") or "Lifetime"
            bound_g = info.get("bound_guild_name") or info.get("bound_guild_id") or "Belum Ditentukan"
            lines.append(f"• `{uid}` ({u_name}) — Exp: `{exp}` | Server: {bound_g}")

        embed = discord.Embed(
            title="📜 Ringkasan Lisensi Aktif",
            description="\n".join(lines)[:3900],
            color=0x3498DB
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Cabut Lisensi", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="dash_revoke_license", row=2)
    async def revoke_license_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.panel_message = interaction.message
        await interaction.response.send_modal(RevokeLicenseModal(self.bot, self.engine, self))

    @discord.ui.button(label="Direktori Server", style=discord.ButtonStyle.secondary, emoji="🌐", custom_id="dash_manage_servers", row=3)
    async def manage_servers_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        view = BotGuildsView(self.bot, self.engine)
        try:
            embed = await view.build_embed()
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        except Exception:
            log.exception("Could not open the bot guild directory")
            await interaction.followup.send("❌ Daftar server gagal dibuka. Silakan coba lagi.", ephemeral=True)

    def build_dashboard_embed(self) -> discord.Embed:
        status_text = "🟢 **Aktif**" if self.engine.paywall_enabled else "⚪ **Nonaktif**"

        embed = discord.Embed(
            title=f"🛠️ Panel Lisensi {get_bot_display_name(self.bot)}",
            description=(
                "Kelola akses berbayar, paket, dan lisensi server atau pengguna."
            ),
            color=0x2ECC71 if self.engine.paywall_enabled else 0x95A5A6,
            timestamp=datetime.now(timezone.utc)
        )
        embed.add_field(name="⚙️ Mode Berbayar", value=status_text, inline=False)
        embed.add_field(name="🏢 Server Berlisensi", value=f"**{len(self.engine.whitelisted_guilds)}** Server", inline=True)
        embed.add_field(name="💎 Total User VIP", value=f"**{len(self.engine.premium_users)}** Pengguna", inline=True)
        embed.add_field(name="📦 Paket Harga Aktif", value=f"**{len(self.engine.pricing_plans)}** Paket / Kombo", inline=True)
        embed.set_footer(text="Gunakan tombol di atas untuk mengelola lisensi.")
        return embed

class PackageModal(discord.ui.Modal, title="Pengaturan Paket & Kombo"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, parent_view: OwnerDashboardView):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.parent_view = parent_view

        self.plan_id = discord.ui.TextInput(
            label="ID Paket (Huruf kecil & underscore)",
            placeholder="Contoh: combo_sultan_hemat / server_1_bulan",
            required=True,
            max_length=50
        )
        self.add_item(self.plan_id)

        self.plan_name = discord.ui.TextInput(
            label="Nama Paket / Kombo Publik",
            placeholder="Contoh: Paket Kombo Sultan (Server + VIP)",
            required=True,
            max_length=100
        )
        self.add_item(self.plan_name)

        self.price = discord.ui.TextInput(
            label="Harga Normal (Angka IDR)",
            placeholder="Contoh: 150000",
            required=True,
            max_length=15
        )
        self.add_item(self.price)

        self.discount = discord.ui.TextInput(
            label="Diskon Persen (0-100)",
            placeholder="Contoh: 20 (isi 0 jika tanpa diskon)",
            default="0",
            required=True,
            max_length=3
        )
        self.add_item(self.discount)

        self.desc = discord.ui.TextInput(
            label="Deskripsi / Keuntungan Paket",
            style=discord.TextStyle.paragraph,
            placeholder="Rincian keuntungan (misal: Server 1 Bulan + 3 Akun VIP + Kuota 8 Admin)...",
            required=True,
            max_length=500
        )
        self.add_item(self.desc)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            pid = self.plan_id.value.strip().lower()
            pname = self.plan_name.value.strip()
            price_val = int(self.price.value.strip().replace(".", "").replace(",", ""))
            disc_val = max(0, min(100, int(self.discount.value.strip())))
            desc_val = self.desc.value.strip()

            plan_dict = {
                "id": pid,
                "type": "combo" if "combo" in pid or "kombo" in pid else "single",
                "name": pname,
                "price_idr": price_val,
                "discount_percent": disc_val,
                "description": desc_val,
                "is_active": True
            }

            await self.engine.save_pricing_plan(plan_dict)
            await interaction.followup.send(f"✅ Paket `{pname}` berhasil disimpan ke database!", ephemeral=True)
            await self.parent_view.refresh_dashboard()
        except Exception as e:
            await interaction.followup.send(f"❌ Format data tidak valid: {e}", ephemeral=True)

class QuickLicenseModal(discord.ui.Modal, title="Aktivasi Lisensi Cepat"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, parent_view: OwnerDashboardView):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.parent_view = parent_view

        self.target_type = discord.ui.TextInput(
            label="Tipe Target: 'server' atau 'user'",
            placeholder="Ketik 'server' untuk guild atau 'user' untuk akun",
            default="server",
            required=True,
            max_length=10
        )
        self.add_item(self.target_type)

        self.target_id = discord.ui.TextInput(
            label="ID Server atau ID User (Angka)",
            placeholder="Contoh: 123456789012345678",
            required=True,
            max_length=25
        )
        self.add_item(self.target_id)

        self.duration = discord.ui.TextInput(
            label="Durasi Hari (atau 'lifetime')",
            placeholder="Contoh: 30, 90, 365, atau 'lifetime'",
            default="30",
            required=True,
            max_length=15
        )
        self.add_item(self.duration)

        self.notes = discord.ui.TextInput(
            label="Catatan Aktivasi / Bukti",
            placeholder="Contoh: Pembayaran manual via Saweria",
            default="Manual Owner Activation",
            required=False,
            max_length=100
        )
        self.add_item(self.notes)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            ttype = self.target_type.value.strip().lower()
            tid = int(self.target_id.value.strip())
            dur_str = self.duration.value.strip().lower()
            days = None if dur_str in ["lifetime", "permanen", "0", ""] else int(dur_str)
            note = self.notes.value.strip()

            if ttype in ["server", "guild"]:
                await self.engine.whitelist_guild(tid, days=days, notes=note, tier="lifetime" if not days else "premium")
                await interaction.followup.send(f"✅ Server `{tid}` berhasil diaktivasi (Durasi: {dur_str})!", ephemeral=True)
            elif ttype in ["user", "member", "vip"]:
                await self.engine.set_user_premium(tid, days=days, notes=note, tier="vip")
                await interaction.followup.send(f"✅ User `{tid}` berhasil diaktivasi (Durasi: {dur_str})!", ephemeral=True)
            else:
                return await interaction.followup.send("❌ Tipe target harus 'server' atau 'user'.", ephemeral=True)

            await self.parent_view.refresh_dashboard()
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class RevokeLicenseModal(discord.ui.Modal, title="Cabut Lisensi"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, parent_view: OwnerDashboardView):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.parent_view = parent_view

        self.target_type = discord.ui.TextInput(
            label="Tipe Target: 'server' atau 'user'",
            default="server",
            required=True,
            max_length=10
        )
        self.add_item(self.target_type)

        self.target_id = discord.ui.TextInput(
            label="ID Server atau ID User yang Dicabut",
            required=True,
            max_length=25
        )
        self.add_item(self.target_id)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            ttype = self.target_type.value.strip().lower()
            tid = int(self.target_id.value.strip())

            if ttype in ["server", "guild"]:
                await self.engine.remove_guild_license(tid)
                await interaction.followup.send(f"✅ Lisensi server `{tid}` berhasil dicabut.", ephemeral=True)
            elif ttype in ["user", "vip"]:
                await self.engine.remove_user_premium(tid)
                await interaction.followup.send(f"✅ Lisensi user `{tid}` berhasil dicabut.", ephemeral=True)
            else:
                return await interaction.followup.send("❌ Tipe target harus 'server' atau 'user'.", ephemeral=True)

            await self.parent_view.refresh_dashboard()
        except Exception as e:
            await interaction.followup.send(f"❌ Error mencabut lisensi: {e}", ephemeral=True)

class ServerManagerView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, guild: Optional[discord.Guild] = None):
        super().__init__(timeout=None)
        self.bot = bot
        self.engine = engine
        self.guild = guild
        self.panel_message = None

    async def refresh_manager_panel(self, guild):
        if not self.panel_message:
            raise RuntimeError("The server manager panel message is unavailable")
        await self.panel_message.edit(embed=self.build_manager_embed(guild), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild:
            await interaction.response.send_message("❌ Menu ini hanya dapat diakses di server Discord.", ephemeral=True)
            return False

        is_owner_user = is_bot_owner(self.bot, interaction.user)
        is_server_admin = interaction.user.guild_permissions.administrator

        if not (is_owner_user or is_server_admin):
            await interaction.response.send_message("❌ Anda harus memiliki hak akses Administrator di server ini.", ephemeral=True)
            return False
        return True

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Pilih administrator untuk didaftarkan",
        min_values=1,
        max_values=1,
        custom_id="server_manager_add",
        row=0
    )
    async def select_manager(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        await interaction.response.defer(ephemeral=True)
        self.panel_message = interaction.message
        guild = interaction.guild
        if not guild:
            return await interaction.followup.send("❌ Menu ini hanya tersedia di server Discord.", ephemeral=True)
        target_user = select.values[0]

        member = guild.get_member(target_user.id)
        if not member:
            try:
                member = await guild.fetch_member(target_user.id)
            except Exception:
                member = None

        if not member:
            return await interaction.followup.send("❌ Pengguna tidak ditemukan di dalam server ini.", ephemeral=True)

        if not member.guild_permissions.administrator:
            return await interaction.followup.send(
                f"❌ Penolakan Sistem: Pengguna {member.mention} **wajib memiliki izin Administrator** Discord untuk dapat didaftarkan sebagai pengelola bot.",
                ephemeral=True
            )

        success, msg = await self.engine.add_server_manager(guild.id, member.id)
        if success:
            embed = self.build_manager_embed(guild)
            await interaction.message.edit(embed=embed, view=self)
            await interaction.followup.send(f"✅ Berhasil mendaftarkan {member.mention} sebagai pengelola bot server.", ephemeral=True)
        else:
            await interaction.followup.send(f"⚠️ {msg}", ephemeral=True)

    @discord.ui.button(
        label="Hapus Pengelola",
        style=discord.ButtonStyle.danger,
        emoji="🗑️",
        custom_id="server_manager_remove",
        row=1
    )
    async def remove_manager_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild:
            return await interaction.response.send_message("❌ Menu ini hanya tersedia di server Discord.", ephemeral=True)
        self.panel_message = interaction.message
        await interaction.response.send_modal(RemoveManagerModal(self.bot, self.engine, interaction.guild, self))

    def build_manager_embed(self, guild: Optional[discord.Guild] = None) -> discord.Embed:
        guild = guild or self.guild
        if not guild:
            raise RuntimeError("Server context is required to build the manager panel")
        current_managers = self.engine.get_server_managers(guild.id)
        slots_text = []

        for idx in range(8):
            slot_num = idx + 1
            if idx < len(current_managers):
                uid = current_managers[idx]
                member = guild.get_member(int(uid))
                m_str = member.mention if member else f"`{uid}`"
                slots_text.append(f"**Slot {slot_num}:** {m_str} (Administrator)")
            else:
                slots_text.append(f"**Slot {slot_num}:** *[Tersedia]*")

        embed = discord.Embed(
            title=f"🛡️ Pengelola Server: {guild.name}",
            description=(
                "Setiap server berlisensi memiliki jatah kuota **maksimal 8 Administrator** yang berhak mengatur dan menjalankan perintah konfigurasi bot.\n"
                "Gunakan menu pilihan pengguna di bawah untuk menambahkan staf secara langsung."
            ),
            color=0x2ECC71,
            timestamp=datetime.now(timezone.utc)
        )
        embed.add_field(name="📋 Status Kuota Pengelola (Maks 8)", value="\n".join(slots_text), inline=False)
        embed.set_footer(text="Syarat Mutlak: Semua pengguna yang ditambahkan wajib memiliki izin Administrator di Discord.")
        return embed

class RemoveManagerModal(discord.ui.Modal, title="Hapus Pengelola Bot Server"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, guild: discord.Guild, parent_view: ServerManagerView):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.guild = guild
        self.parent_view = parent_view

        self.user_id = discord.ui.TextInput(
            label="User ID Staf yang Dihapus",
            placeholder="Contoh: 123456789012345678",
            required=True,
            max_length=25
        )
        self.add_item(self.user_id)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            uid = int(self.user_id.value.strip())
            success, msg = await self.engine.remove_server_manager(self.guild.id, uid)
            if success:
                await self.parent_view.refresh_manager_panel(self.guild)
                await interaction.followup.send(f"✅ {msg}", ephemeral=True)
            else:
                await interaction.followup.send(f"⚠️ {msg}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Input User ID tidak valid: {e}", ephemeral=True)
