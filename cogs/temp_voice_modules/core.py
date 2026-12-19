from .common import *
from .views import *


class DynamicVoiceCoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.guild_config = load_guild_config()
        self.active_temp_channels = load_temp_channels()
        self.bot.add_view(VCControlView(self))
        self.cleanup_task.start()

    def cog_unload(self):
        self.cleanup_task.cancel()

    async def deep_clean_ghost_channels(self):
        orphans = []
        for ch_id_str, ch_info in list(self.active_temp_channels.items()):
            try:
                ch_id = int(ch_id_str)
                g_id = int(ch_info.get("guild_id", 0))
                cfg = self.guild_config.get(str(g_id), {})
                trigger_vc_id = cfg.get("trigger_vc_id")
                if trigger_vc_id and ch_id == int(trigger_vc_id):
                    orphans.append(ch_id_str)
                    continue
                guild = self.bot.get_guild(g_id)
                if not guild:
                    continue
                channel = guild.get_channel(ch_id)
                if not channel or not isinstance(channel, discord.VoiceChannel):
                    orphans.append(ch_id_str)
                    continue

                humans = [m for m in channel.members if not m.bot]
                if len(humans) == 0:
                    try:
                        await channel.delete(reason="Pembersihan otomatis: channel suara sementara kosong.")
                    except (discord.NotFound, discord.Forbidden):
                        pass
                    except Exception:
                        pass
                    orphans.append(ch_id_str)
                else:
                    current_owner_id = ch_info.get("owner_id")
                    if not any(str(m.id) == current_owner_id for m in humans):
                        new_owner = humans[0]
                        self.active_temp_channels[ch_id_str]["owner_id"] = str(new_owner.id)
            except Exception:
                orphans.append(ch_id_str)

        for o in orphans:
            self.active_temp_channels.pop(o, None)

        if orphans:
            save_temp_channels(self.active_temp_channels)

    @tasks.loop(seconds=30)
    async def cleanup_task(self):
        await self.deep_clean_ghost_channels()

    @cleanup_task.before_loop
    async def before_cleanup_task(self):
        await self.bot.wait_until_ready()
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return
        await self.deep_clean_ghost_channels()

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return

        if before.channel and str(before.channel.id) in self.active_temp_channels:
            human_members = [m for m in before.channel.members if not m.bot]
            vc_id_str = str(before.channel.id)
            if not human_members:
                try:
                    await before.channel.delete(reason="Channel suara kosong (semua anggota keluar).")
                except (discord.NotFound, discord.Forbidden):
                    pass
                except Exception:
                    pass
                self.active_temp_channels.pop(vc_id_str, None)
                save_temp_channels(self.active_temp_channels)
            else:
                current_owner_id = self.active_temp_channels.get(vc_id_str, {}).get("owner_id")
                if str(member.id) == current_owner_id:
                    new_owner = human_members[0]
                    self.active_temp_channels[vc_id_str]["owner_id"] = str(new_owner.id)
                    save_temp_channels(self.active_temp_channels)
                    try:
                        await before.channel.set_permissions(
                            new_owner,
                            connect=True, speak=True, send_messages=True, view_channel=True,
                            manage_channels=True, manage_roles=True,
                            mute_members=True, deafen_members=True, move_members=True
                        )
                        embed = discord.Embed(
                            title="👑 Kepemilikan Dialihkan",
                            description=f"Pemilik sebelumnya meninggalkan ruangan. Kepemilikan ruangan sekarang dialihkan ke {new_owner.mention}.",
                            color=0xFEE75C
                        )
                        await before.channel.send(embed=embed)
                    except Exception:
                        pass

        guild_id_str = str(member.guild.id)
        config = self.guild_config.get(guild_id_str, {})
        trigger_vc_id = config.get('trigger_vc_id')
        target_cat_id = config.get('target_category_id')

        if not trigger_vc_id or not target_cat_id:
            return

        if after.channel and after.channel.id == trigger_vc_id:
            if ENABLE_SCHEDULED_CREATION:
                now = datetime.now()
                start_time = now.replace(hour=CREATION_START_TIME[0], minute=CREATION_START_TIME[1], second=0, microsecond=0)
                end_time = now.replace(hour=CREATION_END_TIME[0], minute=CREATION_END_TIME[1], second=0, microsecond=0)
                if CREATION_END_TIME < CREATION_START_TIME:
                    if now < start_time and now > end_time:
                        return await self.send_scheduled_message(member, "Bot: Maaf, pembuatan channel pribadi hanya tersedia pada waktu yang ditentukan.")
                elif not (start_time <= now <= end_time):
                    return await self.send_scheduled_message(member, "Bot: Maaf, pembuatan channel pribadi hanya tersedia pada waktu yang ditentukan.")

            for ch_id_str, ch_info in list(self.active_temp_channels.items()):
                if not isinstance(ch_info, dict):
                    continue
                if ch_info.get("owner_id") == str(member.id) and ch_info.get("guild_id") == guild_id_str:
                    existing_channel = member.guild.get_channel(int(ch_id_str))
                    if existing_channel:
                        try:
                            await member.move_to(existing_channel)
                            return
                        except Exception:
                            return
                    else:
                        self.active_temp_channels.pop(ch_id_str, None)
                        save_temp_channels(self.active_temp_channels)

            guild = member.guild
            category = guild.get_channel(target_cat_id)
            if not category or not isinstance(category, discord.CategoryChannel):
                try: await member.send("Bot: Gagal membuat channel suara pribadi. Kategori target tidak valid.")
                except discord.Forbidden: pass
                try: await member.move_to(None)
                except Exception: pass
                return

            current_category_channels = [ch for ch in category.voice_channels if ch.name.startswith("Music ") or ch.name.startswith("Voice ")]
            next_channel_number = len(current_category_channels) + 1
            new_channel_name = f"Voice {next_channel_number}"

            try:
                everyone_role = guild.default_role
                overwrites = {
                    everyone_role: discord.PermissionOverwrite(connect=False, speak=True, view_channel=True),
                    guild.me: discord.PermissionOverwrite(connect=True, speak=True, send_messages=True, view_channel=True, read_message_history=True),
                    member: discord.PermissionOverwrite(
                        connect=True, speak=True, send_messages=True, view_channel=True,
                        manage_channels=True, manage_roles=True,
                        mute_members=True, deafen_members=True, move_members=True
                    )
                }

                bitrate_to_set = guild.bitrate_limit
                bitrate_kbps = bitrate_to_set // 1000

                new_vc = await guild.create_voice_channel(
                    name=new_channel_name,
                    category=category,
                    user_limit=0,
                    overwrites=overwrites,
                    bitrate=bitrate_to_set,
                    rtc_region=TARGET_REGION,
                    reason=f"{member.display_name} membuat ruangan suara sementara."
                )

                await member.move_to(new_vc)
                self.active_temp_channels[str(new_vc.id)] = {"owner_id": str(member.id), "guild_id": guild_id_str}
                save_temp_channels(self.active_temp_channels)

                sent_panel = False
                if build_v2_card and send_v2_message:
                    try:
                        buttons = [
                            {"label": "Kunci / Buka Gembok", "emoji": "🔒", "style": 2, "custom_id": "vc:toggle_lock"},
                            {"label": "Batas Kursi", "emoji": "👥", "style": 2, "custom_id": "vc:set_limit"},
                            {"label": "Ganti Nama", "emoji": "✏️", "style": 2, "custom_id": "vc:rename"},
                            {"label": "Tutup Ruangan", "emoji": "🛑", "style": 4, "custom_id": "vc:delete"},
                            {"label": "Beri Akses Teman", "emoji": "➕", "style": 1, "custom_id": "vc:grant_friend"},
                            {"label": "Ketuk Pintu", "emoji": "🚪", "style": 2, "custom_id": "vc:knock_action"},
                            {"label": "Mode Siluman", "emoji": "👻", "style": 2, "custom_id": "vc:toggle_ghost"},
                            {"label": "Usir Member", "emoji": "👢", "style": 2, "custom_id": "vc:kick"},
                            {"label": "Klaim Pemilik", "emoji": "👑", "style": 2, "custom_id": "vc:claim"}
                        ]

                        donation_file_path = 'data/donation_buttons.json'
                        if os.path.exists(donation_file_path):
                            try:
                                with open(donation_file_path, 'r', encoding='utf-8') as f:
                                    donation_data = json.load(f)
                                    for button_data in donation_data:
                                        buttons.append({
                                            "label": button_data['label'],
                                            "style": 5,
                                            "url": button_data['url']
                                        })
                            except Exception:
                                pass

                        card_json = build_v2_card(
                            title="🎙️ Ruang Suara Pribadi",
                            description=(
                                f"Selamat datang di {new_vc.name}, <@{member.id}>!\n"
                                f"Ruangan ini sepenuhnya milikmu.\n"
                                f"Bitrate: **{bitrate_kbps} kbps** | Region: **{TARGET_REGION.upper()}**\n\n"
                                f"**🎮 Kontrol Ruangan Cepat:**\n"
                                f"🔒 **Kunci / Buka Gembok**: Mengatur perizinan masuk ruangan.\n"
                                f"👥 **Batas Kursi**: Pilih preset kapasitas instan (Duet, Squad, Bebas).\n"
                                f"✏️ **Ganti Nama**: Mengubah nama ruanganmu.\n"
                                f"➕ **Beri Akses Teman**: Pilih teman untuk langsung diberi akses masuk & bicara.\n"
                                f"🚪 **Ketuk Pintu**: Teman di luar bisa meminta izin masuk.\n"
                                f"👻 **Mode Siluman**: Sembunyikan ruangan dari sidebar server.\n"
                                f"👢 **Usir Member**: Tendang penyusup dari ruangan.\n"
                                f"👑 **Klaim Pemilik**: Ambil alih ruangan jika pemilik sebelumnya keluar.\n"
                                f"🛑 **Tutup Ruangan**: Menutup dan menghapus ruangan ini seketika.\n\n"
                                f"*Ruangan akan otomatis dihapus jika seluruh anggota keluar.*"
                            ),
                            color=0x2ecc71,
                            buttons=buttons
                        )
                        resp = await send_v2_message(self.bot, new_vc.id, components=[card_json])
                        if resp and not (isinstance(resp, dict) and "error_msg" in resp):
                            sent_panel = True
                    except Exception:
                        sent_panel = False

                if not sent_panel:
                    embed = discord.Embed(
                        title="🎙️ Ruang Suara Pribadi",
                        description=(
                            f"Selamat datang di {new_vc.name}, {member.mention}! Kamu adalah pemilik channel ini.\n"
                            f"Bitrate: **{bitrate_kbps} kbps** | Region: **{TARGET_REGION.upper()}**\n\n"
                            f"Gunakan tombol di bawah untuk mengelola ruanganmu dengan mudah.\n"
                            f"*Ruangan akan otomatis dihapus saat kosong.*"
                        ),
                        color=discord.Color.green()
                    )
                    view = VCControlView(self)
                    await new_vc.send(embed=embed, view=view)
            except discord.Forbidden:
                try: await member.send("Bot: Gagal membuat channel suara pribadi, pastikan bot memiliki izin yang cukup.")
                except discord.Forbidden: pass
                try: await member.move_to(None)
                except Exception: pass
            except Exception as e:
                try: await member.send(f"Bot: Terjadi kesalahan saat membuat channel pribadi: {e}")
                except discord.Forbidden: pass
                try: await member.move_to(None)
                except Exception: pass

    async def send_scheduled_message(self, member, message_content):
        try:
            await member.move_to(None)
        except Exception:
            pass
        try:
            await member.send(message_content)
        except discord.Forbidden:
            pass

    def is_owner_vc(self, ctx):
        if not ctx.author.voice or not ctx.author.voice.channel:
            return False
        channel_id_str = str(ctx.author.voice.channel.id)
        guild_id_str = str(ctx.guild.id)
        if channel_id_str not in self.active_temp_channels:
            return False
        channel_info = self.active_temp_channels[channel_id_str]
        if channel_info.get("guild_id") != guild_id_str:
            return False
        return channel_info.get("owner_id") == str(ctx.author.id)

    def is_owner_vc_by_interaction(self, interaction):
        if not interaction.user.voice or not interaction.user.voice.channel:
            return False
        channel_id_str = str(interaction.user.voice.channel.id)
        guild_id_str = str(interaction.guild.id)
        if channel_id_str not in self.active_temp_channels:
            return False
        channel_info = self.active_temp_channels[channel_id_str]
        if channel_info.get("guild_id") != guild_id_str:
            return False
        return channel_info.get("owner_id") == str(interaction.user.id)

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        if ctx.cog != self:
            return

        try:
            if isinstance(error, commands.CheckFailure):
                await ctx.send("Bot: Kamu harus berada di channel suara pribadi milikmu untuk menggunakan perintah ini.", ephemeral=True)
            elif isinstance(error, commands.MissingRequiredArgument):
                await ctx.send(f"Bot: Argumen tidak lengkap. Contoh penggunaan: !{ctx.command.name} {ctx.command.signature}", ephemeral=True)
            elif isinstance(error, commands.BadArgument):
                await ctx.send("Bot: Argumen tidak valid.", ephemeral=True)
            elif isinstance(error, discord.Forbidden):
                await ctx.send("Bot: Bot tidak memiliki izin yang diperlukan.", ephemeral=True)
        except Exception:
            pass
