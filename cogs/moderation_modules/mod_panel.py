from .common import *
from .views import *


def _is_bot_owner_ctx(ctx) -> bool:
    fn = getattr(ctx.bot, "is_bot_owner", None)
    if callable(fn):
        return bool(fn(ctx.author))
    return getattr(ctx.author, "id", None) == getattr(ctx.bot, "owner_id", None)


class ModerationPanelMixin:
    def _ensure_modpanel_debounce_state(self):
        if not hasattr(self, "_panel_debounce_tasks"):
            self._panel_debounce_tasks = {}
        if not hasattr(self, "_panel_dirty_guilds"):
            self._panel_dirty_guilds = set()

    def _calculate_member_counts(self, guild: discord.Guild, guild_settings: dict):
        total_members = getattr(guild, "member_count", None) or len(guild.members)
        known_bots = set(guild_settings.get("known_bot_ids", []))
        for member in guild.members:
            if member.bot:
                known_bots.add(member.id)
        if known_bots:
            guild_settings["known_bot_ids"] = list(known_bots)
            bot_members = len(known_bots)
        elif guild_settings.get("bot_count"):
            bot_members = guild_settings["bot_count"]
        else:
            bot_members = sum(1 for member in guild.members if member.bot)
        guild_settings["bot_count"] = bot_members
        human_members = max(0, total_members - bot_members)
        return total_members, human_members, bot_members

    def _can_auto_update_panel(self) -> bool:
        if self._is_panel_bot_offline():
            return False
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return False
        return True

    def request_panel_update(self, guild_id: int):
        if not self._can_auto_update_panel():
            return
        self._ensure_modpanel_debounce_state()
        self._panel_dirty_guilds.add(guild_id)
        existing = self._panel_debounce_tasks.get(guild_id)
        if existing and not existing.done():
            return

        async def _debounced_worker():
            try:
                await asyncio.sleep(15)
                if not self._can_auto_update_panel():
                    self._panel_dirty_guilds.discard(guild_id)
                    return
                if guild_id in self._panel_dirty_guilds:
                    self._panel_dirty_guilds.discard(guild_id)
                    guild = self.bot.get_guild(guild_id)
                    if guild:
                        await self.update_panel(guild)
            except asyncio.CancelledError:
                pass
            except Exception as e:
                log.warning(f"⚠️ [MOD_PANEL] Debounce update failed for guild {guild_id}: {e}")
            finally:
                self._panel_debounce_tasks.pop(guild_id, None)

        task = asyncio.create_task(_debounced_worker())
        self._panel_debounce_tasks[guild_id] = task

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if not member.guild:
            return
        if before.channel != after.channel:
            self.request_panel_update(member.guild.id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if not member.guild:
            return
        guild_settings = self.get_guild_settings(member.guild.id)
        if member.bot:
            known = set(guild_settings.get("known_bot_ids", []))
            known.add(member.id)
            guild_settings["known_bot_ids"] = list(known)
            guild_settings["bot_count"] = len(known)
            self.save_settings()
        self.request_panel_update(member.guild.id)

    def _sync_bot_count_on_remove(self, guild: discord.Guild, user: discord.abc.User):
        guild_settings = self.get_guild_settings(guild.id)
        if user.bot:
            known = set(guild_settings.get("known_bot_ids", []))
            known.discard(user.id)
            guild_settings["known_bot_ids"] = list(known)
            guild_settings["bot_count"] = len(known)
            self.save_settings()
        self.request_panel_update(guild.id)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        try:
            if interaction.type == discord.InteractionType.component and interaction.data:
                custom_id = interaction.data.get("custom_id", "")
                if custom_id == "disabled_trap_counter":
                    await interaction.response.send_message("🔨 Fitur ini berjalan otomatis. Anda tidak perlu mengklik tombol ini.", ephemeral=True)
                    return
                if custom_id.startswith("roleselect_") or custom_id.startswith("rolebtn_"):
                    if not interaction.response.is_done():
                        await interaction.response.defer(ephemeral=True)
        except Exception:
            pass

    @tasks.loop(minutes=15)
    async def update_panel_task(self):
        if not self._can_auto_update_panel():
            return
        for guild in self.bot.guilds:
            if not self._can_auto_update_panel():
                return
            await self.update_panel(guild)

    async def update_panel(self, guild: discord.Guild, force: bool = False):
        if not force and not self._can_auto_update_panel():
            return
        guild_settings = self.get_guild_settings(guild.id)
        panel_id = guild_settings.get('mod_panel_message_id')
        channel_id = guild_settings.get('mod_panel_channel_id')

        if not panel_id or not channel_id:
            return

        channel = guild.get_channel(channel_id)
        if not channel:
            return

        try:
            panel_message = await channel.fetch_message(panel_id)
        except discord.NotFound:
            guild_settings['mod_panel_message_id'] = None
            self.save_settings()

            await self.create_mod_panel_if_needed(guild)
            return

        except (discord.Forbidden, discord.errors.DiscordServerError, aiohttp.ClientError, asyncio.TimeoutError) as e:
            return
        except Exception as e:
            return

        card = self._build_modpanel_card(guild, guild_settings)

        try:
            from cogs.v2_layout import edit_v2_message
            resp = await edit_v2_message(self.bot, channel.id, panel_message.id, [card], view=RealtimeModPanelView(self))
            if isinstance(resp, dict) and "error_msg" in resp:
                log.warning(f"⚠️ [MOD_PANEL] Gagal edit modpanel di guild {guild.id}: {resp['error_msg']}")
            elif resp is None:
                try: await panel_message.delete()
                except: pass
                guild_settings['mod_panel_message_id'] = None
                self.save_settings()
                await self.create_mod_panel_if_needed(guild)
        except discord.Forbidden:
            pass
        except Exception as e:
            print(f"Error updating mod panel V2: {e}")

    def _build_modpanel_card(self, guild: discord.Guild, guild_settings: dict) -> dict:
        from cogs.v2_layout import build_v2_card
        total_members, human_members, bot_members = self._calculate_member_counts(guild, guild_settings)
        total_channels = len(guild.channels)

        is_offline = self._is_panel_bot_offline()
        if not is_offline:
            status_emoji = '🟢'
            status_text = 'Online & Berjalan'
            panel_color = 0x2ECC71
        else:
            status_emoji = '🔴'
            status_text = 'Offline / Maintenance'
            panel_color = 0xED4245

        v2_fields = self._build_modpanel_fields(guild, guild_settings, total_members, human_members, bot_members, total_channels, status_emoji, status_text)

        return build_v2_card(
            title=f"🛡️ Moderator Control Panel - {guild.name}",
            description="Statistik real-time mengenai status server dan anggota.",
            fields=v2_fields,
            color=panel_color,
            media_url="https://www.rtmbot.biz.id/costum/images/rtm_x_badut_banner_v2.jpg",
            media_position="top",
            buttons=self._get_modpanel_buttons_for_state(is_offline),
            footer=f"Terakhir diperbarui: {datetime.now(WIB).strftime('%d/%m/%Y %H:%M:%S')} WIB"
        )

    def _build_modpanel_fields(self, guild: discord.Guild, guild_settings: dict, total_members: int, human_members: int, bot_members: int, total_channels: int, status_emoji: str, status_text: str) -> list:
        fields = [
            {
                "name": "📊 Statistik Server",
                "value": f"👥 **Member:** `{total_members}` (🧍 `{human_members}` | 🤖 `{bot_members}`)\n📁 **Channel:** `{total_channels}`"
            },
            {
                "name": "🌐 Status Sistem",
                "value": f"{status_emoji} **{status_text}**"
            }
        ]

        voice_members_count = sum(len(vc.members) for vc in guild.voice_channels)
        busy_vc = max(guild.voice_channels, key=lambda vc: len(vc.members), default=None) if guild.voice_channels else None
        busy_text = f"Teramai: **{busy_vc.name}** (`{len(busy_vc.members)}` member)" if (busy_vc and len(busy_vc.members) > 0) else "Status: *Hening*"
        fields.append({
            "name": "🎙️ Voice Pulse",
            "value": f"🔊 **Aktif di Voice:** `{voice_members_count}` member\n📍 {busy_text}"
        })

        now_utc = datetime.now(timezone.utc)
        timed_out_count = sum(1 for m in guild.members if m.timed_out_until and m.timed_out_until > now_utc)
        trap_count = len(guild_settings.get("trigger_channels", []))
        trap_status = f"`{trap_count}` aktif" if trap_count > 0 else "Nonaktif"
        fields.append({
            "name": "🛡️ Keamanan & Moderasi",
            "value": f"⏳ **Timeout Aktif:** `{timed_out_count}` member\n🪤 **Honeypot Trap:** {trap_status}"
        })

        return fields

    async def create_mod_panel_if_needed(self, guild: discord.Guild):
        guild_settings = self.get_guild_settings(guild.id)
        panel_id = guild_settings.get('mod_panel_message_id')
        channel_id = guild_settings.get('mod_panel_channel_id')

        if not panel_id and channel_id:
            channel = guild.get_channel(channel_id)
            if channel and channel.permissions_for(guild.me).send_messages:
                from cogs.v2_layout import send_v2_message
                card = self._build_modpanel_card(guild, guild_settings)

                response = await send_v2_message(self.bot, channel.id, [card], view=RealtimeModPanelView(self))
                if not response: return

                guild_settings['mod_panel_message_id'] = int(response['id'])
                guild_settings['mod_panel_channel_id'] = channel.id
                self.save_settings()

    @commands.hybrid_command(name="modpanel", description="Membuat panel statistik dan moderasi server.")
    @commands.has_permissions(manage_guild=True)
    async def modpanel(self, ctx: commands.Context):
        try:
            guild_settings = self.get_guild_settings(ctx.guild.id)
            panel_id = guild_settings.get('mod_panel_message_id')
            channel_id = guild_settings.get('mod_panel_channel_id')

            if panel_id and channel_id:
                try:
                    channel = ctx.guild.get_channel(channel_id)
                    if channel:
                        await channel.fetch_message(panel_id)
                        await ctx.send(embed=self._create_embed(description="❌ Panel moderasi sudah ada. Hapus pesan panel lama untuk membuat yang baru.", color=self.color_error), ephemeral=True)
                        return
                except discord.NotFound:
                    guild_settings['mod_panel_message_id'] = None
                    guild_settings['mod_panel_channel_id'] = None
                    self.save_settings()
                except discord.Forbidden:
                    await ctx.send(embed=self._create_embed(description="❌ Bot tidak memiliki izin untuk mengakses channel panel lama. Silakan minta admin server untuk mengatasinya.", color=self.color_error), ephemeral=True)
                    return

            from cogs.v2_layout import send_v2_message
            card = self._build_modpanel_card(ctx.guild, guild_settings)

            response = await send_v2_message(self.bot, ctx.channel.id, [card], view=RealtimeModPanelView(self))
            if response:
                guild_settings['mod_panel_message_id'] = int(response['id'])
                guild_settings['mod_panel_channel_id'] = ctx.channel.id
                self.save_settings()


        except discord.Forbidden:
            await ctx.author.send(embed=self._create_embed(description="❌ Bot tidak memiliki izin `Send Messages` dan `Embed Links` di channel tersebut. Silakan minta admin server untuk memberikan izin yang sesuai.", color=self.color_error))

        except Exception as e:
            await ctx.author.send(embed=self._create_embed(description=f"❌ Terjadi kesalahan tak terduga: {e}", color=self.color_error))

    def _is_panel_bot_offline(self) -> bool:
        fn = getattr(self.bot, "is_bot_offline", None)
        if callable(fn):
            return bool(fn())
        raw = str((getattr(self, "status", None) or {}).get("status", "online")).strip().lower()
        return raw in ("dnd", "offline")

    def _get_modpanel_buttons_for_state(self, is_offline: bool) -> list:
        return list(self.modpanel_buttons)

    def _check_bot_owner(self, user) -> bool:
        fn = getattr(self.bot, "is_bot_owner", None)
        if callable(fn):
            return bool(fn(user))
        if not user:
            return False
        owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
        return str(getattr(user, "id", "")) == str(owner_env) or getattr(user, "id", None) == getattr(self.bot, "owner_id", None)

    async def _apply_toggle_status(self, new_offline: bool, actor=None) -> dict:
        setter = getattr(self.bot, "set_bot_offline_mode", None)
        if callable(setter):
            result = await setter(new_offline, actor=actor)
            if isinstance(result, dict):
                return result
            return {"ok": True, "offline": bool(new_offline), "presence_ok": True, "error": None}
        status_val = "dnd" if new_offline else "online"
        old_status = getattr(self, "status", None)
        try:
            self.status = {"status": status_val}
            self.save_status()
        except Exception as e:
            self.status = old_status
            return {"ok": False, "offline": self._is_panel_bot_offline(), "presence_ok": False, "error": str(e)}
        return {"ok": True, "offline": bool(new_offline), "presence_ok": True, "error": None}

    def _toggle_result_message(self, result: dict, new_offline: bool) -> str:
        if not result.get("ok"):
            return "❌ Status bot gagal disimpan, mode bot **tidak diubah**. Silakan coba lagi."
        if not result.get("presence_ok", True):
            if new_offline:
                return "🟡 Mode **Maintenance** tersimpan dan semua fitur nonaktif, tapi tampilan status bot belum berhasil diubah. Tampilan akan sinkron setelah bot reconnect/restart."
            return "🟢 Bot kembali **Online** dan semua fitur aktif, tapi tampilan status bot belum berhasil diubah. Tampilan akan sinkron setelah bot reconnect/restart."
        if new_offline:
            return "🟡 Mode **Maintenance** diaktifkan. Bot tetap tampil online dengan activity-nya, tapi seluruh proses, event, dan loop bot dimatikan sampai Owner menyalakannya kembali."
        return "🟢 Bot kembali **Online**. Seluruh proses, event, dan loop background aktif kembali."

    def _toggle_result_color(self, result: dict) -> int:
        if not result.get("ok"):
            return self.color_error
        if not result.get("presence_ok", True):
            return getattr(self, "color_warning", self.color_info)
        return self.color_success

    async def _handle_toggle_status_interaction(self, interaction: discord.Interaction):
        if not self._check_bot_owner(interaction.user):
            return await interaction.response.send_message(
                "❌ Hanya **Owner Bot** yang dapat mengubah status Maintenance bot.",
                ephemeral=True,
            )
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        new_offline = not self._is_panel_bot_offline()
        result = await self._apply_toggle_status(new_offline, actor=interaction.user)
        msg = self._toggle_result_message(result, new_offline)
        await interaction.followup.send(embed=self._create_embed(description=msg, color=self._toggle_result_color(result)), ephemeral=True)

    @commands.hybrid_command(name="toggle_status", aliases=["botstatus", "setoffline", "setonline"], description="Ubah mode global bot Online atau Maintenance (Khusus Owner Bot).")
    @commands.check(_is_bot_owner_ctx)
    async def toggle_status(self, ctx: commands.Context):
        if ctx.message and not getattr(ctx, "interaction", None):
            try:
                await ctx.message.delete()
            except (discord.Forbidden, discord.NotFound):
                pass

        invoked = (getattr(ctx, "invoked_with", "") or "").lower()
        current_offline = self._is_panel_bot_offline()

        if invoked == "botstatus":
            msg = (
                "🟡 Status bot saat ini: **Maintenance** — tampil online dengan activity, semua fitur nonaktif."
                if current_offline
                else "🟢 Status bot saat ini: **Online** normal, semua fitur aktif."
            )
            status_color = getattr(self, "color_warning", self.color_info) if current_offline else self.color_success
            await ctx.send(embed=self._create_embed(description=msg, color=status_color), ephemeral=True)
            return

        if invoked == "setoffline":
            new_offline = True
        elif invoked == "setonline":
            new_offline = False
        else:
            new_offline = not current_offline

        if new_offline == current_offline:
            msg = (
                "🟡 Bot sudah dalam mode **Maintenance** — tampil online, fitur nonaktif. Tidak ada yang diubah."
                if current_offline
                else "🟢 Bot sudah **Online** normal. Tidak ada yang diubah."
            )
            await ctx.send(embed=self._create_embed(description=msg, color=self.color_info), ephemeral=True)
            return

        result = await self._apply_toggle_status(new_offline, actor=ctx.author)
        msg = self._toggle_result_message(result, new_offline)
        await ctx.send(embed=self._create_embed(description=msg, color=self._toggle_result_color(result)), ephemeral=True)

    async def fetch_member_from_id_or_name(self, guild, identifier):
        try:
            return await guild.fetch_member(int(identifier))
        except (ValueError, discord.NotFound):
            return guild.get_member_named(identifier)

    @commands.command(name="remove_modpanel")
    @commands.has_permissions(manage_guild=True)
    async def remove_modpanel(self, ctx: commands.Context):
        guild_settings = self.get_guild_settings(ctx.guild.id)
        panel_id = guild_settings.get('mod_panel_message_id')
        channel_id = guild_settings.get('mod_panel_channel_id')

        if panel_id and channel_id:
            try:
                channel = ctx.guild.get_channel(channel_id)
                if channel:
                    message = await channel.fetch_message(panel_id)
                    await message.delete()
            except Exception:
                pass

            guild_settings['mod_panel_message_id'] = None
            guild_settings['mod_panel_channel_id'] = None
            self.save_settings()
            await ctx.send("✅ Panel moderasi berhasil dihapus dan dinonaktifkan.", ephemeral=True)
        else:
            await ctx.send("⚠️ Tidak ada panel moderasi aktif di server ini.", ephemeral=True)

    async def warn_from_modal(self, interaction, member, reason):
        timestamp = int(time.time())
        warning_data = {
            "moderator_id": interaction.user.id,
            "timestamp": timestamp,
            "reason": reason
        }
        guild_id_str = str(interaction.guild.id)
        member_id_str = str(member.id)

        self.warnings.setdefault(guild_id_str, {}).setdefault(member_id_str, []).append(warning_data)
        self.save_warnings()

        try:
            dm_embed = self._create_embed(title=f"🚨 You Received a Warning in {interaction.guild.name}", color=self.color_warning)
            dm_embed.add_field(name="Warning Reason", value=reason, inline=False)
            dm_embed.set_footer(text=f"Warning issued by {interaction.user.display_name}")
            await member.send(embed=dm_embed)
        except discord.Forbidden:
            pass

        await self.check_and_escalate_warnings(interaction.guild, member, interaction.user)

    async def timeout_from_modal(self, interaction, member, duration, reason):
        delta = parse_duration(duration)
        if not delta:
            await interaction.followup.send(embed=self._create_embed(description="❌ Invalid duration format. Use `s`, `m`, `h`, `d`. Example: `10m`.", color=self.color_error), ephemeral=True)
            return
        if delta.total_seconds() > 2419200:
            await interaction.followup.send(embed=self._create_embed(description="❌ Timeout duration cannot exceed 28 days.", color=self.color_error), ephemeral=True)
            return

        try:
            await member.timeout(delta, reason=reason)
            await self.increment_timeout_counter()
            await interaction.followup.send(embed=self._create_embed(description=f"✅ **{member.display_name}** has been timed out for `{duration}`.", color=self.color_success), ephemeral=True)
            await self.log_action(interaction.guild, "🤫 Member Timeout", {"Member": f"{member} ({member.id})", "Duration": duration, "Moderator": interaction.user.mention, "Reason": reason}, self.color_warning)
        except discord.Forbidden:
            await interaction.followup.send(embed=self._create_embed(description="❌ Bot does not have sufficient permissions to timeout this member. Ensure the bot's role is higher.", color=self.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ An error occurred while timing out: {e}", color=self.color_error), ephemeral=True)

    async def kick_from_modal(self, interaction, member, reason):
        try:
            await member.kick(reason=reason)
            await interaction.followup.send(embed=self._create_embed(description=f"✅ **{member.display_name}** has been kicked.", color=self.color_success), ephemeral=True)
            await self.log_action(interaction.guild, "👢 Member Kicked", {"Member": f"{member} ({member.id})", "Moderator": interaction.user.mention, "Reason": reason}, self.color_warning)
        except discord.Forbidden:
            await interaction.followup.send(embed=self._create_embed(description="❌ Bot does not have sufficient permissions to kick this member. Ensure the bot's role is higher.", color=self.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ An error occurred while kicking the member: {e}", color=self.color_error), ephemeral=True)

    async def ban_from_modal(self, interaction, member, reason):
        try:
            await member.ban(reason=reason)
            await interaction.followup.send(embed=self._create_embed(description=f"✅ **{member.display_name}** has been banned.", color=self.color_success), ephemeral=True)
            await self.log_action(interaction.guild, "🔨 Member Banned", {"Member": f"{member} ({member.id})", "Moderator": interaction.user.mention, "Reason": reason}, self.color_error)
        except discord.Forbidden:
            await interaction.followup.send(embed=self._create_embed(description="❌ Bot does not have sufficient permissions to ban this member. Ensure the bot's role is higher.", color=self.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ An error occurred while banning the member: {e}", color=self.color_error), ephemeral=True)

    async def unban_from_modal(self, interaction, user, reason):
        try:
            await interaction.guild.unban(user, reason=reason)
            await interaction.followup.send(embed=self._create_embed(description=f"✅ Ban for **{user}** has been lifted.", color=self.color_success), ephemeral=True)
            await self.log_action(interaction.guild, "🤝 Ban Lifted", {"User": f"{user} ({user.id})", "Moderator": interaction.user.mention, "Reason": reason}, self.color_success)
        except discord.Forbidden:
            await interaction.followup.send(embed=self._create_embed(description="❌ Bot does not have sufficient permissions to unban this member.", color=self.color_error), ephemeral=True)
        except discord.NotFound:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ User `{user}` not found in ban list.", color=self.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ An error occurred while unbanning: {e}", color=self.color_error), ephemeral=True)

    async def unwarn_from_modal(self, interaction, member, warning_index, reason):
        guild_id_str = str(interaction.guild.id)
        member_id_str = str(member.id)

        user_warnings = self.warnings.get(guild_id_str, {}).get(member_id_str, [])

        if not user_warnings:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ **{member.display_name}** has no warnings.", color=self.color_error), ephemeral=True)
            return

        if not (0 < warning_index <= len(user_warnings)):
            await interaction.followup.send(embed=self._create_embed(description=f"❌ Invalid warning index. Use `!warnings {member.display_name}` to see the warning list.", color=self.color_error), ephemeral=True)
            return

        removed_warning = self.warnings[guild_id_str][member_id_str].pop(warning_index - 1)
        self.save_warnings()

        await interaction.followup.send(embed=self._create_embed(description=f"✅ Warning #{warning_index} for **{member.display_name}** has been removed.", color=self.color_success), ephemeral=True)

        log_fields = {
            "Member": f"{member} ({member.id})",
            "Moderator": interaction.user.mention,
            "Reason for Removal": reason,
            "Removed Warning": f"`{removed_warning['reason']}`"
        }
        await self.log_action(interaction.guild, "👍 Warning Removed", log_fields, self.color_success)

    async def remove_timeout_from_modal(self, interaction, member):
        if not member.is_timed_out():
            await interaction.followup.send(embed=self._create_embed(description=f"❌ {member.display_name} is not currently timed out.", color=self.color_error), ephemeral=True)
            return

        try:
            await member.timeout(None, reason=f"Timeout removed by {interaction.user.display_name}")
            await interaction.followup.send(embed=self._create_embed(description=f"✅ Timeout for **{member.display_name}** has been removed.", color=self.color_success), ephemeral=True)
            await self.log_action(interaction.guild, "😊 Timeout Removed", {"Member": f"{member} ({member.id})", "Moderator": interaction.user.mention}, self.color_success)
        except discord.Forbidden:
            await interaction.followup.send(embed=self._create_embed(description="❌ Bot does not have sufficient permissions to remove timeout for this member. Ensure the bot's role is higher.", color=self.color_error), ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=self._create_embed(description=f"❌ An error occurred while removing timeout: {e}", color=self.color_error), ephemeral=True)

    async def clear_from_modal(self, interaction, target_channel, deleted_count):
        embed = self._create_embed(description=f"🗑️ Successfully deleted **{deleted_count}** messages from {target_channel.mention}.", color=self.color_success)
        await interaction.followup.send(embed=embed, ephemeral=True)
        await self.log_action(interaction.guild, "🗑️ Messages Deleted", {"Channel": target_channel.mention, "Amount": f"{deleted_count} messages", "Moderator": interaction.user.mention}, self.color_info)

    @commands.hybrid_command(name="trap", aliases=["setjebakan", "triggerchannel"], description="Set atau hapus channel sebagai jebakan anti-spam (Honey-pot).")
    @app_commands.describe(action="Pilih 'add' untuk tambah, 'remove' untuk hapus jebakan", channel="Channel target")
    @commands.has_permissions(manage_guild=True)
    async def trap(self, ctx: commands.Context, action: str, channel: discord.TextChannel = None):
        action = action.lower()
        if action not in ["add", "remove"]:
            return await ctx.send("❌ Opsi tidak valid. Gunakan `add` atau `remove`.", ephemeral=True)

        target_channel = channel or ctx.channel
        guild_settings = self.get_guild_settings(ctx.guild.id)
        trigger_channels = guild_settings.get("trigger_channels", [])

        if action == "add":
            if target_channel.id in trigger_channels:
                return await ctx.send(f"⚠️ Channel {target_channel.mention} sudah menjadi Trigger Channel.", ephemeral=True)
            trigger_channels.append(target_channel.id)
            guild_settings["trigger_channels"] = trigger_channels
            self.save_settings()
            await ctx.send(embed=self._create_embed(description=f"✅ Channel {target_channel.mention} telah berhasil diatur sebagai jebakan anti-spam (Trap Channel).", color=self.color_success))

            from cogs.v2_layout import build_v2_card, send_v2_message

            global_count = self.settings.get("global_trap_count", 30)
            buttons = [
                {
                    "type": 2,
                    "style": 4,
                    "label": f"Timeouts count: {global_count}",
                    "custom_id": "disabled_trap_counter",
                    "disabled": True,
                    "emoji": {"name": "🔨"}
                }
            ]

            card = build_v2_card(
                title="🚨 PERINGATAN KERAS / WARNING 🚨",
                description="**JANGAN MENGIRIM PESAN DI CHANNEL INI**\n**DO NOT SEND MESSAGES IN THIS CHANNEL**\n\nChannel ini khusus untuk mendeteksi spam & phishing. Setiap pesan yang Anda kirim di sini akan mengakibatkan sanksi **Timeout Otomatis 28 Hari**.\n\n*This channel is strictly for spam & phishing detection, any messages sent here will result in an immediate 28-day timeout.*\n\nMohon patuhi peraturan server yang ada untuk menghindari sanksi dari sistem otomatis kami.",
                color=None,
                buttons=buttons
            )

            try:
                msg_data = await send_v2_message(self.bot, target_channel.id, [card])
                if msg_data and "id" in msg_data:
                    guild_settings[f"trap_msg_{target_channel.id}"] = int(msg_data["id"])

                    if "global_trap_count" not in self.settings:
                        self.settings["global_trap_count"] = 30
                    self.save_settings()
            except Exception as e:
                print(f"Failed to send trap message: {e}")

        elif action == "remove":
            if target_channel.id not in trigger_channels:
                return await ctx.send(f"⚠️ Channel {target_channel.mention} bukan Trigger Channel.", ephemeral=True)
            trigger_channels.remove(target_channel.id)
            guild_settings["trigger_channels"] = trigger_channels
            self.save_settings()
            await ctx.send(embed=self._create_embed(description=f"✅ Channel {target_channel.mention} telah dihapus dari daftar jebakan anti-spam.", color=self.color_success))
