from .common import *
from .views import *


class SusunkataMixin:
    @commands.command(name="susunkata", aliases=['acak', 'resacak'])
    async def susunkata_cmd(self, ctx):
        """Memulai permainan Susun Kata (Anagram)."""
        if not self.is_channel_allowed('resacak', ctx.channel.id):
            return await self.send_game_message(ctx, "Permainan Susun Kata tidak diizinkan di channel ini. / Word Scramble is not allowed in this channel.")
        if not await self.start_game_check(ctx):
            return

        card = build_v2_card(
            title="🔤 ARENA SUSUN KATA / WORD SCRAMBLE",
            description="Asah kecepatan berpikir dan ketelitian menyusun huruf! / Test your speed and unscramble the word!\n\n"
                        "1. Susun kembali huruf acak berdasarkan kategori dan petunjuk. / Unscramble the letters using the category and clue.\n"
                        "2. Jawaban pertama yang benar mendapat **50 RSWN** & **100 EXP**. / The first correct answer earns **50 RSWN** & **100 EXP**.\n"
                        "3. Ada 10 ronde. / There are 10 rounds.",
            color=0x2ecc71,
            footer="Tekan Mulai / Start untuk bermain."
        )
        async def on_start():
            try:
                await self.play_susunkata(ctx)
            finally:
                await self.end_game_cleanup(ctx.channel.id, ctx.channel, 'resacak')

        view = StartGameView(self, ctx.channel.id, ctx.author.id, on_start, timeout=60)
        await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    async def play_susunkata(self, ctx):
        questions = self.get_game_questions(ctx.channel.id, "word_puzzles", self.resacak_questions)
        if not questions:
            return await self.send_game_message(ctx, "Database soal susun kata belum tersedia / The word scramble bank is unavailable.")

        sample_size = min(10, len(questions))
        questions = random.sample(questions, sample_size)
        leaderboard = {}

        for i, q in enumerate(questions, 1):
            original = q['word_id'].strip()
            accepted_answers = {original.casefold(), q['word_en'].strip().casefold()}
            answer_display = bilingual_text(q['word_id'], q['word_en'])
            scrambled_id = scramble_word(q['word_id'])
            scrambled_en = scramble_word(q['word_en'])

            title = f"📝 SOAL SUSUN KATA / WORD SCRAMBLE #{i}/{sample_size}"
            description = (
                f"🇮🇩 **Bahasa Indonesia:**\n# `{scrambled_id}`\n\n"
                f"🇬🇧 **English:**\n# `{scrambled_en}`\n\n"
                "Susun huruf acak menjadi kata! / Unscramble the letters to form a word!"
            )
            fields = [
                {"name": "🏷️ Kategori / Category", "value": f"`{bilingual_text(q['category_id'], q['category_en'])}`", "inline": True},
                {"name": "⏱️ Batas waktu / Time limit", "value": f"`{self.resacak_time_limit} detik / seconds`", "inline": True},
                {"name": "💡 Petunjuk / Clue", "value": f"_{bilingual_text(q['clue_id'], q['clue_en'])}_", "inline": False}
            ]
            footer = f"Pemain pertama / First correct answer: +{self.resacak_reward['rsw']} RSWN & +{self.resacak_reward['exp']} EXP"

            card = build_v2_card(
                title=title,
                description=description,
                fields=fields,
                color=0x2ecc71,
                footer=footer
            )
            await send_v2_message(self.bot, ctx.channel.id, [card])

            def check(m):
                return m.channel == ctx.channel and not m.author.bot

            start_t = datetime.now()
            winner = None
            while (datetime.now() - start_t).total_seconds() < self.resacak_time_limit:
                rem = self.resacak_time_limit - (datetime.now() - start_t).total_seconds()
                if rem <= 0: break
                try:
                    msg = await self.bot.wait_for('message', timeout=rem, check=check)
                    content = msg.content.strip().lower().strip('.,!?~')
                    if content.startswith(('!', '/', '$', '.')): continue
                    if content in accepted_answers:
                        winner = msg.author
                        try:
                            await msg.add_reaction("🎉")
                        except Exception:
                            pass
                        break
                except asyncio.TimeoutError:
                    break

            if winner:
                await self.give_rewards_with_bonus_check(winner, ctx.channel, self.resacak_reward)
                leaderboard[winner] = leaderboard.get(winner, 0) + 1
                await self.send_game_message(ctx, f"✅ **Tepat / Correct!** {winner.mention}: **{answer_display.upper()}**!")
            else:
                await self.send_game_message(ctx, f"⌛ **Waktu habis / Time is up!** Kata / Word: **{answer_display.upper()}**.")

            await asyncio.sleep(2)

        if leaderboard:
            sorted_lb = sorted(leaderboard.items(), key=lambda x: x[1], reverse=True)
            top_users_data = []
            for n, (u_obj, s) in enumerate(sorted_lb[:3], 1):
                u_name = u_obj.display_name if hasattr(u_obj, "display_name") else str(u_obj)
                top_users_data.append({
                    "name": u_name,
                    "member": u_obj if hasattr(u_obj, "display_avatar") else None,
                    "rank": n,
                    "score_str": f"{s} Poin",
                    "sub_str": "Susun Kata"
                })
            try:
                from cogs.card_generator import generate_top3_podium_card, clean_display_text
                card_buf = await generate_top3_podium_card(
                    guild=ctx.guild,
                    top_users_data=top_users_data,
                    title_tag="SUSUN KATA TOP 3",
                    subtitle_text=f"Papan Skor Susun Kata • {clean_display_text(ctx.guild.name, fallback='Server')}",
                    bot_name=(self.bot.user.display_name if self.bot.user else "ハキムラーマン"),
                    footer_system="Mini Games • Susun Kata"
                )
                if card_buf:
                    file = discord.File(fp=card_buf, filename="susunkata_top3.png")
                    await self.send_game_message(ctx, file=file)
            except Exception:
                pass
            desc = "\n".join([f"**#{n}.** {u.display_name if hasattr(u, 'display_name') else str(u)}: {s} poin" for n, (u, s) in enumerate(sorted_lb, 1)])
            lb_card = build_v2_card(title="🏆 Papan Skor Susun Kata", description=desc, color=discord.Color.gold().value)
            await send_v2_message(self.bot, ctx.channel.id, [lb_card])
