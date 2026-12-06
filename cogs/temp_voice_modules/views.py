from .common import *


class RenameVCModal(discord.ui.Modal, title="Ganti Nama Ruangan"):
    new_name = discord.ui.TextInput(
        label="Nama Baru",
        placeholder="Masukkan nama ruangan baru...",
        min_length=2,
        max_length=100
    )
    def __init__(self, cog_instance):
        super().__init__()
        self.cog = cog_instance

    async def on_submit(self, interaction: discord.Interaction):
        if not self.cog.is_owner_vc_by_interaction(interaction):
            return await interaction.response.send_message("❌ Kamu bukan pemilik ruangan ini!", ephemeral=True)
        vc = interaction.user.voice.channel
        new_name_val = self.new_name.value.strip()
        try:
            await vc.edit(name=new_name_val, reason=f"Ganti nama ruangan oleh {interaction.user.display_name}")
            embed = discord.Embed(
                title="✏️ Nama Ruangan Diubah",
                description=f"Nama ruangan berhasil diubah menjadi **{new_name_val}**.",
                color=0x57F287
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Bot tidak memiliki izin untuk mengubah nama channel ini.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class CustomLimitModal(discord.ui.Modal, title="Atur Batas Kursi"):
    seat_limit = discord.ui.TextInput(
        label="Jumlah Kursi (0 = Tak Terbatas)",
        placeholder="Contoh: 0, 2, 4, 8...",
        min_length=1,
        max_length=2
    )

    def __init__(self, cog_instance):
        super().__init__()
        self.cog = cog_instance

    async def on_submit(self, interaction: discord.Interaction):
        if not self.cog.is_owner_vc_by_interaction(interaction):
            return await interaction.response.send_message("❌ Kamu bukan pemilik ruangan ini!", ephemeral=True)
        val_str = self.seat_limit.value.strip()
        if not val_str.isdigit():
            return await interaction.response.send_message("❌ Masukkan angka valid antara 0 sampai 99.", ephemeral=True)
        limit_val = int(val_str)
        if limit_val < 0 or limit_val > 99:
            return await interaction.response.send_message("❌ Batas kursi harus antara 0 hingga 99.", ephemeral=True)
        vc = interaction.user.voice.channel
        try:
            await vc.edit(user_limit=limit_val, reason=f"Atur batas kursi oleh {interaction.user.display_name}")
            txt = f"{limit_val} orang" if limit_val > 0 else "Tak Terbatas (Bebas)"
            embed = discord.Embed(
                title="👥 Batas Kursi Diperbarui",
                description=f"Kapasitas ruangan sekarang: **{txt}**.",
                color=0x57F287
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class LimitPresetSelect(discord.ui.Select):
    def __init__(self, cog_instance):
        options = [
            discord.SelectOption(label="Bebas (Tanpa Batas)", value="0", emoji="🌐", description="Siapa saja boleh masuk tanpa batasan kursi"),
            discord.SelectOption(label="Duet (2 Orang)", value="2", emoji="👥", description="Cocok untuk ngobrol berdua / privat"),
            discord.SelectOption(label="Trio (3 Orang)", value="3", emoji="🥉", description="Cocok untuk mabar tim 3 orang"),
            discord.SelectOption(label="Squad (4 Orang)", value="4", emoji="🎮", description="Standar tim game 4 orang"),
            discord.SelectOption(label="Party (8 Orang)", value="8", emoji="🎉", description="Kapasitas ruang pesta / nobar"),
            discord.SelectOption(label="Rombongan (15 Orang)", value="15", emoji="🚌", description="Ruangan diskusi besar"),
            discord.SelectOption(label="Kustom (Ketik Angka)", value="custom", emoji="🔢", description="Ketik jumlah kursi bebas 0-99")
        ]
        super().__init__(placeholder="Pilih kapasitas kursi ruangan...", options=options, min_values=1, max_values=1)
        self.cog = cog_instance

    async def callback(self, interaction: discord.Interaction):
        if not self.cog.is_owner_vc_by_interaction(interaction):
            return await interaction.response.send_message("❌ Kamu bukan pemilik ruangan ini!", ephemeral=True)
        chosen = self.values[0]
        if chosen == "custom":
            return await interaction.response.send_modal(CustomLimitModal(self.cog))
        limit_val = int(chosen)
        vc = interaction.user.voice.channel
        try:
            await vc.edit(user_limit=limit_val, reason=f"Preset kursi oleh {interaction.user.display_name}")
            txt = f"{limit_val} orang" if limit_val > 0 else "Tak Terbatas (Bebas)"
            embed = discord.Embed(
                title="👥 Batas Kursi Diperbarui",
                description=f"Kapasitas ruangan berhasil diatur ke **{txt}**.",
                color=0x57F287
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class FriendSelect(discord.ui.UserSelect):
    def __init__(self, cog_instance):
        super().__init__(
            placeholder="Pilih teman yang ingin diberi izin masuk & bicara...",
            min_values=1,
            max_values=10
        )
        self.cog = cog_instance

    async def callback(self, interaction: discord.Interaction):
        if not self.cog.is_owner_vc_by_interaction(interaction):
            return await interaction.response.send_message("❌ Kamu bukan pemilik ruangan ini!", ephemeral=True)
        vc = interaction.user.voice.channel
        invited_mentions = []
        invite_url = None
        try:
            invite_obj = await vc.create_invite(max_age=3600, max_uses=10, unique=True, reason=f"Undangan teman oleh {interaction.user.display_name}")
            invite_url = invite_obj.url
        except Exception:
            invite_url = None

        for user_obj in self.values:
            member = interaction.guild.get_member(user_obj.id) or user_obj
            try:
                await vc.set_permissions(member, connect=True, speak=True, view_channel=True, reason=f"Izin khusus teman oleh {interaction.user.display_name}")
                invited_mentions.append(member.mention)
                if invite_url and hasattr(member, 'send'):
                    try:
                        dm_embed = discord.Embed(
                            title="👋 Undangan Ruangan Suara",
                            description=(
                                f"Kamu telah diberi akses khusus oleh **{interaction.user.display_name}** "
                                f"untuk masuk dan berbicara di ruang pribadinya (**{vc.name}**)!\n\n"
                                f"🔗 **Klik tautan ini untuk langsung bergabung:**\n{invite_url}"
                            ),
                            color=0x5865F2
                        )
                        await member.send(embed=dm_embed)
                    except Exception:
                        pass
            except Exception:
                pass

        if invited_mentions:
            names_str = ", ".join(invited_mentions)
            embed = discord.Embed(
                title="✅ Akses Teman Diberikan",
                description=(
                    f"Akses masuk dan izin berbicara berhasil diberikan kepada: {names_str}\n\n"
                    f"*(Mereka sekarang bisa masuk dan berbicara bebas meskipun ruangan sedang digembok)*"
                ),
                color=0x57F287
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message("❌ Gagal memberikan izin ke user yang dipilih.", ephemeral=True)

class KickSelect(discord.ui.Select):
    def __init__(self, members_to_kick):
        options = []
        for m in members_to_kick:
            options.append(discord.SelectOption(label=m.display_name, value=str(m.id), emoji="👢"))
        super().__init__(placeholder="Pilih anggota yang ingin dikeluarkan...", options=options, min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        vc = interaction.user.voice.channel if interaction.user.voice else None
        if not vc:
            return await interaction.response.send_message("❌ Kamu tidak berada di dalam voice channel.", ephemeral=True)
        target_id = int(self.values[0])
        target_member = vc.guild.get_member(target_id)
        if target_member and target_member in vc.members:
            try:
                await target_member.move_to(None, reason=f"Dikeluarkan oleh pemilik ruangan {interaction.user.display_name}")
                await interaction.response.send_message(f"👢 **{target_member.display_name}** telah dikeluarkan dari ruangan.", ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(f"❌ Gagal mengeluarkan member: {e}", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Anggota tersebut sudah tidak ada di dalam ruangan.", ephemeral=True)

class KnockDecisionView(discord.ui.View):
    def __init__(self, cog_instance, guest_id: int, vc_id: int):
        super().__init__(timeout=300)
        self.cog = cog_instance
        self.guest_id = guest_id
        self.vc_id = vc_id

    @discord.ui.button(label="Izinkan & Buka Pintu", emoji="✅", style=discord.ButtonStyle.success)
    async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel_info = self.cog.active_temp_channels.get(str(self.vc_id))
        if not channel_info or channel_info.get("owner_id") != str(interaction.user.id):
            return await interaction.response.send_message("❌ Hanya pemilik ruangan yang dapat memutuskan izin masuk.", ephemeral=True)

        guild = interaction.guild
        vc = guild.get_channel(self.vc_id)
        if not vc:
            return await interaction.response.send_message("❌ Ruangan sudah tidak ada.", ephemeral=True)

        guest = guild.get_member(self.guest_id)
        if not guest:
            return await interaction.response.send_message("❌ Tamu yang mengetuk sudah tidak ditemukan di server.", ephemeral=True)

        try:
            await vc.set_permissions(guest, connect=True, speak=True, view_channel=True, reason=f"Ketuk pintu disetujui oleh {interaction.user.display_name}")
            moved_in = False
            if guest.voice and guest.voice.channel:
                try:
                    await guest.move_to(vc)
                    moved_in = True
                except Exception:
                    moved_in = False

            try:
                invite_obj = await vc.create_invite(max_age=3600, max_uses=1, unique=True)
                join_text = f"\n🔗 Klik untuk langsung masuk: {invite_obj.url}" if not moved_in else "\n*(Kamu telah dipindahkan langsung ke dalam ruangan)*"
                await guest.send(f"🚪 Pemilik ruangan **{vc.name}** telah menerima permintaan masukmu! Kamu sekarang memiliki akses masuk dan hak berbicara.{join_text}")
            except Exception:
                pass

            for item in self.children:
                item.disabled = True

            embed = discord.Embed(
                title="✅ Tamu Diterima Masuk",
                description=f"{guest.mention} telah diizinkan masuk dan diberi hak berbicara di ruangan ini.",
                color=0x57F287
            )
            await interaction.response.edit_message(embed=embed, view=self)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan saat memproses izin: {e}", ephemeral=True)

    @discord.ui.button(label="Tolak", emoji="❌", style=discord.ButtonStyle.danger)
    async def reject_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel_info = self.cog.active_temp_channels.get(str(self.vc_id))
        if not channel_info or channel_info.get("owner_id") != str(interaction.user.id):
            return await interaction.response.send_message("❌ Hanya pemilik ruangan yang dapat memutuskan izin masuk.", ephemeral=True)

        guest = interaction.guild.get_member(self.guest_id)
        if guest:
            try:
                await guest.send(f"🚪 Maaf, pemilik ruangan suara belum dapat menerima permintaan masukmu saat ini.")
            except Exception:
                pass

        for item in self.children:
            item.disabled = True

        embed = discord.Embed(
            title="🛑 Tamu Ditolak",
            description=f"Permintaan masuk dari <@{self.guest_id}> telah ditolak.",
            color=0xED4245
        )
        await interaction.response.edit_message(embed=embed, view=self)

class VCControlView(discord.ui.View):
    def __init__(self, cog_instance):
        super().__init__(timeout=None)
        self.cog = cog_instance
        self.load_donation_buttons()

    def load_donation_buttons(self):
        try:
            donation_file_path = 'data/donation_buttons.json'
            if os.path.exists(donation_file_path):
                with open(donation_file_path, 'r', encoding='utf-8') as f:
                    donation_data = json.load(f)
                    for button_data in donation_data:
                        self.add_item(discord.ui.Button(
                            label=button_data['label'],
                            style=discord.ButtonStyle.url,
                            url=button_data['url'],
                            row=2
                        ))
        except Exception:
            pass

    async def _check_owner(self, interaction: discord.Interaction):
        if not self.cog.is_owner_vc_by_interaction(interaction):
            await interaction.response.send_message("❌ Kamu bukan pemilik ruangan ini!", ephemeral=True)
            return False
        return True

    @discord.ui.button(emoji="🔒", label="Kunci / Buka Gembok", style=discord.ButtonStyle.secondary, custom_id="vc:toggle_lock", row=0)
    async def toggle_lock_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        vc = interaction.user.voice.channel
        everyone_role = interaction.guild.default_role
        current_ov = vc.overwrites_for(everyone_role)
        is_currently_locked = current_ov.connect is False

        try:
            if is_currently_locked:
                current_ov.connect = True
                current_ov.speak = True
                await vc.set_permissions(everyone_role, overwrite=current_ov, reason=f"Gembok dibuka oleh {interaction.user.display_name}")
                embed = discord.Embed(
                    title="🔓 Gembok Ruangan Dibuka",
                    description="Pintu ruangan sekarang **TERBUKA UMUM**. Siapa saja dapat bergabung dan berbicara.",
                    color=0x57F287
                )
            else:
                current_ov.connect = False
                current_ov.speak = True
                await vc.set_permissions(everyone_role, overwrite=current_ov, reason=f"Ruangan digembok oleh {interaction.user.display_name}")
                embed = discord.Embed(
                    title="🔒 Ruangan Digembok",
                    description=(
                        "Pintu ruangan sekarang **TERKUNCI**.\n"
                        "Orang luar tidak dapat masuk kecuali kamu beri akses lewat tombol **Beri Akses Teman** "
                        "atau kamu setujui ketukan pintunya."
                    ),
                    color=0xED4245
                )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Bot tidak memiliki izin untuk mengubah perizinan channel ini.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    @discord.ui.button(emoji="👥", label="Batas Kursi", style=discord.ButtonStyle.secondary, custom_id="vc:set_limit", row=0)
    async def set_limit_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        sub_view = discord.ui.View(timeout=120)
        sub_view.add_item(LimitPresetSelect(self.cog))
        embed = discord.Embed(
            title="👥 Pengaturan Batas Kursi",
            description="Pilih kapasitas maksimal jumlah anggota yang diizinkan masuk ke ruangan suaramu:",
            color=0x5865F2
        )
        await interaction.response.send_message(embed=embed, view=sub_view, ephemeral=True)

    @discord.ui.button(emoji="✏️", label="Ganti Nama", style=discord.ButtonStyle.secondary, custom_id="vc:rename", row=0)
    async def rename_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        await interaction.response.send_modal(RenameVCModal(self.cog))

    @discord.ui.button(emoji="🛑", label="Tutup Ruangan", style=discord.ButtonStyle.danger, custom_id="vc:delete", row=0)
    async def delete_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        vc = interaction.user.voice.channel
        vc_id_str = str(vc.id)
        if vc_id_str in self.cog.active_temp_channels:
            del self.cog.active_temp_channels[vc_id_str]
            save_temp_channels(self.cog.active_temp_channels)
        try:
            await interaction.response.send_message("🛑 Ruangan telah dibongkar dan ditutup.", ephemeral=True)
            await vc.delete(reason=f"Ruangan dihapus oleh pemilik {interaction.user.display_name}")
        except discord.NotFound:
            await interaction.response.send_message("❌ Ruangan ini sudah terhapus.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("❌ Bot tidak memiliki izin untuk menghapus ruangan ini.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    @discord.ui.button(emoji="➕", label="Beri Akses Teman", style=discord.ButtonStyle.primary, custom_id="vc:grant_friend", row=1)
    async def grant_friend_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        sub_view = discord.ui.View(timeout=120)
        sub_view.add_item(FriendSelect(self.cog))
        embed = discord.Embed(
            title="➕ Beri Akses Masuk & Bicara Teman",
            description=(
                "Pilih satu atau beberapa teman dari daftar di bawah.\n"
                "Teman yang dipilih akan **otomatis dibuka gemboknya** (diberi izin Connect, Speak, dan View), "
                "serta bot akan mengirimkan tautan undangan langsung ke DM mereka."
            ),
            color=0x5865F2
        )
        await interaction.response.send_message(embed=embed, view=sub_view, ephemeral=True)

    @discord.ui.button(emoji="🚪", label="Ketuk Pintu", style=discord.ButtonStyle.secondary, custom_id="vc:knock_action", row=1)
    async def knock_action_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.user.voice.channel if interaction.user.voice else None
        if vc and self.cog.is_owner_vc_by_interaction(interaction):
            embed = discord.Embed(
                title="🚪 Panduan Fitur Ketuk Pintu",
                description=(
                    "Fitur **Ketuk Pintu** memungkinkan teman di luar ruangan untuk meminta izin masuk saat ruanganmu sedang terkunci.\n\n"
                    "Saat ada yang mengetuk pintu, bot akan mengirim notifikasi tombol **[Izinkan & Buka Pintu]** atau **[Tolak]** langsung di sini."
                ),
                color=0x5865F2
            )
            return await interaction.response.send_message(embed=embed, ephemeral=True)

        if not vc:
            return await interaction.response.send_message("❌ Kamu harus terhubung ke voice channel untuk mengetuk pintu ruangan lain.", ephemeral=True)

        await interaction.response.send_message("ℹ️ Gunakan perintah `/knock` untuk mengetuk pintu ruangan yang terkunci.", ephemeral=True)

    @discord.ui.button(emoji="👻", label="Mode Siluman", style=discord.ButtonStyle.secondary, custom_id="vc:toggle_ghost", row=1)
    async def toggle_ghost_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        vc = interaction.user.voice.channel
        everyone_role = interaction.guild.default_role
        current_perm = vc.overwrites_for(everyone_role).view_channel
        try:
            if current_perm is True or current_perm is None:
                await vc.set_permissions(everyone_role, view_channel=False)
                await interaction.response.send_message("👻 **Mode Siluman Aktif!** Ruangan ini sekarang tersembunyi dari daftar sidebar member biasa.", ephemeral=True)
            else:
                await vc.set_permissions(everyone_role, view_channel=True)
                await interaction.response.send_message("👀 **Mode Siluman Dimatikan!** Ruangan sekarang terlihat di sidebar umum.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    @discord.ui.button(emoji="👢", label="Usir Member", style=discord.ButtonStyle.secondary, custom_id="vc:kick", row=1)
    async def kick_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_owner(interaction): return
        vc = interaction.user.voice.channel
        others = [m for m in vc.members if m.id != interaction.user.id and not m.bot]
        if not others:
            return await interaction.response.send_message("❌ Tidak ada orang lain di dalam ruanganmu untuk dikeluarkan.", ephemeral=True)
        sub_view = discord.ui.View(timeout=120)
        sub_view.add_item(KickSelect(others))
        await interaction.response.send_message("Pilih anggota yang ingin dikeluarkan:", view=sub_view, ephemeral=True)

    @discord.ui.button(emoji="👑", label="Klaim Pemilik", style=discord.ButtonStyle.secondary, custom_id="vc:claim", row=1)
    async def claim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = interaction.user.voice.channel if interaction.user.voice else None
        if not vc:
            return await interaction.response.send_message("❌ Kamu harus berada di dalam ruangan suara untuk mengklaimnya.", ephemeral=True)

        vc_id_str = str(vc.id)
        if vc_id_str not in self.cog.active_temp_channels:
            return await interaction.response.send_message("❌ Ini bukan ruangan sementara yang terdaftar.", ephemeral=True)

        current_owner_id = int(self.cog.active_temp_channels[vc_id_str].get("owner_id", 0))
        if current_owner_id == interaction.user.id:
            return await interaction.response.send_message("✅ Kamu sudah menjadi pemilik sah ruangan ini!", ephemeral=True)

        current_owner_in_vc = any(member.id == current_owner_id for member in vc.members)
        if current_owner_in_vc:
            return await interaction.response.send_message("❌ Pemilik ruangan masih ada di dalam! Kamu tidak bisa merebut kepemilikan.", ephemeral=True)

        self.cog.active_temp_channels[vc_id_str]["owner_id"] = str(interaction.user.id)
        save_temp_channels(self.cog.active_temp_channels)
        try:
            await vc.set_permissions(
                interaction.user,
                connect=True, speak=True, send_messages=True, view_channel=True,
                manage_channels=True, manage_roles=True,
                mute_members=True, deafen_members=True, move_members=True
            )
        except Exception:
            pass
        await interaction.response.send_message("👑 **Berhasil!** Kamu sekarang adalah pemilik ruangan ini.", ephemeral=True)
