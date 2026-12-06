from .common import *
from .views import *


class SambungKataMixin:
    @commands.command(name="sambung", aliases=['sk', 'sambungkata', 'ressambung'])
    async def sambung_kata_cmd(self, ctx):
        """Memulai permainan Sambung Kata multiplayer berantai."""
        if not self.is_channel_allowed('ressambung', ctx.channel.id):
            return await self.send_game_message(ctx, self.get_game_text(ctx.channel.id, "Permainan Sambung Kata tidak diizinkan di channel ini.", "Word Chain is not allowed in this channel."))

        if not await self.start_game_check(ctx):
            return

        card = build_v2_card(
            title="🔗 ARENA SAMBUNG KATA / WORD CHAIN",
            description=bilingual_text("Tantang kecepatan berpikir dan kosakatamu bersama teman-teman!\n\n"
                        "**Aturan Permainan:**\n"
                        "1. Pemain bergiliran menyambung kata yang diawali **2 huruf terakhir** kata sebelumnya.\n"
                        "2. Batas waktu **20 detik** per giliran.\n"
                        "3. Kata valid yang belum digunakan menambah combo.\n"
                        "4. Kata salah, berulang, atau tidak valid menyebabkan eliminasi.\n"
                        "5. Pemain terakhir yang bertahan menjadi pemenang.\n\n"
                        "Bergabung di lobby, lalu tunggu host memulai.",
                        "Challenge your quick thinking and vocabulary!\n\n"
                        "**How to play:**\n"
                        "1. Take turns using a valid word that starts with the previous word's last **two letters**.\n"
                        "2. You have **20 seconds** per turn.\n"
                        "3. Repeated, invalid, or incorrectly chained words eliminate the player.\n"
                        "4. The last player standing wins.\n\n"
                        "Join the lobby and wait for the host to start."),
            fields=[{"name": "👥 Pemain Bergabung (1)", "value": ctx.author.mention}],
            color=0xe91e63,
            footer=bilingual_text("Host atau moderator dapat memulai saat semua siap.", "The host or a moderator can start when everyone is ready.")
        )

        async def start_game_callback(players):
            try:
                await self.play_sambung_kata(ctx, players)
            finally:
                await self.end_game_cleanup(ctx.channel.id, ctx.channel, 'sambung_kata')

        view = SambungKataLobbyView(self, ctx.channel.id, ctx.author, start_game_callback, timeout=45)
        await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    async def play_sambung_kata(self, ctx, players):
        word_bank = self.sambung_kata_words + self.sambung_kata_words_en
        if not word_bank:
            await self.send_game_message(ctx, "⚠️ Database bank kata belum tersedia. / The word list is unavailable.")
            return

        active_players = list(players)
        random.shuffle(active_players)

        valid_words = {word.strip().casefold() for word in word_bank if isinstance(word, str) and word.strip().isalpha()}
        current_word = random.choice(tuple(valid_words))
        used_words = {current_word}
        turn_index = 0
        combo = 0

        card_start = build_v2_card(
            title="🚀 PERMAINAN SAMBUNG KATA / WORD CHAIN STARTED",
            description=bilingual_text(f"Kata pembuka dari bot:\n\n# 🔤 `{current_word.upper()}`\n\n"
                        f"Urutan bermain: {' ➔ '.join([p.display_name for p in active_players])}",
                        f"Starting word:\n\n# 🔤 `{current_word.upper()}`\n\n"
                        f"Turn order: {' ➔ '.join([p.display_name for p in active_players])}"
                        ),
            color=0x2ecc71
        )
        await send_v2_message(self.bot, ctx.channel.id, [card_start])
        await asyncio.sleep(3)

        while len(active_players) > 1:
            current_player = active_players[turn_index]
            prefix = current_word[-2:].lower()

            combo_text = f"🔥 Combo x{combo} (+{combo * 15}%)" if combo > 1 else "Normal"
            card_turn = build_v2_card(
                title=f"⏳ Giliran / Turn: {current_player.display_name}",
                description=bilingual_text(f"Kata sebelumnya: **`{current_word.upper()}`**\n\nKetik kata valid yang diawali:\n# 🔤 「 `{prefix.upper()}`... 」",
                            f"Previous word: **`{current_word.upper()}`**\n\n"
                            f"Type a valid word beginning with:\n# 🔤 「 `{prefix.upper()}`... 」"
                            ),
                fields=[
                    {"name": "👥 Pemain bertahan / Players remaining", "value": f"{len(active_players)}"},
                    {"name": "🔥 Combo Multiplier", "value": combo_text}
                ],
                color=current_player.color.value if current_player.color != discord.Color.default() else 0xe91e63,
                footer=f"Waktu / Time: {self.sambung_kata_time_limit} detik / seconds"
            )
            await send_v2_message(self.bot, ctx.channel.id, [card_turn])

            def check(m):
                return m.channel == ctx.channel and m.author.id == current_player.id and not m.author.bot

            eliminated = False
            try:
                while True:
                    msg = await self.bot.wait_for('message', check=check, timeout=self.sambung_kata_time_limit)
                    content = msg.content.strip().casefold().strip('.,!?~')
                    if content.startswith(('!', '/', '$', '.')):
                        continue
                    break

                if not content.startswith(prefix):
                    await self.send_game_message(ctx, f"❌ **Salah / Wrong chain!** `{content.upper()}` tidak diawali / does not start with **`{prefix.upper()}`**. {current_player.mention} tereliminasi / is eliminated.")
                    eliminated = True
                elif content in used_words:
                    await self.send_game_message(ctx, f"❌ **Sudah dipakai / Already used!** `{content.upper()}` sudah pernah disebut / has already been played. {current_player.mention} tereliminasi / is eliminated.")
                    eliminated = True
                elif len(content) < 3 or not content.isalpha():
                    await self.send_game_message(ctx, f"❌ **Kata tidak valid / Invalid word!** Gunakan kata kamus minimal 3 huruf / Use a dictionary word with at least 3 letters. {current_player.mention} tereliminasi / is eliminated.")
                    eliminated = True
                elif content not in valid_words:
                    await self.send_game_message(ctx, f"❌ **Kata tidak ditemukan di kamus / Word not found in the dictionary!** {current_player.mention} tereliminasi / is eliminated.")
                    eliminated = True
                else:
                    try:
                        await msg.add_reaction("✅")
                    except discord.HTTPException:
                        log.warning("Could not react to valid Word Chain answer in channel %s", ctx.channel.id)
                    current_word = content
                    used_words.add(content)
                    combo += 1
                    turn_index = (turn_index + 1) % len(active_players)

            except asyncio.TimeoutError:
                await self.send_game_message(ctx, f"⌛ **Waktu habis / Time is up!** {current_player.mention} tidak menjawab / did not answer in time and tereliminasi / is eliminated.")
                eliminated = True

            if eliminated:
                combo = 0
                active_players.pop(turn_index)
                if active_players:
                    turn_index = turn_index % len(active_players)

            await asyncio.sleep(2)

        if len(active_players) == 1:
            winner = active_players[0]
            bonus_mult = 1.0 + (min(combo, 10) * 0.1)
            final_reward = {
                "rsw": int(self.sambung_kata_winner_reward["rsw"] * bonus_mult),
                "exp": int(self.sambung_kata_winner_reward["exp"] * bonus_mult)
            }
            await self.give_rewards_with_bonus_check(winner, ctx.channel, final_reward)
            win_card = build_v2_card(
                title="🏆 JUARA SAMBUNG KATA / WORD CHAIN CHAMPION!",
                description=bilingual_text(f"Selamat {winner.mention}, kamu bertahan hingga akhir!\n\n"
                            f"🎁 **Hadiah:** +{final_reward['rsw']} RSWN & +{final_reward['exp']} EXP\n"
                            f"🔥 **Combo tertinggi:** x{combo}",
                            f"Congratulations {winner.mention}, you are the last player standing!\n\n"
                            f"🎁 **Winner reward:** +{final_reward['rsw']} RSWN & +{final_reward['exp']} EXP\n"
                            f"🔥 **Best combo:** x{combo}"
                            ),
                color=discord.Color.gold().value
            )
            await send_v2_message(self.bot, ctx.channel.id, [win_card])
