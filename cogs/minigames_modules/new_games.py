from .common import *
from .views import *
import re
import unicodedata


class NewMinigamesMixin:
    NEW_GAME_INFO = {
        "escape_room": {
            "title": "🔐 ESCAPE ROOM / RUANG TERKUNCI",
            "minimum": 2,
            "maximum": 6,
            "limit": 180,
            "color": 0x8e44ad
        },
        "codebreaker": {
            "title": "🔢 CODEBREAKER / KODE RAHASIA",
            "minimum": 2,
            "maximum": 6,
            "limit": 300,
            "color": 0x3498db
        },
        "memory_chain": {
            "title": "🧠 RANTAI INGATAN / MEMORY CHAIN",
            "minimum": 2,
            "maximum": 8,
            "color": 0x2ecc71
        }
    }
    MEMORY_SYMBOLS = ("apple", "moon", "key", "fish", "star", "bell", "leaf", "sun")
    MEMORY_EMOJIS = {
        "apple": "🍎",
        "moon": "🌙",
        "key": "🔑",
        "fish": "🐟",
        "star": "⭐",
        "bell": "🔔",
        "leaf": "🍃",
        "sun": "☀️"
    }

    async def start_escape_room(self, ctx):
        if not ctx.guild:
            await self.send_new_game_notice(
                ctx.channel.id,
                "Minigame ini hanya tersedia di server. / This minigame is only available in a server."
            )
            return
        questions = self.get_valid_escape_questions()
        if len(questions) < 5:
            await self.send_new_game_notice(
                ctx.channel.id,
                "Bank puzzle Escape Room belum memiliki minimal 5 soal bilingual yang valid. / "
                "The Escape Room bank needs at least 5 valid bilingual puzzles."
            )
            return
        await self.open_new_game_lobby(ctx, "escape_room")

    async def start_codebreaker(self, ctx):
        if not ctx.guild:
            await self.send_new_game_notice(
                ctx.channel.id,
                "Minigame ini hanya tersedia di server. / This minigame is only available in a server."
            )
            return
        await self.open_new_game_lobby(ctx, "codebreaker")

    async def start_memory_chain(self, ctx):
        if not ctx.guild:
            await self.send_new_game_notice(
                ctx.channel.id,
                "Minigame ini hanya tersedia di server. / This minigame is only available in a server."
            )
            return
        await self.open_new_game_lobby(ctx, "memory_chain")

    def get_valid_escape_questions(self):
        if not isinstance(self.escape_room_questions, list):
            log.error("Escape Room puzzle bank is not a list")
            return []
        valid = []
        seen_ids = set()
        for puzzle in self.escape_room_questions:
            if not isinstance(puzzle, dict):
                continue
            puzzle_id = puzzle.get("id")
            required_text = (
                "category_id", "category_en", "question_id", "question_en",
                "hint_id", "hint_en"
            )
            answers_valid = all(
                isinstance(puzzle.get(key), list)
                and puzzle[key]
                and all(isinstance(answer, str) and answer.strip() for answer in puzzle[key])
                for key in ("answers_id", "answers_en")
            )
            if (
                not isinstance(puzzle_id, str)
                or not puzzle_id
                or puzzle_id in seen_ids
                or any(not isinstance(puzzle.get(key), str) or not puzzle[key].strip() for key in required_text)
                or not isinstance(puzzle.get("difficulty"), int)
                or puzzle["difficulty"] not in (1, 2, 3)
                or not answers_valid
            ):
                log.warning("Skipping invalid Escape Room puzzle entry %r", puzzle_id)
                continue
            seen_ids.add(puzzle_id)
            valid.append(puzzle)
        return valid

    async def send_new_game_notice(self, channel_id, message):
        card = build_v2_card(
            title="🎮 Minigame / Minigame",
            description=message,
            color=0xe67e22
        )
        response = await send_v2_message(self.bot, channel_id, [card])
        self.ensure_new_game_response(response, "send minigame notice")

    def ensure_new_game_response(self, response, action):
        if response is None:
            raise RuntimeError(f"Could not {action}: Discord returned an empty response")
        if isinstance(response, dict) and response.get("error_msg"):
            raise RuntimeError(f"Could not {action}: {response['error_msg']}")

    def new_game_lobby_card(self, session):
        info = self.NEW_GAME_INFO[session["game"]]
        players = list(session["players"].values())
        player_text = "\n".join(player.mention for player in players) or "—"
        descriptions = {
            "escape_room": bilingual_text(
                "Selesaikan 5 puzzle berurutan bersama tim. Setiap tahap memiliki batas waktu 3 menit. Jawaban dan petunjuk tersedia lewat tombol.",
                "Solve 5 linked puzzles as a team. Each stage has a 3-minute timer. Submit answers and request hints with buttons."
            ),
            "codebreaker": bilingual_text(
                "Pecahkan kode 4 angka berbeda dari 1–6. Tim memiliki maksimal 8 tebakan dan 5 menit.",
                "Crack a 4-digit code with unique digits from 1–6. The team has up to 8 guesses and 5 minutes."
            ),
            "memory_chain": bilingual_text(
                "Ingat urutan emoji yang semakin panjang. Urutan ditampilkan sebentar; jawaban dimasukkan melalui tombol privat.",
                "Remember the growing emoji sequence. It is shown briefly; enter your answer using private buttons."
            )
        }
        return build_v2_card(
            title=info["title"],
            description=descriptions[session["game"]],
            fields=[
                {
                    "name": f"👥 Pemain / Players ({len(players)}/{session['player_limit']})",
                    "value": player_text
                },
                {
                    "name": "🎯 Syarat / Requirement",
                    "value": bilingual_text(
                        f"Minimal {session['min_players']} pemain. Host: {session['host'].mention}",
                        f"At least {session['min_players']} players. Host: {session['host'].mention}"
                    )
                }
            ],
            color=info["color"],
            footer="Tekan Ikut / Join untuk bergabung, lalu host menekan Mulai / Start."
        )

    async def open_new_game_lobby(self, ctx, game):
        if not await self.start_game_check(ctx):
            return
        info = self.NEW_GAME_INFO[game]
        session = {
            "game": game,
            "channel_id": ctx.channel.id,
            "channel": ctx.channel,
            "guild": ctx.guild,
            "host": ctx.author,
            "players": {ctx.author.id: ctx.author},
            "player_limit": info["maximum"],
            "min_players": info["minimum"],
            "started": False,
            "phase": "lobby",
            "lock": asyncio.Lock(),
            "lobby_view": None,
            "game_view": None,
            "message_id": None
        }
        self.new_game_sessions[ctx.channel.id] = session
        view = NewGameLobbyView(self, session)
        session["lobby_view"] = view
        try:
            response = await send_v2_message(
                self.bot,
                ctx.channel.id,
                [self.new_game_lobby_card(session)],
                view=view
            )
            self.ensure_new_game_response(response, f"open {game} lobby")
            if not isinstance(response, dict) or not response.get("id"):
                raise RuntimeError(f"The {game} lobby response did not contain a message ID")
        except Exception:
            await self.end_game_cleanup(ctx.channel.id, ctx.channel)
            raise
        session["message_id"] = int(response["id"])

    async def launch_new_game(self, session):
        if self.new_game_sessions.get(session["channel_id"]) is not session:
            return
        session["started"] = True
        session["lobby_view"] = None
        if session["game"] == "escape_room":
            questions = self.get_valid_escape_questions()
            selected = random.sample(questions, 5)
            session["puzzles"] = sorted(selected, key=lambda puzzle: puzzle["difficulty"])
            session.update({
                "phase": "escape",
                "stage_index": 0,
                "stage_solved": False,
                "hint_used": False,
                "wrong_attempts": 0,
                "hints_used": 0,
                "solved_stages": 0,
                "score": 0,
                "stage_event": asyncio.Event()
            })
            view = EscapeRoomView(self, session)
            session["game_view"] = view
            task = asyncio.create_task(self.run_escape_room(session))
        elif session["game"] == "codebreaker":
            session.update({
                "phase": "codebreaker",
                "secret": random.sample("123456", 4),
                "guesses": [],
                "guess_event": asyncio.Event(),
                "ended": False
            })
            view = CodebreakerView(self, session)
            session["game_view"] = view
            await self.edit_new_game_message(session, self.codebreaker_card(session), view)
            if self.new_game_sessions.get(session["channel_id"]) is not session:
                return
            task = asyncio.create_task(self.run_codebreaker(session))
        else:
            session.update({
                "phase": "memory_show",
                "alive": set(session["players"]),
                "sequence": [],
                "round": 0,
                "round_event": asyncio.Event(),
                "submitted": set(),
                "round_player_count": 0,
                "ended": False
            })
            view = MemoryGameView(self, session)
            session["game_view"] = view
            task = asyncio.create_task(self.run_memory_chain(session))
        self.track_game_task(session["channel_id"], task)

    async def edit_new_game_message(self, session, card, view=None):
        response = await edit_v2_message(
            self.bot,
            session["channel_id"],
            session["message_id"],
            [card],
            view=view
        )
        self.ensure_new_game_response(response, "update game message")

    def escape_stage_card(self, session):
        puzzle = session["puzzles"][session["stage_index"]]
        stage = session["stage_index"] + 1
        return build_v2_card(
            title=f"🔐 ESCAPE ROOM • TAHAP / STAGE {stage}/5",
            description=(
                f"**{puzzle['category_id']} / {puzzle['category_en']}**\n"
                f"{puzzle['question_id']}\n{puzzle['question_en']}\n\n"
                f"⏱️ Waktu tahap / Stage time: 3 menit / minutes"
            ),
            fields=[
                {
                    "name": "🏆 Skor / Score",
                    "value": f"{session['score']} • {session['solved_stages']}/5"
                },
                {
                    "name": "💡 Petunjuk / Hints",
                    "value": f"{session['hints_used']} • −15 poin setiap petunjuk / −15 points per hint"
                }
            ],
            color=0x8e44ad,
            footer="Tekan Jawab / Answer atau Petunjuk / Hint."
        )

    async def run_escape_room(self, session):
        channel = session["channel"]
        try:
            for index in range(5):
                if session.get("ended"):
                    break
                session["stage_index"] = index
                session["stage_solved"] = False
                session["hint_used"] = False
                session["wrong_attempts"] = 0
                session["stage_event"] = asyncio.Event()
                session["phase"] = "escape"
                view = EscapeRoomView(self, session)
                session["game_view"] = view
                await self.edit_new_game_message(session, self.escape_stage_card(session), view)
                try:
                    await asyncio.wait_for(
                        session["stage_event"].wait(),
                        timeout=self.NEW_GAME_INFO["escape_room"]["limit"]
                    )
                except asyncio.TimeoutError:
                    session["ended"] = True
                    session["end_reason"] = "timeout"
                    break
                if session.get("ended"):
                    break
                session["solved_stages"] += 1
                stage_score = max(10, 100 - session["wrong_attempts"] * 10 - (15 if session["hint_used"] else 0))
                session["score"] += stage_score
            completed = session["solved_stages"] == 5 and not session.get("ended")
            session["phase"] = "ended"
            answer_summary = []
            if not completed:
                puzzle = session["puzzles"][session["stage_index"]]
                answer_summary = [
                    {
                        "name": "Jawaban terakhir / Last answer",
                        "value": f"{puzzle['answers_id'][0]} / {puzzle['answers_en'][0]}"
                    }
                ]
            card = build_v2_card(
                title="🏁 ESCAPE ROOM SELESAI / ESCAPE ROOM FINISHED",
                description=bilingual_text(
                    "Tim berhasil keluar dari ruangan!" if completed else "Waktu habis atau game diakhiri sebelum semua tahap selesai.",
                    "The team escaped!" if completed else "Time ran out or the game ended before all stages were solved."
                ),
                fields=[
                    {"name": "🧩 Tahap selesai / Stages solved", "value": f"{session['solved_stages']}/5"},
                    {"name": "🏆 Skor / Score", "value": str(session["score"])}
                ] + answer_summary,
                color=0x2ecc71 if completed else 0xe67e22
            )
            await self.edit_new_game_message(session, card)
            if completed:
                await self.reward_new_game_players(session, list(session["players"].values()))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Escape Room failed in channel %s", session["channel_id"])
            await self.send_new_game_notice(
                session["channel_id"],
                "Escape Room mengalami kendala dan dihentikan. / Escape Room encountered a problem and was stopped."
            )
        finally:
            await self.end_game_cleanup(session["channel_id"], channel)

    async def submit_escape_answer(self, session, interaction, answer):
        if interaction.user.id not in session["players"]:
            return await interaction.response.send_message(
                bilingual_text("Hanya pemain lobby yang dapat menjawab.", "Only lobby players can answer."),
                ephemeral=True
            )
        async with session["lock"]:
            if session.get("phase") != "escape" or session.get("stage_solved") or session.get("ended"):
                return await interaction.response.send_message(
                    bilingual_text("Tahap ini sudah selesai.", "This stage has ended."),
                    ephemeral=True
                )
            puzzle = session["puzzles"][session["stage_index"]]
            accepted = {
                self.normalize_new_game_answer(value)
                for value in (*puzzle["answers_id"], *puzzle["answers_en"])
            }
            if self.normalize_new_game_answer(answer) not in accepted:
                session["wrong_attempts"] += 1
                return await interaction.response.send_message(
                    bilingual_text("Belum tepat. Coba lagi.", "Not quite. Try again."),
                    ephemeral=True
                )
            session["stage_solved"] = True
            session["stage_event"].set()
            await interaction.response.send_message(
                bilingual_text("Benar! Tahap berikutnya segera dibuka.", "Correct! The next stage will open shortly."),
                ephemeral=True
            )

    async def request_escape_hint(self, session, interaction):
        if interaction.user.id not in session["players"]:
            return await interaction.response.send_message(
                bilingual_text("Hanya pemain lobby yang dapat meminta petunjuk.", "Only lobby players can request a hint."),
                ephemeral=True
            )
        async with session["lock"]:
            if session.get("phase") != "escape" or session.get("stage_solved") or session.get("ended"):
                return await interaction.response.send_message(
                    bilingual_text("Petunjuk tahap ini sudah tidak tersedia.", "Hints are no longer available for this stage."),
                    ephemeral=True
                )
            if session["hint_used"]:
                return await interaction.response.send_message(
                    bilingual_text("Petunjuk tahap ini sudah digunakan.", "The hint for this stage has already been used."),
                    ephemeral=True
                )
            session["hint_used"] = True
            session["hints_used"] += 1
            puzzle = session["puzzles"][session["stage_index"]]
            hint = f"💡 **Petunjuk / Hint:** {puzzle['hint_id']}\n{puzzle['hint_en']}"
            await interaction.response.send_message(hint, ephemeral=True)

    @staticmethod
    def normalize_new_game_answer(value):
        normalized = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(re.findall(r"[\w]+", normalized, flags=re.UNICODE))

    def codebreaker_card(self, session):
        attempts = session["guesses"]
        history = "\n".join(
            f"**{index}.** `{guess['guess']}` — {guess['exact']} tepat / exact, "
            f"{guess['misplaced']} salah posisi / misplaced"
            for index, guess in enumerate(attempts, 1)
        ) or bilingual_text("Belum ada tebakan.", "No guesses yet.")
        return build_v2_card(
            title="🔢 CODEBREAKER / KODE RAHASIA",
            description=(
                "Pecahkan kode 4 angka berbeda dari 1–6. / Crack a 4-digit code with unique digits from 1–6.\n"
                "Gunakan tombol Masukkan Tebakan / Use the Enter Guess button.\n\n"
                f"**Tebakan / Guesses ({len(attempts)}/8):**\n{history}"
            ),
            color=0x3498db,
            footer="⏱️ Batas waktu 5 menit / 5-minute time limit"
        )

    async def submit_codebreaker_guess(self, session, user_id, guess):
        async with session["lock"]:
            if session.get("phase") != "codebreaker" or session.get("ended"):
                return "ended"
            if any(item["guess"] == guess for item in session["guesses"]):
                return "duplicate"
            secret = session["secret"]
            exact = sum(left == right for left, right in zip(guess, secret))
            matching_digits = sum(min(guess.count(digit), secret.count(digit)) for digit in set(guess))
            misplaced = matching_digits - exact
            session["guesses"].append({
                "guess": guess,
                "exact": exact,
                "misplaced": misplaced,
                "user_id": user_id
            })
            if exact == len(secret):
                session["winner"] = user_id
                session["ended"] = True
            elif len(session["guesses"]) >= 8:
                session["ended"] = True
            await self.edit_new_game_message(
                session,
                self.codebreaker_card(session),
                session.get("game_view")
            )
            if session["ended"]:
                session["guess_event"].set()
                return "correct" if exact == len(secret) else "incorrect"
            return "incorrect"

    async def run_codebreaker(self, session):
        try:
            try:
                await asyncio.wait_for(
                    session["guess_event"].wait(),
                    timeout=self.NEW_GAME_INFO["codebreaker"]["limit"]
                )
            except asyncio.TimeoutError:
                session["end_reason"] = "timeout"
            won = session.get("winner") is not None
            session["phase"] = "ended"
            details = "\n".join(
                f"**{index}.** `{guess['guess']}` — {guess['exact']} tepat / exact, "
                f"{guess['misplaced']} salah posisi / misplaced"
                for index, guess in enumerate(session["guesses"], 1)
            ) or bilingual_text("Tidak ada tebakan.", "No guesses.")
            card = build_v2_card(
                title="🏁 KODE TERPECAHKAN / CODEBREAKER FINISHED",
                description=bilingual_text(
                    "Tim berhasil memecahkan kode!" if won else "Kode tidak berhasil dipecahkan.",
                    "The team cracked the code!" if won else "The code was not cracked."
                ),
                fields=[
                    {"name": "🔐 Kode / Code", "value": f"`{''.join(session['secret'])}`"},
                    {"name": "📝 Riwayat / History", "value": details}
                ],
                color=0x2ecc71 if won else 0xe67e22
            )
            await self.edit_new_game_message(session, card)
            if won:
                await self.reward_new_game_players(session, list(session["players"].values()))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Codebreaker failed in channel %s", session["channel_id"])
            await self.send_new_game_notice(
                session["channel_id"],
                "Codebreaker mengalami kendala dan dihentikan. / Codebreaker encountered a problem and was stopped."
            )
        finally:
            await self.end_game_cleanup(session["channel_id"], session["channel"])

    def memory_card(self, session, reveal):
        sequence = " ".join(self.MEMORY_EMOJIS[symbol] for symbol in session["sequence"])
        if not reveal:
            sequence = " ".join("⬛" for _ in session["sequence"])
        alive_names = [
            member.mention
            for user_id, member in session["players"].items()
            if user_id in session["alive"]
        ]
        return build_v2_card(
            title=f"🧠 RANTAI INGATAN / MEMORY CHAIN • RONDE {session['round']}",
            description=(
                f"{'Lihat dan ingat urutan ini!' if reveal else 'Urutan disembunyikan. Masukkan urutannya lewat tombol.'}\n"
                f"{'Watch and remember this sequence!' if reveal else 'The sequence is hidden. Enter it using the button.'}\n\n"
                f"# {sequence}"
            ),
            fields=[
                {
                    "name": "👥 Bertahan / Still in",
                    "value": ", ".join(alive_names) or "—"
                },
                {
                    "name": "✅ Jawaban / Submitted",
                    "value": f"{len(session['submitted'])}/{session['round_player_count']}"
                },
                {
                    "name": "⏱️ Waktu / Time",
                    "value": "Lihat 4 detik, jawab 15 detik / View 4 seconds, answer in 15 seconds"
                }
            ],
            color=0x2ecc71,
            footer="Tekan Masukkan Urutan / Enter Sequence saat fase menjawab dibuka."
        )

    async def run_memory_chain(self, session):
        symbols = self.MEMORY_SYMBOLS
        try:
            for round_number in range(1, 13):
                if session.get("ended") or len(session["alive"]) <= 1:
                    break
                session["round"] = round_number
                session["sequence"].append(random.choice(symbols))
                session["sequence_length"] = len(session["sequence"])
                session["submitted"] = set()
                session["round_player_count"] = len(session["alive"])
                session["phase"] = "memory_show"
                session["round_event"] = asyncio.Event()
                view = MemoryGameView(self, session)
                session["game_view"] = view
                await self.edit_new_game_message(session, self.memory_card(session, True), view)
                try:
                    await asyncio.wait_for(session["round_event"].wait(), timeout=4)
                except asyncio.TimeoutError:
                    pass
                if session.get("ended"):
                    break
                session["round_event"].clear()
                session["phase"] = "memory_answer"
                await self.edit_new_game_message(session, self.memory_card(session, False), view)
                try:
                    await asyncio.wait_for(session["round_event"].wait(), timeout=15)
                except asyncio.TimeoutError:
                    pass
                if session.get("ended"):
                    break
                missing = session["alive"] - session["submitted"]
                session["alive"].difference_update(missing)
                if len(session["alive"]) <= 1:
                    break
                session["phase"] = "memory_round_result"
                session["game_view"] = None
                result_card = build_v2_card(
                    title=f"✅ HASIL RONDE / ROUND RESULT {round_number}",
                    description=(
                        f"Urutan / Sequence: {' '.join(self.MEMORY_EMOJIS[symbol] for symbol in session['sequence'])}\n"
                        f"Pemain tereliminasi / Eliminated: {len(missing)}"
                    ),
                    color=0x5865f2
                )
                await self.edit_new_game_message(session, result_card)
                if round_number < 12:
                    await asyncio.sleep(2)
            winners = [
                member for user_id, member in session["players"].items()
                if user_id in session["alive"]
            ]
            session["phase"] = "ended"
            if session.get("ended"):
                winners = []
            winner_text = ", ".join(member.mention for member in winners)
            description = (
                bilingual_text("Pemenang:", "Winner(s):") + f" {winner_text}"
                if winners
                else bilingual_text(
                    "Game dihentikan oleh host atau moderator." if session.get("ended") else "Tidak ada pemain yang bertahan.",
                    "The game was ended by the host or a moderator." if session.get("ended") else "No players survived."
                )
            )
            card = build_v2_card(
                title="🏁 RANTAI INGATAN SELESAI / MEMORY CHAIN FINISHED",
                description=description,
                fields=[
                    {
                        "name": "🧠 Ronde tercapai / Rounds reached",
                        "value": f"{session['round']}/12"
                    },
                    {
                        "name": "🔎 Urutan terakhir / Final sequence",
                        "value": " ".join(self.MEMORY_EMOJIS[symbol] for symbol in session["sequence"])
                    }
                ],
                color=0xe67e22 if session.get("ended") or not winners else 0x2ecc71
            )
            await self.edit_new_game_message(session, card)
            if winners and not session.get("ended"):
                await self.reward_new_game_players(session, winners)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Memory Chain failed in channel %s", session["channel_id"])
            await self.send_new_game_notice(
                session["channel_id"],
                "Rantai Ingatan mengalami kendala dan dihentikan. / Memory Chain encountered a problem and was stopped."
            )
        finally:
            await self.end_game_cleanup(session["channel_id"], session["channel"])

    async def submit_memory_sequence(self, session, interaction, answer):
        user_id = interaction.user.id
        async with session["lock"]:
            if session.get("phase") != "memory_answer" or session.get("ended"):
                return "ended"
            if user_id not in session["alive"]:
                return "ended"
            if user_id in session["submitted"]:
                return "duplicate"
            session["submitted"].add(user_id)
            correct = answer == session["sequence"]
            if not correct:
                session["alive"].discard(user_id)
            await self.edit_new_game_message(
                session,
                self.memory_card(session, False),
                session.get("game_view")
            )
            if session["alive"] <= session["submitted"]:
                session["round_event"].set()
            return "correct" if correct else "incorrect"

    async def reward_new_game_players(self, session, players):
        for player in players:
            try:
                await self.give_rewards_with_bonus_check(
                    player,
                    session["channel"],
                    {"rsw": 50, "exp": 100}
                )
            except Exception:
                log.exception(
                    "Could not award minigame reward to user %s in channel %s",
                    player.id,
                    session["channel_id"]
                )
