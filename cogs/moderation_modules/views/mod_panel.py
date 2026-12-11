from ..common import *


class ModeratorActionView(discord.ui.View):
    def __init__(self, cog_instance, member: discord.Member, message: discord.Message, timeout_status: bool = False):
        super().__init__(timeout=180)
        self.cog = cog_instance
        self.member = member
        self.message = message
        self.timeout_status = timeout_status
        self._add_buttons()

    def _add_buttons(self):
        if self.member.is_timed_out():
            self.remove_timeout_button = discord.ui.Button(
                label="Remove Timeout",
                style=discord.ButtonStyle.success,
                emoji="✅",
            )
            self.remove_timeout_button.callback = self.remove_timeout_callback
            self.add_item(self.remove_timeout_button)

        self.timeout_button = discord.ui.Button(
            label="Timeout (1 Jam)",
            style=discord.ButtonStyle.green,
            emoji="⏳",
            disabled=self.timeout_status
        )
        self.timeout_button.callback = self.timeout_callback
        self.add_item(self.timeout_button)

        self.ban_button = discord.ui.Button(
            label="Ban",
            style=discord.ButtonStyle.red,
            emoji="🔨"
        )
        self.ban_button.callback = self.ban_callback
        self.add_item(self.ban_button)

        self.kick_button = discord.ui.Button(
            label="Kick",
            style=discord.ButtonStyle.secondary,
            emoji="👢"
        )
        self.kick_button.callback = self.kick_callback
        self.add_item(self.kick_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.guild_permissions.kick_members or interaction.user.guild_permissions.ban_members

    async def remove_timeout_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.followup.send("❌ Anda tidak memiliki izin untuk mencabut timeout.", ephemeral=True)

        try:
            await self.member.timeout(None, reason=f"Timeout removed by moderator {interaction.user.display_name} via report.")
            await interaction.followup.send(f"✅ Timeout untuk anggota {self.member.mention} berhasil dicabut.", ephemeral=True)
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
        except discord.Forbidden:
            await interaction.followup.send("❌ Bot tidak memiliki izin untuk mencabut timeout pada anggota ini.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    async def timeout_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.followup.send("❌ Anda tidak memiliki izin untuk melakukan timeout.", ephemeral=True)

        duration = timedelta(hours=1)
        reason = f"Timeout by moderator {interaction.user.display_name} via report for a rule violation (link filter)."
        try:
            await self.member.timeout(duration, reason=reason)
            if hasattr(self.cog, "increment_timeout_counter"):
                await self.cog.increment_timeout_counter()
            await interaction.followup.send(f"✅ Anggota {self.member.mention} berhasil di-timeout lagi selama 1 jam.", ephemeral=True)
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
        except discord.Forbidden:
            await interaction.followup.send("❌ Bot tidak memiliki izin untuk melakukan timeout pada anggota ini.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    async def ban_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not interaction.user.guild_permissions.ban_members:
            return await interaction.followup.send("❌ Anda tidak memiliki izin untuk melakukan ban.", ephemeral=True)

        reason = f"Banned by moderator {interaction.user.display_name} via report for a rule violation (link filter)."
        try:
            await self.member.ban(reason=reason)
            await interaction.followup.send(f"✅ Anggota {self.member.mention} berhasil di-ban.", ephemeral=True)
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
        except discord.Forbidden:
            await interaction.followup.send("❌ Bot tidak memiliki izin untuk melakukan ban pada anggota ini.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    async def kick_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not interaction.user.guild_permissions.kick_members:
            return await interaction.followup.send("❌ Anda tidak memiliki izin untuk melakukan kick.", ephemeral=True)

        reason = f"Kicked by moderator {interaction.user.display_name} via report for a rule violation (link filter)."
        try:
            await self.member.kick(reason=reason)
            await interaction.followup.send(f"✅ Anggota {self.member.mention} berhasil di-kick.", ephemeral=True)
            for item in self.children:
                item.disabled = True
            await interaction.message.edit(view=self)
        except discord.Forbidden:
            await interaction.followup.send("❌ Bot tidak memiliki izin untuk melakukan kick pada anggota ini.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class ModPanelModal(discord.ui.Modal):
    def __init__(self, cog_instance, title):
        super().__init__(title=title)
        self.cog = cog_instance

class WarnModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Peringatkan Pengguna")
        self.user_id = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.reason = discord.ui.TextInput(
            label="Alasan Peringatan",
            placeholder="Contoh: Spam link di channel #general",
            style=discord.TextStyle.paragraph,
            required=True
        )
        self.add_item(self.user_id)
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            member_id_or_name = self.user_id.value.strip()
            reason = self.reason.value.strip()
            member = await self.cog.fetch_member_from_id_or_name(interaction.guild, member_id_or_name)

            if member is None:
                return await interaction.followup.send("❌ Pengguna tidak ditemukan.", ephemeral=True)

            warnings_list = self.cog.warnings.get(str(member.guild.id), {}).get(str(member.id), [])
            warning_count = len(warnings_list)

            await self.cog.warn_from_modal(interaction, member, reason)

            if warning_count > 0:
                 await interaction.followup.send(f"✅ {member.display_name} telah diberi peringatan. Total peringatan: **{warning_count + 1}**.", ephemeral=True)
            else:
                await interaction.followup.send(f"✅ {member.display_name} telah diberi peringatan. Ini adalah peringatan pertama mereka.", ephemeral=True)

        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class TimeoutModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Beri Timeout Pengguna")
        self.user_id = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.duration = discord.ui.TextInput(
            label="Durasi (misal: 10m, 1h, 2d)",
            placeholder="Contoh: 30m (30 menit)",
            required=True
        )
        self.reason = discord.ui.TextInput(
            label="Alasan Timeout",
            placeholder="Contoh: Pelanggaran peraturan",
            required=False,
            style=discord.TextStyle.paragraph
        )
        self.add_item(self.user_id)
        self.add_item(self.duration)
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            member_id_or_name = self.user_id.value.strip()
            duration = self.duration.value.strip()
            reason = self.reason.value.strip() or "No reason provided."

            member = await self.cog.fetch_member_from_id_or_name(interaction.guild, member_id_or_name)

            if member is None:
                return await interaction.followup.send("❌ Pengguna tidak ditemukan.", ephemeral=True)

            await self.cog.timeout_from_modal(interaction, member, duration, reason)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class KickModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Tendang Pengguna")
        self.user_id = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.reason = discord.ui.TextInput(
            label="Alasan Kick",
            placeholder="Contoh: Melanggar peraturan berulang kali",
            required=False,
            style=discord.TextStyle.paragraph
        )
        self.add_item(self.user_id)
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            member_id_or_name = self.user_id.value.strip()
            reason = self.reason.value.strip() or "No reason provided."

            member = await self.cog.fetch_member_from_id_or_name(interaction.guild, member_id_or_name)

            if member is None:
                return await interaction.followup.send("❌ Pengguna tidak ditemukan.", ephemeral=True)

            await self.cog.kick_from_modal(interaction, member, reason)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class BanModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Blokir Pengguna")
        self.user_id = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.reason = discord.ui.TextInput(
            label="Alasan Ban",
            placeholder="Contoh: Pelanggaran berat",
            required=False,
            style=discord.TextStyle.paragraph
        )
        self.add_item(self.user_id)
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            member_id_or_name = self.user_id.value.strip()
            reason = self.reason.value.strip() or "No reason provided."

            member = await self.cog.fetch_member_from_id_or_name(interaction.guild, member_id_or_name)

            if member is None:
                return await interaction.followup.send("❌ Pengguna tidak ditemukan.", ephemeral=True)

            await self.cog.ban_from_modal(interaction, member, reason)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class ClearModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Hapus Pesan")
        self.amount = discord.ui.TextInput(
            label="Jumlah Pesan (1-100)",
            placeholder="Contoh: 10",
            required=True
        )
        self.channel_id = discord.ui.TextInput(
            label="Channel ID (Opsional)",
            placeholder="ID channel target (kosongkan untuk channel ini)",
            required=False
        )
        self.add_item(self.amount)
        self.add_item(self.channel_id)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            amount = int(self.amount.value.strip())
            if amount <= 0 or amount > 100:
                return await interaction.followup.send("❌ Jumlah harus antara 1 dan 100.", ephemeral=True)

            channel_id_str = self.channel_id.value.strip()
            target_channel = interaction.channel
            if channel_id_str:
                target_channel = interaction.guild.get_channel(int(channel_id_str))
                if not target_channel or not hasattr(target_channel, 'purge'):
                    return await interaction.followup.send("❌ Channel ID tidak valid atau tidak mendukung fitur hapus pesan.", ephemeral=True)

            if not hasattr(target_channel, 'purge'):
                return await interaction.followup.send("❌ Channel ini tidak mendukung fitur hapus pesan.", ephemeral=True)

            deleted = await target_channel.purge(limit=amount)

            await self.cog.clear_from_modal(interaction, target_channel, len(deleted))
        except ValueError:
            await interaction.followup.send("❌ Masukkan angka yang valid.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class UnbanModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Cabut Ban Pengguna")
        self.user_identifier = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.reason = discord.ui.TextInput(
            label="Alasan Pencabutan Ban",
            placeholder="Contoh: Kesalahan administrasi",
            required=False,
            style=discord.TextStyle.paragraph
        )
        self.add_item(self.user_identifier)
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            user_identifier = self.user_identifier.value.strip()
            reason = self.reason.value.strip() or "No reason provided."

            user_to_unban = None
            try:
                user_id = int(user_identifier)
                temp_user = await self.cog.bot.fetch_user(user_id)
                user_to_unban = temp_user
            except ValueError:
                for entry in [entry async for entry in interaction.guild.bans()]:
                    if str(entry.user).lower() == user_identifier.lower():
                        user_to_unban = entry.user
                        break
            except discord.NotFound:
                pass

            if user_to_unban is None:
                return await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ User `{user_identifier}` not found in ban list or invalid ID/Name#Tag.", color=self.cog.color_error), ephemeral=True)

            await self.cog.unban_from_modal(interaction, user_to_unban, reason)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class UnwarnModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Cabut Peringatan Pengguna")
        self.user_id = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.warning_index = discord.ui.TextInput(
            label="Nomor Peringatan",
            placeholder="Contoh: 1 (Gunakan !warnings untuk melihat nomor)",
            required=True
        )
        self.reason = discord.ui.TextInput(
            label="Alasan Pencabutan Peringatan",
            placeholder="Contoh: Kesalahan administrasi",
            required=False,
            style=discord.TextStyle.paragraph
        )
        self.add_item(self.user_id)
        self.add_item(self.warning_index)
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            member_id_or_name = self.user_id.value.strip()
            warning_index = int(self.warning_index.value.strip())
            reason = self.reason.value.strip() or "Admin error."

            member = await self.cog.fetch_member_from_id_or_name(interaction.guild, member_id_or_name)

            if member is None:
                return await interaction.followup.send("❌ Pengguna tidak ditemukan.", ephemeral=True)

            await self.cog.unwarn_from_modal(interaction, member, warning_index, reason)
        except ValueError:
            await interaction.followup.send("❌ Nomor peringatan harus berupa angka.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class RemoveTimeoutModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Cabut Timeout Pengguna")
        self.user_id = discord.ui.TextInput(
            label="ID atau username#tag",
            placeholder="Contoh: 123456789012345678 atau John#1234",
            required=True
        )
        self.add_item(self.user_id)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            member_id_or_name = self.user_id.value.strip()
            member = await self.cog.fetch_member_from_id_or_name(interaction.guild, member_id_or_name)

            if member is None:
                return await interaction.followup.send("❌ Pengguna tidak ditemukan.", ephemeral=True)

            await self.cog.remove_timeout_from_modal(interaction, member)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class LockModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Kunci Channel")
        self.channel_id = discord.ui.TextInput(
            label="Channel ID (Opsional)",
            placeholder="ID channel target (kosongkan untuk channel ini)",
            required=False
        )
        self.add_item(self.channel_id)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            channel_id_str = self.channel_id.value.strip()
            target_channel = interaction.channel
            if channel_id_str:
                target_channel = interaction.guild.get_channel(int(channel_id_str))
                if not target_channel or not isinstance(target_channel, discord.TextChannel):
                    return await interaction.followup.send("❌ Channel ID tidak valid.", ephemeral=True)

            current_perms = target_channel.permissions_for(interaction.guild.default_role)
            if not current_perms.send_messages is False:
                await target_channel.set_permissions(interaction.guild.default_role, send_messages=False)
                await interaction.followup.send(embed=self.cog._create_embed(description=f"🔒 Channel {target_channel.mention} telah dikunci.", color=self.cog.color_success), ephemeral=True)
                await self.cog.log_action(interaction.guild, "🔒 Channel Locked", {"Channel": target_channel.mention, "Moderator": interaction.user.mention}, self.cog.color_warning)
            else:
                await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Channel {target_channel.mention} sudah terkunci.", color=self.cog.color_error), ephemeral=True)

        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class UnlockModal(ModPanelModal):
    def __init__(self, cog_instance):
        super().__init__(cog_instance, title="Buka Kunci Channel")
        self.channel_id = discord.ui.TextInput(
            label="Channel ID (Opsional)",
            placeholder="ID channel target (kosongkan untuk channel ini)",
            required=False
        )
        self.add_item(self.channel_id)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            channel_id_str = self.channel_id.value.strip()
            target_channel = interaction.channel
            if channel_id_str:
                target_channel = interaction.guild.get_channel(int(channel_id_str))
                if not target_channel or not isinstance(target_channel, discord.TextChannel):
                    return await interaction.followup.send("❌ Channel ID tidak valid.", ephemeral=True)

            current_perms = target_channel.permissions_for(interaction.guild.default_role)
            if not current_perms.send_messages is True:
                await target_channel.set_permissions(interaction.guild.default_role, send_messages=None)
                await interaction.followup.send(embed=self.cog._create_embed(description=f"🔓 Channel {target_channel.mention} telah dibuka kuncinya.", color=self.cog.color_success), ephemeral=True)
                await self.cog.log_action(interaction.guild, "🔓 Channel Unlocked", {"Channel": target_channel.mention, "Moderator": interaction.user.mention}, self.cog.color_success)
            else:
                await interaction.followup.send(embed=self.cog._create_embed(description=f"❌ Channel {target_channel.mention} sudah tidak terkunci.", color=self.cog.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

class RealtimeModPanelView(discord.ui.View):
    def __init__(self, cog_instance):
        super().__init__(timeout=None)
        self.cog = cog_instance
        self.add_buttons()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild:
            await interaction.response.send_message("❌ Panel ini hanya dapat digunakan di dalam server.", ephemeral=True)
            return False

        custom_id = (getattr(interaction, "data", None) or {}).get("custom_id", "")
        if custom_id == "modpanel_toggle_status":
            if not self.cog._check_bot_owner(interaction.user):
                await interaction.response.send_message("❌ Hanya **Owner Bot** yang dapat mengubah status Online/Offline bot.", ephemeral=True)
                return False
            return True

        perms = getattr(interaction.user, "guild_permissions", None)
        is_owner = bool(interaction.guild and interaction.user.id == interaction.guild.owner_id)
        is_staff = perms and (
            perms.administrator
            or perms.manage_guild
            or perms.kick_members
            or perms.ban_members
            or perms.moderate_members
            or perms.manage_messages
            or perms.manage_channels
        )

        if not (is_owner or is_staff):
            await interaction.response.send_message("❌ Anda harus memiliki izin staf/moderator untuk menggunakan tombol moderasi ini.", ephemeral=True)
            return False
        return True

    def add_buttons(self):
        warn_button = discord.ui.Button(label="Warn", style=discord.ButtonStyle.secondary, emoji="⚠️", row=0, custom_id="modpanel_warn")
        warn_button.callback = self.warn_user_callback
        self.add_item(warn_button)

        timeout_button = discord.ui.Button(label="Timeout", style=discord.ButtonStyle.primary, emoji="⏳", row=0, custom_id="modpanel_timeout")
        timeout_button.callback = self.timeout_user_callback
        self.add_item(timeout_button)

        kick_button = discord.ui.Button(label="Kick", style=discord.ButtonStyle.danger, emoji="👢", row=0, custom_id="modpanel_kick")
        kick_button.callback = self.kick_user_callback
        self.add_item(kick_button)

        ban_button = discord.ui.Button(label="Ban", style=discord.ButtonStyle.danger, emoji="🔨", row=0, custom_id="modpanel_ban")
        ban_button.callback = self.ban_user_callback
        self.add_item(ban_button)

        unwarn_button = discord.ui.Button(label="Unwarn", style=discord.ButtonStyle.success, emoji="🛡️", row=1, custom_id="modpanel_unwarn")
        unwarn_button.callback = self.unwarn_user_callback
        self.add_item(unwarn_button)

        remove_timeout_button = discord.ui.Button(label="Untimeout", style=discord.ButtonStyle.success, emoji="⏱️", row=1, custom_id="modpanel_untimeout")
        remove_timeout_button.callback = self.remove_timeout_callback
        self.add_item(remove_timeout_button)

        unban_button = discord.ui.Button(label="Unban", style=discord.ButtonStyle.success, emoji="🤝", row=1, custom_id="modpanel_unban")
        unban_button.callback = self.unban_user_callback
        self.add_item(unban_button)

        clear_button = discord.ui.Button(label="Clear Chat", style=discord.ButtonStyle.danger, emoji="🧹", row=2, custom_id="modpanel_clear")
        clear_button.callback = self.clear_messages_callback
        self.add_item(clear_button)

        self.lock_button = discord.ui.Button(label="Lock", style=discord.ButtonStyle.danger, emoji="🔒", row=2, custom_id="modpanel_lock")
        self.lock_button.callback = self.lock_channel_callback
        self.add_item(self.lock_button)

        self.unlock_button = discord.ui.Button(label="Unlock", style=discord.ButtonStyle.success, emoji="🔓", row=2, custom_id="modpanel_unlock")
        self.unlock_button.callback = self.unlock_channel_callback
        self.add_item(self.unlock_button)

        is_off = getattr(self.cog, "_is_panel_bot_offline", lambda: False)()
        self.status_button = discord.ui.Button(
            label="Bot Offline (Set Online)" if is_off else "Bot Online (Set Offline)",
            style=discord.ButtonStyle.danger if is_off else discord.ButtonStyle.success,
            emoji="🔴" if is_off else "🟢",
            row=3,
            custom_id="modpanel_toggle_status",
        )
        self.status_button.callback = self.toggle_status_callback
        self.add_item(self.status_button)

    async def toggle_status_callback(self, interaction: discord.Interaction):
        await self.cog._handle_toggle_status_interaction(interaction)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        await interaction.response.send_message(f"❌ Terjadi kesalahan: {error}", ephemeral=True)

    async def warn_user_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.kick_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Kick Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "WarnModal", WarnModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def timeout_user_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Moderate Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "TimeoutModal", TimeoutModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def kick_user_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.kick_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Kick Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "KickModal", KickModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def ban_user_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.ban_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Ban Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "BanModal", BanModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def unban_user_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.ban_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Ban Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "UnbanModal", UnbanModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def unwarn_user_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.kick_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Kick Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "UnwarnModal", UnwarnModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def remove_timeout_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.moderate_members:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Moderate Members`.", ephemeral=True)
        modal_cls = getattr(self.cog, "RemoveTimeoutModal", RemoveTimeoutModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def clear_messages_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Manage Messages`.", ephemeral=True)
        modal_cls = getattr(self.cog, "ClearModal", ClearModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def lock_channel_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Manage Channels`.", ephemeral=True)

        modal_cls = getattr(self.cog, "LockModal", LockModal)
        await interaction.response.send_modal(modal_cls(self.cog))

    async def unlock_channel_callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message("❌ Anda tidak memiliki izin `Manage Channels`.", ephemeral=True)

        modal_cls = getattr(self.cog, "UnlockModal", UnlockModal)
        await interaction.response.send_modal(modal_cls(self.cog))
