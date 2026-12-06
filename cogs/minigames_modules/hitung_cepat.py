from .common import *
from .views import *


class HitungCepatMixin:
    @commands.command(name="hitungcepat", aliases=['math', 'hitung', 'matematika'])
    async def hitung_cepat_cmd(self, ctx):
        if not await self.start_game_check(ctx):
            return
        try:
            await self.play_hitung_cepat(ctx)
        finally:
            await self.end_game_cleanup(ctx.channel.id, ctx.channel)

    async def play_hitung_cepat(self, ctx):
        if not self.hitung_cepat_data:
            return await self.send_game_message(ctx, "Database soal hitung cepat belum tersedia / The math question bank is unavailable.")

        sample_size = min(10, len(self.hitung_cepat_data))
        problems = random.sample(self.hitung_cepat_data, sample_size)
        leaderboard = {}

        card_start = build_v2_card(
            title="⚡ HITUNG CEPAT / QUICK MATH DIMULAI",
            description=f"Akan ada **{sample_size} soal aritmatika / math questions**. Siapa paling cepat dan tepat / The fastest correct answer wins!",
            color=0xe74c3c
        )
        await send_v2_message(self.bot, ctx.channel.id, [card_start])
        await asyncio.sleep(3)

        for i, item in enumerate(problems, 1):
            problem = item['problem']
            answer_str = str(item['answer']).strip()

            card_problem = build_v2_card(
                title=f"🧮 SOAL MATEMATIKA / MATH QUESTION #{i}/{sample_size}",
                description=f"# `{problem} = ?`",
                color=0xe74c3c,
                footer="Batas waktu / Time limit: 15 detik / seconds"
            )
            await send_v2_message(self.bot, ctx.channel.id, [card_problem])

            def check(m):
                return m.channel == ctx.channel and not m.author.bot

            start_t = datetime.now()
            winner = None
            while (datetime.now() - start_t).total_seconds() < 15.0:
                rem = 15.0 - (datetime.now() - start_t).total_seconds()
                if rem <= 0: break
                try:
                    msg = await self.bot.wait_for('message', timeout=rem, check=check)
                    content = msg.content.strip()
                    if content.startswith(('!', '/', '$', '.')): continue
                    if content == answer_str:
                        winner = msg.author
                        try:
                            await msg.add_reaction("⚡")
                        except Exception:
                            pass
                        break
                except asyncio.TimeoutError:
                    break

            if winner:
                await self.give_rewards_with_bonus_check(winner, ctx.channel)
                leaderboard[winner] = leaderboard.get(winner, 0) + 1
                await self.send_game_message(ctx, f"⚡ **Tepat / Correct!** {winner.mention} menjawab / answered **{answer_str}** dengan benar!")
            else:
                await self.send_game_message(ctx, f"⌛ **Waktu habis / Time is up!** Jawaban / Answer: **{answer_str}**.")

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
                    "score_str": f"{s} Benar",
                    "sub_str": "Hitung Cepat"
                })
            try:
                from cogs.card_generator import generate_top3_podium_card, clean_display_text
                card_buf = await generate_top3_podium_card(
                    guild=ctx.guild,
                    top_users_data=top_users_data,
                    title_tag="HITUNG CEPAT TOP 3",
                    subtitle_text=f"Papan Skor Hitung Cepat • {clean_display_text(ctx.guild.name, fallback='Server')}",
                    bot_name=(self.bot.user.display_name if self.bot.user else "ハキムラーマン"),
                    footer_system="Mini Games • Hitung Cepat"
                )
                if card_buf:
                    file = discord.File(fp=card_buf, filename="hitung_cepat_top3.png")
                    await self.send_game_message(ctx, file=file)
            except Exception:
                pass
            desc = "\n".join([f"**#{n}.** {u.display_name if hasattr(u, 'display_name') else str(u)}: **{s}** soal benar" for n, (u, s) in enumerate(sorted_lb, 1)])
            lb_card = build_v2_card(title="🏆 Papan Skor Hitung Cepat", description=desc, color=0x2ecc71)
            await send_v2_message(self.bot, ctx.channel.id, [lb_card])
