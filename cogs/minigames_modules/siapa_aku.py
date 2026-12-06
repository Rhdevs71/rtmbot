from .common import *
from .views import *


class SiapaAkuMixin:
    @commands.command(name="siapaaku", aliases=['tebaksiapa', 'siapakahaku'])
    async def siapa_aku_cmd(self, ctx):
        """Kuis petunjuk bertahap tebak tokoh, hewan, atau benda."""
        if not await self.start_game_check(ctx):
            return
        try:
            await self.play_siapa_aku(ctx)
        finally:
            await self.end_game_cleanup(ctx.channel.id, ctx.channel)

    async def play_siapa_aku(self, ctx):
        questions = self.get_game_questions(ctx.channel.id, "who_am_i", self.siapakah_aku_data)
        if not questions or len(questions) < 1:
            return await self.send_game_message(ctx, "Database soal 'Siapa Aku' belum tersedia / The Who Am I question bank is unavailable.")

        sample_size = min(10, len(questions))
        questions = random.sample(questions, sample_size)
        leaderboard = {}

        card = build_v2_card(
            title="🕵️ KUIS SIAPA AKU? / WHO AM I?",
            description=f"Akan ada **{sample_size} soal**.\nThere will be **{sample_size} questions**.\nPetunjuk baru muncul setiap **10 detik** / A new clue appears every **10 seconds**.",
            color=0x1abc9c
        )
        await send_v2_message(self.bot, ctx.channel.id, [card])
        await asyncio.sleep(3)

        for i, item in enumerate(questions, 1):
            targets = {item['name_id'].strip().casefold(), item['name_en'].strip().casefold()}
            target_display = bilingual_text(item['name_id'], item['name_en'])
            clues_id = item['clues_id']
            clues_en = item['clues_en']
            category = bilingual_text(item['category_id'], item['category_en'])

            round_solved = False
            winner = None
            attempts = {}
            current_message_id = None

            for c_idx, clue in enumerate(clues_id):
                if round_solved: break

                clue_fields = []
                for prev_i in range(c_idx + 1):
                    clue_fields.append({
                        "name": f"🔍 Petunjuk / Clue #{prev_i + 1}",
                        "value": f"_{bilingual_text(clues_id[prev_i], clues_en[prev_i])}_",
                        "inline": False
                    })

                title = f"🕵️ SIAPA AKU? / WHO AM I? • SOAL / QUESTION #{i}/{sample_size}"
                description = f"Kategori / Category: **{category}**\n\nPetunjuk ke-**{c_idx + 1}** dari **{len(clues_id)}** terbuka!\nClue **{c_idx + 1}** of **{len(clues_id)}** is revealed!"
                footer = "Maksimal 2 tebakan / Maximum 2 guesses • Petunjuk berikutnya / Next clue in 10 detik / seconds"

                card = build_v2_card(
                    title=title,
                    description=description,
                    fields=clue_fields,
                    color=0x3498db,
                    footer=footer
                )
                if current_message_id:
                    await edit_v2_message(self.bot, ctx.channel.id, current_message_id, [card])
                else:
                    resp = await send_v2_message(self.bot, ctx.channel.id, [card])
                    if resp and isinstance(resp, dict) and "id" in resp:
                        current_message_id = int(resp["id"])

                def check(m):
                    return m.channel == ctx.channel and not m.author.bot

                start_c = datetime.now()
                while (datetime.now() - start_c).total_seconds() < 10.0:
                    rem = 10.0 - (datetime.now() - start_c).total_seconds()
                    if rem <= 0: break
                    try:
                        user_m = await self.bot.wait_for('message', timeout=rem, check=check)
                        content = user_m.content.strip().lower().strip('.,!?~')
                        if content.startswith(('!', '/', '$', '.')): continue

                        uid = user_m.author.id
                        if attempts.get(uid, 0) >= 2:
                            continue

                        if content in targets:
                            winner = user_m.author
                            round_solved = True
                            try:
                                await user_m.add_reaction("🎉")
                            except Exception:
                                pass
                            break
                        else:
                            attempts[uid] = attempts.get(uid, 0) + 1
                            try:
                                await user_m.add_reaction("❌")
                            except Exception:
                                pass
                            if attempts[uid] == 2:
                                await self.send_game_message(ctx, f"⚠️ {user_m.author.mention}, batas tebakan habis / you have used both guesses.")
                    except asyncio.TimeoutError:
                        break

            if winner:
                await self.give_rewards_with_bonus_check(winner, ctx.channel)
                leaderboard[winner] = leaderboard.get(winner, 0) + 1
                await self.send_game_message(ctx, f"🎉 **Tepat / Correct!** {winner.mention}: **{target_display.upper()}**!")
            else:
                await self.send_game_message(ctx, f"⌛ **Waktu habis / Time is up!** Jawaban / Answer: **{target_display.upper()}**.")

            await asyncio.sleep(3)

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
                    "sub_str": "Siapa Aku?"
                })
            try:
                from cogs.card_generator import generate_top3_podium_card, clean_display_text
                card_buf = await generate_top3_podium_card(
                    guild=ctx.guild,
                    top_users_data=top_users_data,
                    title_tag="SIAPA AKU TOP 3",
                    subtitle_text=f"Papan Skor Siapa Aku • {clean_display_text(ctx.guild.name, fallback='Server')}",
                    bot_name=(self.bot.user.display_name if self.bot.user else "ハキムラーマン"),
                    footer_system="Mini Games • Siapa Aku"
                )
                if card_buf:
                    file = discord.File(fp=card_buf, filename="siapa_aku_top3.png")
                    await self.send_game_message(ctx, file=file)
            except Exception:
                pass
            desc = "\n".join([f"**#{n}.** {u.display_name if hasattr(u, 'display_name') else str(u)}: **{s}** poin" for n, (u, s) in enumerate(sorted_lb, 1)])
            lb_card = build_v2_card(title="🏆 Papan Skor Akhir 'Siapa Aku?'", description=desc, color=0xffd700)
            await send_v2_message(self.bot, ctx.channel.id, [lb_card])
