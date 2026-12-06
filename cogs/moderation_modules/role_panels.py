from .common import *
from .views import *


class RolePanelsMixin:
    async def handle_ticket_open(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        user = interaction.user
        guild_settings = self.get_guild_settings(guild.id)

        existing = discord.utils.get(guild.text_channels, name=f"ticket-{user.name.lower()}")
        if existing:
            return await interaction.followup.send(f"❌ Anda sudah memiliki tiket yang aktif: {existing.mention}", ephemeral=True)

        cat_id = guild_settings.get("ticket_category_id")
        category = guild.get_channel(cat_id) if cat_id else None

        support_role_id = guild_settings.get("ticket_support_role_id")
        if support_role_id:
            support_role = guild.get_role(support_role_id)
        else:
            env_role_id = int(os.getenv("TICKET_SUPPORT_ROLE_ID", 1264935423184998422))
            support_role = guild.get_role(env_role_id)

        if not support_role:
            support_role = next((r for r in guild.roles if r.permissions.manage_channels or r.permissions.administrator), None)

        ow = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, manage_messages=True)
        }
        if support_role:
            ow[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        try:
            tc = await guild.create_text_channel(
                f"ticket-{user.name.lower()}",
                overwrites=ow,
                category=category,
                topic=f"Tiket Bantuan untuk {user.name} (ID: {user.id})"
            )
        except Exception as e:
            return await interaction.followup.send(f"❌ Gagal membuat kanal tiket: {e}", ephemeral=True)

        from cogs.v2_layout import build_v2_card, send_v2_message
        close_view = GlobalTicketCloseView(self)
        bot_name = self.bot.user.name if self.bot.user else "Bot"
        card = build_v2_card(
            title=f"🎫 Tiket Bantuan • {user.display_name}",
            description=(
                f"Halo {user.mention}, selamat datang di kanal dukungan pribadi Anda!\n\n"
                "Silakan sampaikan pertanyaan, kendala, atau kebutuhan Anda dengan jelas dan lengkap.\n"
                "Tim staf kami telah diberi tahu dan akan segera merespons Anda secepatnya."
            ),
            fields=[
                {"name": "👤 Pembuat Tiket", "value": f"{user.mention} (`{user.id}`)"},
                {"name": "🛡️ Tim Staf Siaga", "value": support_role.mention if support_role else "`Staf / Admin`"},
                {"name": "💡 Panduan Penggunaan Tiket", "value": "• Sampaikan kronologi atau pertanyaan secara detail.\n• Lampirkan tangkapan layar/bukti pendukung jika ada.\n• Jangan melakukan spam tag staf.\n• Klik tombol **Tutup Tiket** di bawah jika urusan telah selesai."}
            ],
            color=0x2ECC71,
            footer=f"{bot_name} • Klik tombol Tutup Tiket di bawah jika urusan telah selesai"
        )

        staff_ping = support_role.mention if support_role else ""
        components = [card, *close_view.to_components()]
        resp = await send_v2_message(self.bot, tc.id, components)
        if not resp or "id" not in resp:
            embed = discord.Embed(
                title=f"🎫 Tiket Bantuan • {user.display_name}",
                description=(
                    f"Halo {user.mention}! Silakan jelaskan kebutuhan Anda di sini.\n"
                    "Tim staf kami akan segera membantu Anda."
                ),
                color=0x2ECC71
            )
            embed.add_field(name="👤 Pembuat Tiket", value=f"{user.mention} (`{user.id}`)", inline=True)
            embed.add_field(name="🛡️ Tim Staf", value=support_role.mention if support_role else "`Staf / Admin`", inline=True)
            embed.add_field(name="💡 Panduan", value="Sampaikan keluhan dengan jelas, lalu klik Tutup Tiket jika selesai.", inline=False)
            embed.set_footer(text="Klik tombol Tutup Tiket di bawah jika urusan telah selesai.")
            await tc.send(content=f"{user.mention} {staff_ping}", embed=embed, view=close_view)

        else:
            register_view(self.bot, close_view, message_id=int(resp["id"]))
            if staff_ping:
                await tc.send(f"{user.mention} {staff_ping}", delete_after=5)

        await interaction.followup.send(f"✅ Tiket Anda berhasil dibuka di {tc.mention}!", ephemeral=True)

    async def handle_ticket_close(self, interaction: discord.Interaction):
        channel = interaction.channel
        guild = interaction.guild
        user = interaction.user

        is_staff = user.guild_permissions.manage_channels or user.guild_permissions.administrator
        is_creator = False
        if channel.topic and str(user.id) in channel.topic:
            is_creator = True
        elif channel.name.startswith("ticket-") and user.name.lower() in channel.name:
            is_creator = True

        if not is_creator and not is_staff:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin untuk menutup tiket ini.", ephemeral=True)

        await interaction.response.send_message("🔒 Tiket akan ditutup dan dihapus dalam 5 detik...")
        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Tiket ditutup oleh {user.display_name}")
        except Exception:
            pass

    @commands.hybrid_command(name="setup", aliases=["settings", "setupserver"], description="Buka Master Server Control Center untuk konfigurasi terpadu")
    @commands.has_permissions(manage_guild=True)
    async def setup(self, ctx: commands.Context):
        view_instance = MasterSetupDashboardView(self, ctx.guild, ctx.author)
        settings = self.get_guild_settings(ctx.guild.id)
        auto_r = ctx.guild.get_role(settings.get("auto_role_id")) if settings.get("auto_role_id") else None
        welcome_c = ctx.guild.get_channel(settings.get("welcome_channel_id")) if settings.get("welcome_channel_id") else None
        boost_c = ctx.guild.get_channel(settings.get("boost_channel_id")) if settings.get("boost_channel_id") else None
        ticket_cat = ctx.guild.get_channel(settings.get("ticket_category_id")) if settings.get("ticket_category_id") else None
        ticket_role = ctx.guild.get_role(settings.get("ticket_support_role_id")) if settings.get("ticket_support_role_id") else None

        role_txt = auto_r.name if auto_r else "Belum diatur"
        welcome_txt = f"#{welcome_c.name}" if welcome_c else "Belum diatur"
        boost_status = "Aktif" if settings.get("boost_enabled", True) else "Nonaktif"
        boost_txt = f"#{boost_c.name} ({boost_status})" if boost_c else "Belum diatur"

        ticket_parts = []
        if ticket_cat:
            ticket_parts.append(f"Kategori: {ticket_cat.name}")
        if ticket_role:
            ticket_parts.append(f"Staf: @{ticket_role.name}")
        ticket_txt = " • ".join(ticket_parts) if ticket_parts else "Belum diatur"

        bot_name = self.bot.user.name if self.bot.user else "Bot"
        card = build_v2_card(
            title=f"⚙️ Master Server Control Center • {ctx.guild.name}",
            description=(
                "**Pusat Kendali Administrasi & Otomatisasi Komunitas**\n\n"
                "Pilih modul konfigurasi pada menu di bawah untuk mengelola sistem server secara langsung. "
                "Seluruh perubahan disimpan dan diterapkan secara instan."
            ),
            fields=[
                {"name": "👤 Auto Role & Sambutan", "value": f"`Role: {role_txt}` • `Kanal: {welcome_txt}`"},
                {"name": "🚀 Notifikasi Server Booster", "value": f"`{boost_txt}`"},
                {"name": "🎫 Sistem Layanan Tiket", "value": f"`{ticket_txt}`"},
                {"name": "🎭 Pengambilan Peran Mandiri", "value": "`Konfigurasi Panel Self-Role Interaktif`"}
            ],
            color=self.color_info,
            footer=f"{bot_name} • Pilih modul pengaturan pada menu di bawah ini"
        )
        components = [card, *view_instance.to_components()]
        resp = await send_v2_message(self.bot, ctx.channel.id, components)
        if not resp or "id" not in resp:
            embed = self._create_embed(
                title=f"⚙️ Master Server Control Center • {ctx.guild.name}",
                description="Pilih modul yang ingin Anda konfigurasi dari menu dropdown di bawah ini:",
                color=self.color_info,
                author_name=ctx.guild.name,
                author_icon_url=ctx.guild.icon.url if ctx.guild.icon else ""
            )
            await ctx.send(embed=embed, view=view_instance)
        else:
            register_view(self.bot, view_instance, message_id=int(resp["id"]))

    @commands.hybrid_command(name="panelrole", description="Studio panel ambil role mandiri: buat baru, kelola role & atur seleksi")
    @commands.has_permissions(manage_guild=True)
    async def panelrole(self, ctx: commands.Context):
        view = RolePanelDashboardView(self, ctx.guild, ctx.author)
        embed = view.build_dashboard_embed()
        await ctx.send(embed=embed, view=view, ephemeral=True)

    @commands.hybrid_command(name="setuppanelrole", aliases=["panelrolesetup", "quickpanelrole"], description="Setup kilat 1 langkah membuat panel role langsung jadi tanpa wizard")
    @app_commands.describe(
        channel="Kanal teks tempat panel akan dipasang",
        role1="Role pertama (wajib)",
        role2="Role kedua (opsional)",
        role3="Role ketiga (opsional)",
        role4="Role keempat (opsional)",
        role5="Role kelima (opsional)",
        judul="Judul panel role",
        deskripsi="Deskripsi/petunjuk di panel role",
        mode="Gaya tampilan panel (Dropdown / Tombol)",
        aturan="Aturan pemilihan (Bebas: bisa pilih banyak / Ketat: pilih 1 saja)"
    )
    @commands.has_permissions(manage_roles=True)
    async def setuppanelrole(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel,
        role1: discord.Role,
        role2: Optional[discord.Role] = None,
        role3: Optional[discord.Role] = None,
        role4: Optional[discord.Role] = None,
        role5: Optional[discord.Role] = None,
        judul: Optional[str] = "🎭 AMBIL ROLE MANDIRI",
        deskripsi: Optional[str] = "Pilih role yang kamu inginkan di bawah ini:",
        mode: Literal["select", "button"] = "select",
        aturan: Literal["free", "exclusive"] = "free"
    ):
        if ctx.interaction:
            await ctx.defer(ephemeral=True)

        raw_roles = [r for r in [role1, role2, role3, role4, role5] if r is not None]
        valid_roles_data = {}
        rejected = []

        for r in raw_roles:
            if r >= ctx.guild.me.top_role or r.managed:
                rejected.append(r.name)
                continue
            valid_roles_data[str(r.id)] = {
                "label": r.name[:50],
                "emoji": None,
                "description": f"Role akses @{r.name}"[:100],
                "exclusive": (aturan == "exclusive")
            }

        if not valid_roles_data:
            msg = "❌ Semua role yang kamu pilih berada di atas bot atau merupakan managed role."
            if rejected:
                msg += f" ({', '.join(rejected)})"
            return await ctx.send(embed=self._create_embed(description=msg, color=self.color_error), ephemeral=True)

        panel_data = {
            "channel_id": channel.id,
            "mode": mode,
            "rule_type": aturan,
            "title": judul or "🎭 AMBIL ROLE MANDIRI",
            "description": deskripsi or "Pilih role yang kamu inginkan di bawah ini:",
            "placeholder": "✨ Pilih role yang ingin kamu ambil",
            "roles": valid_roles_data,
            "roles_data": valid_roles_data
        }

        card, fallback_embed, initial_view = self._build_role_panel_render(ctx.guild, panel_data, "temp_id")
        components = [card, *initial_view.to_components()]

        resp = await send_v2_message(self.bot, channel.id, components)
        if not resp or "id" not in resp:
            sent_msg = await channel.send(embed=fallback_embed, view=initial_view)
            msg_id = sent_msg.id
        else:
            msg_id = int(resp["id"])

        guild_settings = self.get_guild_settings(ctx.guild.id)
        if "role_panels" not in guild_settings:
            guild_settings["role_panels"] = {}
        guild_settings["role_panels"][str(msg_id)] = panel_data
        self.save_settings()

        await self._sync_role_panel_message(ctx.guild, panel_data, str(msg_id))

        info_desc = (
            f"✅ Panel role berhasil dibuat dan terpasang di {channel.mention}!\n\n"
            f"• **ID Pesan:** `{msg_id}`\n"
            f"• **Judul:** {judul}\n"
            f"• **Gaya:** `{mode.upper()}` | **Aturan:** `{'Ketat (1 Role Saja)' if aturan == 'exclusive' else 'Bebas'}`\n"
            f"• **Jumlah Role:** `{len(valid_roles_data)}` role dimasukkan"
        )
        if rejected:
            info_desc += f"\n⚠️ *Role dilewati karena posisinya di atas bot:* {', '.join(rejected)}"

        embed = self._create_embed(
            title="🎉 Setup Panel Role Selesai!",
            description=info_desc,
            color=self.color_success
        )
        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="addpanelrole", aliases=["tambahpanelrole"], description="Tambah role ke dalam panel role yang sudah ada secara instan")
    @app_commands.describe(
        message_id="ID pesan panel role",
        role="Role yang ingin ditambahkan",
        label="Teks label tombol/menu (opsional, default: nama role)",
        emoji="Emoji untuk role (opsional, contoh: 🎭)",
        deskripsi="Deskripsi singkat role (opsional)"
    )
    @commands.has_permissions(manage_roles=True)
    async def addpanelrole(
        self,
        ctx: commands.Context,
        message_id: str,
        role: discord.Role,
        label: Optional[str] = None,
        emoji: Optional[str] = None,
        deskripsi: Optional[str] = None
    ):
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        try:
            emoji = normalize_optional_component_emoji(emoji)
        except ValueError as exc:
            return await ctx.send(embed=self._create_embed(description=f"❌ {exc}", color=self.color_error), ephemeral=True)

        if "/" in message_id:
            message_id = message_id.split("/")[-1].strip()
        if role >= ctx.guild.me.top_role or role.managed:
            return await ctx.send(embed=self._create_embed(description="❌ Role ini tidak dapat diatur karena posisinya di atas bot atau merupakan managed role.", color=self.color_error), ephemeral=True)

        settings = self.get_guild_settings(ctx.guild.id)
        panels = settings.get("role_panels", {})
        if message_id not in panels:
            return await ctx.send(embed=self._create_embed(description=f"❌ Panel dengan ID `{message_id}` tidak ditemukan.", color=self.color_error), ephemeral=True)

        panel_data = panels[message_id]
        roles = panel_data.get("roles") or panel_data.get("roles_data") or {}
        if len(roles) >= 25:
            return await ctx.send(embed=self._create_embed(description="❌ Panel ini sudah mencapai batas maksimal 25 role.", color=self.color_error), ephemeral=True)

        roles[str(role.id)] = {
            "label": (label or role.name)[:50],
            "emoji": emoji,
            "description": (deskripsi or f"Role akses @{role.name}")[:100],
            "exclusive": False
        }
        panel_data["roles"] = roles
        panel_data["roles_data"] = roles
        self.save_settings()

        await self._sync_role_panel_message(ctx.guild, panel_data, message_id)
        embed = self._create_embed(
            title="➕ Role Ditambahkan",
            description=f"✅ Role {role.mention} berhasil ditambahkan ke panel `{message_id}` dan disinkronisasi ke Discord.",
            color=self.color_success
        )
        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="removepanelrole", aliases=["hapuspanelrole", "rmpanelrole"], description="Hapus panel role seutuhnya atau hapus role tertentu dari panel")
    @app_commands.describe(
        message_id="ID pesan panel role",
        role="Pilih role yang ingin dihapus (kosongkan jika ingin menghapus seluruh konfigurasi panel)"
    )
    @commands.has_permissions(manage_roles=True)
    async def removepanelrole(self, ctx: commands.Context, message_id: str, role: Optional[discord.Role] = None):
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        if "/" in message_id:
            message_id = message_id.split("/")[-1].strip()
        settings = self.get_guild_settings(ctx.guild.id)
        panels = settings.get("role_panels", {})

        if message_id not in panels:
            return await ctx.send(embed=self._create_embed(description=f"❌ Panel role dengan ID `{message_id}` tidak ditemukan.", color=self.color_error), ephemeral=True)

        panel_data = panels[message_id]

        if role is None:
            deleted_panel = panels.pop(message_id, None)
            self.save_settings()
            ch_id = deleted_panel.get("channel_id") if deleted_panel else None
            ch = ctx.guild.get_channel(ch_id) if ch_id else None
            if ch:
                try:
                    msg = await ch.fetch_message(int(message_id))
                    await msg.delete()
                except Exception:
                    pass
            embed = self._create_embed(
                title="🗑️ Panel Role Dihapus",
                description=f"✅ Seluruh konfigurasi panel role `{message_id}` dan pesannya di Discord berhasil dihapus murni.",
                color=self.color_success
            )
            return await ctx.send(embed=embed, ephemeral=True)

        roles = panel_data.get("roles") or panel_data.get("roles_data") or {}
        role_id_str = str(role.id)

        if role_id_str not in roles:
            return await ctx.send(embed=self._create_embed(description=f"❌ Role {role.mention} tidak terdaftar di dalam panel ini.", color=self.color_error), ephemeral=True)

        roles.pop(role_id_str, None)
        panel_data["roles"] = roles
        panel_data["roles_data"] = roles
        self.save_settings()

        await self._sync_role_panel_message(ctx.guild, panel_data, message_id)
        embed = self._create_embed(
            title="✅ Role Berhasil Dihapus",
            description=f"Role {role.mention} berhasil dihapus dari panel `{message_id}`.",
            color=self.color_success
        )
        await ctx.send(embed=embed, ephemeral=True)

    def _make_mass_role_progress_bar(self, current: int, total: int, length: int = 16) -> str:
        if total <= 0:
            return f"`[{'█' * length}]` 100.0%"
        pct = min(1.0, max(0.0, current / total))
        filled = int(round(length * pct))
        bar = '█' * filled + '░' * (length - filled)
        return f"`[{bar}]` {pct * 100:.1f}%"

    async def _run_mass_give_role(self, ctx: commands.Context, role: discord.Role, targets: list[discord.Member], status_msg: discord.Message):
        guild_id = ctx.guild.id
        total = len(targets)
        processed = 0
        success = 0
        failed = 0
        skipped = 0
        start_time = time.time()
        last_update_time = time.time()

        try:
            for member in targets:
                if role in member.roles:
                    skipped += 1
                    processed += 1
                    continue

                try:
                    await member.add_roles(role, reason=f"Mass Give Role by Bot Owner ({ctx.author})")
                    success += 1
                except discord.HTTPException as e:
                    if e.status == 429:
                        retry_after = getattr(e, "retry_after", 5.0) or 5.0
                        await asyncio.sleep(retry_after + 1.0)
                        try:
                            await member.add_roles(role, reason=f"Mass Give Role by Bot Owner ({ctx.author})")
                            success += 1
                        except Exception:
                            failed += 1
                    else:
                        failed += 1
                except Exception:
                    failed += 1

                processed += 1

                now = time.time()
                if now - last_update_time >= 12.0:
                    last_update_time = now
                    elapsed = now - start_time
                    rate = processed / elapsed if elapsed > 0 else 1
                    remaining = total - processed
                    eta_sec = int(remaining / rate) if rate > 0 else 0
                    eta_str = str(timedelta(seconds=eta_sec))

                    embed = discord.Embed(
                        title="👑 Mass Give Role — Sedang Berjalan...",
                        color=0x5865F2,
                        timestamp=discord.utils.utcnow()
                    )
                    embed.description = (
                        f"**Role:** {role.mention} (`{role.name}`)\n"
                        f"**Target Member Manusia:** `{total}` member\n\n"
                        f"{self._make_mass_role_progress_bar(processed, total)}\n\n"
                        f"⏳ **Diproses:** `{processed}/{total}`\n"
                        f"✅ **Berhasil:** `{success}`\n"
                        f"⏭️ **Dilewati (Sudah Punya):** `{skipped}`\n"
                        f"❌ **Gagal:** `{failed}`\n"
                        f"⏱️ **Estimasi Selesai (ETA):** `{eta_str}`"
                    )
                    embed.set_footer(text="Gunakan /cancelmassrole untuk membatalkan proses kapan saja.")
                    try:
                        await status_msg.edit(embed=embed)
                    except Exception:
                        pass

                await asyncio.sleep(0.35)

            elapsed_total = int(time.time() - start_time)
            dur_str = str(timedelta(seconds=elapsed_total))
            embed = discord.Embed(
                title="🎉 Mass Give Role — Selesai!",
                color=0x57F287,
                timestamp=discord.utils.utcnow()
            )
            embed.description = (
                f"**Role:** {role.mention} (`{role.name}`)\n"
                f"**Target Member Manusia:** `{total}` member\n\n"
                f"{self._make_mass_role_progress_bar(total, total)}\n\n"
                f"✅ **Berhasil Diberikan:** `{success}` member\n"
                f"⏭️ **Dilewati:** `{skipped}` member\n"
                f"❌ **Gagal:** `{failed}` member\n"
                f"⏱️ **Total Waktu Pengerjaan:** `{dur_str}`"
            )
            embed.set_footer(text="Proses pembagian role massal selesai sepenuhnya.")
            try:
                await status_msg.edit(embed=embed)
            except Exception:
                pass
        except asyncio.CancelledError:
            embed = discord.Embed(
                title="🛑 Mass Give Role — Dibatalkan!",
                color=0xED4245,
                timestamp=discord.utils.utcnow()
            )
            embed.description = (
                f"**Role:** {role.mention} (`{role.name}`)\n"
                f"Proses pembagian role massal telah dibatalkan oleh Owner.\n\n"
                f"⏳ **Terakhir Diproses:** `{processed}/{total}`\n"
                f"✅ **Berhasil Diberikan:** `{success}`\n"
                f"❌ **Gagal/Dilewati:** `{failed + skipped}`\n"
                f"⏸️ **Sisa Dibatalkan:** `{total - processed}`"
            )
            embed.set_footer(text="Operasi mass role dihentikan.")
            try:
                await status_msg.edit(embed=embed)
            except Exception:
                pass
            raise
        finally:
            self.active_mass_role_tasks.pop(guild_id, None)

    @commands.hybrid_command(
        name="massgiverole",
        aliases=["massrole", "giveroleall"],
        description="Bagikan role ke seluruh anggota manusia di server secara aman tanpa lag (Khusus Bot Owner)"
    )
    @app_commands.describe(role="Role yang ingin dibagikan ke seluruh member manusia")
    async def massgiverole(self, ctx: commands.Context, role: discord.Role):
        if not ctx.guild:
            return await ctx.send("❌ Perintah ini hanya dapat dijalankan di dalam server.", ephemeral=True)

        if not await self.bot.is_owner(ctx.author):
            return await ctx.send("❌ Perintah ini khusus untuk **Bot Owner** demi keamanan server.", ephemeral=True)

        bot_member = ctx.guild.me or ctx.guild.get_member(self.bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_roles:
            return await ctx.send("❌ Bot tidak memiliki izin **Manage Roles** di server ini.", ephemeral=True)

        if role >= bot_member.top_role:
            return await ctx.send(f"❌ Posisi role {role.mention} berada di atas atau setara dengan role tertinggi bot. Naikkan role bot terlebih dahulu.", ephemeral=True)

        if role.managed:
            return await ctx.send(f"❌ Role {role.mention} adalah role terkelola (integrasi/bot/booster) dan tidak dapat diberikan secara manual.", ephemeral=True)

        guild_id = ctx.guild.id
        if guild_id in self.active_mass_role_tasks and not self.active_mass_role_tasks[guild_id].done():
            return await ctx.send("⚠️ Masih ada proses mass role yang sedang berjalan di server ini. Gunakan `/cancelmassrole` jika ingin membatalkannya.", ephemeral=True)

        await ctx.defer(ephemeral=False)

        init_embed = discord.Embed(
            title="🔍 Menyiapkan Mass Give Role...",
            description="Sedang memindai dan menyinkronkan daftar anggota server...",
            color=0x5865F2
        )
        status_msg = await ctx.send(embed=init_embed)

        try:
            if not ctx.guild.chunked:
                await ctx.guild.chunk()
        except Exception:
            pass

        target_members = [m for m in ctx.guild.members if not m.bot and role not in m.roles]
        total_targets = len(target_members)

        if total_targets == 0:
            done_embed = discord.Embed(
                title="ℹ️ Tidak Ada Target Member",
                description=f"Semua anggota manusia di server sudah memiliki role {role.mention} atau tidak ditemukan member manusia yang belum punya role tersebut.",
                color=0xFEE75C
            )
            return await status_msg.edit(embed=done_embed)

        est_time_sec = int(total_targets * 0.4)
        est_str = str(timedelta(seconds=est_time_sec))

        start_embed = discord.Embed(
            title="👑 Mass Give Role — Memulai Proses",
            color=0x5865F2,
            timestamp=discord.utils.utcnow()
        )
        start_embed.description = (
            f"**Role:** {role.mention} (`{role.name}`)\n"
            f"**Target Member Manusia:** `{total_targets}` member\n"
            f"*(Bot dan member yang sudah memiliki role otomatis dilewati)*\n\n"
            f"{self._make_mass_role_progress_bar(0, total_targets)}\n\n"
            f"⏳ **Status:** Memulai pembagian role secara bertahap...\n"
            f"⏱️ **Estimasi Durasi:** ± `{est_str}`"
        )
        start_embed.set_footer(text="Gunakan /cancelmassrole untuk membatalkan proses kapan saja.")
        await status_msg.edit(embed=start_embed)

        task = asyncio.create_task(self._run_mass_give_role(ctx, role, target_members, status_msg))
        self.active_mass_role_tasks[guild_id] = task

    @commands.hybrid_command(
        name="cancelmassrole",
        aliases=["stopmassrole"],
        description="Batalkan proses pembagian role massal yang sedang berjalan (Khusus Bot Owner)"
    )
    async def cancelmassrole(self, ctx: commands.Context):
        if not ctx.guild:
            return await ctx.send("❌ Perintah ini hanya dapat dijalankan di dalam server.", ephemeral=True)

        if not await self.bot.is_owner(ctx.author):
            return await ctx.send("❌ Perintah ini khusus untuk **Bot Owner**.", ephemeral=True)

        guild_id = ctx.guild.id
        task = self.active_mass_role_tasks.get(guild_id)
        if not task or task.done():
            return await ctx.send("ℹ️ Tidak ada proses mass role yang sedang berjalan di server ini.", ephemeral=True)

        task.cancel()
        return await ctx.send("🛑 Permintaan pembatalan proses mass role berhasil dikirim.", ephemeral=True)

    @commands.hybrid_command(name="ticket", aliases=["tiket", "setupticket"], description="Buka panel konfigurasi atau pasang panel tiket bantuan")
    @commands.has_permissions(manage_guild=True)
    async def ticket(self, ctx: commands.Context):
        view = TicketSetupView(self, ctx.guild, ctx.author)
        embed = self._create_embed(
            title="🎫 Pengaturan Sistem Tiket Bantuan Server",
            description=(
                "Atur sistem tiket bantuan server dengan 3 langkah mudah:\n\n"
                "1. **Pilih Kategori Kanal** tempat kanal tiket privat akan dibuat.\n"
                "2. **Pilih Role Staf / Support** yang dapat melihat dan menjawab tiket.\n"
                "3. **Pilih Kanal Target** dan klik **Pasang Panel Tiket**."
            ),
            color=0x2ECC71
        )
        await ctx.send(embed=embed, view=view, ephemeral=True)

    @commands.hybrid_command(name="announce", aliases=["pengumuman", "broadcast"], description="Kirim pengumuman langsung via modal (Mendukung Webhook, Polling & Voice Channel)")
    @app_commands.describe(channel_identifier="Tag channel, ID, atau nama channel (Teks / Voice)")
    @commands.has_permissions(manage_guild=True)
    async def announce(self, ctx, channel_identifier: str):
        target_channel = None

        if channel_identifier.startswith('<#') and channel_identifier.endswith('>'):
            try:
                channel_id = int(channel_identifier[2:-1])
                target_channel = ctx.guild.get_channel(channel_id) or self.bot.get_channel(channel_id)
            except ValueError:
                pass

        if not target_channel and channel_identifier.isdigit():
            try:
                channel_id = int(channel_identifier)
                target_channel = ctx.guild.get_channel(channel_id) or self.bot.get_channel(channel_id)
            except ValueError:
                pass

        if not target_channel:
            target_channel = discord.utils.get(ctx.guild.channels, name=channel_identifier.lower().replace('#', ''))

        valid_channel_types = (discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.Thread)
        if not target_channel or not isinstance(target_channel, valid_channel_types):
            await ctx.send(embed=self._create_embed(
                description=f"❌ Channel '{channel_identifier}' tidak ditemukan atau tidak mendukung pesan. Mohon gunakan mention channel (`#general` atau channel voice) atau ID channel yang benar.",
                color=self.color_error
            ))
            return

        view_instance = AnnounceButtonView(self.bot, self, ctx, target_channel)
        initial_msg = await ctx.send(embed=self._create_embed(
            title="🔔 Siap Membuat Pengumuman?",
            description=f"Anda akan membuat pengumuman di channel {target_channel.mention}.\nTekan tombol di bawah untuk mengaktifkan mention `@everyone`, Polling, dan membuka formulir untuk mengisi teks pengumuman langsung. Anda memiliki **60 detik**.",
            color=self.color_info),
            view=view_instance
        )
        view_instance.message = initial_msg
