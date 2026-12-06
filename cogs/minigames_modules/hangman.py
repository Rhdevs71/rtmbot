from .common import *
from .views import *


class HangmanMixin:
    @commands.command(name="hangman", aliases=['tebakkata', 'resman'])
    async def hangman_cmd(self, ctx):
        if not self.is_channel_allowed('resman', ctx.channel.id):
            return await self.send_game_message(ctx, "Permainan Hangman tidak diizinkan di channel ini. / Hangman is not allowed in this channel.")
        if not await self.start_game_check(ctx):
            return

        card = build_v2_card(
            title="🪢 HANGMAN / TEBAK KATA",
            description="Tebak kata rahasia huruf demi huruf! / Guess the hidden word, one letter at a time!\n\n"
                        "1. Ada 10 soal dengan dua petunjuk yang muncul bergiliran. / Play 10 questions with two clues revealed in sequence.\n"
                        f"2. Petunjuk kedua muncul setelah {self.hangman_second_clue_delay} detik; waktu menjawab {self.hangman_time_limit} detik. / The second clue appears after {self.hangman_second_clue_delay} seconds; you have {self.hangman_time_limit} seconds to answer.\n"
                        f"3. Petunjuk jawaban / Buy a hint with `!bantuanhangman` ({self.bantuan_price_hangman} RSWN via DM).",
            color=0x34495e,
            footer="Tekan Mulai / Start untuk bermain."
        )
        async def on_start():
            try:
                self.active_hangman_games[ctx.channel.id] = {
                    "score": 0, "correct": 0, "wrong": 0, "current_question": 0,
                    "time_limit": self.hangman_time_limit, "question": None, "game_over": False, "scores": {}
                }
                await self.play_hangman(ctx)
            finally:
                await self.end_game_cleanup(ctx.channel.id, ctx.channel, 'hangman')

        view = StartGameView(self, ctx.channel.id, ctx.author.id, on_start, timeout=60)
        await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    async def play_hangman(self, ctx):
        game_data = self.active_hangman_games.get(ctx.channel.id)
        questions = self.get_game_questions(ctx.channel.id, "word_puzzles", self.hangman_questions)
        if not game_data or not questions:
            return await self.send_game_message(ctx, "Database soal Hangman belum tersedia / The Hangman question bank is unavailable.")

        sample_size = min(10, len(questions))
        game_data["question"] = random.sample(questions, sample_size)

        for index, question in enumerate(game_data["question"]):
            if game_data.get("game_over"): break
            game_data["current_question"] = index + 1
            await self.ask_hangman(ctx, question, index + 1, sample_size)
            await asyncio.sleep(2)

        await self.end_hangman(ctx)

    async def ask_hangman(self, ctx, question, q_num, total_q):
        game_data = self.active_hangman_games.get(ctx.channel.id)
        if not game_data:
            return
        target_word = question['word_id'].strip()
        accepted_answers = {target_word.casefold(), question['word_en'].strip().casefold()}
        answer_display = bilingual_text(question['word_id'], question['word_en'])
        target_word_en = question['word_en'].strip()
        hidden_id = " ".join(char if not char.isalpha() else "_" for char in target_word)
        hidden_en = " ".join(char if not char.isalpha() else "_" for char in target_word_en)
        clue_fields = [
            {"name": "🏷️ Kategori / Category", "value": f"`{bilingual_text(question['category_id'], question['category_en'])}`", "inline": True},
            {"name": "💡 Petunjuk 1 / Clue 1", "value": f"_{bilingual_text(question['clue_id'], question['clue_en'])}_", "inline": False}
        ]

        def build_question_card(fields):
            return build_v2_card(
                title=f"❓ HANGMAN / TEBAK KATA #{q_num}/{total_q}",
                description=f"🇮🇩 **Bahasa Indonesia:**\n# `{hidden_id}`\n\n"
                            f"🇬🇧 **English:**\n# `{hidden_en}`\n\n"
                            "Tebak salah satu jawabannya di chat! / Guess either answer in chat!",
                fields=fields,
                color=0x2ecc71,
                footer=f"Waktu / Time: {self.hangman_time_limit} detik / seconds"
            )

        await send_v2_message(self.bot, ctx.channel.id, [build_question_card(clue_fields)])

        def check(m):
            return m.channel == ctx.channel and not m.author.bot

        loop = asyncio.get_running_loop()
        start_t = loop.time()
        second_clue_shown = False
        solved = False
        while loop.time() - start_t < self.hangman_time_limit:
            elapsed = loop.time() - start_t
            remaining = self.hangman_time_limit - elapsed
            until_second_clue = self.hangman_second_clue_delay - elapsed
            wait_time = min(remaining, until_second_clue) if not second_clue_shown else remaining
            try:
                msg = await self.bot.wait_for('message', timeout=wait_time, check=check)
                content = msg.content.strip().lower().strip('.,!?~')
                if content.startswith(('!', '/', '$', '.')): continue
                if content in accepted_answers:
                    author = msg.author
                    mult = self.get_anomaly_multiplier()
                    final_r = int(self.reward_per_correct_hangman * mult)

                    scores = game_data["scores"]
                    if author.id not in scores:
                        scores[author.id] = {"user": author, "correct": 0, "wrong": 0, "total_rsw": 0}
                    scores[author.id]["correct"] += 1
                    scores[author.id]["total_rsw"] += final_r
                    game_data["correct"] += 1

                    await self.send_game_message(ctx, f"✅ **Tepat / Correct!** {author.mention}: **{answer_display.upper()}** (+{final_r} RSWN)!")
                    try:
                        await msg.add_reaction("🎉")
                    except discord.HTTPException:
                        log.warning("Could not react to correct Hangman answer in channel %s", ctx.channel.id)
                    solved = True
                    break
                try:
                    await msg.add_reaction("❌")
                except discord.HTTPException:
                    log.warning("Could not react to incorrect Hangman answer in channel %s", ctx.channel.id)
            except asyncio.TimeoutError:
                if not second_clue_shown and loop.time() - start_t >= self.hangman_second_clue_delay:
                    clue_fields.append({
                        "name": "💡 Petunjuk 2 / Clue 2",
                        "value": (
                            f"🇮🇩 {build_hangman_letter_hint(target_word)}\n"
                            f"🇬🇧 {build_hangman_letter_hint(target_word_en, english=True)}"
                        ),
                        "inline": False
                    })
                    await send_v2_message(self.bot, ctx.channel.id, [build_question_card(clue_fields)])
                    second_clue_shown = True
                    continue
                break

        if not solved:
            await self.send_game_message(ctx, f"⌛ **Waktu habis / Time is up!** Jawaban / Answer: **{answer_display.upper()}**.")

    async def end_hangman(self, ctx):
        game_data = self.active_hangman_games.get(ctx.channel.id)
        if not game_data:
            return
        self.bank_data = load_json_from_root('data/bank_data.json')
        self.level_data = load_json_from_root('data/level_data.json')
        guild_id = str(ctx.guild.id)
        for user_id, score_data in game_data["scores"].items():
            uid_str = str(user_id)
            self.bank_data.setdefault(uid_str, {"balance": 0, "debt": 0})['balance'] += score_data['total_rsw']
            self.level_data.setdefault(guild_id, {}).setdefault(uid_str, {"exp": 0, "level": 1})['exp'] += score_data['correct'] * 50
        save_json_to_root(self.bank_data, 'data/bank_data.json')
        save_json_to_root(self.level_data, 'data/level_data.json')
        await self.display_leaderboard(ctx, 'Hangman', game_data["scores"])

    @commands.command(name="bantuanhangman", aliases=['hmanplis', 'hinthangman'])
    async def bantuan_hangman_cmd(self, ctx):
        """Membeli bocoran jawaban Hangman via DM."""
        user_id = str(ctx.author.id)
        if ctx.channel.id not in self.active_hangman_games:
            return await ctx.send("Tidak ada sesi Hangman di channel ini / No Hangman game is running in this channel.")
        self.bank_data = load_json_from_root('data/bank_data.json')
        user_data = self.bank_data.setdefault(user_id, {"balance": 0, "debt": 0})
        if user_data.get('balance', 0) < self.bantuan_price_hangman:
            return await ctx.send(f"😢 Saldo RSWN tidak cukup / Insufficient RSWN balance. Harga / Price: {self.bantuan_price_hangman} RSWN.")

        game = self.active_hangman_games[ctx.channel.id]
        curr_idx = game["current_question"] - 1
        if 0 <= curr_idx < len(game["question"]):
            correct_word = bilingual_text(
                game["question"][curr_idx]['word_id'],
                game["question"][curr_idx]['word_en']
            )
            user_data['balance'] -= self.bantuan_price_hangman
            save_json_to_root(self.bank_data, 'data/bank_data.json')
            try:
                await ctx.author.send(f"🔐 **Bocoran / Hangman hint:** Jawaban / Answer: **{correct_word}**")
                await self.send_game_message(ctx, f"{ctx.author.mention}, bantuan dikirim via DM / your hint was sent by DM.")
            except discord.Forbidden:
                user_data['balance'] += self.bantuan_price_hangman
                save_json_to_root(self.bank_data, 'data/bank_data.json')
                await ctx.send("❌ DM gagal dikirim. Buka DM akunmu lalu coba lagi / Could not send a DM. Enable DMs and try again.")
