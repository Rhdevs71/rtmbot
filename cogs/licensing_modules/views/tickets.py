from ..common import *
from ..engine import LicensingEngine

class PackageSelectionView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, default_guild_id: Optional[int] = None):
        super().__init__(timeout=900)
        self.bot = bot
        self.engine = engine
        self.default_guild_id = default_guild_id

        options = []
        for p in self.engine.pricing_plans[:20]:
            if not p.get("is_active", True):
                continue
            pname = p.get("name", "Paket")
            price = p.get("price_idr", 0)
            disc = p.get("discount_percent", 0)
            final_p = int(price * (1 - disc / 100)) if disc > 0 else price
            options.append(discord.SelectOption(
                label=pname[:100],
                value=pname[:100],
                description=f"{format_rupiah(final_p)} (Diskon {disc}%)" if disc > 0 else format_rupiah(final_p),
                emoji="📦" if p.get("type") != "combo" else "🔥"
            ))

        if not options:
            options.append(discord.SelectOption(
                label="Paket Standar",
                value="Paket Standar",
                description=f"Paket lisensi resmi {get_bot_display_name(bot)}",
                emoji="📦"
            ))

        options.append(discord.SelectOption(
            label="Donasi Sukarela / Paket Lainnya",
            value="Donasi Sukarela / Paket Lainnya",
            description="Konfirmasi transfer paket khusus atau dukungan sukarela",
            emoji="✨"
        ))

        select = discord.ui.Select(
            placeholder="Pilih paket yang telah Anda bayar...",
            min_values=1,
            max_values=1,
            options=options
        )
        select.callback = self.on_select_package
        self.add_item(select)

    async def on_select_package(self, interaction: discord.Interaction):
        selected_plan = interaction.data["values"][0]
        modal = TicketSubmissionModal(
            self.bot,
            self.engine,
            default_guild_id=self.default_guild_id or (interaction.guild.id if interaction.guild else None),
            selected_plan=selected_plan
        )
        await interaction.response.send_modal(modal)

