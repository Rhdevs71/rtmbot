from .common import *
from .views import *


class WerewolfCommandsMixin:
    @commands.group(name="ww", invoke_without_command=True, help="Kumpulan perintah untuk game Werewolf. Gunakan `!ww help` untuk melihat semua perintah.")
    async def werewolf_group(self, ctx):
        print(f"[{datetime.now()}] [DEBUG WW] Command !ww (group) dipanggil oleh {ctx.author.display_name}. Subcommand tidak ditentukan.")
        if ctx.invoked_subcommand is None:
            await self.join_werewolf(ctx)

    @werewolf_group.command(name="join", help="Bergabung ke antrean game Werewolf.")
    async def join_werewolf(self, ctx):
        print(f"[{datetime.now()}] [DEBUG WW] Command !ww join dipanggil oleh {ctx.author.display_name} di {ctx.channel.name}.")
        if ctx.channel.id in self.active_games:
            return await ctx.send("Sudah ada game aktif di channel ini. Kamu tidak bisa bergabung sekarang.", ephemeral=True)

        if not ctx.guild:
            return await ctx.send("Werewolf hanya bisa dimainkan di server Discord.", ephemeral=True)

        channel_id = ctx.channel.id

        if channel_id not in self.werewolf_join_queues:
            self.werewolf_join_queues[channel_id] = []

        if ctx.author not in self.werewolf_join_queues[channel_id]:
            self.werewolf_join_queues[channel_id].append(ctx.author)
            current_players = len(self.werewolf_join_queues[channel_id])
            await ctx.send(f"**{ctx.author.display_name}** telah bergabung ke antrean Werewolf! ({current_players} pemain dalam antrean)")
            print(f"[{datetime.now()}] [DEBUG WW] {ctx.author.display_name} bergabung antrean Werewolf di channel {channel_id}.")

            global_config = self.global_werewolf_config.get('default_config', {})
            min_players_for_game = global_config.get('min_players', 3)

            if current_players >= min_players_for_game:
                await ctx.send(f"Antrean mencapai {current_players} pemain! Ketik `!ww mulai` untuk memulai game sekarang!", delete_after=30)
                print(f"[{datetime.now()}] [DEBUG WW] Antrean cukup, minta host untuk memulai.")
        else:
            await ctx.send(f"Kamu sudah ada di antrean Werewolf.", ephemeral=True)

    @werewolf_group.command(name="keluar", help="Keluar dari antrean game Werewolf.")
    async def leave_werewolf(self, ctx):
        print(f"[{datetime.now()}] [DEBUG WW] Command !ww keluar dipanggil oleh {ctx.author.display_name} di {ctx.channel.name}.")
        channel_id = ctx.channel.id
        if channel_id in self.werewolf_join_queues and ctx.author in self.werewolf_join_queues[channel_id]:
            self.werewolf_join_queues[channel_id].remove(ctx.author)
            current_players = len(self.werewolf_join_queues[channel_id])
            await ctx.send(f"**{ctx.author.display_name}** telah keluar dari antrean Werewolf. ({current_players} pemain tersisa)")
            print(f"[{datetime.now()}] [DEBUG WW] {ctx.author.display_name} keluar antrean Werewolf di channel {channel_id}.")
            if current_players == 0:
                del self.werewolf_join_queues[channel_id]
        else:
            await ctx.send("Kamu tidak ada di antrean Werewolf.", ephemeral=True)

    @werewolf_group.command(name="set", help="[Admin Server] Atur peran default untuk game Werewolf global.")
    @commands.has_permissions(manage_guild=True)
    async def set_werewolf_config(self, ctx):
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Command !ww set dipanggil oleh {ctx.author.display_name} di channel: {ctx.channel.name} ({ctx.channel.id}).")

        game_state = self.werewolf_game_states.get(ctx.channel.id)

        total_players_for_setup = len(self.werewolf_join_queues.get(ctx.channel.id, []))
        if game_state:
            total_players_for_setup = len(game_state['players'])

        if total_players_for_setup == 0:
            total_players_for_setup = self.global_werewolf_config.get('default_config', {}).get('min_players', 3)
            await ctx.send(f"Antrean pemain kosong. Mengatur peran untuk minimal {total_players_for_setup} pemain. Anda bisa mengubah ini nanti.", delete_after=15)
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Antrean kosong, mengatur peran untuk minimal {total_players_for_setup} pemain.")

        initial_view = WerewolfRoleSetupView(self, ctx.channel.id, total_players_for_setup, self.global_werewolf_config.get('default_config', {}))
        message = await ctx.send(embed=initial_view.create_embed(), view=initial_view)
        if game_state:
            game_state['last_role_setup_message'] = message
        self.active_werewolf_setup_messages[ctx.channel.id] = message.id
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Menu setup Werewolf dikirim ke channel {ctx.channel.name}.")

    @werewolf_group.command(name="mulai", help="[Host] Memulai game Werewolf dengan pemain di antrean.")
    @commands.cooldown(1, 30, commands.BucketType.channel)
    async def force_start_werewolf_game(self, ctx):
        print(f"[{datetime.now()}] [DEBUG WW] Command !ww mulai dipanggil oleh {ctx.author.display_name} di {ctx.channel.name}.")
        if await self._check_mimic_attack(ctx): return
        if not await self.start_game_check_global(ctx): return

        channel_id = ctx.channel.id
        guild = ctx.guild

        if channel_id not in self.werewolf_join_queues or not self.werewolf_join_queues[channel_id]:
            return await ctx.send("Tidak ada pemain di antrean untuk memulai game. Gunakan `!ww` dulu!", ephemeral=True)

        queued_players = self.werewolf_join_queues[channel_id]

        if not ctx.author.voice or not ctx.author.voice.channel:
            return await ctx.send("Untuk memulai Werewolf, kamu (host) harus berada di **voice channel**!", ephemeral=True)

        vc_channel = ctx.author.voice.channel

        game_players_raw = [m for m in vc_channel.members if not m.bot and m in queued_players]

        global_config_data = self.global_werewolf_config.get('default_config', {})
        min_players_for_game = global_config_data.get('min_players', 3)

        if len(game_players_raw) < min_players_for_game:
            return await ctx.send(f"Jumlah pemain di voice channel ({len(game_players_raw)}) terlalu sedikit untuk memulai game Werewolf. Minimal {min_players_for_game} pemain aktif!", ephemeral=True)

        confirm_embed = discord.Embed(
            title="Konfirmasi Mulai Game Werewolf",
            description=(f"Akan memulai game Werewolf dengan **{len(game_players_raw)} pemain** yang saat ini berada di voice channel **{vc_channel.name}**.\n\n"
                         "Pemain yang akan bermain:\n" + "\n".join([p.mention for p in game_players_raw])),
            color=discord.Color.orange()
        )
        confirm_embed.set_footer(text="Tekan ✅ untuk konfirmasi, ❌ untuk batal. (30 detik)")

        confirmation_msg = await ctx.send(embed=confirm_embed)
        await confirmation_msg.add_reaction("✅")
        await confirmation_msg.add_reaction("❌")

        try:
            reaction, user = await self.bot.wait_for(
                'reaction_add',
                timeout=30.0,
                check=lambda r, u: u == ctx.author and str(r.emoji) in ["✅", "❌"] and r.message.id == confirmation_msg.id
            )
            if str(reaction.emoji) == "❌":
                await ctx.send("Memulai game Werewolf dibatalkan.", delete_after=10)
                await confirmation_msg.delete()
                self.active_games.discard(channel_id)
                print(f"[{datetime.now()}] [DEBUG WW] Konfirmasi batal oleh host.")
                return
            await confirmation_msg.delete()
            print(f"[{datetime.now()}] [DEBUG WW] Konfirmasi diterima dari host.")
        except asyncio.TimeoutError:
            await ctx.send("Konfirmasi waktu habis, memulai game Werewolf dibatalkan.", delete_after=10)
            await confirmation_msg.delete()
            self.active_games.discard(channel_id)
            print(f"[{datetime.now()}] [DEBUG WW] Konfirmasi waktu habis.")
            return

        self.active_games.add(channel_id)

        if channel_id in self.werewolf_join_queues:
            del self.werewolf_join_queues[channel_id]
            print(f"[{datetime.now()}] [DEBUG WW] Antrean Werewolf dibersihkan.")

        try:
            if ctx.voice_client:
                if ctx.voice_client.channel != vc_channel:
                    await ctx.voice_client.move_to(vc_channel)
                    await ctx.send(f"Bot pindah ke voice channel: **{vc_channel.name}** untuk Werewolf.", delete_after=10)
                    print(f"[{datetime.now()}] [DEBUG WW] Bot pindah VC ke {vc_channel.name}.")
            else:
                await vc_channel.connect()
                await ctx.send(f"Bot bergabung ke voice channel: **{vc_channel.name}** untuk Werewolf.", delete_after=10)
                print(f"[{datetime.now()}] [DEBUG WW] Bot berhasil bergabung ke VC {vc_channel.name}.")

            game_state = self.werewolf_game_states.setdefault(channel_id, {})
            game_state['voice_client'] = ctx.voice_client

        except discord.Forbidden:
            print(f"[{datetime.now()}] [DEBUG WW] Bot tidak punya izin join/pindah VC. Forbidden.")
            self.end_game_cleanup_global(channel_id, game_type='werewolf')
            return await ctx.send("Bot tidak memiliki izin untuk bergabung atau pindah ke voice channel Anda. Pastikan saya memiliki izin `Connect` dan `Speak`.", ephemeral=True)
        except Exception as e:
            print(f"[{datetime.now()}] [DEBUG WW] Error saat bot bergabung/pindah VC: {e}.")
            self.end_game_cleanup_global(channel_id, game_type='werewolf')
            return await ctx.send(f"Terjadi kesalahan saat bot bergabung/pindah ke voice channel: `{e}`", ephemeral=True)

        await ctx.send("Game Werewolf akan dimulai! Bersiaplah...")
        print(f"[{datetime.now()}] [DEBUG WW] Memulai alur game Werewolf di channel {channel_id}...")

        game_state['host'] = ctx.author
        game_state['players'] = {p.id: {'obj': p, 'role': None, 'status': 'alive', 'death_reason': None, 'poison_potion_used': False, 'healing_potion_used': False, 'hunter_target': None} for p in game_players_raw}
        game_state['living_players'] = {p.id for p in game_players_raw}
        game_state['dead_players'] = set()
        game_state['main_channel'] = ctx.channel
        game_state['voice_channel'] = vc_channel
        game_state['phase'] = 'starting'
        game_state['day_num'] = 0
        game_state['killed_this_night'] = None
        game_state['voted_out_today'] = None
        game_state['role_actions_pending'] = {}
        game_state['werewolf_votes'] = {}
        game_state['timers'] = {}
        game_state['vote_message'] = None
        game_state['players_who_voted'] = set()
        game_state['player_map'] = {}
        game_state['reverse_player_map'] = {}
        game_state['werewolf_dm_thread'] = None
        game_state['total_players'] = len(game_players_raw)
        game_state['role_actions_votes'] = {}

        game_task = self.bot.loop.create_task(self._werewolf_game_flow(ctx, channel_id))
        game_state['game_task'] = game_task

    @werewolf_group.command(name="batal", help="[Host/Admin] Batalkan game Werewolf yang sedang berjalan.")
    async def cancel_werewolf_game(self, ctx):
        print(f"[{datetime.now()}] [DEBUG WW] Command !ww batal dipanggil oleh {ctx.author.display_name}.")
        channel_id = ctx.channel.id
        game_state = self.werewolf_game_states.get(channel_id)

        if not game_state:
            return await ctx.send("Tidak ada game Werewolf yang sedang berjalan di channel ini.", ephemeral=True)

        if not (ctx.author.id == game_state['host'].id or ctx.author.guild_permissions.administrator):
            return await ctx.send("Hanya host game atau administrator yang bisa membatalkan game ini.", ephemeral=True)

        await ctx.send("Game Werewolf dibatalkan secara paksa. Dunia kembali damai... untuk sementara.")
        print(f"[{datetime.now()}] [DEBUG WW] Game Werewolf di channel {channel_id} dibatalkan secara paksa.")
        self.end_game_cleanup_global(channel_id, game_type='werewolf')

    @werewolf_group.command(name="status", help="Melihat status game Werewolf saat ini.")
    async def werewolf_status(self, ctx):
        print(f"[{datetime.now()}] [DEBUG WW] Command !ww status dipanggil oleh {ctx.author.display_name}.")
        channel_id = ctx.channel.id
        game_state = self.werewolf_game_states.get(channel_id)

        if not game_state or game_state['phase'] == 'game_over':
            return await ctx.send("Tidak ada game Werewolf yang sedang berjalan di channel ini.", ephemeral=True)

        living_players_mentions = []
        for p_id in game_state['living_players']:
            player_data = game_state['players'].get(p_id)
            if player_data:
                player_member = player_data['obj']
                player_num = game_state['reverse_player_map'].get(p_id, 'N/A')
                living_players_mentions.append(f"`{player_num}` {player_member.display_name} ({player_member.mention})")
            else:
                living_players_mentions.append(f"Pemain tidak ditemukan (ID: {p_id})")

        dead_players_mentions = []
        for p_id in game_state['dead_players']:
            player_data = game_state['players'].get(p_id)
            if player_data:
                player_member = player_data['obj']
                role = player_data['role']
                dead_players_mentions.append(f"☠️ {player_member.display_name} ({role})")
            else:
                dead_players_mentions.append(f"☠️ Pemain tidak ditemukan (ID: {p_id})")

        embed = discord.Embed(
            title="🐺 Status Game Werewolf 🐺",
            description=f"Host: {game_state['host'].mention}\n"
                        f"Fase Saat Ini: **{game_state['phase'].replace('_', ' ').title()}** (Hari {game_state['day_num']})",
            color=discord.Color.purple()
        )

        embed.add_field(name="Pemain Hidup", value="\n".join(living_players_mentions) if living_players_mentions else "Tidak ada.", inline=False)
        embed.add_field(name="Pemain Mati", value="\n".join(dead_players_mentions) if dead_players_mentions else "Tidak ada.", inline=False)

        if game_state['phase'] == 'night':
            embed.set_footer(text=f"Aksi malam akan berakhir dalam {self._get_time_remaining(game_state['timers'].get('night_end_time'))}")
        elif game_state['phase'] == 'day':
            embed.set_footer(text=f"Diskusi siang akan berakhir dalam {self._get_time_remaining(game_state['timers'].get('day_discussion_end_time'))}")
        elif game_state['phase'] == 'voting':
            embed.set_footer(text=f"Voting akan berakhir dalam {self._get_time_remaining(game_state['timers'].get('voting_end_time'))}")

        await ctx.send(embed=embed)
        print(f"[{datetime.now()}] [DEBUG WW] Status game Werewolf dikirim ke channel {ctx.channel.name}.")

    @werewolf_group.command(name="help", help="Menampilkan semua perintah Werewolf dan cara menggunakannya.")
    async def werewolf_help(self, ctx):
        embed = discord.Embed(
            title="📚 Panduan Perintah Werewolf 🐺",
            description="Berikut adalah daftar perintah yang bisa kamu gunakan dalam game Werewolf:",
            color=discord.Color.purple()
        )
        embed.add_field(
            name="Untuk Pemain (di channel utama):",
            value="""
            `!ww` atau `!ww join` - Bergabung ke antrean game Werewolf.
            `!ww keluar` - Keluar dari antrean game.
            `!ww status` - Melihat status game yang sedang berjalan (fase, pemain hidup/mati).
            `!vote <nomor_warga>` - (Hanya saat fase siang) Mengirimkan suara untuk menggantung pemain dengan nomor tertentu. Contoh: `!vote 3`
            """,
            inline=False
        )
        embed.add_field(
            name="Untuk Pemain (di DM dengan bot/Werewolf thread):",
            value="""
            `!bunuh <nomor_warga>` - (Hanya Werewolf biasa/Alpha Werewolf saat malam) Memilih target pembunuhan.
            `!lindungi <nomor_warga>` - (Hanya Dokter saat malam) Memilih pemain untuk dilindungi.
            `!cek <nomor_warga>` - (Hanya Peramal saat malam) Memeriksa peran pemain.
            `!jaga <nomor_warga>` - (Hanya Pengawal saat malam) Melindungi pemain dari hukuman gantung.
            `!tembak <nomor_warga>` - (Hanya Pemburu saat malam) Memilih target yang akan ditembak jika Pemburu mati.
            `!racun <nomor_warga>` - (Hanya Penyihir saat malam) Menggunakan ramuan racun untuk membunuh. (1x pakai)
            `!penawar <nomor_warga>` - (Hanya Penyihir saat malam) Menggunakan ramuan penawar untuk menghidupkan kembali korban Werewolf. (1x pakai)
            `!jagamalam <nomor_warga>` - (Hanya Penjaga Malam saat malam) Melindungi pemain dari semua aksi malam.
            `!perisai <nomor_warga>` - (Hanya Ksatria Suci saat malam) Melindungi pemain dari Werewolf.
            `!intai <nomor_warga>` - (Hanya Mata-Mata Werewolf saat malam) Mengintai peran pemain.
            """,
            inline=False
        )
        embed.add_field(
            name="Untuk Host/Admin:",
            value="""
            `!ww mulai` - Memulai game Werewolf dengan pemain di antrean. Host harus berada di voice channel.
            `!ww batal` - Membatalkan game Werewolf yang sedang berjalan.
            `!ww set` - Mengatur jumlah peran default untuk game Werewolf (hanya admin server).
            `!stopwolfaudio` - Menghentikan audio Werewolf yang sedang diputar.
            """,
            inline=False
        )
        embed.set_footer(text="Catatan: Untuk perintah DM, pastikan DM-mu terbuka!")
        await ctx.send(embed=embed)

    @commands.command(name="vote")
    async def werewolf_vote_cmd(self, ctx, target_num: int):
        print(f"[{datetime.now()}] [DEBUG WW] !vote command dipanggil oleh {ctx.author.display_name} di {ctx.channel.name}.")
        channel_id = ctx.channel.id
        game_state = self.werewolf_game_states.get(channel_id)

        if not game_state or game_state['phase'] not in ['day', 'voting']:
            return await ctx.send("Tidak ada game Werewolf yang aktif, atau bukan fase diskusi/voting.", ephemeral=True)

        player_data = game_state['players'].get(ctx.author.id)
        if not player_data or player_data['status'] != 'alive':
            return await ctx.send("Kamu sudah mati dan tidak bisa memilih.", ephemeral=True)

        target_member_obj = game_state['player_map'].get(target_num)
        if not target_member_obj:
            return await ctx.send(f"Warga dengan nomor `{target_num}` tidak ditemukan. Pilih warga yang hidup dari daftar.", ephemeral=True)

        target_player_data = game_state['players'].get(target_member_obj.id)
        if not target_player_data or target_player_data['status'] != 'alive':
            return await ctx.send(f"Warga **{target_member_obj.display_name}** (`{target_num}`) sudah mati. Pilih warga yang hidup dari daftar.", ephemeral=True)

        if target_member_obj.id == ctx.author.id:
            return await ctx.send("Kamu tidak bisa memilih dirimu sendiri untuk digantung!", ephemeral=True)

        game_state['role_actions_votes'].setdefault('vote', {})
        game_state['role_actions_votes']['vote'][ctx.author.id] = target_member_obj.id
        game_state['players_who_voted'].add(ctx.author.id)

        await ctx.send(f"✅ **{ctx.author.display_name}** telah memilih untuk menggantung **{target_member_obj.display_name}**.", delete_after=5)
        print(f"[{datetime.now()}] [DEBUG WW] {ctx.author.display_name} memilih untuk menggantung {target_member_obj.display_name}.")

    @commands.command(name="stopwolfaudio", aliases=["stopwerewolfaudio"], help="Hentikan audio Werewolf yang sedang diputar.")
    async def stop_werewolf_audio(self, ctx):
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Command !stopwolfaudio dipanggil oleh {ctx.author.display_name}.")
        channel_id = ctx.channel.id
        game_state = self.werewolf_game_states.get(channel_id)
        if not game_state or (ctx.author.id != game_state.get('host', None).id and not ctx.author.guild_permissions.manage_channels):
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] !stopwolfaudio: Bukan host atau moderator, blokir.")
            return await ctx.send("Hanya host game Werewolf atau moderator yang bisa menghentikan audio.", ephemeral=True)

        voice_client = game_state.get('voice_client')
        if voice_client and (voice_client.is_playing() or voice_client.is_paused()):
            voice_client.stop()
            await ctx.send("Audio Werewolf dihentikan.")
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Audio Werewolf dihentikan di channel {ctx.channel.name}.")
        else:
            await ctx.send("Tidak ada audio Werewolf yang sedang diputar.")
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Tidak ada audio Werewolf yang diputar di channel {ctx.channel.name}.")
