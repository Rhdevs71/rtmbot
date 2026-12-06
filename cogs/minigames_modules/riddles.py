from .common import *
from .views import *


class RiddlesMixin:
    @commands.command(name="tekateki", aliases=['riddle', 'teka-teki', 'tekatekiharian'])
    async def tekateki_cmd(self, ctx):
        puzzles = [puzzle for puzzle in self.tekateki_harian_data if isinstance(puzzle, dict)]
        if not puzzles:
            return await ctx.send("Database teka-teki harian belum tersedia / The daily riddle bank is unavailable.")
        if not self.daily_puzzle:
            puzzle = random.choice(puzzles)
            async with ctx.typing():
                translated = await self.ensure_daily_puzzle_translation(puzzle)
            if not translated:
                return await ctx.send(
                    "Teka-teki belum bisa ditampilkan dalam dua bahasa karena terjemahan AI gagal. "
                    "Coba lagi nanti / The riddle could not be displayed bilingually because AI translation failed. Please try again later."
                )
            self.daily_puzzle = puzzle
            self.daily_puzzle_solvers.clear()

        q = self.daily_puzzle
        q_text = q.get('question') or q.get('riddle', 'Teka-teki misterius')
        q_text_en = q.get('question_en', 'A mysterious riddle')
        title = "🧩 TEKA-TEKI HARIAN / DAILY SERVER RIDDLE"
        description = (
            f"# 💭 _{q_text}_\n_{q_text_en}_\n\n"
            "Ketik **`!jawab <tebakan>`** untuk menjawab / Type **`!jawab <guess>`** to answer."
        )
        category = q.get('category', 'Logika & Teka-teki')
        category_en = q.get('category_en', 'Logic & Riddles')
        clue = q.get('clue', 'Pikirkan baik-baik!')
        clue_en = q.get('clue_en', 'Think it through!')
        fields = [
            {"name": "🏷️ Kategori / Category", "value": f"`{category} / {category_en}`", "inline": True},
            {"name": "💡 Kisi-kisi / Hint", "value": f"_{clue} / {clue_en}_", "inline": True},
            {"name": "🏆 Pemenang / Solvers", "value": f"{len(self.daily_puzzle_solvers)} member(s)", "inline": True}
        ]
        footer = "Teka-teki harian / Daily riddle • Reward: +50 RSWN & +100 EXP"

        card = build_v2_card(
            title=title,
            description=description,
            fields=fields,
            color=0xf1c40f,
            footer=footer
        )
        await send_v2_message(self.bot, ctx.channel.id, [card])

    @commands.command(name="jawab")
    async def jawab_teka_teki_cmd(self, ctx, *, user_answer: str):
        if not self.daily_puzzle:
            return await ctx.send("Belum ada Teka-Teki Harian yang aktif / No daily riddle is active yet.")
        if ctx.author.id in self.daily_puzzle_solvers:
            return await ctx.send("Kamu sudah berhasil memecahkan teka-teki hari ini / You already solved today's riddle!")

        correct_answers = {
            (self.daily_puzzle.get('answer') or '').strip().casefold(),
            (self.daily_puzzle.get('answer_en') or '').strip().casefold()
        }
        normalized_answer = user_answer.strip().strip(".,!?~` ").casefold()
        if normalized_answer in {answer.strip(".,!?~` ") for answer in correct_answers}:
            self.daily_puzzle_solvers.add(ctx.author.id)
            await self.give_rewards_with_bonus_check(ctx.author, ctx.channel)
            try:
                await ctx.message.add_reaction("🎉")
            except Exception:
                pass
            await ctx.send(f"🎉 **Hebat / Brilliant!** {ctx.author.mention} berhasil / solved today's daily riddle!")
        else:
            try:
                await ctx.message.add_reaction("❌")
            except Exception:
                pass