class PublicLicenseActionView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, target_user_id: int, target_guild_id: Optional[int] = None):
        super().__init__(timeout=None)
        self.bot = bot
        self.engine = engine
        self.target_user_id = target_user_id
        self.target_guild_id = target_guild_id

    @discord.ui.button(label="💬 Konfirmasi Pembayaran / Buka Tiket", style=discord.ButtonStyle.success, emoji="📩", custom_id="lic_pub_open_ticket", row=1)
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = PackageSelectionView(
            self.bot,
            self.engine,
            default_guild_id=self.target_guild_id or (interaction.guild.id if interaction.guild else None)
        )
        embed = discord.Embed(
            title="📦 Pilih Paket yang Anda Beli",
            description="Silakan pilih paket lisensi yang telah Anda transfer pada menu dropdown di bawah ini:",
            color=0x3498DB
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(label="🏢 Daftarkan Server Ini", style=discord.ButtonStyle.primary, emoji="⭐", custom_id="lic_pub_claim_slot", row=1)
    async def claim_vip_server_slot(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if not interaction.guild:
            return await interaction.followup.send("❌ Anda hanya dapat mendaftarkan server saat menjalankan perintah di dalam server Discord.", ephemeral=True)

        user = interaction.user
        if is_bot_owner(self.bot, user):
            await self.engine.whitelist_guild(interaction.guild.id, days=None, notes="Registered by Bot Owner", tier="lifetime")
            return await interaction.followup.send(f"👑 **Owner Override:** Server **{interaction.guild.name}** berhasil didaftarkan sebagai Server Premium Permanen!", ephemeral=True)

        is_vip, _ = await self.engine.check_user_premium(user.id)
        if not is_vip:
            return await interaction.followup.send(
                "❌ **Akses Ditolak:** Anda belum memiliki lisensi User VIP aktif.\n"
                "Silakan berlangganan paket User VIP terlebih dahulu untuk mendapatkan kuota pendaftaran 1 server premium.",
                ephemeral=True
            )

        success, msg = await self.engine.bind_user_vip_guild(user.id, interaction.guild.id, interaction.guild.name)
        if success:
            await interaction.followup.send(f"🎉 {msg}\nSeluruh member di server ini sekarang dapat menggunakan seluruh fitur bot!", ephemeral=True)
        else:
            await interaction.followup.send(f"⚠️ {msg}", ephemeral=True)

    @discord.ui.button(label="🔄 Cek Status Lisensi", style=discord.ButtonStyle.secondary, emoji="⚡", custom_id="lic_pub_refresh_status", row=1)
    async def refresh_status(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        user = interaction.user
        gid = interaction.guild.id if interaction.guild else None
        uid = user.id

        is_owner_user = is_bot_owner(self.bot, user)

        is_g_lic = False
        g_info = None
        if gid:
            is_g_lic, g_info = await self.engine.check_guild_licensed(gid)

        is_u_lic, u_info = await self.engine.check_user_premium(uid)

        status_lines = []
        if is_owner_user:
            status_lines.append("👑 **Status Akun:** Bot Creator / Global Owner (Akses Tak Terbatas Lintas Server)")
        elif is_u_lic:
            exp_u = u_info.get("expires_at") or "Permanen (Lifetime)"
            bound_g = u_info.get("bound_guild_name") or "Belum Ditentukan"
            status_lines.append(f"💎 **Akun Personal:** User VIP (Masa Aktif: `{exp_u}`)\n  • *Server Terdaftar:* **{bound_g}**")
        else:
            status_lines.append("⚪ **Akun Personal:** Pengguna Reguler")

        if gid:
            if is_g_lic:
                exp = g_info.get("expires_at") or "Permanen (Lifetime)"
                tier_label = "Lisensi Server Langsung" if g_info.get("tier") != "user_vip_slot" else f"Kuota User VIP ({g_info.get('bound_by')})"
                status_lines.append(f"✅ **Status Server:** Berlisensi Aktif (`{tier_label}` — Exp: `{exp}`)")
            else:
                status_lines.append("❌ **Status Server:** Belum Memiliki Lisensi Aktif (Server Reguler)")

        embed = discord.Embed(
            title="🔍 Status Lisensi Terkini",
            description="\n".join(status_lines),
            color=0x2ECC71 if (is_g_lic if gid else (is_owner_user or is_u_lic)) else 0xE74C3C
        )
        embed.set_footer(text="Gunakan tombol Buka Tiket jika baru saja melakukan pembayaran.")
        await interaction.followup.send(embed=embed, ephemeral=True)

class TicketSubmissionModal(discord.ui.Modal, title="Formulir Konfirmasi Pembayaran"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, default_guild_id: Optional[int] = None, selected_plan: str = "Paket Standar"):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.default_guild_id = default_guild_id

        self.subject = discord.ui.TextInput(
            label="Paket yang Dipilih",
            default=selected_plan,
            required=True,
            max_length=100
        )
        self.add_item(self.subject)

        self.sender_account = discord.ui.TextInput(
            label="Nama Akun Pengirim / Nomor Donasi",
            placeholder="Nama Anda pada Bagi-Bagi / Saweria / SociaBuzz",
            required=True,
            max_length=100
        )
        self.add_item(self.sender_account)

        self.proof_and_notes = discord.ui.TextInput(
            label="Catatan & Tautan Bukti Transfer",
            style=discord.TextStyle.paragraph,
            placeholder="Tuliskan catatan transaksi atau tautan screenshot bukti pembayaran...",
            required=True,
            max_length=1000
        )
        self.add_item(self.proof_and_notes)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        user = interaction.user
        guild = interaction.guild
        gid = guild.id if guild else (self.default_guild_id or 0)
        gname = guild.name if guild else "Direct Message"

        ticket_payload = {
            "user_id": str(user.id),
            "guild_id": str(gid),
            "user_name": str(user),
            "guild_name": gname,
            "subject": self.subject.value.strip(),
            "sender_account": self.sender_account.value.strip(),
            "proof_and_notes": self.proof_and_notes.value.strip(),
        }

        tid = await self.engine.save_support_ticket(ticket_payload)

        owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
        owner_obj = None
        try:
            owner_obj = await self.bot.fetch_user(int(owner_env))
        except Exception:
            owner_obj = self.bot.get_user(int(owner_env))

        if owner_obj:
            owner_embed = discord.Embed(
                title=f"📩 Tiket Konfirmasi Baru: {tid}",
                description=f"Pengguna {user.mention} (`{user.id}`) mengajukan konfirmasi pembayaran atau permohonan bantuan.",
                color=0x3498DB,
                timestamp=datetime.now(timezone.utc)
            )
            owner_embed.add_field(name="🌐 Server Asal", value=f"**{gname}** (`{gid}`)", inline=True)
            owner_embed.add_field(name="👤 Pengguna", value=f"{user} (`{user.id}`)", inline=True)
            owner_embed.add_field(name="📦 Paket yang Dipilih", value=f"**{self.subject.value.strip()}**", inline=False)
            owner_embed.add_field(name="💳 Akun Pengirim", value=f"`{self.sender_account.value.strip()}`", inline=True)
            owner_embed.add_field(name="🆔 Referensi Tiket", value=f"`{tid}`", inline=True)
            owner_embed.add_field(name="📄 Catatan & Bukti", value=self.proof_and_notes.value.strip()[:1000], inline=False)

            view = OwnerTicketDMView(self.bot, self.engine, ticket_id=tid, customer_id=user.id, target_guild_id=gid)
            try:
                ticket_message = await owner_obj.send(embed=owner_embed, view=view)
                self.bot.add_view(view, message_id=ticket_message.id)
            except Exception as e:
                log.exception("Could not send owner ticket message %s", tid)

        confirm_embed = discord.Embed(
            title="✅ Tiket Berhasil Dikirimkan!",
            description=(
                f"ID Tiket Anda: **`{tid}`**\n\n"
                f"Paket: **{self.subject.value.strip()}**\n"
                "Data konfirmasi Anda telah diteruskan langsung ke Developer/Owner bot.\n"
                "Owner akan memverifikasi mutasi donasi Anda dan mengaktifkan lisensi segera. Anda akan menerima notifikasi otomatis di DM saat proses selesai."
            ),
            color=0x2ECC71
        )
        await interaction.followup.send(embed=confirm_embed, ephemeral=True)

class OwnerTicketDMView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, ticket_id: str, customer_id: int, target_guild_id: int):
        super().__init__(timeout=None)
        self.bot = bot
        self.engine = engine
        self.ticket_id = ticket_id
        self.customer_id = customer_id
        self.target_guild_id = target_guild_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not is_bot_owner(self.bot, interaction.user):
            await interaction.response.send_message("❌ Hanya Owner bot yang dapat menggunakan tombol tindakan ini.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Setujui Server 1 Bulan", style=discord.ButtonStyle.success, emoji="🌟", custom_id="lic_ticket_server_monthly", row=0)
    async def approve_server_monthly(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        if not self.target_guild_id:
            return await interaction.followup.send("❌ Server ID tidak valid untuk aktivasi server.", ephemeral=True)

        await self.engine.whitelist_guild(self.target_guild_id, days=30, notes=f"Approved via ticket {self.ticket_id}")

        try:
            cust = await self.bot.fetch_user(self.customer_id)
            if cust:
                await cust.send(
                    f"🎉 **Pembayaran Terverifikasi!**\n"
                    f"Lisensi premium untuk server Anda (`{self.target_guild_id}`) telah aktif selama **30 hari**.\n"
                    f"Terima kasih atas dukungan Anda!"
                )
        except Exception:
            pass

        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(view=self)
        await interaction.followup.send(f"✅ Berhasil mengaktifkan server `{self.target_guild_id}` selama 30 hari.", ephemeral=True)

    @discord.ui.button(label="Setujui Server Permanen", style=discord.ButtonStyle.primary, emoji="👑", custom_id="lic_ticket_server_lifetime", row=0)
    async def approve_server_lifetime(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        if not self.target_guild_id:
            return await interaction.followup.send("❌ Server ID tidak valid untuk aktivasi server.", ephemeral=True)

        await self.engine.whitelist_guild(self.target_guild_id, days=None, notes=f"Lifetime approved via {self.ticket_id}", tier="lifetime")

        try:
            cust = await self.bot.fetch_user(self.customer_id)
            if cust:
                await cust.send(
                    f"👑 **Lisensi Permanen Terverifikasi!**\n"
                    f"Lisensi server Anda (`{self.target_guild_id}`) telah aktif secara **Permanen (Lifetime)**.\n"
                    f"Terima kasih banyak atas dukungan luar biasa Anda!"
                )
        except Exception:
            pass

        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(view=self)
        await interaction.followup.send(f"⭐ Berhasil mengaktifkan server `{self.target_guild_id}` permanen (Lifetime).", ephemeral=True)

    @discord.ui.button(label="Setujui User VIP", style=discord.ButtonStyle.secondary, emoji="💎", custom_id="lic_ticket_user_vip", row=1)
    async def approve_user_vip(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        await self.engine.set_user_premium(self.customer_id, days=30, notes=f"Approved via ticket {self.ticket_id}")

        try:
            cust = await self.bot.fetch_user(self.customer_id)
            if cust:
                await cust.send(
                    f"💎 **Status VIP Terverifikasi!**\n"
                    f"Akun Anda telah diaktifkan sebagai **User VIP** selama **30 hari**.\n"
                    f"Anda berhak mendaftarkan 1 server pilihan Anda menjadi Premium menggunakan tombol `[🏢 Daftarkan Server Ini]` pada perintah `!rtm`."
                )
        except Exception:
            pass

        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(view=self)
        await interaction.followup.send(f"💎 Berhasil mengaktifkan User VIP untuk `{self.customer_id}`.", ephemeral=True)

    @discord.ui.button(label="Balas Pengguna", style=discord.ButtonStyle.secondary, emoji="💬", custom_id="lic_ticket_reply_customer", row=1)
    async def reply_customer(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = OwnerReplyModal(self.bot, self.engine, customer_id=self.customer_id, ticket_id=self.ticket_id, target_guild_id=self.target_guild_id)
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="Tutup Tiket", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="lic_ticket_close", row=1)
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(view=self)
        await interaction.followup.send(f"🔒 Tiket `{self.ticket_id}` telah ditutup.", ephemeral=True)

class OwnerReplyModal(discord.ui.Modal, title="Kirim Balasan ke Pengguna"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, customer_id: int, ticket_id: str, target_guild_id: int):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.customer_id = customer_id
        self.ticket_id = ticket_id
        self.target_guild_id = target_guild_id

        self.reply_text = discord.ui.TextInput(
            label="Pesan Balasan Resmi dari Owner",
            style=discord.TextStyle.paragraph,
            placeholder="Ketik balasan untuk pelanggan di sini...",
            required=True,
            max_length=1500
        )
        self.add_item(self.reply_text)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            cust = await self.bot.fetch_user(self.customer_id)
            if cust:
                embed = discord.Embed(
                    title=f"📩 Balasan Resmi Owner • Tiket {self.ticket_id}",
                    description=self.reply_text.value.strip(),
                    color=0x3498DB,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_footer(text=f"Dukungan pelanggan {get_bot_display_name(self.bot)}")

                view = CustomerReplyView(
                    self.bot,
                    self.engine,
                    ticket_id=self.ticket_id,
                    owner_id=interaction.user.id,
                    target_guild_id=self.target_guild_id
                )
                reply_message = await cust.send(embed=embed, view=view)
                self.bot.add_view(view, message_id=reply_message.id)
                await interaction.followup.send("✅ Pesan balasan berhasil terkirim ke DM pengguna.", ephemeral=True)
            else:
                await interaction.followup.send("❌ Tidak dapat menemukan pengguna di Discord.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Gagal mengirim DM ke pengguna: {e}", ephemeral=True)

class CustomerReplyView(discord.ui.View):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, ticket_id: str, owner_id: int, target_guild_id: int):
        super().__init__(timeout=None)
        self.bot = bot
        self.engine = engine
        self.ticket_id = ticket_id
        self.owner_id = owner_id
        self.target_guild_id = target_guild_id

    @discord.ui.button(label="↩️ Balas Owner / Lanjutkan Obrolan", style=discord.ButtonStyle.primary, emoji="💬", custom_id="cust_reply_btn")
    async def reply_to_owner_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = CustomerReplyModal(
            self.bot,
            self.engine,
            ticket_id=self.ticket_id,
            owner_id=self.owner_id,
            target_guild_id=self.target_guild_id
        )
        await interaction.response.send_modal(modal)

class CustomerReplyModal(discord.ui.Modal, title="Kirim Balasan ke Owner"):
    def __init__(self, bot: commands.Bot, engine: LicensingEngine, ticket_id: str, owner_id: int, target_guild_id: int):
        super().__init__()
        self.bot = bot
        self.engine = engine
        self.ticket_id = ticket_id
        self.owner_id = owner_id
        self.target_guild_id = target_guild_id

        self.reply_text = discord.ui.TextInput(
            label="Pesan Anda untuk Owner",
            style=discord.TextStyle.paragraph,
            placeholder="Tuliskan tanggapan atau informasi tambahan di sini...",
            required=True,
            max_length=1500
        )
        self.add_item(self.reply_text)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            owner_obj = await self.bot.fetch_user(self.owner_id)
            if owner_obj:
                embed = discord.Embed(
                    title=f"📩 Balasan Pelanggan • Tiket {self.ticket_id}",
                    description=self.reply_text.value.strip(),
                    color=0x2ECC71,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.add_field(name="👤 Pengirim", value=f"{interaction.user} (`{interaction.user.id}`)", inline=True)
                embed.set_footer(text="Gunakan tombol di bawah untuk membalas kembali atau menyetujui lisensi.")

                view = OwnerTicketDMView(
                    self.bot,
                    self.engine,
                    ticket_id=self.ticket_id,
                    customer_id=interaction.user.id,
                    target_guild_id=self.target_guild_id
                )
                ticket_message = await owner_obj.send(embed=embed, view=view)
                self.bot.add_view(view, message_id=ticket_message.id)
                await interaction.followup.send("✅ Pesan balasan Anda berhasil terkirim ke DM Owner.", ephemeral=True)
            else:
                await interaction.followup.send("❌ Gagal menemukan Owner bot.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Gagal mengirim pesan ke Owner: {e}", ephemeral=True)
