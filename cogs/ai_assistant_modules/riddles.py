from .common import *
from .views import *


class RiddlesMixin:
    def riddle_guess_like(self, content):
        body = content.strip()
        if not body or "?" in body or len(body) > 60:
            return False
        normalized = normalize_riddle_answer(body)
        if len(normalized) < 3 or normalized in {"wkwk", "wkwkwk", "haha", "hehe", "hihi", "lol"}:
            return False
        return len(body.split()) <= 6

    def is_riddle_answer_correct(self, riddle, content):
        normalized = normalize_riddle_answer(content)
        if not normalized:
            return False
        accepted = {
            normalize_riddle_answer(answer)
            for answer in (*riddle["answers_id"], *riddle["answers_en"])
        }
        if normalized in accepted:
            return True
        for candidate in accepted:
            if len(normalized) < 4 or len(candidate) < 4:
                continue
            if difflib.SequenceMatcher(None, normalized, candidate).ratio() >= 0.88:
                return True
        return False

    def _valid_riddle_entries(self):
        if not isinstance(self.riddle_bank, list):
            return None
        valid_entries = [riddle for riddle in self.riddle_bank if isinstance(riddle, dict)]
        if not valid_entries or len({riddle.get("id") for riddle in valid_entries}) != len(valid_entries):
            log.error("Raka riddle bank is empty or contains duplicate IDs")
            return None
        required_text = ("id", "question_id", "question_en", "hint_id", "hint_en")
        required_answers = ("answers_id", "answers_en")
        for riddle in valid_entries:
            if any(not isinstance(riddle.get(key), str) or not riddle[key].strip() for key in required_text):
                log.error("Riddle bank entry %r is missing required bilingual fields", riddle.get("id"))
                return None
            answers_valid = all(
                isinstance(riddle.get(key), list)
                and riddle[key]
                and all(isinstance(answer, str) and answer.strip() for answer in riddle[key])
                for key in required_answers
            )
            if not answers_valid:
                log.error("Riddle bank entry %r is missing required bilingual answers", riddle.get("id"))
                return None
        return valid_entries

    def _riddle_question_text(self, riddle, round_number):
        return (
            f"🧩 **Ronde {round_number} / Round {round_number}**\n"
            f"{riddle['question_id']}\n"
            f"{riddle['question_en']}\n\n"
            "Langsung balas tebakanmu / Just reply with your guess. "
            "Ketik `petunjuk` untuk hint. Waktu / time: **5 menit / 5 minutes**."
        )

    def _schedule_riddle_timeout(self, channel_id, riddle_id, channel):
        previous_task = self.riddle_timeout_tasks.pop(channel_id, None)
        if previous_task and previous_task is not asyncio.current_task():
            previous_task.cancel()
        self.riddle_timeout_tasks[channel_id] = asyncio.create_task(
            self._expire_riddle(channel_id, riddle_id, channel)
        )

    async def _expire_riddle(self, channel_id, riddle_id, channel):
        try:
            await asyncio.sleep(RIDDLE_ROUND_SECONDS)
        except asyncio.CancelledError:
            return

        session = self.active_riddles.get(channel_id)
        if not session or session["riddle"]["id"] != riddle_id:
            return
        riddle = session["riddle"]
        score = session.get("score", 0)
        self.active_riddles.pop(channel_id, None)
        self.riddle_timeout_tasks.pop(channel_id, None)
        try:
            await channel.send(
                f"⌛ Waktu habis / Time is up. Jawaban / Answer: **{riddle['answers_id'][0]} / {riddle['answers_en'][0]}**.\n"
                f"Sesi ditutup dengan **{score}** jawaban benar. Mulai lagi? `/ai teka` atau `!ai teka`."
            )
        except discord.HTTPException:
            log.exception("Failed to announce Raka riddle timeout in channel %s", channel_id)

    def clear_riddle_session(self, channel_id):
        self.active_riddles.pop(channel_id, None)
        task = self.riddle_timeout_tasks.pop(channel_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()

    def select_next_riddle(self, riddles):
        riddle_ids = [riddle["id"] for riddle in riddles]
        remaining_ids = []
        seen_ids = set()
        for riddle_id in self.riddle_state["remaining_ids"]:
            if isinstance(riddle_id, str) and riddle_id in riddle_ids and riddle_id not in seen_ids:
                remaining_ids.append(riddle_id)
                seen_ids.add(riddle_id)
        if not remaining_ids:
            remaining_ids = riddle_ids.copy()
            random.shuffle(remaining_ids)
            last_id = self.riddle_state.get("last_id")
            if len(remaining_ids) > 1 and remaining_ids[-1] == last_id:
                remaining_ids[-1], remaining_ids[0] = remaining_ids[0], remaining_ids[-1]

        selected_id = remaining_ids.pop()
        selected = next(riddle for riddle in riddles if riddle["id"] == selected_id)
        previous_state = self.riddle_state
        self.riddle_state = {"remaining_ids": remaining_ids, "last_id": selected_id}
        try:
            state_path = os.path.abspath(RIDDLE_STATE_PATH)
            os.makedirs(os.path.dirname(state_path), exist_ok=True)
            temporary_path = f"{state_path}.tmp"
            with open(temporary_path, "w", encoding="utf-8") as state_file:
                json.dump(self.riddle_state, state_file, ensure_ascii=False, indent=2)
            os.replace(temporary_path, state_path)
        except OSError:
            self.riddle_state = previous_state
            raise
        return selected

    def is_riddle_invitation(self, message):
        content = message.content.casefold()
        addressed_to_raka = (
            self.bot.user in message.mentions
            or bool(re.match(r"\s*raka\b", content))
            or (
                message.reference
                and isinstance(message.reference.resolved, discord.Message)
                and message.reference.resolved.author.id == self.bot.user.id
            )
        )
        asks_to_play = re.search(
            r"\b(main|mainin|mainkan|bermain|play|ayo|yuk|ajak|temenin|mau)\b",
            content
        )
        asks_for_riddles = re.search(
            r"\b(teka[\s-]?teki|riddle|tebak[\s-]?tebakan)\b",
            content
        )
        return bool(addressed_to_raka and asks_to_play and asks_for_riddles)

    async def _continue_riddle_session(self, channel, session):
        if self.active_riddles.get(channel.id) is not session:
            return
        valid_entries = self._valid_riddle_entries()
        if valid_entries is None:
            self.clear_riddle_session(channel.id)
            return await channel.send("Bank teka-teki tidak valid atau kosong / The riddle bank is invalid or empty.")
        try:
            riddle = self.select_next_riddle(valid_entries)
        except OSError:
            log.exception("Could not persist Raka riddle rotation state")
            self.clear_riddle_session(channel.id)
            return await channel.send("Sesi teka-teki gagal disimpan / Could not save the riddle rotation.")
        session["riddle"] = riddle
        session["round"] = session.get("round", 1) + 1
        session["expires_at"] = time.time() + RIDDLE_ROUND_SECONDS
        self._schedule_riddle_timeout(channel.id, riddle["id"], channel)
        await channel.send(self._riddle_question_text(riddle, session["round"]))

    async def _handle_riddle_solved(self, message, session):
        riddle = session["riddle"]
        session["score"] = session.get("score", 0) + 1
        try:
            await message.add_reaction("✅")
        except discord.HTTPException:
            log.warning("Could not react to a correct Raka riddle answer in channel %s", message.channel.id)
        await message.channel.send(
            f"✅ **Benar / Correct, {message.author.mention}!** "
            f"Jawaban / Answer: **{riddle['answers_id'][0]} / {riddle['answers_en'][0]}** — "
            f"skor / score: **{session['score']}**."
        )
        await asyncio.sleep(1.0)
        await self._continue_riddle_session(message.channel, session)

    async def handle_riddle_message(self, message):
        session = self.active_riddles.get(message.channel.id)
        if not session:
            return False
        content = message.content.strip()
        if not content or content.startswith(("!", "/", "$", ".")):
            return False

        if session["expires_at"] <= time.time():
            riddle = session["riddle"]
            self.clear_riddle_session(message.channel.id)
            await message.channel.send(
                f"⌛ Waktu habis / Time is up. Jawaban / Answer: **{riddle['answers_id'][0]} / {riddle['answers_en'][0]}**.\n"
                f"Sesi ditutup dengan **{session.get('score', 0)}** jawaban benar. Mulai lagi? `/ai teka` atau `!ai teka`."
            )
            return True

        normalized = normalize_riddle_answer(content)
        if normalized in {"petunjuk", "hint", "clue"}:
            riddle = session["riddle"]
            await message.channel.send(
                f"💡 **Petunjuk / Hint:** {riddle['hint_id']}\n{riddle['hint_en']}"
            )
            return True

        if self.is_riddle_answer_correct(session["riddle"], content):
            await self._handle_riddle_solved(message, session)
            return True

        if not self.riddle_guess_like(content):
            return False

        try:
            await message.add_reaction("❌")
        except discord.HTTPException:
            log.warning("Could not react to a wrong Raka riddle answer in channel %s", message.channel.id)
        return True

    async def start_riddle_game(self, channel, author):
        lock = self.riddle_start_locks.setdefault(channel.id, asyncio.Lock())
        async with lock:
            return await self._start_riddle_game_locked(channel, author)

    async def _start_riddle_game_locked(self, channel, author):
        channel_id = channel.id
        active = self.active_riddles.get(channel_id)
        if active and active["expires_at"] > time.time():
            return await channel.send(
                "Masih ada teka-teki aktif di channel ini / There is already an active riddle in this channel. "
                "Ketik `petunjuk` untuk hint atau `/ai teka_selesai` untuk menutup sesi."
            )
        if active:
            self.clear_riddle_session(channel_id)

        valid_entries = self._valid_riddle_entries()
        if valid_entries is None:
            return await channel.send("Bank teka-teki tidak valid atau kosong / The riddle bank is invalid or empty.")

        try:
            riddle = self.select_next_riddle(valid_entries)
        except OSError:
            log.exception("Could not persist Raka riddle rotation state")
            return await channel.send("Sesi teka-teki gagal disimpan / Could not save the riddle rotation.")

        session = {
            "riddle": riddle,
            "host_id": author.id,
            "expires_at": time.time() + RIDDLE_ROUND_SECONDS,
            "score": 0,
            "round": 1
        }
        self.active_riddles[channel_id] = session
        self._schedule_riddle_timeout(channel_id, riddle["id"], channel)
        await channel.send(
            "Sesi teka-teki dibuka / Riddle session started. Jawab langsung di chat: "
            "salah dibalas ❌, benar dibalas ✅ dan soal baru muncul otomatis.\n"
            "Berhenti kapan saja dengan `/ai teka_selesai`.\n\n"
            + self._riddle_question_text(riddle, 1)
        )
