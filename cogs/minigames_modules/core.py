from .common import *
from .views import *


class CoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.active_emoji_games = {}
        self.active_hangman_games = {}
        self.active_resacak_games = {}
        self.active_resipa_games = {}
        self.active_sambung_games = {}
        self.active_voting_games = {}
        self.active_games = set()
        self.spyfall_game_states = {}
        self.spyfall_tasks = {}
        self.spyfall_sessions = {}
        self.active_game_tasks = {}
        self.bank_data = load_json_from_root('data/bank_data.json')
        self.level_data = load_json_from_root('data/level_data.json')
        self.allowed_channels = load_json_from_root('data/game_channels.json')
        self.config_data = load_json_from_root('data/config.json')
        self.last_spy_id = self.config_data.get('last_spy_id', None)

        self.emoji_questions = self.load_data_file('data/emoji_questions.json', "questions")
        self.sambung_kata_words_en = load_json_from_root('data/sambung_kata_words_en.json')
        self.hangman_questions = self.load_data_file('data/questions_hangman.json')
        self.resacak_questions = self.load_data_file('data/questions_hangman.json')
        self.resipa_questions = self.load_data_file('data/questions_resipa.json')
        self.sambung_kata_words = self.load_data_file('data/sambung_kata_words.json')
        self.siapakah_aku_data = load_json_from_root('data/siapakah_aku.json')
        self.pernah_gak_pernah_data = load_json_from_root('data/pernah_gak_pernah.json')
        self.hitung_cepat_data = load_json_from_root('data/hitung_cepat.json')
        self.mata_mata_locations = load_json_from_root('data/mata_mata_locations.json')
        self.tekateki_harian_data = load_json_from_root('data/teka_teki_harian.json')
        self.siapa_paling_questions = load_json_from_root('data/siapa_paling.json')
        self.escape_room_questions = load_json_from_root('data/escape_room_questions.json')
        self.new_game_sessions = {}

        self.bantuan_price_emoji = 35
        self.reward_per_correct_emoji = 30
        self.time_limit_emoji = 60
        self.bantuan_price_hangman = 40
        self.reward_per_correct_hangman = 30
        self.resacak_reward = {"rsw": 50, "exp": 100}
        self.resipa_reward = {"rsw": 50, "exp": 100}
        self.sambung_kata_winner_reward = {"rsw": 60, "exp": 120}
        self.voting_winner_reward = {"rsw": 60, "exp": 120}
        self.voting_participant_reward = {"rsw": 25, "exp": 50}
        self.resacak_time_limit = 30
        self.resipa_time_limit = 30
        self.sambung_kata_time_limit = 20
        self.hangman_time_limit = 45
        self.hangman_second_clue_delay = 12
        self.reward = {"rsw": 50, "exp": 100}

        self.daily_puzzle = None
        self.daily_puzzle_solvers = set()
        self.daily_puzzle_channel_id = int(os.getenv("DAILY_PUZZLE_CHANNEL_ID", 765140300145360896))
        self.quiz_attempts_per_question = {}
        self.cooldown_users = {}

    def cog_unload(self):
        if hasattr(self, 'post_daily_puzzle') and self.post_daily_puzzle.is_running():
            self.post_daily_puzzle.cancel()

    def load_data_file(self, file_path, key=None):
        data = load_json_from_root(file_path)
        if key:
            return data.get(key, [])
        return data

    def get_game_questions(self, channel_id, key, fallback):
        source = fallback if isinstance(fallback, list) else []
        required_fields = MINIGAME_BANK_FIELDS.get(key)
        id_field = MINIGAME_BANK_ID_FIELDS.get(key)
        if not required_fields or not id_field:
            log.error("Unknown minigame bank key: %s", key)
            return []

        questions = []
        seen = set()
        for question in source:
            if not isinstance(question, dict):
                log.error("Skipping non-object entry in minigame bank %s", key)
                continue
            missing = [field for field in required_fields if field not in question]
            if missing:
                log.error("Skipping incomplete entry in minigame bank %s; missing %s", key, ", ".join(missing))
                continue
            text_fields = required_fields
            if key == "who_am_i":
                text_fields = tuple(field for field in required_fields if field not in {"clues_id", "clues_en"})
            if any(not isinstance(question[field], str) or not question[field].strip() for field in text_fields):
                log.error("Skipping empty bilingual field in minigame bank %s", key)
                continue
            if key == "who_am_i" and (
                not isinstance(question["clues_id"], list)
                or not isinstance(question["clues_en"], list)
                or not question["clues_id"]
                or len(question["clues_id"]) != len(question["clues_en"])
                or any(not isinstance(clue, str) or not clue.strip() for clue in (*question["clues_id"], *question["clues_en"]))
            ):
                log.error("Skipping invalid bilingual clue list in minigame bank %s", key)
                continue
            identity = " ".join(str(question[id_field]).casefold().split())
            if identity in seen:
                continue
            seen.add(identity)
            questions.append(question)
        return questions

    def get_game_text(self, channel_id, indonesian, english):
        return bilingual_text(indonesian, english)

    def get_anomaly_multiplier(self):
        try:
            dunia_cog = self.bot.get_cog('DuniaHidup')
            if dunia_cog and hasattr(dunia_cog, 'active_anomaly') and isinstance(dunia_cog.active_anomaly, dict):
                if dunia_cog.active_anomaly.get('type') == 'exp_boost':
                    return dunia_cog.active_anomaly.get('effect', {}).get('multiplier', 1)
        except Exception:
            pass
        return 1

    async def end_game_cleanup(self, channel_id, channel_obj=None, game_type=None, session_id=None):
        """Memastikan channel_id selalu dibersihkan dari active_games."""
        if session_id is not None and self.spyfall_sessions.get(channel_id) != session_id:
            return

        game_task = self.active_game_tasks.get(channel_id)
        if game_task and game_task is not asyncio.current_task():
            self.active_game_tasks.pop(channel_id, None)
            if not game_task.done():
                game_task.cancel()
                await asyncio.gather(game_task, return_exceptions=True)
                return
        else:
            self.active_game_tasks.pop(channel_id, None)

        if channel_id:
            self.active_games.discard(channel_id)
        if channel_obj and hasattr(channel_obj, 'id'):
            self.active_games.discard(channel_obj.id)

        new_game_session = self.new_game_sessions.pop(channel_id, None)
        if new_game_session:
            new_game_session["ended"] = True
            new_game_session["phase"] = "ended"
            for event_key in ("stage_event", "guess_event", "round_event"):
                event = new_game_session.get(event_key)
                if event:
                    event.set()
            for view in (new_game_session.get("lobby_view"), new_game_session.get("game_view")):
                if view:
                    view.stop()

        task_entry = self.spyfall_tasks.get(channel_id)
        if task_entry and (session_id is None or task_entry[0] == session_id):
            self.spyfall_tasks.pop(channel_id, None)
            task = task_entry[1]
            if task is not asyncio.current_task() and not task.done():
                task.cancel()

        game_state = self.spyfall_game_states.get(channel_id)
        if game_state and (session_id is None or game_state.get('session_id') == session_id):
            spy_member = game_state.get('spy')
            self.last_spy_id = spy_member.id if spy_member else None
            self.config_data['last_spy_id'] = self.last_spy_id
            save_json_to_root(self.config_data, 'data/config.json')
            self.spyfall_game_states.pop(channel_id, None)
        if session_id is None or self.spyfall_sessions.get(channel_id) == session_id:
            self.spyfall_sessions.pop(channel_id, None)

        if channel_id in self.quiz_attempts_per_question:
            self.quiz_attempts_per_question.pop(channel_id, None)

        users_in_cooldown = [uid for uid, c_time in self.cooldown_users.items() if c_time > datetime.now()]
        for uid in users_in_cooldown:
            self.cooldown_users.pop(uid, None)

        for g_dict in [self.active_emoji_games, self.active_hangman_games, self.active_resacak_games,
                       self.active_resipa_games, self.active_sambung_games, self.active_voting_games]:
            g_dict.pop(channel_id, None)

        if channel_obj:
            self.game_completion_count = getattr(self, 'game_completion_count', 0) + 1
            if self.game_completion_count % 4 == 0:
                donation_message = (
                    "🎮 **Permainan Telah Usai!** Terima kasih sudah bermain bersama kami.\n\n"
                    "Apakah kamu menikmati keseruan ini? Dukung terus pengembangan bot agar kami "
                    "bisa terus menghadirkan minigames yang makin asyik dan menantang! 🙏"
                )
                try:
                    await channel_obj.send(donation_message, view=DonationView())
                except Exception:
                    pass

    def track_game_task(self, channel_id, task=None):
        task = task or asyncio.current_task()
        if task is None:
            return None
        self.active_game_tasks[channel_id] = task

        def forget_finished_task(finished_task):
            if self.active_game_tasks.get(channel_id) is finished_task:
                self.active_game_tasks.pop(channel_id, None)

        task.add_done_callback(forget_finished_task)
        return task

    async def give_rewards_with_bonus_check(self, user: discord.Member, channel: discord.TextChannel, reward_base: dict = None):
        if reward_base is None:
            reward_base = self.reward.copy()

        anomaly_multiplier = self.get_anomaly_multiplier()
        final_rsw = int(reward_base.get('rsw', 0) * anomaly_multiplier)
        final_exp = int(reward_base.get('exp', 0) * anomaly_multiplier)

        user_id_str, guild_id_str = str(user.id), str(user.guild.id)
        leveling_cog = self.bot.get_cog("ProgressionSystem")
        if leveling_cog and hasattr(leveling_cog, "add_user_rewards"):
            leveling_cog.add_user_rewards(user.guild.id, user.id, exp_amount=final_exp, rswn_amount=final_rsw)
        else:
            self.bank_data = load_json_from_root('data/bank_data.json')
            self.level_data = load_json_from_root('data/level_data.json')
            self.bank_data.setdefault(user_id_str, {'balance': 0, 'debt': 0})['balance'] += final_rsw
            user_level_data = self.level_data.setdefault(guild_id_str, {}).setdefault(user_id_str, {'exp': 0, 'level': 1})
            user_level_data['exp'] += final_exp
            save_json_to_root(self.bank_data, 'data/bank_data.json')
            save_json_to_root(self.level_data, 'data/level_data.json')

        if anomaly_multiplier > 1 and channel:
            await channel.send(f"✨ **BONUS ANOMALI!** {user.mention} mendapatkan hadiah berlipat ganda ({final_rsw} RSWN & {final_exp} EXP)!", delete_after=15)

    async def send_game_message(self, ctx, *args, **kwargs):
        if kwargs.get("file"):
            return await send_v2_message(self.bot, ctx.channel.id, [], files=[kwargs["file"]])

        if not args:
            raise ValueError("send_game_message requires a message")

        card = build_v2_card(description=str(args[0]), color=0x5865f2)
        response = await send_v2_message(self.bot, ctx.channel.id, [card])
        if isinstance(response, dict) and response.get("error_msg"):
            raise RuntimeError(f"Failed to send game message: {response['error_msg']}")

        delete_after = kwargs.get("delete_after")
        message_id = int(response["id"]) if isinstance(response, dict) and response.get("id") else None
        if delete_after and message_id:
            async def delete_later():
                await asyncio.sleep(delete_after)
                channel = self.bot.get_channel(ctx.channel.id)
                if channel:
                    try:
                        message = await channel.fetch_message(message_id)
                        await message.delete()
                    except discord.NotFound:
                        return
                    except discord.HTTPException:
                        log.exception("Failed to delete temporary game message %s", message_id)
            asyncio.create_task(delete_later())
        return response

    async def start_game_check(self, ctx):
        if hasattr(ctx, 'interaction') and ctx.interaction and not ctx.interaction.response.is_done():
            try:
                await ctx.defer()
            except Exception:
                pass
        if ctx.channel.id in self.active_games:
            card = build_v2_card(
                title="⚠️ Ada Game Aktif",
                description="Masih ada permainan yang sedang berlangsung di channel ini. / A game is already running in this channel.\n"
                            "Tunggu hingga selesai, atau gunakan `!stopgame` untuk mereset sesi yang macet. / Wait for it to finish or use `!stopgame` to reset a stuck session.",
                color=0xe67e22
            )
            await send_v2_message(self.bot, ctx.channel.id, [card])
            return False
        self.active_games.add(ctx.channel.id)
        self.track_game_task(ctx.channel.id)
        return True

    def is_channel_allowed(self, game_name, channel_id):
        game_channels = self.allowed_channels.get(game_name)
        if game_channels and channel_id not in game_channels:
            return False
        return True

    @commands.hybrid_command(name="minigames", aliases=['games', 'daftargame', 'listgame'], description="Pusat Arcade & Minigames interaktif server")
    async def games_catalog_cmd(self, ctx):
        bot_name = self.bot.user.name if self.bot.user else "Bot"
        title = f"🎮 {bot_name} • PUSAT ARCADE & MINIGAMES"
        description = (
            f"Selamat datang di arena bermain **{bot_name}**! Pilih game untuk melihat aturan dalam Bahasa Indonesia dan English.\n"
            f"Welcome to **{bot_name}**! Choose a game to see its rules in Indonesian and English.\n\n"
            "👉 **Pilih game lalu tekan Mulai / Choose a game and press Start** untuk bermain di channel ini / to play in this channel."
        )
        fields = [
            {"name": "🔗 Multiplayer & Party", "value": "`!sambung`, `!siapapaling`, `!matamata`, `!pernahgak`", "inline": False},
            {"name": "🧠 Kuis & Asah Otak", "value": "`!tebakemoji`, `!susunkata`, `!kuisipa`, `!hangman`, `!siapaaku`, `!hitungcepat`", "inline": False},
            {"name": "🆕 Game Baru / New Games", "value": "Escape Room • Codebreaker • Rantai Ingatan / Memory Chain", "inline": False},
            {"name": "🌐 Bahasa / Language", "value": "Instruksi dan pertanyaan ditampilkan dalam Bahasa Indonesia dan English.", "inline": False},
            {"name": "🧹 Emergency Reset", "value": "Ketik `!stopgame` jika ada game yang macet di channel ini.", "inline": False}
        ]
        footer = "Pilih game / Choose a game, lalu tekan Mulai / Start"
        view = GameCatalogView(self, ctx)
        card = build_v2_card(
            title=title,
            description=description,
            fields=fields,
            color=0xf1c40f,
            footer=footer
        )
        if ctx.interaction:
            return await send_v2_interaction(self.bot, ctx.interaction, card, view=view, ephemeral=False)
        return await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    @commands.command(name="stopgame", aliases=['resetgame', 'batalgame', 'cancelgame', 'endgame'])
    async def stop_game_cmd(self, ctx):
        channel_id = ctx.channel.id
        await self.end_game_cleanup(channel_id, ctx.channel)
        card = build_v2_card(
            title="🧹 Status Game Direset / Game Reset",
            description=f"Antrean dan status permainan di channel {ctx.channel.mention} telah dibersihkan.\n"
                        f"Game queue and status in {ctx.channel.mention} have been cleared. Kamu bisa memulai game baru / You can start a new game now!",
            color=0x2ecc71
        )
        await send_v2_message(self.bot, ctx.channel.id, [card])

    @commands.command(name="setgamechannel")
    @commands.has_permissions(administrator=True)
    async def set_game_channel(self, ctx, game_name: str, action: str, channel: discord.TextChannel = None):
        game_name = game_name.lower()
        alias_map = {
            'sambung': 'ressambung', 'sk': 'ressambung', 'sambungkata': 'ressambung',
            'tebakemoji': 'resmoji', 'emoji': 'resmoji',
            'hangman': 'resman', 'tebakkata': 'resman',
            'susunkata': 'resacak', 'acak': 'resacak',
            'kuisipa': 'resipa', 'ipa': 'resipa',
            'siapapaling': 'siapapaling', 'paling': 'siapapaling'
        }
        canonical_name = alias_map.get(game_name, game_name)
        valid_games = ['resmoji', 'resman', 'resacak', 'resipa', 'ressambung', 'siapapaling']
        if canonical_name not in valid_games:
            return await ctx.send(f"Nama game tidak valid. Pilih dari: `sambung`, `tebakemoji`, `hangman`, `susunkata`, `kuisipa`, `siapapaling`.")
        if canonical_name not in self.allowed_channels:
            self.allowed_channels[canonical_name] = []
        action = action.lower()
        if action == 'add':
            if not channel:
                return await ctx.send("Sebutkan channel yang ingin diizinkan.")
            if channel.id not in self.allowed_channels[canonical_name]:
                self.allowed_channels[canonical_name].append(channel.id)
                await ctx.send(f"✅ Channel {channel.mention} diizinkan untuk game `{canonical_name}`.")
            else:
                await ctx.send(f"Channel {channel.mention} sudah terdaftar.")
        elif action == 'remove':
            if not channel:
                return await ctx.send("Sebutkan channel yang ingin dihapus.")
            if channel.id in self.allowed_channels[canonical_name]:
                self.allowed_channels[canonical_name].remove(channel.id)
                await ctx.send(f"Channel {channel.mention} telah dihapus dari izin game `{canonical_name}`.")
            else:
                await ctx.send(f"Channel {channel.mention} tidak ditemukan dalam izin.")
        elif action == 'list':
            channels = self.allowed_channels.get(canonical_name, [])
            if not channels:
                return await ctx.send(f"Tidak ada pembatasan channel untuk `{canonical_name}`. Game bisa dimainkan di mana saja.")
            channel_mentions = [f"<#{cid}>" for cid in channels]
            await ctx.send(f"Channel yang diizinkan untuk `{canonical_name}`: {', '.join(channel_mentions)}")
        else:
            await ctx.send("Aksi tidak valid. Gunakan `add`, `remove`, atau `list`.")
        save_json_to_root(self.allowed_channels, 'data/game_channels.json')

    async def display_leaderboard(self, ctx, game_title, session_scores):
        if not session_scores: return
        sorted_scores = sorted(session_scores.values(), key=lambda x: x.get("score", x.get("correct", 0)), reverse=True)
        top_users_data = []
        for i, data in enumerate(sorted_scores[:3]):
            user = data['user']
            score = data.get('score', data.get('total_rsw', 0))
            correct = data.get('correct', 0)
            top_users_data.append({
                "member": user,
                "name": user.display_name,
                "rank": i + 1,
                "score_str": f"+{score:,} RSWN",
                "sub_str": f"Benar / Correct: {correct}"
            })
        if top_users_data:
            try:
                from cogs.card_generator import generate_top3_podium_card, clean_display_text
                card_buf = await generate_top3_podium_card(
                    guild=ctx.guild,
                    top_users_data=top_users_data,
                    title_tag=f"{clean_display_text(game_title, fallback='GAME').upper()} TOP 3",
                    subtitle_text=f"Papan Skor / Session Leaderboard: {clean_display_text(game_title, fallback='Game')} • {clean_display_text(ctx.guild.name, fallback='Server')}",
                    bot_name=(self.bot.user.display_name if self.bot.user else "ハキムラーマン"),
                    footer_system=f"Mini Games • Session / Sesi {clean_display_text(game_title, fallback='Game')}"
                )
                if card_buf:
                    file = discord.File(fp=card_buf, filename="minigames_top3.png")
                    await ctx.send(file=file)
            except Exception:
                pass
        lb_fields = []
        for i, data in enumerate(sorted_scores[:5]):
            user = data['user']
            score = data.get('score', data.get('total_rsw', 0))
            lb_fields.append({
                "name": f"#{i + 1}. {user.display_name}",
                "value": f"💰 **Hadiah / Reward RSWN:** +{score}\n✅ **Benar / Correct:** {data.get('correct', 0)}\n❌ **Salah / Incorrect:** {data.get('wrong', 0)}"
            })
        card = build_v2_card(title=f"🏆 Papan Peringkat / Session Leaderboard: {game_title}", fields=lb_fields, color=discord.Color.gold().value)
        await send_v2_message(self.bot, ctx.channel.id, [card])

    async def ensure_daily_puzzle_translation(self, puzzle):
        question = puzzle.get('question') or puzzle.get('riddle')
        answer = puzzle.get('answer')
        if not isinstance(question, str) or not question.strip() or not isinstance(answer, str) or not answer.strip():
            return False
        if puzzle.get('question_en') and puzzle.get('answer_en'):
            if not puzzle.get('category_en'):
                puzzle['category_en'] = 'Logic & Riddles'
            if not puzzle.get('clue_en'):
                puzzle['clue_en'] = 'Think it through!'
            return True

        category = puzzle.get('category', 'Logika & Teka-teki')
        clue = puzzle.get('clue', 'Pikirkan baik-baik!')
        prompt = (
            "Translate the following Indonesian riddle, fixed answer, category, and clue into natural English. "
            "Preserve the riddle's meaning and do not change or solve it. "
            "Return only a JSON object with string fields question_en, answer_en, category_en, and clue_en.\n"
            f"Riddle: {question.strip()}\nFixed answer: {answer.strip()}\n"
            f"Category: {category}\nClue: {clue}"
        )
        try:
            from cogs.ai_assistant import generate_smart_response
            response = await generate_smart_response([prompt], enable_search=False)
            response_text = response.text.strip()
            json_start = response_text.find('{')
            json_end = response_text.rfind('}')
            if json_start < 0 or json_end < json_start:
                raise ValueError("Gemini did not return the required JSON translation")
            translated = json.loads(response_text[json_start:json_end + 1])
            question_en = translated.get('question_en')
            answer_en = translated.get('answer_en')
            category_en = translated.get('category_en')
            clue_en = translated.get('clue_en')
            if not all(
                isinstance(value, str) and value.strip()
                for value in (question_en, answer_en, category_en, clue_en)
            ):
                raise ValueError("Gemini returned an incomplete English translation")
            puzzle['question_en'] = question_en.strip()
            puzzle['answer_en'] = answer_en.strip()
            puzzle['category_en'] = category_en.strip()
            puzzle['clue_en'] = clue_en.strip()
            return True
        except Exception:
            log.exception("Could not translate the daily riddle into English")
            return False
