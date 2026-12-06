from .common import *
from .views import *


class PernahGakMixin:
    @commands.command(name="pernahgak", aliases=['nhie', 'pernah'])
    async def pernah_gak_cmd(self, ctx):
        if not await self.start_game_check(ctx):
            return
        try:
            await self.play_pernah_gak(ctx)
        finally:
            await self.end_game_cleanup(ctx.channel.id, ctx.channel)

    async def play_pernah_gak(self, ctx):
        questions = self.get_game_questions(ctx.channel.id, "never_have_i_ever", self.pernah_gak_pernah_data)
        if not questions:
            return await self.send_game_message(ctx, "Database pertanyaan belum tersedia / The question bank is unavailable.")

        sample_size = min(10, len(questions))
        questions = random.sample(questions, sample_size)
        session_results = []

        card_start = build_v2_card(
            title="🤔 PERNAH GAK PERNAH / NEVER HAVE I EVER DIMULAI",
            description=f"Akan ada {sample_size} pernyataan / There will be {sample_size} statements.\nJawab sejujur-jujurnya menggunakan tombol / Answer honestly using the buttons!",
            color=0xf1c40f
        )
        await send_v2_message(self.bot, ctx.channel.id, [card_start])
        await asyncio.sleep(3)

        for i, statement in enumerate(questions, 1):
            statement_id, statement_en = statement["id"], statement["en"]
            card_stmt = build_v2_card(
                title=f"❓ PERNYATAAN / STATEMENT #{i}/{sample_size}",
                description=f"# 💬 _{statement_id}_\n_{statement_en}_\n\nPilih jawaban / Choose an answer below!",
                color=0xf1c40f,
                footer="Waktu menjawab / Answer time: 15 detik / seconds"
            )
            view = PernahGakView(ctx.guild.members, timeout=15)
            msg = await send_v2_message(self.bot, ctx.channel.id, [card_stmt], view=view)
            await asyncio.sleep(15)

            for child in view.children: child.disabled = True
            if msg and isinstance(msg, dict) and "id" in msg:
                try:
                    await edit_v2_message(self.bot, ctx.channel.id, int(msg["id"]), [card_stmt], view=view)
                except Exception:
                    pass

            pernah_names = []
            gak_pernah_names = []
            for uid, ans in view.answers.items():
                mem = ctx.guild.get_member(uid)
                if mem:
                    if ans in {"Pernah", "I have"}: pernah_names.append(mem.display_name)
                    else: gak_pernah_names.append(mem.display_name)
                    await self.give_rewards_with_bonus_check(mem, ctx.channel, {"rsw": 15, "exp": 30})

            session_results.append({
                "statement": bilingual_text(statement_id, statement_en),
                "pernah": pernah_names,
                "gak_pernah": gak_pernah_names
            })
            await asyncio.sleep(2)

        summary_desc = ""
        for i, res in enumerate(session_results, 1):
            summary_desc += f"**{i}. {res['statement']}**\n"
            summary_desc += f"  ✅ Pernah / I have ({len(res['pernah'])}): {', '.join(res['pernah']) if res['pernah'] else '-'}\n"
            summary_desc += f"  ❌ Gak pernah / Never ({len(res['gak_pernah'])}): {', '.join(res['gak_pernah']) if res['gak_pernah'] else '-'}\n\n"

        summary_card = build_v2_card(
            title="📊 RINGKASAN / SUMMARY PERNAH GAK PERNAH",
            description=summary_desc[:4000],
            color=0x3498db
        )
        await send_v2_message(self.bot, ctx.channel.id, [summary_card])
