from .common import *
from .views import *


class WerewolfFlowMixin:
    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return

        if isinstance(message.channel, discord.DMChannel):
            await self._process_dm_werewolf_command(message)
        elif isinstance(message.channel, discord.Thread) and message.channel.name.startswith("Werewolf Den"):
            await self._process_thread_werewolf_command(message)

    async def _process_dm_werewolf_command(self, message):
        """Processes DM commands for Werewolf roles."""
        player_id = message.author.id
        game_state = None
        for channel_id, state in self.werewolf_game_states.items():
            if player_id in state['players'] and state['players'][player_id]['status'] == 'alive':
                game_state = state
                break

        if not game_state:
            return

        player_data = game_state['players'][player_id]
        role_name = player_data['role']
        role_info = self.werewolf_roles_data['roles'].get(role_name, {})

        if game_state['phase'] != 'night':
            return await message.channel.send("Bukan waktunya untuk beraksi! Tunggu hingga malam tiba.")

        content = message.content.lower().strip()
        parts = content.split()

        if len(parts) != 2 or not parts[1].isdigit():
            return await message.channel.send("Format perintah tidak valid. Gunakan: `!<peran> <nomor_warga>`")

        command = parts[0]
        target_num = int(parts[1])

        target_member_obj = game_state['player_map'].get(target_num)
        if not target_member_obj or target_member_obj.id not in game_state['living_players']:
            return await message.channel.send("Nomor warga tidak valid atau warga sudah mati. Pilih dari daftar pemain hidup.")

        target_id = target_member_obj.id

        if not role_info.get('can_target_self', False) and target_id == player_id:
            return await message.channel.send("Kamu tidak bisa menarget dirimu sendiri untuk aksi ini.")

        if role_name in ["Werewolf", "Alpha Werewolf", "Mata-Mata Werewolf"]:
            if isinstance(game_state.get('werewolf_dm_thread'), discord.Thread) and message.channel.id != game_state['werewolf_dm_thread'].id:
                return await message.channel.send(f"Silakan lakukan aksi Werewolf Anda di thread grup Werewolf: <#{game_state['werewolf_dm_thread'].id}>")

            if command == '!bunuh' and role_name in ["Werewolf", "Alpha Werewolf"]:
                alpha_ww_exists = False
                for p_id, p_data in game_state['players'].items():
                    if p_data['status'] == 'alive' and p_data['role'] == "Alpha Werewolf":
                        alpha_ww_exists = True
                        break

                if alpha_ww_exists and role_name == "Werewolf":
                    await message.channel.send("Hanya Alpha Werewolf yang bisa membuat keputusan pembunuhan. Silakan diskusikan di thread dan biarkan Alpha Werewolf memilih.")
                    return

                game_state['werewolf_votes'][player_id] = target_id
                await message.channel.send(f"Kamu telah memilih untuk membunuh **{target_member_obj.display_name}**.")
                self.log_game_event(f"{message.author.display_name} ({role_name}) memilih untuk membunuh {target_member_obj.display_name}.")
            elif command == '!intai' and role_name == "Mata-Mata Werewolf":
                game_state['role_actions_pending'][player_id] = {role_name: target_id}
                await message.channel.send(f"Kamu telah memilih untuk mengintai **{target_member_obj.display_name}**.")
                self.log_game_event(f"{message.author.display_name} ({role_name}) memilih untuk mengintai {target_member_obj.display_name}.")
            else:
                return await message.channel.send("Perintah tidak valid untuk peran Anda atau fase saat ini.")
            return

        if command == role_info.get('dm_command'):
            if role_name == "Penyihir":
                if parts[0] == '!racun':
                    if player_data['poison_potion_used']:
                        return await message.channel.send("Kamu sudah menggunakan ramuan racunmu.")
                    game_state['role_actions_pending'][player_id] = {role_name: target_id, 'Penyihir_command': 'racun'}
                    await message.channel.send(f"Kamu telah memilih untuk meracuni **{target_member_obj.display_name}**.")
                    self.log_game_event(f"{message.author.display_name} ({role_name}) memilih untuk meracuni {target_member_obj.display_name}.")
                elif parts[0] == '!penawar':
                    if player_data['healing_potion_used']:
                        return await message.channel.send("Kamu sudah menggunakan ramuan penawarmu.")
                    if game_state['killed_this_night'] == target_id and game_state['players'][target_id]['status'] == 'dead' and game_state['players'][target_id]['death_reason'] == 'werewolf':
                        game_state['role_actions_pending'][player_id] = {role_name: target_id, 'Penyihir_command': 'penawar'}
                        await message.channel.send(f"Kamu telah memilih untuk menawar **{target_member_obj.display_name}**.")
                        self.log_game_event(f"{message.author.display_name} ({role_name}) memilih untuk menawar {target_member_obj.display_name}.")
                    else:
                        return await message.channel.send("Ramuan penawarmu tidak berpengaruh karena target tidak dibunuh Werewolf malam ini atau tidak dalam kondisi mati yang bisa diselamatkan.")
                else:
                    return await message.channel.send("Ramuan tidak dikenal. Gunakan `!racun` atau `!penawar`.")

            elif command in ["!lindungi", "!cek", "!jaga", "!jagamalam", "!perisai", "!tembak"]:
                game_state['role_actions_pending'][player_id] = {role_name: target_id}
                await message.channel.send(f"Kamu telah memilih **{target_member_obj.display_name}** untuk aksi {role_name}.")
                self.log_game_event(f"{message.author.display_name} ({role_name}) memilih {target_member_obj.display_name}.")
            else:
                await message.channel.send("Perintah tidak valid untuk peran Anda.")
        else:
            await message.channel.send("Perintah tidak valid untuk peran Anda atau fase saat ini. Cek `!ww help`.")

        print(f"[{datetime.now()}] [DEBUG WW] Aksi peran DM diproses: {message.author.display_name} ({role_name}) -> {target_member_obj.display_name}.")

    async def _process_thread_werewolf_command(self, message):
        """Processes commands inside the Werewolf private thread."""
        player_id = message.author.id
        thread_channel_id = message.channel.id

        game_state = None
        for channel_id, state in self.werewolf_game_states.items():
            if state.get('werewolf_dm_thread') and state['werewolf_dm_thread'].id == thread_channel_id:
                game_state = state
                break

        if not game_state:
            return

        player_data = game_state['players'].get(player_id)
        if not player_data or player_data['status'] != 'alive' or player_data['role_info'].get('team') != "Werewolf":
            await message.channel.send("Hanya Werewolf yang hidup yang dapat berinteraksi di sini.", ephemeral=True)
            return

        role_name = player_data['role']
        content = message.content.lower().strip()
        parts = content.split()

        if len(parts) != 2 or not parts[1].isdigit():
            return await message.channel.send("Format perintah tidak valid. Gunakan: `!bunuh <nomor_warga>` atau `!intai <nomor_warga>`")

        command = parts[0]
        target_num = int(parts[1])

        target_member_obj = game_state['player_map'].get(target_num)
        if not target_member_obj or target_member_obj.id not in game_state['living_players']:
            return await message.channel.send(f"Nomor warga `{target_num}` tidak valid atau warga sudah mati. Pilih dari daftar pemain hidup.")

        target_id = target_member_obj.id

        if game_state['phase'] != 'night':
            return await message.channel.send("Bukan waktunya untuk beraksi! Tunggu hingga malam tiba.")

        if command == '!bunuh' and role_name in ["Werewolf", "Alpha Werewolf"]:
            alpha_ww_exists = False
            for p_id, p_data in game_state['players'].items():
                if p_data['status'] == 'alive' and p_data['role'] == "Alpha Werewolf":
                    alpha_ww_exists = True
                    break

            if alpha_ww_exists and role_name == "Werewolf":
                await message.channel.send("Hanya Alpha Werewolf yang bisa membuat keputusan pembunuhan. Silakan diskusikan di sini dan biarkan Alpha Werewolf memilih.")
                return

            game_state['werewolf_votes'][player_id] = target_id
            await message.add_reaction("✅")
            await message.channel.send(f"**{message.author.display_name}** telah memilih untuk membunuh **{target_member_obj.display_name}**.", delete_after=10)
            self.log_game_event(f"{message.author.display_name} ({role_name}) memilih untuk membunuh {target_member_obj.display_name} di thread.")
        elif command == '!intai' and role_name == "Mata-Mata Werewolf":
            game_state['role_actions_pending'][player_id] = {role_name: target_id}
            await message.add_reaction("✅")
            await message.channel.send(f"**{message.author.display_name}** telah memilih untuk mengintai **{target_member_obj.display_name}**.", delete_after=10)
            self.log_game_event(f"{message.author.display_name} ({role_name}) memilih untuk mengintai {target_member_obj.display_name} di thread.")
        else:
            await message.channel.send("Perintah tidak valid untuk peran Anda di thread ini.", ephemeral=True)
            return

        print(f"[{datetime.now()}] [DEBUG WW] Aksi peran thread diproses: {message.author.display_name} ({role_name}) -> {target_member_obj.display_name}.")

    def _get_time_remaining(self, end_time_str):
        if not end_time_str:
            return "N/A"
        end_time = datetime.fromisoformat(end_time_str)
        time_left = end_time - datetime.utcnow()
        total_seconds = int(time_left.total_seconds())
        if total_seconds <= 0:
            return "Waktu habis!"

        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes} menit {seconds} detik"

    async def send_dm(self, user_id, message, embed=None):
        """Helper to send DM to a user."""
        user = self.bot.get_user(user_id)
        if not user:
            print(f"[{datetime.now()}] [DEBUG WW] Gagal menemukan user {user_id} untuk DM.")
            return
        try:
            dm_channel = await user.create_dm()
            await dm_channel.send(content=message, embed=embed)
            print(f"[{datetime.now()}] [DEBUG WW] DM berhasil dikirim ke {user.display_name}.")
        except discord.Forbidden:
            print(f"[{datetime.now()}] [DEBUG WW] Gagal DM {user.display_name}. DM tertutup.")
        except Exception as e:
            print(f"[{datetime.now()}] [DEBUG WW] Error mengirim DM ke {user.display_name}: {e}")

    def log_game_event(self, event_message):
        """Helper to log game events."""
        print(f"[{datetime.now()}] [GAME LOG] {event_message}")

    async def _voting_reminder(self, game_state, voting_start_time):
        main_channel = game_state['main_channel']
        while datetime.utcnow() < voting_start_time:
            await asyncio.sleep(10)
            if game_state['phase'] not in ['day', 'voting']:
                return

        if game_state['phase'] == 'day':
            game_state['phase'] = 'voting'
            await main_channel.send("🔔 **WAKTU VOTING!** Kalian punya waktu singkat untuk memilih siapa yang akan digantung. Gunakan `!vote <nomor_warga>` sekarang!")

        voting_end_time = datetime.fromisoformat(game_state['timers']['voting_end_time'])
        while datetime.utcnow() < voting_end_time:
            time_left = voting_end_time - datetime.utcnow()
            total_seconds = int(time_left.total_seconds())
            if total_seconds <= 0: break

            minutes, seconds = divmod(total_seconds, 60)
            if minutes < 1 and seconds % 10 == 0:
                await main_channel.send(f"⏳ **{seconds} detik** tersisa untuk voting!", delete_after=10)
            elif minutes > 0 and minutes % 1 == 0 and seconds == 0:
                    await main_channel.send(f"⏳ **{minutes} menit** tersisa untuk voting!", delete_after=10)
            await asyncio.sleep(min(10, total_seconds if total_seconds > 0 else 1))

    async def _process_day_vote(self, game_state):
        print(f"[{datetime.now()}] [DEBUG WW] Memproses voting siang.")
        main_channel = game_state['main_channel']

        votes = game_state['role_actions_votes'].get('vote', {})

        if not votes:
            game_state['voted_out_today'] = None
            print(f"[{datetime.now()}] [DEBUG WW] Tidak ada vote siang.")
            return

        target_counts = Counter()
        for voter_id, target_id in votes.items():
            if voter_id in game_state['living_players']:
                target_counts[target_id] += 1

        if not target_counts:
            game_state['voted_out_today'] = None
            print(f"[{datetime.now()}] [DEBUG WW] Tidak ada vote valid dari pemain hidup.")
            return

        max_votes = 0
        potential_lynch_targets = []
        for target_id, count in target_counts.items():
            if count > max_votes:
                max_votes = count
                potential_lynch_targets = [target_id]
            elif count == max_votes:
                potential_lynch_targets.append(target_id)

        lynched_player_id = random.choice(potential_lynch_targets)
        print(f"[{datetime.now()}] [DEBUG WW] Target lynch terpilih: {lynched_player_id} dengan {max_votes} suara.")

        guard_target_id = None
        for p_id, p_data in game_state['players'].items():
            if p_data['status'] == 'alive' and p_data['role'] == 'Pengawal':
                if p_id in game_state['role_actions_pending'] and 'Pengawal' in game_state['role_actions_pending'][p_id]:
                    guard_target_id = game_state['role_actions_pending'][p_id]['Pengawal']
                    break

        if lynched_player_id == guard_target_id:
            guarded_member = game_state['players'].get(lynched_player_id, {}).get('obj')
            if guarded_member:
                await main_channel.send(f"🛡️ **{guarded_member.display_name}** diselamatkan dari hukuman mati oleh seorang Pengawal misterius!")
                self.log_game_event(f"{guarded_member.display_name} diselamatkan oleh Pengawal dari hukuman gantung.")
            game_state['voted_out_today'] = None
        else:
            game_state['voted_out_today'] = lynched_player_id
            player_data_lynched = game_state['players'].get(lynched_player_id)
            if player_data_lynched:
                player_data_lynched['status'] = 'dead'
                player_data_lynched['death_reason'] = 'lynched'
                game_state['living_players'].discard(lynched_player_id)
                game_state['dead_players'].add(lynched_player_id)
                self.log_game_event(f"{player_data_lynched['obj'].display_name} dilynch.")

    def _check_win_condition(self, game_state):
        living_werewolves = {p_id for p_id, p_data in game_state['players'].items() if p_data['status'] == 'alive' and p_data['role_info'].get('team') == "Werewolf"}
        living_villagers = {p_id for p_id, p_data in game_state['players'].items() if p_data['status'] == 'alive' and p_data['role_info'].get('team') == "Village"}

        print(f"[{datetime.now()}] [DEBUG WW] Cek kondisi kemenangan. WW hidup: {len(living_werewolves)}, Warga hidup: {len(living_villagers)}.")

        if not living_werewolves and len(living_villagers) > 0:
            print(f"[{datetime.now()}] [DEBUG WW] Kondisi menang: Desa menang (semua WW mati).")
            return "Village"

        if len(living_werewolves) > 0 and len(living_werewolves) >= len(living_villagers):
            print(f"[{datetime.now()}] [DEBUG WW] Kondisi menang: Werewolf menang (jumlah WW >= jumlah Warga).")
            return "Werewolf"

        if not living_villagers and len(living_werewolves) > 0:
            print(f"[{datetime.now()}] [DEBUG WW] Kondisi menang: Werewolf menang (semua warga mati, WW masih ada).")
            return "Werewolf"

        print(f"[{datetime.now()}] [DEBUG WW] Belum ada kondisi kemenangan terpenuhi. (WW: {len(living_werewolves)}, Warga: {len(living_villagers)})")
        return None

    async def _end_game(self, game_state, winner):
        print(f"[{datetime.now()}] [DEBUG WW] _end_game dipanggil. Pemenang: {winner}.")
        main_channel = game_state['main_channel']
        game_state['phase'] = 'game_over'

        players_to_check_hunter = list(game_state['players'].keys())
        for player_id in players_to_check_hunter:
            player_data = game_state['players'].get(player_id)
            if player_data and player_data['status'] == 'dead' and player_data['role'] == 'Pemburu':
                hunter_target_id = player_data.get('hunter_target')
                if hunter_target_id:
                    target_player_data = game_state['players'].get(hunter_target_id)
                    if target_player_data and target_player_data['status'] == 'alive':
                        target_player_data['status'] = 'dead'
                        target_player_data['death_reason'] = 'hunter_revenge'
                        game_state['living_players'].discard(hunter_target_id)
                        game_state['dead_players'].add(hunter_target_id)
                        await main_channel.send(f"🔫 Sebagai balas dendam, Pemburu **{player_data['obj'].display_name}** menembak mati **{target_player_data['obj'].display_name}**!")
                        self.log_game_event(f"Pemburu {player_data['obj'].display_name} menembak mati {target_player_data['obj'].display_name} sebagai balas dendam.")
                        if game_state['voice_client'] and target_player_data['obj'].voice and target_player_data['obj'].voice.channel:
                               try:
                                   await target_player_data['obj'].move_to(main_channel.guild.afk_channel or None)
                               except discord.Forbidden:
                                   pass
                               except Exception as e:
                                   print(f"[{datetime.now()}] [DEBUG WW] Error memindahkan korban Pemburu: {e}")
                    else:
                        await main_channel.send(f"Pemburu **{player_data['obj'].display_name}** mencoba menembak, tetapi targetnya tidak valid atau sudah mati.")
                        self.log_game_event(f"Pemburu {player_data['obj'].display_name} mencoba menembak target invalid.")
                else:
                    await main_channel.send(f"Pemburu **{player_data['obj'].display_name}** mati, tetapi tidak menembak siapapun.")
                    self.log_game_event(f"Pemburu {player_data['obj'].display_name} mati tanpa menembak.")

        final_winner = self._check_win_condition(game_state)
        if final_winner:
            winner = final_winner


        if winner == "Werewolf":
            embed = discord.Embed(
                title="🐺 Para Werewolf Berjaya! 🐺",
                description="Kegelapan menyelimuti desa. Para Werewolf telah menguasai dan memangsa semua penduduk!",
                color=discord.Color.dark_red()
            )
            embed.set_image(url=self.global_werewolf_config['default_config']['image_urls'].get('night_phase_image_url'))
        else:
            embed = discord.Embed(
                title="🌟 Penduduk Desa Selamat! 🌟",
                description="Para penduduk telah bersatu dan berhasil mengusir semua Werewolf dari desa!",
                color=discord.Color.gold()
            )
            embed.set_image(url=self.global_werewolf_config['default_config']['image_urls'].get('day_phase_image_url'))

        await main_channel.send(embed=embed)
        await asyncio.sleep(3)

        final_roles_text = ""
        for player_id in game_state['players']:
            player_data = game_state['players'][player_id]
            member = player_data['obj']
            role = player_data['role']
            status = "HIDUP" if player_data['status'] == 'alive' else "MATI"

            if member:
                player_num = game_state['reverse_player_map'].get(player_id, '?')
                final_roles_text += f"**{player_num}. {member.display_name}** ({role}) - {status}\n"

        final_roles_embed = discord.Embed(
            title="📜 Ringkasan Akhir Permainan 📜",
            description=final_roles_text,
            color=discord.Color.greyple()
        )
        await main_channel.send(embed=final_roles_embed)

        if game_state.get('voice_client'):
            await game_state['voice_client'].disconnect()
            game_state['voice_client'] = None
            print(f"[{datetime.now()}] [DEBUG WW] Bot disconnect dari VC.")

        for player_id in game_state['players']:
            player_data = game_state['players'][player_id]
            player = player_data['obj']
            if not player:
                print(f"[{datetime.now()}] [DEBUG WW] Pemain {player_id} tidak ditemukan untuk hadiah.")
                continue

            player_role = player_data['role']
            is_living = player_data['status'] == 'alive'

            player_team_won = False
            player_role_data = self.werewolf_roles_data['roles'].get(player_role, {})
            if winner == "Werewolf" and player_role_data.get('team') == "Werewolf":
                player_team_won = True
            elif winner == "Village" and player_role_data.get('team') == "Village":
                player_team_won = True

            if player_team_won:
                if is_living:
                    await self.give_rewards_with_bonus_check(player, main_channel.guild.id, main_channel, custom_rsw=500, custom_exp=300)
                    print(f"[{datetime.now()}] [DEBUG WW] {player.display_name} (HIDUP, TIM MENANG) mendapat hadiah penuh.")
                else:
                    await self.give_rewards_with_bonus_check(player, main_channel.guild.id, main_channel, custom_rsw=100, custom_exp=50)
                    print(f"[{datetime.now()}] [DEBUG WW] {player.display_name} (MATI, TIM MENANG) mendapat hadiah parsial.")
            else:
                await self.give_rewards_with_bonus_check(player, main_channel.guild.id, main_channel, custom_rsw=50, custom_exp=25)
                print(f"[{datetime.now()}] [DEBUG WW] {player.display_name} (TIM KALAH) mendapat hadiah partisipasi.")

        print(f"[{datetime.now()}] [DEBUG WW] Game berakhir di channel {game_state['main_channel'].name}. Pemenang: {winner}.")

        donasi_embed = discord.Embed(
            title="✨ Suka dengan permainannya? Dukung kami! ✨",
            description=(
                "Pengembangan bot ini membutuhkan waktu dan usaha. "
                "Setiap dukungan kecil dari Anda sangat berarti untuk menjaga bot ini tetap aktif "
                "dan menghadirkan fitur-fitur baru yang lebih seru!\n\n"
                "Terima kasih telah bermain!"
            ),
            color=discord.Color.gold()
        )
        donasi_view = discord.ui.View()
        donasi_view.add_item(discord.ui.Button(label="Bagi Bagi (DANA/Gopay/OVO)", style=discord.ButtonStyle.url, url="https://bagibagi.co/Rh7155"))
        donasi_view.add_item(discord.ui.Button(label="Saweria (All Payment Method)", style=discord.ButtonStyle.url, url="https://saweria.co/RH7155"))

        await main_channel.send(embed=donasi_embed, view=donasi_view)
        print(f"[{datetime.now()}] [DEBUG WW] Pesan donasi dikirim di akhir game Werewolf.")
