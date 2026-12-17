from .common import *
from .views import *


class VoiceMixin:
    @commands.command(name="setvoicerole", help="Atur role yang diberikan otomatis saat member mencapai akumulasi jam voice tertentu")
    @commands.has_permissions(administrator=True)
    async def set_voice_role(self, ctx: commands.Context, hours: int, role: discord.Role):
        if hours <= 0:
            return await ctx.send("Jam akumulasi voice harus lebih besar dari 0.")
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(guild_id, {})
        config.setdefault("voice_roles", {})
        config["voice_roles"][str(hours)] = role.id
        self.save_config_data(all_configs)
        await ctx.send(f"Role {role.mention} akan diberikan otomatis saat member mencapai **{hours} Jam Aktif Voice**.")

    @commands.command(name="removevoicerole", help="Hapus pengaturan role milestone voice pada target jam tertentu")
    @commands.has_permissions(administrator=True)
    async def remove_voice_role(self, ctx: commands.Context, hours: int):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        v_roles = config.get("voice_roles", {})
        if str(hours) in v_roles:
            del v_roles[str(hours)]
            self.save_config_data(all_configs)
            await ctx.send(f"Pengaturan voice role untuk **{hours} Jam** berhasil dihapus.")
        else:
            await ctx.send(f"Tidak ada pengaturan role untuk akumulasi **{hours} Jam**.")

    @commands.command(name="listvoiceroles", aliases=["voiceroles"], help="Lihat daftar role penghargaan jam voice server")
    async def list_voice_roles(self, ctx: commands.Context):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        v_roles = config.get("voice_roles", {})
        if not v_roles:
            return await ctx.send("Belum ada pengaturan role milestone jam voice di server ini.")

        sorted_milestones = sorted(v_roles.items(), key=lambda x: int(x[0]))
        lines = []
        for hrs, rid in sorted_milestones:
            role = ctx.guild.get_role(int(rid))
            r_mention = role.mention if role else f"<Role Terhapus ({rid})>"
            lines.append(f"• **{hrs} Jam Voice**: {r_mention}")

        embed = discord.Embed(
            title=f"Daftar Role Milestone Voice | {ctx.guild.name}",
            description="\n".join(lines),
            color=0x2ECC71
        )
        await ctx.send(embed=embed)

    @commands.command(name="setvoiceboost", help="Atur kanal voice yang memberikan bonus multiplier EXP")
    @commands.has_permissions(administrator=True)
    async def set_voice_boost(self, ctx: commands.Context, channel: discord.VoiceChannel, multiplier: float = 1.5):
        if multiplier < 1.0 or multiplier > 5.0:
            return await ctx.send("Multiplier harus bernilai antara 1.0 hingga 5.0.")
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(guild_id, {})
        config.setdefault("voice_boost_channels", {})
        config["voice_boost_channels"][str(channel.id)] = multiplier
        self.save_config_data(all_configs)
        await ctx.send(f"Kanal {channel.mention} kini memberikan bonus **{multiplier}x EXP & Koin** saat aktif di voice.")

    @commands.command(name="removevoiceboost", help="Hapus status kanal voice bonus EXP")
    @commands.has_permissions(administrator=True)
    async def remove_voice_boost(self, ctx: commands.Context, channel: discord.VoiceChannel):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        boosts = config.get("voice_boost_channels", {})
        if str(channel.id) in boosts:
            del boosts[str(channel.id)]
            self.save_config_data(all_configs)
            await ctx.send(f"Status bonus EXP pada kanal {channel.mention} telah dihapus.")
        else:
            await ctx.send(f"Kanal {channel.mention} tidak terdaftar sebagai kanal bonus.")

    @commands.command(name="listvoiceboost", aliases=["voiceboosts"], help="Lihat daftar kanal voice bonus multiplier EXP server")
    async def list_voice_boosts(self, ctx: commands.Context):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        boosts = config.get("voice_boost_channels", {})
        if not boosts:
            return await ctx.send("Belum ada kanal voice bonus di server ini.")

        lines = []
        for cid, mult in boosts.items():
            ch = ctx.guild.get_channel(int(cid))
            c_name = ch.mention if ch else f"<#{cid}>"
            lines.append(f"• **{c_name}**: `{mult}x Bonus EXP & Koin`")

        embed = discord.Embed(
            title=f"Kanal Voice Bonus EXP | {ctx.guild.name}",
            description="\n".join(lines),
            color=0x3498DB
        )
        await ctx.send(embed=embed)

    def _is_valid_session_start(self, ts, now: float = None) -> bool:
        if not isinstance(ts, (int, float)):
            return False
        ref = time.time() if now is None else now
        return 1_700_000_000 <= float(ts) <= ref + 5

    def _collect_top_voice_uids(self, guild: discord.Guild, limit: int = 20) -> list:
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(str(guild.id), {})
        top_acc = sorted(
            [(uid, ud.get("voice_time", 0)) for uid, ud in data.items() if isinstance(ud, dict) and ud.get("voice_time", 0) > 0 and str(uid).isdigit() and len(str(uid)) >= 17],
            key=lambda x: x[1],
            reverse=True,
        )[:limit]
        top_ses = sorted(
            [(uid, ud.get("longest_single_session", 0)) for uid, ud in data.items() if isinstance(ud, dict) and ud.get("longest_single_session", 0) > 0 and str(uid).isdigit() and len(str(uid)) >= 17],
            key=lambda x: x[1],
            reverse=True,
        )[:limit]
        seen = set()
        uids = []
        for uid, _ in top_acc + top_ses:
            if uid not in seen:
                seen.add(uid)
                uids.append(uid)
        return uids

    async def _resolve_panel_member_names(self, guild: discord.Guild, candidate_uids: list):
        """Resolve member display names missing from lightweight member cache (chunk_guilds_at_startup=False)."""
        if not guild or not candidate_uids:
            return
        name_cache = getattr(self, "_voice_name_cache", None)
        if name_cache is None:
            name_cache = {}
            self._voice_name_cache = name_cache
        miss_until = getattr(self, "_voice_name_miss_until", None)
        if miss_until is None:
            miss_until = {}
            self._voice_name_miss_until = miss_until

        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(str(guild.id), {})
        now = time.time()
        dirty = False

        for uid in candidate_uids:
            uid_str = str(uid)
            if not uid_str.isdigit() or len(uid_str) < 17:
                continue
            u_int = int(uid_str)
            udata = data.get(uid_str) if isinstance(data, dict) else None
            member = guild.get_member(u_int)
            if member:
                name_cache[u_int] = member.display_name
                if isinstance(udata, dict) and udata.get("display_name") != member.display_name:
                    udata["display_name"] = member.display_name
                    dirty = True
                continue

            stored = str(udata.get("display_name") or "").strip() if isinstance(udata, dict) else ""
            if stored and not stored.startswith("Member "):
                name_cache[u_int] = stored
                continue

            if u_int in name_cache or now < miss_until.get(u_int, 0.0):
                continue

            resolved = None
            user_cached = self.bot.get_user(u_int)
            if user_cached:
                resolved = getattr(user_cached, "display_name", None) or getattr(user_cached, "global_name", None) or user_cached.name
            else:
                try:
                    fetched_member = await guild.fetch_member(u_int)
                    if fetched_member:
                        resolved = fetched_member.display_name
                except discord.NotFound:
                    try:
                        fetched_user = await self.bot.fetch_user(u_int)
                        if fetched_user:
                            resolved = getattr(fetched_user, "display_name", None) or getattr(fetched_user, "global_name", None) or fetched_user.name
                    except Exception:
                        miss_until[u_int] = now + 3600
                except Exception:
                    miss_until[u_int] = now + 300

            if resolved:
                name_cache[u_int] = resolved
                if isinstance(udata, dict) and udata.get("display_name") != resolved:
                    udata["display_name"] = resolved
                    dirty = True
            elif u_int not in miss_until:
                miss_until[u_int] = now + 1800

        if dirty:
            save_json(LEVEL_FILE, all_level_data)
            self._dirty_level = True

    def _format_panel_member_name(self, guild: discord.Guild, uid: str, udata: dict) -> str:
        u_int = int(uid)
        member = guild.get_member(u_int)
        if member:
            return member.display_name
        resolved = (getattr(self, "_voice_name_cache", None) or {}).get(u_int)
        if resolved:
            return resolved
        user = self.bot.get_user(u_int)
        if user:
            return getattr(user, "display_name", None) or getattr(user, "global_name", None) or user.name
        stored = str((udata or {}).get("display_name") or "").strip()
        if stored and not stored.startswith("Member "):
            return stored
        return f"Member `{uid[:6]}`"

    def build_voice_panel_card(self, guild: discord.Guild):
        guild_id = str(guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})

        def _is_displayable_entry(uid: str, udata: dict) -> bool:
            uid_s = str(uid)
            if not uid_s.isdigit() or len(uid_s) < 17 or not isinstance(udata, dict):
                return False
            m = guild.get_member(int(uid_s))
            if m and m.bot:
                return False
            return True

        users_with_voice = [
            (uid, udata) for uid, udata in data.items()
            if _is_displayable_entry(uid, udata) and udata.get("voice_time", 0) > 0
        ]
        sorted_voice_all = sorted(users_with_voice, key=lambda x: x[1].get("voice_time", 0), reverse=True)[:10]

        medals = ["🥇", "🥈", "🥉"] + [f"`#{i}`" for i in range(4, 11)]
        top_all_lines = []
        for idx, (uid, udata) in enumerate(sorted_voice_all, start=1):
            name = self._format_panel_member_name(guild, str(uid), udata)
            m_icon = medals[idx - 1]
            dur = format_voice_duration(udata.get("voice_time", 0))
            top_all_lines.append(f"{m_icon} **{name}** : `{dur}`")

        top_all_text = "\n".join(top_all_lines) if top_all_lines else "Belum ada catatan durasi voice."
        top_all_text += "\n\n*Total akumulasi seluruh durasi aktif member sejak pertama kali tercatat.*"

        users_with_session = [
            (uid, udata) for uid, udata in data.items()
            if _is_displayable_entry(uid, udata) and udata.get("longest_single_session", 0) > 0
        ]
        sorted_voice_session = sorted(users_with_session, key=lambda x: x[1].get("longest_single_session", 0), reverse=True)[:10]
        top_session_lines = []
        for idx, (uid, udata) in enumerate(sorted_voice_session, start=1):
            u_int = int(uid)
            name = self._format_panel_member_name(guild, str(uid), udata)
            m_icon = medals[idx - 1]
            dur_peak = format_digital_clock(udata.get("longest_single_session", 0))
            if u_int in self._voice_active_sessions and self._is_valid_session_start(self._voice_active_sessions[u_int]):
                cur_act = format_digital_clock(int(time.time() - self._voice_active_sessions[u_int]))
                extra_str = f" *(🔥 Aktif: `{cur_act}`)*"
            elif udata.get("last_single_session", 0) > 0:
                last_dur = format_digital_clock(udata.get("last_single_session", 0))
                extra_str = f" *(Terakhir: `{last_dur}`)*"
            else:
                extra_str = ""
            top_session_lines.append(f"{m_icon} **{name}** : `{dur_peak}`{extra_str}")

        top_session_text = "\n".join(top_session_lines) if top_session_lines else "Belum ada catatan sesi voice."
        top_session_text += "\n\n*Rekor nonstop (HH:MM:SS) & durasi sesi terakhir sebelum putus.*"

        active_members_count = 0
        active_channels_info = []
        for vc in guild.voice_channels:
            active_in_vc = [m for m in vc.members if not m.bot]
            if active_in_vc:
                active_members_count += len(active_in_vc)
                names = ", ".join(m.display_name for m in active_in_vc[:4])
                if len(active_in_vc) > 4:
                    names += f" +{len(active_in_vc) - 4} lainnya"
                active_channels_info.append(f"🔊 **{vc.name}** ({len(active_in_vc)} member): {names}")

        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})
        records = guild_config.get("voice_records", {})
        longest = records.get("longest_session", {})
        rec_dur = longest.get("duration_seconds", 0)
        rec_ch_name = longest.get("channel_name")
        rec_ch_id = longest.get("channel_id")
        rec_active = longest.get("is_active_now", False)

        if rec_dur > 0 and (rec_ch_name or rec_ch_id):
            ch_display = f"#{rec_ch_name}" if rec_ch_name else f"<#{rec_ch_id}>"
            status_tag = "🔥 *Sedang Berjalan*" if rec_active else "🏁 *Rekor Tercatat*"
            record_str = f"**{ch_display}** : `{format_voice_duration(rec_dur)}` ({status_tag})"
        else:
            record_str = "Belum ada rekor sesi room tercatat."

        fields = [
            {
                "name": "🏆 REKOR ROOM TERLAMA",
                "value": record_str
            },
            {
                "name": "👑 TOP 10 VOICE AKUMULASI",
                "value": top_all_text
            },
            {
                "name": "⚡ TOP 10 SESI VOICE TERLAMA",
                "value": top_session_text
            },
            {
                "name": f"🎙️ STATUS VOICE REAL-TIME ({active_members_count} MEMBER AKTIF)",
                "value": "\n".join(active_channels_info) if active_channels_info else "Saat ini belum ada member di Voice Channel."
            }
        ]

        buttons = [
            {"label": "Cek Voice Saya", "style": 1, "emoji": "⏱️", "custom_id": "voicepanel_check_self"},
            {"label": "Top 20 Akumulasi", "style": 2, "emoji": "👑", "custom_id": "voicepanel_top20_alltime"},
            {"label": "Top 20 Sesi Terlama", "style": 2, "emoji": "⚡", "custom_id": "voicepanel_top20_session"},
            {"label": "Perbarui Panel", "style": 2, "emoji": "🔄", "custom_id": "voicepanel_refresh"}
        ]

        now_wib = datetime.utcnow() + timedelta(hours=7)
        card = build_v2_card(
            title=f"🎙️ Voice Activity & Leaderboard | {guild.name}",
            description="Papan peringkat dan aktivitas member di voice channel server.",
            fields=fields,
            color=0x2ECC71,
            buttons=buttons,
            footer=f"Auto-update tiap 1 menit | Terakhir diperbarui: {now_wib.strftime('%d/%m/%Y %H:%M:%S')} WIB"
        )
        return card

    async def reposition_voice_panel_bottom(self, guild: discord.Guild, channel: discord.abc.Messageable):
        """Hapus panel lama dan kirim ulang di paling bawah jika ada chat baru yang masuk ke channel panel."""
        if not self._is_active_leader():
            return
        guild_id = str(guild.id)
        lock = self._voice_panel_locks.setdefault(guild_id, asyncio.Lock())
        if lock.locked():
            return
        async with lock:
            all_configs = load_json(CONFIG_FILE)
            guild_config = all_configs.get(guild_id, {})
            panel_id = guild_config.get("voice_panel_message_id")
            channel_id = guild_config.get("voice_panel_channel_id")

            if not channel_id or channel.id != channel_id:
                return

            if panel_id:
                try:
                    old_panel = await channel.fetch_message(panel_id)
                    await old_panel.delete()
                except Exception:
                    pass

            await self._resolve_panel_member_names(guild, self._collect_top_voice_uids(guild))
            card = self.build_voice_panel_card(guild)
            try:
                from cogs.v2_layout import send_v2_message
                resp = await send_v2_message(self.bot, channel.id, [card])
                if resp and isinstance(resp, dict) and "id" in resp and "error_msg" not in resp:
                    guild_config["voice_panel_message_id"] = int(resp["id"])
                    self.save_config_data(all_configs)
            except Exception:
                pass

    async def update_voice_panel(self, guild: discord.Guild):
        """Update data panel voice secara berkala dengan sistem Self-Healing (otomatis buat ulang jika terhapus)."""
        if not self._is_active_leader():
            return
        guild_id = str(guild.id)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})
        panel_id = guild_config.get("voice_panel_message_id")
        channel_id = guild_config.get("voice_panel_channel_id")

        if not channel_id:
            return

        channel = guild.get_channel(channel_id)
        if not channel:
            return

        lock = self._voice_panel_locks.setdefault(guild_id, asyncio.Lock())
        if lock.locked():
            return
        async with lock:
            panel_message = None
            if panel_id:
                try:
                    panel_message = await channel.fetch_message(panel_id)
                except discord.NotFound:
                    panel_message = None
                except Exception:
                    return

            await self._resolve_panel_member_names(guild, self._collect_top_voice_uids(guild))
            card = self.build_voice_panel_card(guild)
            from cogs.v2_layout import send_v2_message, edit_v2_message

            if panel_message is None or (channel.last_message_id and channel.last_message_id != panel_id):
                if panel_message:
                    try:
                        await panel_message.delete()
                    except Exception:
                        pass
                resp = await send_v2_message(self.bot, channel.id, [card])
                if resp and isinstance(resp, dict) and "id" in resp and "error_msg" not in resp:
                    guild_config["voice_panel_message_id"] = int(resp["id"])
                    self.save_config_data(all_configs)
                return

            try:
                resp = await edit_v2_message(self.bot, channel.id, panel_message.id, [card])
                if not resp or (isinstance(resp, dict) and "error_msg" in resp):
                    try:
                        await panel_message.delete()
                    except Exception:
                        pass
                    new_resp = await send_v2_message(self.bot, channel.id, [card])
                    if new_resp and isinstance(new_resp, dict) and "id" in new_resp and "error_msg" not in new_resp:
                        guild_config["voice_panel_message_id"] = int(new_resp["id"])
                        self.save_config_data(all_configs)
            except Exception:
                pass

    @commands.hybrid_command(name="voicepanel", description="Pasang panel leaderboard dan aktivitas voice server yang otomatis ter-update.")
    @commands.has_permissions(manage_guild=True)
    async def voicepanel(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        guild = ctx.guild
        guild_id = str(guild.id)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.setdefault(guild_id, {})

        old_panel_id = guild_config.get("voice_panel_message_id")
        old_channel_id = guild_config.get("voice_panel_channel_id")
        if old_panel_id and old_channel_id:
            old_channel = guild.get_channel(old_channel_id)
            if old_channel:
                try:
                    old_msg = await old_channel.fetch_message(old_panel_id)
                    await old_msg.delete()
                except Exception:
                    pass

        await self._resolve_panel_member_names(guild, self._collect_top_voice_uids(guild))
        card = self.build_voice_panel_card(guild)
        from cogs.v2_layout import send_v2_message
        resp = await send_v2_message(self.bot, ctx.channel.id, [card])
        if resp and isinstance(resp, dict) and "id" in resp and "error_msg" not in resp:
            guild_config["voice_panel_message_id"] = int(resp["id"])
            guild_config["voice_panel_channel_id"] = ctx.channel.id
            self.save_config_data(all_configs)
            await ctx.send("✅ Panel aktivitas voice berhasil dipasang di channel ini dan akan selalu berada di posisi terbawah.", ephemeral=True)
        else:
            await ctx.send("❌ Gagal memasang panel voice. Silakan coba beberapa saat lagi.", ephemeral=True)

    @commands.command(name="removevoicepanel", aliases=["voicepanel_remove"], description="Hapus dan nonaktifkan panel aktivitas voice di server ini")
    @commands.has_permissions(manage_guild=True)
    async def voicepanel_remove(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        guild = ctx.guild
        guild_id = str(guild.id)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.setdefault(guild_id, {})
        panel_id = guild_config.get("voice_panel_message_id")
        channel_id = guild_config.get("voice_panel_channel_id")

        if panel_id and channel_id:
            channel = guild.get_channel(channel_id)
            if channel:
                try:
                    msg = await channel.fetch_message(panel_id)
                    await msg.delete()
                except Exception:
                    pass

        guild_config["voice_panel_message_id"] = None
        guild_config["voice_panel_channel_id"] = None
        self.save_config_data(all_configs)
        await ctx.send("✅ Panel aktivitas voice berhasil dinonaktifkan.", ephemeral=True)

    @commands.hybrid_command(name="voicetime", description="Cek total durasi aktif di voice channel server ini")
    @app_commands.describe(member="Member yang ingin dicek waktu voice-nya (kosongkan untuk diri sendiri)")
    async def voicetime(self, ctx: commands.Context, member: discord.Member = None):
        target = member or ctx.author
        guild_id = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})
        user_data = data.get(str(target.id), {})

        v_time = user_data.get("voice_time", 0)
        w_time = user_data.get("weekly_voice_time", 0)

        all_v = sorted([(uid, ud.get("voice_time", 0)) for uid, ud in data.items()], key=lambda x: x[1], reverse=True)
        rank_no = "N/A"
        for idx, (uid, _) in enumerate(all_v, start=1):
            if uid == str(target.id):
                rank_no = f"#{idx}"
                break

        current_vc = target.voice.channel if target.voice else None
        status_text = f"🟢 Sedang online di **#{current_vc.name}**" if current_vc else "⚪ Sedang tidak berada di Voice Channel"

        embed = discord.Embed(
            title=f"🎙️ Statistik Voice • {target.display_name}",
            color=0x2ECC71 if current_vc else discord.Color.blue(),
            timestamp=datetime.now()
        )
        if target.avatar:
            embed.set_thumbnail(url=target.avatar.url)
        embed.add_field(name="⏱️ Total Waktu Voice (All-Time)", value=f"**{format_voice_duration(v_time)}**", inline=True)
        embed.add_field(name="⚡ Waktu Minggu Ini", value=f"**{format_voice_duration(w_time)}**", inline=True)
        embed.add_field(name="🏆 Peringkat Voice Server", value=f"**{rank_no}** dari {len(all_v)} member", inline=True)
        embed.add_field(name="📡 Status Voice Saat Ini", value=status_text, inline=False)
        embed.set_footer(text="Gunakan /voicepanel untuk memasang papan leaderboard voice lengkap.")
        await ctx.send(embed=embed)

    @commands.command(name="addvoicetime", description="Tambahkan durasi voice untuk diri sendiri atau member lain")
    async def addvoicetime(
        self,
        ctx: commands.Context,
        jam: int = 0,
        menit: int = 0,
        detik: int = 0,
        member: discord.Member = None,
        weekly: bool = True
    ):
        await ctx.defer(ephemeral=True)
        is_bot_owner = await self.bot.is_owner(ctx.author)
        if not is_bot_owner and ctx.author.id != ctx.guild.owner_id:
            return await ctx.send("❌ Perintah ini khusus untuk Owner bot / Server!", ephemeral=True)

        total_sec = (jam * 3600) + (menit * 60) + detik
        if total_sec <= 0:
            return await ctx.send("❌ Masukkan durasi yang valid (minimal 1 detik/menit/jam)!", ephemeral=True)

        target = member or ctx.author
        guild_id = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.setdefault(guild_id, {})
        user_data = data.setdefault(str(target.id), {"exp": 0, "weekly_exp": 0, "level": 0, "badges": []})
        user_data["display_name"] = target.display_name

        user_data.setdefault("voice_time", 0)
        user_data["voice_time"] += total_sec

        if weekly:
            user_data.setdefault("weekly_voice_time", 0)
            user_data["weekly_voice_time"] += total_sec

        self.save_level_data(all_level_data)

        try:
            await self.update_voice_panel(ctx.guild)
        except Exception:
            pass

        added_str = format_voice_duration(total_sec)
        total_all_str = format_voice_duration(user_data["voice_time"])
        total_weekly_str = format_voice_duration(user_data.get("weekly_voice_time", 0))

        await ctx.send(
            f"✅ **Durasi voice berhasil ditambahkan!**\n"
            f"• **Target:** {target.mention}\n"
            f"• **Penambahan:** `+{added_str}`\n"
            f"• **Total All-Time:** `{total_all_str}`\n"
            f"• **Total Mingguan:** `{total_weekly_str}`",
            ephemeral=True
        )

    @commands.command(name="setvoicetime", description="Atur total durasi voice diri sendiri atau member lain ke angka tertentu")
    async def setvoicetime(
        self,
        ctx: commands.Context,
        jam: int = 0,
        menit: int = 0,
        detik: int = 0,
        member: discord.Member = None,
        weekly: bool = True
    ):
        await ctx.defer(ephemeral=True)
        is_bot_owner = await self.bot.is_owner(ctx.author)
        if not is_bot_owner and ctx.author.id != ctx.guild.owner_id:
            return await ctx.send("❌ Perintah ini khusus untuk Owner bot / Server!", ephemeral=True)

        total_sec = (jam * 3600) + (menit * 60) + detik
        if total_sec < 0:
            return await ctx.send("❌ Durasi tidak boleh negatif!", ephemeral=True)

        target = member or ctx.author
        guild_id = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.setdefault(guild_id, {})
        user_data = data.setdefault(str(target.id), {"exp": 0, "weekly_exp": 0, "level": 0, "badges": []})
        user_data["display_name"] = target.display_name

        user_data["voice_time"] = total_sec
        if weekly:
            user_data["weekly_voice_time"] = total_sec

        self.save_level_data(all_level_data)

        try:
            await self.update_voice_panel(ctx.guild)
        except Exception:
            pass

        set_str = format_voice_duration(total_sec)
        await ctx.send(
            f"✅ **Durasi voice berhasil diatur!**\n"
            f"• **Target:** {target.mention}\n"
            f"• **Total Durasi:** `{set_str}`\n"
            f"• **Termasuk Mingguan:** `{'Ya' if weekly else 'Tidak'}`",
            ephemeral=True
        )

    @commands.hybrid_command(
        name="setchannelrecord",
        description="Atur atau adopsi rekor voice channel terlama server (bisa untuk room yang sedang berjalan)"
    )
    @commands.has_permissions(administrator=True)
    @app_commands.describe(
        channel="Voice channel yang memegang rekor",
        jam="Jumlah jam durasi rekor",
        menit="Jumlah menit durasi rekor",
        detik="Jumlah detik durasi rekor",
        sedang_aktif="Apakah sesi voice di channel ini sedang aktif berjalan sekarang? (Default: True)"
    )
    async def setchannelrecord(
        self,
        ctx: commands.Context,
        channel: discord.VoiceChannel,
        jam: int = 0,
        menit: int = 0,
        detik: int = 0,
        sedang_aktif: bool = True
    ):
        await ctx.defer(ephemeral=True)
        is_bot_owner = await self.bot.is_owner(ctx.author)
        if not is_bot_owner and ctx.author.id != ctx.guild.owner_id and not ctx.author.guild_permissions.administrator:
            return await ctx.send("❌ Perintah ini khusus untuk Administrator atau Owner bot/Server!", ephemeral=True)

        total_sec = (jam * 3600) + (menit * 60) + detik
        if total_sec < 0:
            return await ctx.send("❌ Durasi tidak boleh negatif!", ephemeral=True)

        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.setdefault(guild_id, {})
        records = guild_config.setdefault("voice_records", {})

        records["longest_session"] = {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "duration_seconds": total_sec,
            "is_active_now": sedang_aktif,
            "updated_at": datetime.utcnow().isoformat()
        }

        if sedang_aktif:
            self._channel_voice_sessions[(guild_id, channel.id)] = total_sec
        else:
            self._channel_voice_sessions.pop((guild_id, channel.id), None)

        self.save_config_data(all_configs)

        try:
            await self.update_voice_panel(ctx.guild)
        except Exception:
            pass

        dur_str = format_voice_duration(total_sec)
        status_info = "Sedang Berjalan (akan terus bertambah setiap menit jika ada member di room)" if sedang_aktif else "Tercatat sebagai rekor selesai"

        await ctx.send(
            f"✅ **Rekor voice channel server berhasil diatur!**\n"
            f"• **Channel:** {channel.mention}\n"
            f"• **Durasi Rekor:** `{dur_str}`\n"
            f"• **Status:** {status_info}",
            ephemeral=True
        )

    @commands.hybrid_command(name="voicerecord", description="Cek rekor durasi sesi voice channel terlama di server ini")
    async def voicerecord(self, ctx: commands.Context):
        await ctx.defer()
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})
        records = guild_config.get("voice_records", {})
        longest = records.get("longest_session", {})

        dur_sec = longest.get("duration_seconds", 0)
        ch_name = longest.get("channel_name")
        ch_id = longest.get("channel_id")
        is_active = longest.get("is_active_now", False)

        embed = discord.Embed(
            title=f"🏆 Rekor Voice Channel Terlama | {ctx.guild.name}",
            color=0xF1C40F,
            timestamp=datetime.now()
        )
        if ctx.guild.icon:
            embed.set_thumbnail(url=ctx.guild.icon.url)

        if dur_sec > 0 and (ch_name or ch_id):
            channel_obj = ctx.guild.get_channel(ch_id) if ch_id else None
            ch_mention = channel_obj.mention if channel_obj else (f"#{ch_name}" if ch_name else f"<#{ch_id}>")
            dur_str = format_voice_duration(dur_sec)
            status_text = "🔥 **Sedang Berjalan Sekarang**" if is_active else "🏁 **Rekor Selesai Tercatat**"

            embed.add_field(name="🎙️ Channel Pemegang Rekor", value=ch_mention, inline=True)
            embed.add_field(name="⏱️ Durasi Rekor", value=f"`{dur_str}`", inline=True)
            embed.add_field(name="📡 Status Sesi", value=status_text, inline=False)
            embed.set_footer(text="Gunakan /voicepanel untuk melihat papan live activity.")
        else:
            embed.description = "Belum ada rekor sesi voice channel yang tercatat di server ini."
            embed.set_footer(text="Rekor akan otomatis tercatat saat member aktif di voice channel.")

        await ctx.send(embed=embed)

    def restore_voice_sessions(self):
        """Memulihkan sesi aktif voice dari MongoDB agar continuous session tidak ter-reset saat bot restart."""
        mongo_client = getattr(self.bot, 'mongo_client', None)
        active_docs = {}
        if mongo_client:
            try:
                col = mongo_client.get_database("rtmbot")["active_voice_sessions"]
                active_docs = {d["_id"]: d.get("start_time", time.time()) for d in col.find()}
            except Exception:
                pass

        now = time.time()
        current_voice_uids = set()
        for guild in self.bot.guilds:
            for vc in guild.voice_channels:
                for member in vc.members:
                    if member.bot:
                        continue
                    uid_str = str(member.id)
                    current_voice_uids.add(uid_str)
                    if member.id in self._voice_active_sessions:
                        continue
                    if uid_str in active_docs and self._is_valid_session_start(active_docs[uid_str], now):
                        self._voice_active_sessions[member.id] = float(active_docs[uid_str])
                    else:
                        self._voice_active_sessions[member.id] = now
                        if mongo_client:
                            def _sync_new(u_id, g_id, c_id, s_t):
                                try:
                                    mongo_client.get_database("rtmbot")["active_voice_sessions"].replace_one(
                                        {"_id": u_id},
                                        {"_id": u_id, "start_time": s_t, "guild_id": g_id, "channel_id": c_id},
                                        upsert=True
                                    )
                                except Exception:
                                    pass
                            threading.Thread(target=_sync_new, args=(uid_str, str(guild.id), str(vc.id), now), daemon=True).start()

        if mongo_client and active_docs:
            stale_uids = [uid for uid in active_docs.keys() if uid not in current_voice_uids]
            if stale_uids:
                def _clean_stale(stales):
                    try:
                        mongo_client.get_database("rtmbot")["active_voice_sessions"].delete_many({"_id": {"$in": stales}})
                    except Exception:
                        pass
                threading.Thread(target=_clean_stale, args=(stale_uids,), daemon=True).start()

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        """Mencatat durasi voice saat user join/leave dengan presisi dan menyimpan data seketika."""
        if member.bot or not self._is_active_leader():
            return

        guild = member.guild
        now = time.time()

        if before.channel is None and after.channel is not None:
            if not (guild.afk_channel and after.channel.id == guild.afk_channel.id):
                self._voice_active_sessions[member.id] = now
                mongo_client = getattr(self.bot, 'mongo_client', None)
                if mongo_client:
                    def _save_active():
                        try:
                            mongo_client.get_database("rtmbot")["active_voice_sessions"].replace_one(
                                {"_id": str(member.id)},
                                {"_id": str(member.id), "start_time": now, "guild_id": str(guild.id), "channel_id": str(after.channel.id)},
                                upsert=True
                            )
                        except Exception:
                            pass
                    threading.Thread(target=_save_active, daemon=True).start()

        elif before.channel is not None and (after.channel is None or (guild.afk_channel and after.channel.id == guild.afk_channel.id)):
            join_time = self._voice_active_sessions.pop(member.id, None)
            mongo_client = getattr(self.bot, 'mongo_client', None)
            if mongo_client:
                def _remove_active():
                    try:
                        mongo_client.get_database("rtmbot")["active_voice_sessions"].delete_one({"_id": str(member.id)})
                    except Exception:
                        pass
                threading.Thread(target=_remove_active, daemon=True).start()

            if self._is_valid_session_start(join_time, now):
                elapsed = int(now - float(join_time))
                if 0 < elapsed <= 30 * 86400:
                    all_level_data = load_json(LEVEL_FILE)
                    data = all_level_data.setdefault(str(guild.id), {})
                    user_data = data.setdefault(str(member.id), {"exp": 0, "weekly_exp": 0, "level": 0, "badges": []})
                    user_data["display_name"] = member.display_name
                    user_data["last_single_session"] = elapsed
                    user_data.setdefault("longest_single_session", 0)
                    if elapsed > user_data["longest_single_session"]:
                        user_data["longest_single_session"] = elapsed

                    rem_seconds = elapsed % 60
                    if rem_seconds > 0:
                        user_data.setdefault("voice_time", 0)
                        user_data["voice_time"] += rem_seconds
                        user_data.setdefault("weekly_voice_time", 0)
                        user_data["weekly_voice_time"] += rem_seconds
                    self.save_level_data(all_level_data)
