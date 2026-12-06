from .common import *
from .views import *


class WerewolfRoundMixin:
    async def _werewolf_game_flow(self, ctx, channel_id):
        print(f"[{datetime.now()}] [DEBUG WW] _werewolf_game_flow dimulai untuk channel {channel_id}.")
        game_state = self.werewolf_game_states[channel_id]
        main_channel = game_state['main_channel']
        global_config = self.global_werewolf_config.get('default_config', {})

        try:
            await self._assign_roles(game_state)

            game_state['phase'] = 'starting'
            await self._send_werewolf_visual(main_channel, "game_start")
            await self._play_werewolf_audio(game_state, "game_start_audio_url")
            await main_channel.send(f"Selamat datang di {main_channel.guild.name} The Werewolf! Setiap pemain telah menerima peran mereka melalui DM.")
            await asyncio.sleep(5)

            while True:
                winner = self._check_win_condition(game_state)
                if winner:
                    print(f"[{datetime.now()}] [DEBUG WW] Kondisi kemenangan terpenuhi di awal ronde: {winner}.")
                    await self._end_game(game_state, winner)
                    break

                game_state['day_num'] += 1

                game_state['phase'] = 'night'
                game_state['killed_this_night'] = None
                game_state['role_actions_pending'] = {}
                game_state['werewolf_votes'] = {}

                await self._send_werewolf_visual(main_channel, "night_phase")
                await self._play_werewolf_audio(game_state, "night_phase_audio_url")
                await main_channel.send(f"🌙 **MALAM HARI {game_state['day_num']} TIBA!** Semua pemain tertidur. Para peran khusus, periksa DM kalian untuk beraksi!")
                print(f"[{datetime.now()}] [DEBUG WW] Fase Malam Hari {game_state['day_num']} dimulai.")

                await self._send_night_action_DMs(game_state)

                night_duration = global_config.get("night_duration_seconds", 60)
                end_time = datetime.utcnow() + timedelta(seconds=night_duration)
                game_state['timers']['night_end_time'] = end_time
                print(f"[{datetime.now()}] [DEBUG WW] Malam Hari {game_state['day_num']} akan berakhir pada: {game_state['timers']['night_end_time']}.")
                try:
                    while datetime.utcnow() < end_time:
                        living_ww = [p for p in game_state['players'].values() if p['status'] == 'alive' and p['role_info'].get('team') == 'Werewolf' and p['role'] in ['Werewolf', 'Alpha Werewolf']]
                        living_special_village = [p for p in game_state['players'].values() if p['status'] == 'alive' and p['role_info'].get('team') == 'Village' and p['role_info'].get('action_prompt')]
                        ww_done = not living_ww or bool(game_state.get('werewolf_votes'))
                        village_done = all(p['obj'].id in game_state.get('role_actions_pending', {}) for p in living_special_village)
                        if ww_done and village_done and (living_ww or living_special_village):
                            await main_channel.send("✨ **Semua tindakan malam telah diterima.** Fajar menyingsing lebih cepat...", delete_after=5)
                            break
                        await asyncio.sleep(2)
                except asyncio.CancelledError:
                    raise

                game_state['phase'] = 'night_resolution'
                print(f"[{datetime.now()}] [DEBUG WW] Memproses aksi malam untuk Hari {game_state['day_num']}.")
                await self._process_night_actions(game_state)

                victims_this_night_for_announcement = []
                for p_id, p_data in game_state['players'].items():
                    if p_data['status'] == 'dead' and p_data.get('death_reason') in ['werewolf', 'witch_poison', 'sacrificed_for_werewolf']:
                        if p_id not in game_state['dead_players']:
                             victims_this_night_for_announcement.append(p_data)

                game_state['living_players'].clear()
                game_state['dead_players'].clear()
                for p_id, p_data in game_state['players'].items():
                    if p_data['status'] == 'alive':
                        game_state['living_players'].add(p_id)
                    else:
                        game_state['dead_players'].add(p_id)


                if victims_this_night_for_announcement:
                    await self._send_werewolf_visual(main_channel, "night_resolution")
                    for victim_data in victims_this_night_for_announcement:
                        victim_member = victim_data['obj']
                        victim_role = victim_data['role']
                        death_reason = victim_data['death_reason']

                        death_message = ""
                        if death_reason == 'werewolf':
                            death_message = f"Warga **{victim_member.display_name}** ({victim_member.mention}) ditemukan tak bernyawa! Dia adalah seorang **{victim_role}**."
                        elif death_reason == 'witch_poison':
                            death_message = f"Warga **{victim_member.display_name}** ({victim_member.mention}) tewas karena ramuan racun Penyihir! Dia adalah seorang **{victim_role}**."
                        elif death_reason == 'sacrificed_for_werewolf':
                            death_message = f"**Ksatria Suci** **{victim_member.display_name}** ({victim_member.mention}) gugur melindungi seorang Werewolf! Dia adalah seorang **{victim_role}**."

                        await main_channel.send(f"☀️ **PAGI HARI {game_state['day_num']}!** Teror semalam berakhir... {death_message}")
                        self.log_game_event(f"Pengumuman kematian: {victim_member.display_name} ({victim_role}) mati karena {death_reason}.")

                        if game_state['voice_client']:
                            try:
                                afk_channel = main_channel.guild.afk_channel
                                if afk_channel and victim_member.voice and victim_member.voice.channel:
                                    await victim_member.move_to(afk_channel)
                                else:
                                    await victim_member.edit(mute=True, deafen=True)
                                print(f"[{datetime.now()}] [DEBUG WW] {victim_member.display_name} dipindahkan/dimute-deafen.")
                            except discord.Forbidden:
                                print(f"[{datetime.now()}] [DEBUG WW] Bot tidak punya izin untuk memindahkan/mute {victim_member.display_name}.")
                            except Exception as e:
                                print(f"[{datetime.now()}] [DEBUG WW] Error memindahkan/mute {victim_member.display_name}: {e}")
                else:
                    await self._send_werewolf_visual(main_channel, "day_phase")
                    await main_channel.send(f"☀️ **PAGI HARI {game_state['day_num']}!** Malam berlalu tanpa korban... Keberuntungan masih berpihak pada penduduk!")
                    self.log_game_event("Malam berlalu tanpa korban.")

                print(f"[{datetime.now()}] [DEBUG WW] Resolusi malam untuk Hari {game_state['day_num']} selesai.")
                await asyncio.sleep(5)

                winner = self._check_win_condition(game_state)
                if winner:
                    print(f"[{datetime.now()}] [DEBUG WW] Kondisi kemenangan terpenuhi setelah malam: {winner}.")
                    await self._end_game(game_state, winner)
                    break

                game_state['phase'] = 'day'
                game_state['voted_out_today'] = None
                game_state['players_who_voted'] = set()
                game_state['role_actions_votes']['vote'] = {}

                await self._send_werewolf_visual(main_channel, "day_phase")
                await self._play_werewolf_audio(game_state, "day_phase_audio_url")
                await main_channel.send(f"🗣️ **DISKUSI HARI {game_state['day_num']}!** Para penduduk, diskusikan siapa yang harus digantung hari ini. Gunakan `!vote <nomor_warga>`")
                print(f"[{datetime.now()}] [DEBUG WW] Fase Siang Hari {game_state['day_num']} dimulai.")

                day_discussion_duration = global_config.get("day_discussion_duration_seconds", 180)
                voting_duration = global_config.get("voting_duration_seconds", 60)

                day_discussion_end_time = datetime.utcnow() + timedelta(seconds=day_discussion_duration)
                game_state['timers']['day_discussion_end_time'] = day_discussion_end_time.isoformat()

                voting_start_time = day_discussion_end_time - timedelta(seconds=voting_duration)
                game_state['timers']['voting_end_time'] = (day_discussion_end_time).isoformat()

                self.bot.loop.create_task(self._voting_reminder(game_state, voting_start_time))

                try:
                    await asyncio.sleep(day_discussion_duration)
                except asyncio.CancelledError:
                    raise

                game_state['phase'] = 'voting_resolution'
                print(f"[{datetime.now()}] [DEBUG WW] Memproses voting siang untuk Hari {game_state['day_num']}.")
                await self._process_day_vote(game_state)

                if game_state['voted_out_today']:
                    lynched_member_id = game_state['voted_out_today']
                    lynched_player_data = game_state['players'].get(lynched_member_id)

                    if lynched_player_data:
                        lynched_member = lynched_player_data['obj']
                        lynched_role = lynched_player_data['role']
                        await main_channel.send(f"🔥 **KEPUTUSAN HARI INI!** Warga **{lynched_member.display_name}** ({lynched_member.mention}) telah digantung! Dia adalah seorang **{lynched_role}**.")
                        if game_state['voice_client']:
                            try:
                                afk_channel = main_channel.guild.afk_channel
                                if afk_channel and lynched_member.voice and lynched_member.voice.channel:
                                    await lynched_member.move_to(afk_channel)
                                else:
                                    await lynched_member.edit(mute=True, deafen=True)
                                print(f"[{datetime.now()}] [DEBUG WW] {lynched_member.display_name} dipindahkan/dimute-deafen.")
                            except discord.Forbidden:
                                print(f"[{datetime.now()}] [DEBUG WW] Bot tidak punya izin untuk memindahkan/mute {lynched_member.display_name}.")
                            except Exception as e:
                                print(f"[{datetime.now()}] [DEBUG WW] Error memindahkan/mute {lynched_member.display_name}: {e}")
                    else:
                        await main_channel.send(f"🔥 **KEPUTUSAN HARI INI!** Seorang warga telah digantung! (ID: {lynched_member_id})")
                else:
                    await main_channel.send(f"🔥 **KEPUTUSAN HARI INI!** Tidak ada yang digantung hari ini. Para penduduk desa tidak bisa sepakat, atau tidak ada yang mencurigakan...")
                print(f"[{datetime.now()}] [DEBUG WW] Resolusi voting Hari {game_state['day_num']} selesai.")
                await asyncio.sleep(5)

        except asyncio.CancelledError:
            print(f"[{datetime.now()}] [DEBUG WW] Werewolf game flow for channel {channel_id} dibatalkan.")
            await main_channel.send("Game Werewolf dihentikan.")
        except Exception as e:
            print(f"[{datetime.now()}] [DEBUG WW] Werewolf Flow: ERROR fatal di channel {channel_id}: {e}", file=sys.stderr)
            await main_channel.send(f"Terjadi kesalahan fatal pada game Werewolf: `{e}`. Game dihentikan.")
        finally:
            self.end_game_cleanup_global(channel_id, game_type='werewolf')
            print(f"[{datetime.now()}] [DEBUG WW] _werewolf_game_flow selesai atau dibatalkan untuk channel {channel_id}.")

    async def _assign_roles(self, game_state):
        print(f"[{datetime.now()}] [DEBUG WW] Memulai penetapan peran Werewolf.")
        players_list_raw = list(game_state['players'].values())
        random.shuffle(players_list_raw)

        configured_roles_counts = self.global_werewolf_config.get('default_config', {}).get('roles', {})

        role_pool = []
        for role_name, count in configured_roles_counts.items():
            if role_name != "Warga Polos":
                role_pool.extend([role_name] * count)

        villager_count = len(players_list_raw) - len(role_pool)
        if villager_count > 0:
            role_pool.extend(["Warga Polos"] * villager_count)

        random.shuffle(role_pool)

        if len(role_pool) != len(players_list_raw):
            print(f"[{datetime.now()}] [DEBUG WW] Peringatan: Jumlah peran awal ({len(role_pool)}) tidak sesuai jumlah pemain ({len(players_list_raw)}). Menyesuaikan.")
            if len(role_pool) > len(players_list_raw):
                role_pool = random.sample(role_pool, len(players_list_raw))
            while len(role_pool) < len(players_list_raw):
                role_pool.append("Warga Polos")
            print(f"[{datetime.now()}] [DEBUG WW] Peran disesuaikan, jumlah akhir: {len(role_pool)}.")

        for i, player_data in enumerate(players_list_raw):
            player_member = player_data['obj']
            role_name = role_pool[i]

            game_state['players'][player_member.id]['role'] = role_name
            if role_name == "Penyihir":
                game_state['players'][player_member.id]['poison_potion_used'] = False
                game_state['players'][player_member.id]['healing_potion_used'] = False
            elif role_name == "Pemburu":
                game_state['players'][player_member.id]['hunter_target'] = None

            game_state['players'][player_member.id]['role_info'] = self.werewolf_roles_data['roles'].get(role_name, {})


            role_info = self.werewolf_roles_data['roles'].get(role_name, {})
            dm_embed = discord.Embed(
                title=f"🐺 Peranmu dalam Werewolf: **{role_name}** {role_info.get('emoji', '')} 🐺",
                description=role_info.get('description', 'Tidak ada deskripsi peran.'),
                color=discord.Color.dark_grey()
            )
            dm_embed.add_field(name="Tujuanmu", value=role_info.get('goal', 'Tujuanmu adalah membantu timmu menang!'), inline=False)

            if role_name in ["Werewolf", "Alpha Werewolf", "Mata-Mata Werewolf"]:
                werewolves_in_game = [
                    p_data['obj'] for p_id, p_data in game_state['players'].items()
                    if p_id != player_member.id and self.werewolf_roles_data['roles'].get(p_data['role'], {}).get('team') == "Werewolf"
                ]

                if werewolves_in_game:
                    pack_list = "\n".join([f"- {pm.display_name} ({pm.mention})" for pm in werewolves_in_game if pm])
                    if pack_list:
                            dm_embed.add_field(name="Rekan Werewolfmu", value=pack_list, inline=False)
                    else:
                            dm_embed.add_field(name="Rekan Werewolfmu", value="Kamu adalah satu-satunya Werewolf yang kesepian.", inline=False)
                else:
                    dm_embed.add_field(name="Rekan Werewolfmu", value="Kamu adalah satu-satunya Werewolf yang kesepian.", inline=False)

            try:
                await player_member.send(embed=dm_embed)
                print(f"[{datetime.now()}] [DEBUG WW] Peran {role_name} dikirim ke DM {player_member.display_name}.")
            except discord.Forbidden:
                print(f"[{datetime.now()}] [DEBUG WW] Gagal DM {player_member.display_name} untuk peran. DM tertutup.")
                await game_state['main_channel'].send(f"⚠️ Gagal mengirim DM peran ke {player_member.mention}. Pastikan DM-mu terbuka!", delete_after=15)

        print(f"[{datetime.now()}] [DEBUG WW] Peran telah ditetapkan: {game_state['players']}")

        game_state['player_map'] = {i+1: p_data['obj'] for i, p_data in enumerate(players_list_raw)}
        game_state['reverse_player_map'] = {p_data['obj'].id: i+1 for i, p_data in enumerate(players_list_raw)}

    async def _send_night_action_DMs(self, game_state):
        print(f"[{datetime.now()}] [DEBUG WW] Mengirim DM aksi malam.")
        main_channel = game_state['main_channel']
        living_players_list_formatted = []

        current_living_players_obj = [game_state['players'][p_id]['obj'] for p_id in game_state['living_players']]
        game_state['player_map'] = {i+1: p for i, p in enumerate(current_living_players_obj)}
        game_state['reverse_player_map'] = {p.id: i+1 for i, p in enumerate(current_living_players_obj)}

        for p_id in game_state['living_players']:
            player_data = game_state['players'].get(p_id)
            if player_data:
                player_member = player_data['obj']
                player_num = game_state['reverse_player_map'].get(p_id, 'N/A')
                living_players_list_formatted.append(f"{player_num}. {player_member.display_name}")

        player_list_text = "\n".join(living_players_list_formatted)
        if not player_list_text:
            player_list_text = "Tidak ada pemain yang hidup."

        werewolves_and_spies_living = [p_data for p_id, p_data in game_state['players'].items()
                                       if p_data['status'] == 'alive' and p_data['role_info'].get('team') == "Werewolf"]

        if werewolves_and_spies_living:
            if not game_state.get('werewolf_dm_thread') or game_state['werewolf_dm_thread'] is False:
                try:
                    thread = await main_channel.create_thread(
                        name=f"Werewolf Den - Hari {game_state['day_num']}",
                        type=discord.ChannelType.private_thread,
                        invitable=False,
                        auto_archive_duration=60
                    )
                    game_state['werewolf_dm_thread'] = thread
                    print(f"[{datetime.now()}] [DEBUG WW] Private thread Werewolf dibuat: {thread.name}.")

                    for ww_data in werewolves_and_spies_living:
                        ww_member = ww_data['obj']
                        await thread.add_user(ww_member)

                    thread_prompt = f"**MALAM HARI {game_state['day_num']}!** Kalian adalah tim Werewolf. Diskusikan dan pilih target pembunuhan kalian. Kirim `!bunuh <nomor_warga>` di sini."
                    if any(p['role'] == "Mata-Mata Werewolf" for p in werewolves_and_spies_living):
                        thread_prompt += f"\nMata-Mata Werewolf bisa menggunakan `!intai <nomor_warga>` di sini."
                    await thread.send(f"{thread_prompt}\n\n**Daftar Pemain Hidup:**\n{player_list_text}")
                    print(f"[{datetime.now()}] [DEBUG WW] Member Werewolf ditambahkan ke thread dan pesan dikirim.")

                except discord.Forbidden:
                    print(f"[{datetime.now()}] [DEBUG WW] Bot tidak punya izin membuat private thread untuk Werewolf. Akan menggunakan DM pribadi.", file=sys.stderr)
                    game_state['werewolf_dm_thread'] = False
                    for ww_data in werewolves_and_spies_living:
                        ww_member = ww_data['obj']
                        dm_channel = await ww_member.create_dm()
                        dm_prompt = f"**MALAM HARI {game_state['day_num']}!** Kamu adalah **{ww_data['role']}**. "
                        if ww_data['role'] in ["Werewolf", "Alpha Werewolf"]:
                            dm_prompt += f"Diskusikan dengan rekanmu (jika ada) siapa yang akan dibunuh. Kemudian, kirim `!bunuh <nomor_warga>` di DM ini.\n\n"
                        elif ww_data['role'] == "Mata-Mata Werewolf":
                            dm_prompt += f"{ww_data['role_info'].get('action_prompt', 'Saatnya beraksi!')} Kirim `!intai <nomor_warga>` di DM ini.\n\n"
                        await dm_channel.send(f"{dm_prompt}**Daftar Pemain Hidup:**\n{player_list_text}")
                        print(f"[{datetime.now()}] [DEBUG WW] DM aksi malam untuk Werewolf ({ww_member.display_name}) dikirim sebagai fallback.")
                except Exception as e:
                    print(f"[{datetime.now()}] [DEBUG WW] Error creating Werewolf thread: {e}. Falling back to DMs.", file=sys.stderr)
                    game_state['werewolf_dm_thread'] = False
                    for ww_data in werewolves_and_spies_living:
                        ww_member = ww_data['obj']
                        dm_channel = await ww_member.create_dm()
                        dm_prompt = f"**MALAM HARI {game_state['day_num']}!** Kamu adalah **{ww_data['role']}**. "
                        if ww_data['role'] in ["Werewolf", "Alpha Werewolf"]:
                            dm_prompt += f"Diskusikan dengan rekanmu (jika ada) siapa yang akan dibunuh. Kemudian, kirim `!bunuh <nomor_warga>` di DM ini.\n\n"
                        elif ww_data['role'] == "Mata-Mata Werewolf":
                            dm_prompt += f"{ww_data['role_info'].get('action_prompt', 'Saatnya beraksi!')} Kirim `!intai <nomor_warga>` di DM ini.\n\n"
                        await dm_channel.send(f"{dm_prompt}**Daftar Pemain Hidup:**\n{player_list_text}")
                        print(f"[{datetime.now()}] [DEBUG WW] DM aksi malam untuk Werewolf ({ww_member.display_name}) dikirim sebagai fallback.")
            elif isinstance(game_state['werewolf_dm_thread'], discord.Thread):
                thread_prompt = f"**MALAM HARI {game_state['day_num']}!** Waktunya beraksi! Diskusikan dan pilih target. Kirim `!bunuh <nomor_warga>`."
                if any(p['role'] == "Mata-Mata Werewolf" for p in werewolves_and_spies_living):
                    thread_prompt += f"\nMata-Mata Werewolf bisa menggunakan `!intai <nomor_warga>` di sini."
                await game_state['werewolf_dm_thread'].send(f"{thread_prompt}\n\n**Daftar Pemain Hidup:**\n{player_list_text}")
                print(f"[{datetime.now()}] [DEBUG WW] Pesan aksi malam dikirim ke thread Werewolf.")

        roles_with_individual_dm_actions = [
            r_data for r_data in self.werewolf_roles_data['roles'].values()
            if r_data.get('night_action_order') is not None and r_data['team'] == "Village"
        ]
        roles_with_individual_dm_actions.sort(key=lambda x: x['night_action_order'])

        for role_data in roles_with_individual_dm_actions:
            role_name = next(k for k, v in self.werewolf_roles_data['roles'].items() if v == role_data)

            players_of_role = [p_data['obj'] for p_id, p_data in game_state['players'].items()
                               if p_data['status'] == 'alive' and p_data['role'] == role_name]

            for player_member in players_of_role:
                try:
                    dm_channel = await player_member.create_dm()
                    if role_name == "Penyihir":
                        player_data = game_state['players'][player_member.id]
                        potion_status = []
                        if not player_data['poison_potion_used']:
                            potion_status.append("Ramuan Racun: SIAP (`!racun <nomor_warga>`)")
                        if not player_data['healing_potion_used']:
                            potion_status.append("Ramuan Penawar: SIAP (`!penawar <nomor_warga>`)")
                        if not potion_status:
                            potion_status.append("Semua ramuanmu sudah habis.")

                        prompt_message = (
                            f"**MALAM HARI {game_state['day_num']}!** Kamu adalah **{role_name}** {role_data.get('emoji', '')}.\n\n"
                            f"**Status Ramuanmu:**\n" + "\n".join(potion_status) + "\n\n"
                            f"**Daftar Pemain Hidup:**\n{player_list_text}"
                        )
                    else:
                        prompt_message = (
                            f"**MALAM HARI {game_state['day_num']}!** Kamu adalah **{role_name}** {role_data.get('emoji', '')}. "
                            f"{role_data.get('action_prompt', 'Saatnya beraksi!')} "
                            f"Kirim `{role_data.get('dm_command', '!aksi')} <nomor_warga>` di DM ini.\n\n"
                            f"**Daftar Pemain Hidup:**\n{player_list_text}"
                        )
                    await dm_channel.send(prompt_message)
                    print(f"[{datetime.now()}] [DEBUG WW] DM aksi malam untuk {role_name} ({player_member.display_name}) dikirim.")
                except discord.Forbidden:
                    print(f"[{datetime.now()}] [DEBUG WW] Gagal DM {player_member.display_name} untuk aksi malam. DM tertutup.")
                    await main_channel.send(f"⚠️ Gagal mengirim DM aksi malam ke {player_member.mention}. Pastikan DM-mu terbuka!", delete_after=15)

    async def _process_night_actions(self, game_state):
        print(f"[{datetime.now()}] [DEBUG WW] Memproses aksi malam.")
        main_channel = game_state['main_channel']

        actions_to_process = []
        for player_id, actions_data in game_state['role_actions_pending'].items():
            player_role_name = game_state['players'][player_id]['role']
            target_id = actions_data.get(player_role_name)

            if player_role_name == "Penyihir":
                command_type = actions_data.get('Penyihir_command')
                if command_type:
                    actions_to_process.append({
                        'player_id': player_id,
                        'role_name': player_role_name,
                        'target_id': target_id,
                        'command_type': command_type,
                        'order': self.werewolf_roles_data['roles'][player_role_name].get('night_action_order', 99)
                    })
            else:
                if target_id is None and player_role_name not in ["Werewolf", "Alpha Werewolf", "Mata-Mata Werewolf"]:
                    continue

                actions_to_process.append({
                    'player_id': player_id,
                    'role_name': player_role_name,
                    'target_id': target_id,
                    'order': self.werewolf_roles_data['roles'][player_role_name].get('night_action_order', 99)
                })

        werewolf_target_candidates = Counter(game_state['werewolf_votes'].values())
        potential_werewolf_kill_target_id = None
        if werewolf_target_candidates:
            max_votes_ww = 0
            for target_id, count in werewolf_target_candidates.items():
                if count > max_votes_ww:
                    max_votes_ww = count

            top_werewolf_targets = [
                target_id for target_id, count in werewolf_target_candidates.items()
                if count == max_votes_ww
            ]
            potential_werewolf_kill_target_id = random.choice(top_werewolf_targets)
            print(f"[{datetime.now()}] [DEBUG WW] Werewolf memilih target: {game_state['players'].get(potential_werewolf_kill_target_id, {}).get('obj', 'N/A')}.")

        actions_to_process.sort(key=lambda x: x['order'])

        protected_by_guard_id = None
        protected_by_doctor_id = None
        protected_by_knight_id = None

        for p_id in game_state['living_players']:
            game_state['players'][p_id]['death_reason'] = None

        for action in [a for a in actions_to_process if a['order'] == 0]:
            guard_player_data = game_state['players'].get(action['player_id'])
            target_player_data = game_state['players'].get(action['target_id'])

            if guard_player_data and guard_player_data['status'] == 'alive' and target_player_data and target_player_data['status'] == 'alive':
                protected_by_guard_id = target_player_data['obj'].id
                await self.send_dm(guard_player_data['obj'].id, f"Kamu telah berhasil menjaga **{target_player_data['obj'].display_name}** malam ini.")
                self.log_game_event(f"Penjaga Malam {guard_player_data['obj'].display_name} menjaga {target_player_data['obj'].display_name}.")
            else:
                if guard_player_data and guard_player_data['status'] == 'alive':
                    await self.send_dm(guard_player_data['obj'].id, "Targetmu tidak valid atau sudah mati. Aksimu gagal.")

        for action in [a for a in actions_to_process if a['order'] == 1]:
            acting_player_data = game_state['players'].get(action['player_id'])
            target_player_data = game_state['players'].get(action['target_id'])

            if not acting_player_data or acting_player_data['status'] != 'alive':
                continue

            if not target_player_data or target_player_data['status'] != 'alive':
                await self.send_dm(acting_player_data['obj'].id, f"Targetmu tidak valid atau sudah mati.")
                continue

            if protected_by_guard_id == target_player_data['obj'].id:
                await self.send_dm(acting_player_data['obj'].id, f"Aksimu gagal karena **{target_player_data['obj'].display_name}** dijaga oleh Penjaga Malam.")
                self.log_game_event(f"{acting_player_data['obj'].display_name} mencoba aksi '{action['role_name']}' pada {target_player_data['obj'].display_name}, tapi gagal karena dijaga.")
                continue

            if action['role_name'] == 'Dokter':
                protected_by_doctor_id = target_player_data['obj'].id
                await self.send_dm(acting_player_data['obj'].id, f"Kamu telah melindungi **{target_player_data['obj'].display_name}** malam ini.")
                self.log_game_event(f"Dokter {acting_player_data['obj'].display_name} melindungi {target_player_data['obj'].display_name}.")
            elif action['role_name'] == 'Ksatria Suci':
                protected_by_knight_id = target_player_data['obj'].id
                await self.send_dm(acting_player_data['obj'].id, f"Kamu telah melindungi **{target_player_data['obj'].display_name}** dengan perisaimu malam ini.")
                self.log_game_event(f"Ksatria Suci {acting_player_data['obj'].display_name} melindungi {target_player_data['obj'].display_name}.")

        if potential_werewolf_kill_target_id:
            target_to_kill_data = game_state['players'].get(potential_werewolf_kill_target_id)
            if target_to_kill_data and target_to_kill_data['status'] == 'alive':

                if protected_by_guard_id == target_to_kill_data['obj'].id:
                    self.log_game_event(f"Werewolf gagal membunuh {target_to_kill_data['obj'].display_name} karena dilindungi Penjaga Malam.")
                elif protected_by_doctor_id == target_to_kill_data['obj'].id:
                    self.log_game_event(f"Werewolf gagal membunuh {target_to_kill_data['obj'].display_name} karena dilindungi Dokter.")
                    game_state['killed_this_night'] = None
                elif protected_by_knight_id == target_to_kill_data['obj'].id:
                    knight_player_data = game_state['players'].get(protected_by_knight_id)
                    if knight_player_data and target_to_kill_data['role_info']['team'] == 'Werewolf':
                        knight_player_data['status'] = 'dead'
                        knight_player_data['death_reason'] = 'sacrificed_for_werewolf'
                        game_state['killed_this_night'] = None
                        self.log_game_event(f"Ksatria Suci {knight_player_data['obj'].display_name} mati karena melindungi Werewolf {target_to_kill_data['obj'].display_name}.")
                    else:
                        self.log_game_event(f"Werewolf gagal membunuh {target_to_kill_data['obj'].display_name} karena dilindungi Ksatria Suci.")
                        game_state['killed_this_night'] = None
                else:
                    game_state['players'][target_to_kill_data['obj'].id]['status'] = 'dead'
                    game_state['players'][target_to_kill_data['obj'].id]['death_reason'] = 'werewolf'
                    game_state['killed_this_night'] = target_to_kill_data['obj'].id
                    self.log_game_event(f"Werewolf berhasil membunuh {target_to_kill_data['obj'].display_name}.")
            else:
                self.log_game_event(f"Target pembunuhan Werewolf ({potential_werewolf_kill_target_id}) sudah mati atau tidak valid.")
                game_state['killed_this_night'] = None
        else:
            self.log_game_event(f"Tidak ada target pembunuhan yang disepakati oleh Werewolf.")
            game_state['killed_this_night'] = None

        for action in [a for a in actions_to_process if a['order'] == 3]:
            acting_player_data = game_state['players'].get(action['player_id'])
            target_player_data = game_state['players'].get(action['target_id'])

            if not acting_player_data or acting_player_data['status'] != 'alive':
                continue

            if not target_player_data or target_player_data['status'] != 'alive':
                await self.send_dm(acting_player_data['obj'].id, f"Targetmu tidak valid atau sudah mati.")
                continue

            if protected_by_guard_id == target_player_data['obj'].id:
                await self.send_dm(acting_player_data['obj'].id, f"Aksimu gagal karena **{target_player_data['obj'].display_name}** dijaga oleh Penjaga Malam.")
                self.log_game_event(f"{acting_player_data['obj'].display_name} mencoba aksi '{action['role_name']}' pada {target_player_data['obj'].display_name}, tapi gagal karena dijaga.")
                continue

            if action['role_name'] == 'Peramal':
                target_actual_role_name = target_player_data['role']
                is_werewolf = (self.werewolf_roles_data['roles'].get(target_actual_role_name, {}).get('team') == "Werewolf")
                result_text = f"**{target_player_data['obj'].display_name}** adalah seorang **Werewolf**." if is_werewolf else f"**{target_player_data['obj'].display_name}** adalah **bukan Werewolf**."
                await self.send_dm(acting_player_data['obj'].id, f"Hasil ramalanmu: {result_text}")
                self.log_game_event(f"Peramal {acting_player_data['obj'].display_name} meramal {target_player_data['obj'].display_name} ({target_actual_role_name}).")
            elif action['role_name'] == 'Mata-Mata Werewolf':
                target_actual_role_name = target_player_data['role']
                await self.send_dm(acting_player_data['obj'].id, f"Hasil intaianmu: **{target_player_data['obj'].display_name}** adalah seorang **{target_actual_role_name}**.")
                self.log_game_event(f"Mata-Mata Werewolf {acting_player_data['obj'].display_name} mengintai {target_player_data['obj'].display_name} ({target_actual_role_name}).")

        for action in [a for a in actions_to_process if a['order'] == 5]:
            witch_player_data = game_state['players'].get(action['player_id'])
            target_player_data = game_state['players'].get(action['target_id'])

            if not witch_player_data or witch_player_data['status'] != 'alive':
                continue

            if target_player_data is None:
                if action['command_type'] == 'penawar':
                    continue
                else:
                    await self.send_dm(witch_player_data['obj'].id, "Target untuk ramuan racun tidak valid.")
                    continue

            if protected_by_guard_id == target_player_data['obj'].id:
                await self.send_dm(witch_player_data['obj'].id, f"Aksimu gagal karena **{target_player_data['obj'].display_name}** dijaga oleh Penjaga Malam.")
                self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} mencoba aksi '{action['command_type']}' pada {target_player_data['obj'].display_name}, tapi gagal karena dijaga.")
                continue

            if action['command_type'] == 'racun':
                if not witch_player_data['poison_potion_used']:
                    if target_player_data['status'] == 'alive':
                        witch_player_data['poison_potion_used'] = True
                        game_state['players'][target_player_data['obj'].id]['status'] = 'dead'
                        game_state['players'][target_player_data['obj'].id]['death_reason'] = 'witch_poison'
                        await self.send_dm(witch_player_data['obj'].id, f"Kamu telah berhasil meracuni **{target_player_data['obj'].display_name}**.")
                        self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} meracuni {target_player_data['obj'].display_name}.")
                    else:
                        await self.send_dm(witch_player_data['obj'].id, "Target untuk ramuan racun sudah mati atau tidak valid.")
                        self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} mencoba meracuni target invalid.")
                else:
                    await self.send_dm(witch_player_data['obj'].id, "Kamu sudah menggunakan ramuan racunmu.")
                    self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} mencoba meracuni tapi ramuan habis.")
            elif action['command_type'] == 'penawar':
                if not witch_player_data['healing_potion_used']:
                    if game_state['killed_this_night'] == target_player_data['obj'].id and \
                       game_state['players'][target_player_data['obj'].id]['status'] == 'dead' and \
                       game_state['players'][target_player_data['obj'].id]['death_reason'] == 'werewolf':

                        witch_player_data['healing_potion_used'] = True
                        game_state['players'][target_player_data['obj'].id]['status'] = 'alive'
                        game_state['players'][target_player_data['obj'].id]['death_reason'] = None

                        game_state['killed_this_night'] = None
                        self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} menghidupkan kembali {target_player_data['obj'].display_name}.")
                        await self.send_dm(witch_player_data['obj'].id, f"Kamu telah berhasil menghidupkan kembali **{target_player_data['obj'].display_name}**.")
                    else:
                        await self.send_dm(witch_player_data['obj'].id, "Ramuan penawarmu tidak berpengaruh karena target tidak dibunuh Werewolf malam ini atau tidak dalam kondisi mati yang bisa diselamatkan.")
                        self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} mencoba menawar {target_player_data['obj'].display_name} tapi gagal.")
                else:
                    await self.send_dm(witch_player_data['obj'].id, "Kamu sudah menggunakan ramuan penawarmu.")
                    self.log_game_event(f"Penyihir {witch_player_data['obj'].display_name} mencoba menawar tapi ramuan habis.")


        print(f"[{datetime.now()}] [DEBUG WW] Pemrosesan aksi malam selesai.")
