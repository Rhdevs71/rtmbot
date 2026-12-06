from .common import *
from .views import *

import difflib

import re

MAX_CLOSE_GUESSES = 2

SPY_JUDGE_TIMEOUT = 12.0

SPY_VERDICT_ALIASES = {
    "correct": "correct", "benar": "correct", "tepat": "correct", "valid": "correct",
    "close": "close", "mendekati": "close", "hampir": "close", "dekat": "close",
    "wrong": "wrong", "salah": "wrong", "tidak": "wrong", "meleset": "wrong",
}


def normalize_spy_location_text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())


def spy_location_similarity(guess, target):
    if not guess or not target:
        return 0.0
    return difflib.SequenceMatcher(None, guess, target).ratio()


def parse_spy_verdict(text):
    if not isinstance(text, str):
        return None, ""
    match = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if not match:
        return None, ""
    try:
        payload = json.loads(match.group(0))
    except (TypeError, ValueError):
        return None, ""
    if not isinstance(payload, dict):
        return None, ""
    verdict = SPY_VERDICT_ALIASES.get(str(payload.get("verdict", "")).strip().casefold())
    if not verdict:
        return None, ""
    reason_value = payload.get("reason")
    reason = " ".join(reason_value.split())[:200] if isinstance(reason_value, str) else ""
    return verdict, reason


