from .common import *
from .views import *


class EmojiQuizMixin:
    @commands.command(name="tebakemoji", aliases=['emoji', 'resmoji', 'tebakgambar'])
    async def tebak_emoji_cmd(self, ctx):
        if not self.is_channel_allowed('resmoji', ctx.channel.id):
            return await self.send_game_message(ctx, "Kuis Emoji tidak diizinkan di channel ini. / Emoji Quiz is not allowed in this channel.")
        if not await self.start_game_check(ctx):
            return

        card = build_v2_card(
            title="🧩 KUIS TEBAK EMOJI / EMOJI QUIZ",
            description="Uji imajinasi dan ketelitianmu! / Test your imagination and attention to detail!\n\n"
                        "📌 Tebak kata atau frasa dari emoji dalam 60 detik. / Guess the word or phrase from the emojis within 60 seconds.\n"
                        f"🎁 Jawaban benar / Correct answer: **+{self.reward_per_correct_emoji} RSWN**.\n\n"
                        f"💡 Petunjuk / Hint: `!hintemoji` ({self.bantuan_price_emoji} RSWN via DM).",
            color=0x8e44ad,
            footer="Tekan Mulai / Start untuk bermain."
        )
        async def on_start():
            try:
                self.active_emoji_games[ctx.channel.id] = {
                    "user": ctx.author, "correct": 0, "wrong": 0,
                    "current_question": None, "questions": [], "game_over": False, "scores": {}
                }
                await self.play_emoji_game(ctx)
            finally:
                await self.end_game_cleanup(ctx.channel.id, ctx.channel, 'emoji')

        view = StartGameView(self, ctx.channel.id, ctx.author.id, on_start, timeout=60)
        await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    async def play_emoji_game(self, ctx):
        game_data = self.active_emoji_games.get(ctx.channel.id)
        questions = self.get_game_questions(ctx.channel.id, "emoji", self.emoji_questions)
        if not game_data or not questions:
            await self.send_game_message(ctx, "Database soal emoji belum tersedia / The emoji question bank is unavailable.")
            return

        sample_size = min(10, len(questions))
        game_data["questions"] = random.sample(questions, sample_size)

        for index, question in enumerate(game_data["questions"]):
            if game_data.get("game_over"): break
            game_data["current_question"] = index
            await self.ask_emoji_question(ctx, question, index + 1, sample_size)
            await asyncio.sleep(2)

        if not game_data.get("game_over"):
            await self.end_emoji_game(ctx)

    async def ask_emoji_question(self, ctx, question, q_num, total_q):
        game_data = self.active_emoji_games.get(ctx.channel.id)
        if not game_data: return

        expected_answers = {question['answer_id'].strip().casefold(), question['answer_en'].strip().casefold()}
        answer_display = bilingual_text(question['answer_id'], question['answer_en'])
        title = f"❓ SOAL EMOJI / EMOJI QUESTION #{q_num}/{total_q}"
        description = f"# {question['emoji']}\n\nTebak kata atau frasa dari emoji ini!\nGuess the word or phrase represented by these emojis!"
        fields = [
            {"name": "🎯 Kategori / Category", "value": f"`{bilingual_text(question['category_id'], question['category_en'])}`", "inline": True},
            {"name": "⏱️ Batas waktu / Time limit", "value": f"`{self.time_limit_emoji} detik / seconds`", "inline": True},
            {"name": "💰 Hadiah / Reward", "value": f"`+{self.reward_per_correct_emoji} RSWN`", "inline": True}
        ]
        footer = f"Ketik jawaban / Type your answer • Petunjuk / Hint: !hintemoji ({self.bantuan_price_emoji} RSWN)"

        card = build_v2_card(
            title=title,
            description=description,
            fields=fields,
            color=0x8e44ad,
            footer=footer
        )
        await send_v2_message(self.bot, ctx.channel.id, [card])

        def check(m):
            return m.channel == ctx.channel and not m.author.bot

        start_time = datetime.now()
        while (datetime.now() - start_time).total_seconds() < self.time_limit_emoji:
            rem_time = self.time_limit_emoji - (datetime.now() - start_time).total_seconds()
            if rem_time <= 0: break
            try:
                user_msg = await self.bot.wait_for('message', timeout=rem_time, check=check)
                content = user_msg.content.strip().lower().strip('.,!?~')
                if content.startswith(('!', '/', '$', '.')):
                    continue

                if content in expected_answers or any(len(content) >= 4 and content in answer and len(content) >= len(answer) * 0.6 for answer in expected_answers):
                    author = user_msg.author
                    multiplier = self.get_anomaly_multiplier()
                    final_reward = int(self.reward_per_correct_emoji * multiplier)

                    scores = game_data["scores"]
                    if author.id not in scores:
                        scores[author.id] = {"score": 0, "correct": 0, "wrong": 0, "user": author}
                    scores[author.id]["score"] += final_reward
                    scores[author.id]["correct"] += 1
                    game_data["correct"] += 1

                    await self.send_game_message(ctx, f"✅ **Benar / Correct!** {author.mention}: **{answer_display.upper()}** (+{final_reward} RSWN)!")
                    try:
                        await user_msg.add_reaction("🎉")
                    except Exception:
                        pass
                    return
            except asyncio.TimeoutError:
                break

        await self.send_game_message(ctx, f"⌛ **Waktu habis / Time is up!** Jawaban / Answer: **{answer_display.upper()}**.")

    async def end_emoji_game(self, ctx):
        game_data = self.active_emoji_games.get(ctx.channel.id)
        if not game_data:
            return
        self.bank_data = load_json_from_root('data/bank_data.json')
        for user_id, score_data in game_data["scores"].items():
            uid_str = str(user_id)
            self.bank_data.setdefault(uid_str, {"balance": 0, "debt": 0})['balance'] += score_data['score']
        save_json_to_root(self.bank_data, 'data/bank_data.json')
        await self.display_leaderboard(ctx, 'Tebak Emoji / Emoji Quiz', game_data["scores"])

    @commands.command(name="hintemoji", aliases=['bantuanemoji', 'resplis'])
    async def bantuan_emoji_cmd(self, ctx):
        """Membeli petunjuk jawaban tebak emoji via DM."""
        user_id = str(ctx.author.id)
        self.bank_data = load_json_from_root('data/bank_data.json')
        user_data = self.bank_data.setdefault(user_id, {"balance": 0, "debt": 0})
        if user_data.get('balance', 0) < self.bantuan_price_emoji:
            return await ctx.send(f"😢 Saldo RSWN tidak cukup / Insufficient RSWN balance. Harga / Price: {self.bantuan_price_emoji} RSWN.")
        if ctx.channel.id not in self.active_emoji_games or self.active_emoji_games[ctx.channel.id].get("current_question") is None:
            return await ctx.send("Tidak ada sesi Tebak Emoji di channel ini / No Emoji Quiz is running in this channel.")

        game = self.active_emoji_games[ctx.channel.id]
        curr_q = game["questions"][game["current_question"]]
        user_data['balance'] -= self.bantuan_price_emoji
        save_json_to_root(self.bank_data, 'data/bank_data.json')
        try:
            answer_display = bilingual_text(curr_q['answer_id'], curr_q['answer_en'])
            await ctx.author.send(f"🔐 **Bocoran / Emoji Quiz Hint:** Jawaban / Answer: **{answer_display}**")
            await self.send_game_message(ctx, f"{ctx.author.mention}, bantuan dikirim via DM / your hint was sent by DM.")
        except discord.Forbidden:
            user_data['balance'] += self.bantuan_price_emoji
            save_json_to_root(self.bank_data, 'data/bank_data.json')
            await ctx.send("❌ DM gagal dikirim. Buka DM akunmu lalu coba lagi / Could not send a DM. Enable DMs and try again.")
