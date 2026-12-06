from .common import *
from .views import *


class SiapaPalingMixin:
    @commands.command(name="siapapaling", aliases=['paling', 'wholikely', 'mostlikely', 'votepertanyaan', 'sipaling'])
    async def siapa_paling_cmd(self, ctx):
        if not self.is_channel_allowed('siapapaling', ctx.channel.id):
            return await self.send_game_message(ctx, "Game Si Paling tidak diizinkan di channel ini. / Most Likely To is not allowed in this channel.")

        if not await self.start_game_check(ctx):
            return

        card = build_v2_card(
            title="🗳️ PARTY GAME: SI PALING / MOST LIKELY TO",
            description="Siapa yang paling cocok dengan situasi kocak? / Who best fits each funny situation?\n\n"
                        "**Cara bermain / How to play:**\n"
                        "1. Gabung ke lobby (minimal 2 pemain). / Join the lobby (at least 2 players).\n"
                        "2. Jawab 3 pertanyaan tentang pemain server. / Vote on 3 questions about server members.\n"
                        "3. Pilih secara rahasia melalui menu. / Vote privately using the dropdown.\n"
                        "4. Pemenang tiap ronde mendapat RSWN & EXP. / Each round's winner earns RSWN & EXP.",
            fields=[{"name": "👥 Pemain terdaftar / Players joined (1)", "value": ctx.author.mention}],
            color=0x9b59b6,
            footer="Host atau moderator tekan Mulai / Start saat siap."
        )

        async def start_voting_callback(players):
            try:
                await self.play_siapa_paling(ctx, players)
            finally:
                await self.end_game_cleanup(ctx.channel.id, ctx.channel, 'voting')

        view = SiPalingLobbyView(self, ctx.channel.id, ctx.author, start_voting_callback, timeout=45)
        await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    async def play_siapa_paling(self, ctx, players):
        questions = self.get_game_questions(ctx.channel.id, "most_likely", self.siapa_paling_questions)
        if not questions:
            return await self.send_game_message(ctx, "Bank pertanyaan Si Paling belum tersedia / The Most Likely To question bank is unavailable.")

        total_rounds = 3
        chosen_questions = random.sample(questions, min(total_rounds, len(questions)))
        round_winners = {}

        for round_num, question in enumerate(chosen_questions, 1):
            question_id = question["id"]
            question_en = question["en"]
            vote_card = build_v2_card(
                title=f"🗳️ SI PALING / MOST LIKELY TO • RONDE / ROUND {round_num}/{total_rounds}",
                description=f"# 💭 _{question_id}_\n_{question_en}_\n\nPilih satu pemain / Choose one player from the dropdown. Suara bersifat rahasia / Your vote is private.\nWaktu / Time: **20 detik / seconds**.",
                color=0x9b59b6
            )
            vote_view = SiPalingVoteView(players, timeout=20)
            msg = await send_v2_message(self.bot, ctx.channel.id, [vote_card], view=vote_view)
            await asyncio.sleep(20)

            for child in vote_view.children:
                child.disabled = True
            if msg and isinstance(msg, dict) and "id" in msg:
                try:
                    await edit_v2_message(self.bot, ctx.channel.id, int(msg["id"]), [vote_card], view=vote_view)
                except Exception:
                    pass

            vote_counts = {p.id: 0 for p in players}
            for voter_id, target_id in vote_view.votes.items():
                if target_id in vote_counts:
                    vote_counts[target_id] += 1

            sorted_votes = sorted(vote_counts.items(), key=lambda x: x[1], reverse=True)
            total_votes_in = len(vote_view.votes)

            result_desc = f"# 🏆 Pertanyaan / Question:\n> **\"{question_id}\"**\n> **\"{question_en}\"**\n\n"
            if total_votes_in == 0:
                result_desc += "⚠️ Tidak ada suara / No votes were cast in this round!"
            else:
                top_player_id, top_count = sorted_votes[0]
                top_player = next((p for p in players if p.id == top_player_id), None)
                if top_player and top_count > 0:
                    round_winners[top_player.id] = round_winners.get(top_player.id, 0) + 1
                    result_desc += f"👑 **Pemenang ronde / Round winner:** {top_player.mention} ({top_count} suara / votes)!\n\n"
                    await self.give_rewards_with_bonus_check(top_player, ctx.channel, self.voting_winner_reward)

                result_desc += "**📊 Rincian suara / Vote totals:**\n"
                for p_id, count in sorted_votes[:6]:
                    p_obj = next((p for p in players if p.id == p_id), None)
                    name = p_obj.display_name if p_obj else f"User ({p_id})"
                    percent = int((count / total_votes_in * 100)) if total_votes_in > 0 else 0
                    bar_len = int(percent / 10)
                    bar = "█" * bar_len + "░" * (10 - bar_len)
                    result_desc += f"`{bar}` **{count}** suara / votes ({percent}%) — **{name}**\n"

            result_card = build_v2_card(
                title=f"📊 HASIL RONDE / ROUND {round_num}",
                description=result_desc,
                color=0xf1c40f
            )
            await send_v2_message(self.bot, ctx.channel.id, [result_card])

            for voter_id in vote_view.votes.keys():
                voter_mem = next((p for p in players if p.id == voter_id), None)
                if voter_mem:
                    await self.give_rewards_with_bonus_check(voter_mem, ctx.channel, self.voting_participant_reward)

            if round_num < total_rounds:
                await asyncio.sleep(4)

        final_card = build_v2_card(
            title="🎉 SESI SI PALING / MOST LIKELY TO SELESAI",
            description="Terima kasih sudah bermain!\nThanks for playing!\nReward RSWN & EXP sudah dikirim.\nRSWN & EXP rewards have been sent.",
            color=0x2ecc71
        )
        await send_v2_message(self.bot, ctx.channel.id, [final_card])