class MataMataMixin:
    @commands.command(name="matamata", aliases=['spyfall', 'spy'])
    async def matamata_cmd(self, ctx):
        """Memulai permainan peran Mata-Mata (Spyfall)."""
        if not await self.start_game_check(ctx):
            return
        session_id = uuid.uuid4().hex
        self.spyfall_sessions[ctx.channel.id] = session_id
        try:
            await self.play_matamata(ctx, session_id)
        except asyncio.CancelledError:
            return
        finally:
            await self.end_game_cleanup(ctx.channel.id, ctx.channel, session_id=session_id)

    async def send_spyfall_card(self, channel_id, message, color=0x7289da):
        response = await send_v2_message(
            self.bot,
            channel_id,
            [build_v2_card(title="🎭 MATA-MATA / SPYFALL", description=message, color=color)]
        )
        if isinstance(response, dict) and response.get("error_msg"):
            raise RuntimeError(f"Failed to send Spyfall result: {response['error_msg']}")
        return response

    async def send_spyfall_result(self, ctx, message, color=0x7289da):
        return await self.send_spyfall_card(ctx.channel.id, message, color=color)

    async def finish_spyfall(self, ctx, session_id, message, winners, color=0x2ecc71, game_channel_id=None):
        channel_id = game_channel_id or ctx.channel.id
        channel_obj = self.bot.get_channel(channel_id) or ctx.channel
        game = self.spyfall_game_states.get(channel_id)
        if not game or game.get("session_id") != session_id or game.get("game_ended"):
            return False

        game["game_ended"] = True
        game["phase"] = "ended"
        should_reward = not game.get("rewards_paid", False)
        game["rewards_paid"] = True
        await self.end_game_cleanup(channel_id, channel_obj, session_id=session_id)

        try:
            await self.send_spyfall_card(channel_id, message, color=color)
            if ctx.channel.id != channel_id:
                await self.send_spyfall_card(ctx.channel.id, message, color=color)
        except Exception:
            log.exception("Failed to announce Spyfall result in channel %s", channel_id)

        if should_reward:
            for player in winners:
                try:
                    await self.give_rewards_with_bonus_check(player, channel_obj)
                except Exception:
                    log.exception("Failed to award Spyfall reward to user %s", player.id)
        return True

    def resolve_spyfall_game(self, channel_id, author_id, allow_cross_channel=False):
        game = self.spyfall_game_states.get(channel_id)
        if game and not game.get("game_ended"):
            return channel_id, game
        if not allow_cross_channel:
            return None, None
        candidates = [
            (state_channel_id, state)
            for state_channel_id, state in self.spyfall_game_states.items()
            if state
            and not state.get("game_ended")
            and state.get("spy")
            and state["spy"].id == author_id
        ]
        if not candidates:
            return None, None
        candidates.sort(key=lambda item: item[1].get("started_at", 0), reverse=True)
        return candidates[0]

    def _spy_location_variants(self, location, location_en):
        variants = set()
        for value in (location, location_en):
            normalized = normalize_spy_location_text(value)
            if normalized:
                variants.add(normalized)
        return variants

    def _matched_spy_location(self, guessed_location, location, location_en):
        guess = normalize_spy_location_text(guessed_location)
        if not guess:
            return None
        variants = self._spy_location_variants(location, location_en)
        if guess in variants:
            return {"verdict": "correct", "reason": "Sama persis dengan lokasi rahasia / Exactly matches the secret location", "source": "lokal"}
        for variant in variants:
            if len(guess) >= 4 and (guess in variant or variant in guess):
                return {"verdict": "correct", "reason": "Jelas merujuk ke lokasi rahasia / Clearly refers to the secret location", "source": "lokal"}
            if spy_location_similarity(guess, variant) >= 0.86:
                return {"verdict": "correct", "reason": "Mirip lokasi rahasia, kemungkinan salah ketik / Matches the secret location with a typo", "source": "lokal"}
        return None

    async def judge_spy_location_guess(self, guessed_location, location, location_en):
        local_match = self._matched_spy_location(guessed_location, location, location_en)
        if local_match:
            return local_match
        variants = self._spy_location_variants(location, location_en)
        guess = normalize_spy_location_text(guessed_location)
        best_ratio = max((spy_location_similarity(guess, variant) for variant in variants), default=0.0)
        prompt = (
            "Kamu wasit permainan Spyfall. Mata-mata menebak lokasi rahasia dan tebakannya harus dinilai secara adil.\n"
            f"Lokasi rahasia: {location} / {location_en}\n"
            f"Tebakan mata-mata: {guessed_location.strip()[:300]}\n"
            "Terima sinonim, terjemahan, singkatan, dan deskripsi yang jelas merujuk lokasi rahasia sebagai \"correct\".\n"
            "Pakai \"close\" bila tebakan masih terlalu umum atau hanya menyebut kategori/sekitarnya.\n"
            "Pakai \"wrong\" bila tebakan menunjuk tempat lain atau tidak berkaitan.\n"
            "Balas HANYA JSON satu baris tanpa markdown: {\"verdict\":\"correct|close|wrong\",\"reason\":\"maksimal 15 kata\"}"
        )
        try:
            from cogs.ai_assistant import generate_smart_response
            response = await asyncio.wait_for(
                generate_smart_response([prompt], enable_search=False),
                timeout=SPY_JUDGE_TIMEOUT
            )
            verdict, reason = parse_spy_verdict(response.text)
            if verdict:
                return {"verdict": verdict, "reason": reason, "source": "ai"}
            log.warning("AI judge Spyfall tidak mengembalikan verdict valid; memakai penilaian lokal")
        except asyncio.TimeoutError:
            log.warning("AI judge Spyfall melebihi %.1f detik; memakai penilaian lokal", SPY_JUDGE_TIMEOUT)
        except Exception:
            log.exception("AI judge Spyfall gagal menilai tebakan lokasi")
        fallback_verdict = "close" if best_ratio >= 0.55 else "wrong"
        return {"verdict": fallback_verdict, "reason": "", "source": "fallback"}

    async def play_matamata(self, ctx, session_id):
        if not ctx.author.voice or not ctx.author.voice.channel:
            return await self.send_spyfall_result(ctx, "Kamu harus berada di Voice Channel / You must be in a voice channel untuk memulai / to start.", color=0xe67e22)
        vc = ctx.author.voice.channel
        members = [m for m in vc.members if not m.bot]
        if len(members) < 3:
            return await self.send_spyfall_result(ctx, "Mata-Mata membutuhkan minimal 3 pemain / Spyfall needs at least 3 players di Voice Channel / in your voice channel.", color=0xe67e22)
        locations = self.get_game_questions(ctx.channel.id, "spy_locations", self.mata_mata_locations)
        if not locations:
            return await self.send_spyfall_result(ctx, "Database lokasi belum tersedia / The location bank is unavailable.", color=0xe67e22)

        location_pair = random.choice(locations)
        location = location_pair["id"]
        location_en = location_pair["en"]
        location_display = bilingual_text(location, location_en)
        eligible = [m for m in members if m.id != self.last_spy_id]
        spy = random.choice(eligible) if eligible else random.choice(members)

        self.spyfall_game_states[ctx.channel.id] = {
            'session_id': session_id, 'spy': spy, 'location': location, 'location_en': location_en, 'players': members,
            'vote_in_progress': False, 'game_ended': False, 'phase': 'clue',
            'failed_accusations': 0, 'rewards_paid': False,
            'started_at': datetime.now().timestamp(), 'close_guesses': 0, 'guess_in_progress': False
        }
        self.spyfall_tasks[ctx.channel.id] = (session_id, asyncio.current_task())

        failed_dms = []
        for mem in members:
            try:
                dm = await mem.create_dm()
                if mem.id == spy.id:
                    description = "Kamu adalah **MATA-MATA / THE SPY**! Berbaurlah dan tebak lokasi rahasia.\nYou are the **SPY**! Blend in and try to guess the secret location."
                else:
                    description = f"Lokasi rahasia / Secret location: **{location_display}**.\nCari tahu siapa mata-mata tanpa membocorkan lokasi.\nFind the spy without revealing the location."
                dm_response = await send_v2_message(
                    self.bot,
                    dm.id,
                    [build_v2_card(title="🎭 Peran / Role Mata-Mata", description=description, color=0x7289da)]
                )
                if isinstance(dm_response, dict) and dm_response.get("error_msg"):
                    failed_dms.append(mem.mention)
            except discord.Forbidden:
                failed_dms.append(mem.mention)

        if failed_dms:
            await self.send_spyfall_result(
                ctx,
                f"⚠️ Gagal mengirim DM ke / Could not DM: {', '.join(failed_dms)}. Buka DM lalu mulai ulang / Enable DMs and start again.",
                color=0xe67e22
            )
            return

        await self.send_spyfall_result(
            ctx,
            "Peran dikirim lewat DM / Roles are in your DMs. Bot memandu **dua ronde clue / two clue rounds** dengan urutan acak / in randomized turn order. Berikan satu clue singkat tanpa menyebut lokasi / Give one short clue without naming the location. Gunakan / Use `!tuduh @user` atau / or `!ungkap_lokasi <lokasi/location>` di channel ini maupun lewat DM bot / here or in the bot DM."
        )

        clue_order = members.copy()
        random.shuffle(clue_order)
        for round_number in range(1, 3):
            game = self.spyfall_game_states.get(ctx.channel.id)
            if not game or game.get("session_id") != session_id or game.get("game_ended"):
                return
            game["clue_round"] = round_number
            for player in clue_order:
                game = self.spyfall_game_states.get(ctx.channel.id)
                if not game or game.get("session_id") != session_id or game.get("game_ended"):
                    return
                await self.send_spyfall_result(
                    ctx,
                    f"🗣️ **Ronde clue / Clue round {round_number}/2**\n{player.mention}, sekarang giliranmu / it is your turn. Berikan satu clue tanpa menyebut lokasi / Give a clue without naming the location. Giliran berakhir / ends in **15 detik / seconds**.",
                    color=0x5865f2
                )
                await asyncio.sleep(15)

        game = self.spyfall_game_states.get(ctx.channel.id)
        if not game or game.get("session_id") != session_id or game.get("game_ended"):
            return
        game["phase"] = "final_accusation"
        await self.send_spyfall_result(
            ctx,
            "⏰ Fase penuduhan terakhir / Final accusation phase dibuka selama **2 menit / 2 minutes**. Mata-mata menang jika tidak ada yang berhasil menuduh / The spy wins if nobody identifies them.\n\nGunakan `!tuduh @user` untuk menuduh seseorang / Use `!tuduh @user` to accuse someone.",
            color=0xe67e22
        )
        try:
            spy_dm = await spy.create_dm()
            await send_v2_message(
                self.bot,
                spy_dm.id,
                [build_v2_card(
                    title="🕵️ Kesempatanmu, Mata-Mata!",
                    description="Fase penuduhan terakhir telah dimulai! Kamu bisa menebak lokasi rahasia sekarang.\nThe final accusation phase has started! You can guess the secret location now.\n\nBalas di DM ini atau di channel game dengan / Reply here or in the game channel with `!ungkap_lokasi <lokasi/location>`.",
                    color=0xe67e22
                )]
            )
        except discord.Forbidden:
            pass
        await asyncio.sleep(120)
        game = self.spyfall_game_states.get(ctx.channel.id)
        if game and game.get("session_id") == session_id and not game.get("game_ended"):
            message = f"🎉 Waktu habis / Time is up! **Mata-mata / The spy ({spy.mention}) menang / wins.** Lokasinya / Location: **{location_display}**."
            await self.finish_spyfall(ctx, session_id, message, [spy], color=0xe74c3c)

    @commands.command(name="tuduh")
    async def tuduh_cmd(self, ctx, member: discord.Member):
        if ctx.channel.id not in self.spyfall_game_states:
            return await self.send_spyfall_result(ctx, "Game Mata-Mata belum dimulai / Spyfall is not running in this channel.", color=0xe67e22)
        game = self.spyfall_game_states[ctx.channel.id]
        if game.get('game_ended'): return
        spy, location, players = game['spy'], game['location'], game['players']

        if ctx.author not in players or member not in players:
            return await self.send_spyfall_result(ctx, "Hanya pemain terdaftar yang bisa menuduh / Only registered players can accuse.", color=0xe67e22)
        if game.get('vote_in_progress'):
            return await self.send_spyfall_result(ctx, "Voting sedang berlangsung / A vote is already in progress. Tunggu / Please wait.", color=0xe67e22)

        game['vote_in_progress'] = True
        vote_card = build_v2_card(
            title="🗳️ VOTING TUDUHAN / SPY ACCUSATION",
            description=f"{ctx.author.mention} menuduh / accuses {member.mention} sebagai mata-mata / of being the spy.\n\nSetuju / Approve (✅) atau / or Tolak / Reject (❌)? Voting berakhir / ends dalam / in 30 detik / seconds.",
            color=discord.Color.red().value
        )
        msg = await send_v2_message(self.bot, ctx.channel.id, [vote_card])
        msg_id = int(msg["id"]) if msg and isinstance(msg, dict) and "id" in msg else getattr(msg, "id", None)
        if not msg_id:
            game['vote_in_progress'] = False
            raise RuntimeError("Spyfall accusation vote message could not be created")
        try:
            cached = await ctx.channel.fetch_message(msg_id)
            await cached.add_reaction("✅")
            await cached.add_reaction("❌")
            await asyncio.sleep(30)
            game = self.spyfall_game_states.get(ctx.channel.id)
            if not game or game.get("session_id") != self.spyfall_sessions.get(ctx.channel.id) or game.get("game_ended"):
                return
            cached = await ctx.channel.fetch_message(msg_id)
            yes_count, no_count = 0, 0
            for r in cached.reactions:
                if str(r.emoji) == "✅": yes_count = r.count - 1
                elif str(r.emoji) == "❌": no_count = r.count - 1

            if yes_count > no_count:
                if member.id == spy.id:
                    game['vote_in_progress'] = False
                    message = f"🎉 **Tuduhan tepat / Correct accusation!** {member.mention} adalah mata-mata / was the spy. Tim warga menang / The citizens win!\nLokasi rahasia / Secret location: **{bilingual_text(location, game['location_en'])}**."
                    await self.finish_spyfall(ctx, game["session_id"], message, [p for p in players if p.id != spy.id])
                else:
                    game['failed_accusations'] = game.get('failed_accusations', 0) + 1
                    game['vote_in_progress'] = False
                    await self.send_spyfall_result(
                        ctx,
                        f"❌ **Tuduhan salah / Wrong accusation.** {member.mention} bukan mata-mata / is not the spy. Permainan berlanjut / The game continues; tuduhan gagal / failed accusations: **{game['failed_accusations']}**.",
                        color=0xe67e22
                    )
            else:
                await self.send_spyfall_result(ctx, "❌ Voting tidak mencapai mayoritas / The accusation did not receive a majority. Permainan dilanjutkan / The game continues.", color=0xe67e22)
                game['vote_in_progress'] = False
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            game['vote_in_progress'] = False
            log.exception("Failed while collecting Spyfall accusation votes in channel %s", ctx.channel.id)
            await self.send_spyfall_result(ctx, "Voting gagal diproses / The vote could not be completed. Permainan dilanjutkan / The game continues.", color=0xe67e22)

    @commands.command(name="ungkap_lokasi", aliases=['ulokasi'])
    async def ungkap_lokasi_cmd(self, ctx, *, guessed_location: str):
        game_channel_id, game = self.resolve_spyfall_game(ctx.channel.id, ctx.author.id, allow_cross_channel=ctx.guild is None)
        if not game:
            return await self.send_spyfall_result(ctx, "Game Mata-Mata belum dimulai / Spyfall is not running in this channel.", color=0xe67e22)
        spy = game.get('spy')
        if not spy or ctx.author.id != spy.id:
            return await self.send_spyfall_result(ctx, "Hanya mata-mata yang berhak menebak lokasi / Only the spy can guess the location.", color=0xe67e22)
        if game.get('guess_in_progress'):
            return await self.send_spyfall_result(ctx, "Tebakan sebelumnya masih dinilai / Your previous guess is still being judged. Tunggu / Please wait.", color=0xe67e22)

        game['guess_in_progress'] = True
        try:
            judgement = await self.judge_spy_location_guess(guessed_location, game['location'], game['location_en'])
        finally:
            game['guess_in_progress'] = False

        if self.spyfall_game_states.get(game_channel_id) is not game or game.get('game_ended'):
            return await self.send_spyfall_result(ctx, "Sesi Mata-Mata sudah berakhir sebelum tebakan dinilai / The Spyfall session ended before the guess was judged.", color=0xe67e22)

        verdict = judgement.get('verdict', 'wrong')
        reason = judgement.get('reason') or ""
        note = f"\n📝 **Penilaian / Judgement:** {reason}" if reason else ""
        location_display = bilingual_text(game['location'], game['location_en'])
        guess_display = guessed_location.strip()[:120]

        if verdict == "correct":
            message = (
                f"🎉 **Tebakan tepat / Correct guess!** Mata-mata / The spy ({spy.mention}) berhasil menebak / found lokasi rahasia / the secret location: "
                f"**{location_display}**.\n`{guess_display}` diterima / accepted. Mata-mata menang / The spy wins!{note}"
            )
            return await self.finish_spyfall(ctx, game["session_id"], message, [spy], game_channel_id=game_channel_id)

        if verdict == "close":
            game['close_guesses'] = game.get('close_guesses', 0) + 1
            if game['close_guesses'] <= MAX_CLOSE_GUESSES:
                remaining = MAX_CLOSE_GUESSES - game['close_guesses']
                return await self.send_spyfall_result(
                    ctx,
                    f"🔥 **Mendekati / Close!** `{guess_display}` belum tepat / is not exact yet. "
                    f"Kesempatan mendekati tersisa / remaining close attempts: **{remaining}**.{note}",
                    color=0xe67e22
                )
            message = (
                f"❌ **Kesempatan mendekati habis / Close attempts exhausted.** `{guess_display}` masih belum tepat / still not exact. "
                f"Tim warga menang / The citizens win; lokasi sebenarnya / actual location: **{location_display}**.{note}"
            )
            return await self.finish_spyfall(ctx, game["session_id"], message, [p for p in game['players'] if p.id != spy.id], color=0xe74c3c, game_channel_id=game_channel_id)

        message = (
            f"❌ **Tebakan salah / Wrong guess!** `{guess_display}` meleset / was incorrect. "
            f"Tim warga menang / The citizens win; lokasi sebenarnya / actual location: **{location_display}**.{note}"
        )
        return await self.finish_spyfall(ctx, game["session_id"], message, [p for p in game['players'] if p.id != spy.id], color=0xe74c3c, game_channel_id=game_channel_id)
