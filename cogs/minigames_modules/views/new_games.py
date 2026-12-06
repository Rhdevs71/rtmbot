from ..common import *


class NewGameLobbyView(discord.ui.View):
    def __init__(self, cog, session, timeout=90):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.session = session

    async def refresh(self, interaction):
        card = self.cog.new_game_lobby_card(self.session)
        response = await update_v2_interaction(self.cog.bot, interaction, card, view=self)
        if isinstance(response, dict) and response.get("error_msg"):
            raise RuntimeError("Could not refresh the game lobby")

    @discord.ui.button(label="Ikut / Join", style=discord.ButtonStyle.success, emoji="🙋", row=0)
    async def join_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.session.get("started") or self.is_finished():
            return await interaction.response.send_message(
                bilingual_text("Lobby sudah ditutup.", "This lobby is closed."),
                ephemeral=True
            )
        if interaction.user.bot:
            return await interaction.response.send_message(
                bilingual_text("Bot tidak dapat bergabung.", "Bots cannot join this game."),
                ephemeral=True
            )
        player_limit = self.session["player_limit"]
        players = self.session["players"]
        if interaction.user.id in players:
            return await interaction.response.send_message(
                bilingual_text("Kamu sudah bergabung.", "You already joined."),
                ephemeral=True
            )
        if len(players) >= player_limit:
            return await interaction.response.send_message(
                bilingual_text("Lobby sudah penuh.", "This lobby is full."),
                ephemeral=True
            )
        players[interaction.user.id] = interaction.user
        try:
            await self.refresh(interaction)
        except Exception:
            players.pop(interaction.user.id, None)
            log.exception("Could not add user %s to game lobby", interaction.user.id)
            await interaction.followup.send(
                bilingual_text("Lobby gagal diperbarui. Coba bergabung lagi.", "Could not update the lobby. Please try again."),
                ephemeral=True
            )

    @discord.ui.button(label="Keluar / Leave", style=discord.ButtonStyle.secondary, emoji="↩️", row=0)
    async def leave_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.session.get("started") or self.is_finished():
            return await interaction.response.send_message(
                bilingual_text("Lobby sudah ditutup.", "This lobby is closed."),
                ephemeral=True
            )
        players = self.session["players"]
        if interaction.user.id not in players:
            return await interaction.response.send_message(
                bilingual_text("Kamu belum bergabung.", "You are not in this lobby."),
                ephemeral=True
            )
        players.pop(interaction.user.id)
        previous_host = self.session["host"]
        if interaction.user.id == previous_host.id and players:
            self.session["host"] = next(iter(players.values()))
        if not players:
            self.stop()
            await interaction.response.defer()
            await self.cog.end_game_cleanup(self.session["channel_id"], interaction.channel)
            card = build_v2_card(
                title="Lobby ditutup / Lobby closed",
                description="Semua pemain keluar. / All players left.",
                color=0xe67e22
            )
            await edit_v2_message(
                self.cog.bot,
                self.session["channel_id"],
                self.session["message_id"],
                [card]
            )
            return
        try:
            await self.refresh(interaction)
        except Exception:
            players[interaction.user.id] = interaction.user
            self.session["host"] = previous_host
            log.exception("Could not remove user %s from game lobby", interaction.user.id)
            await interaction.followup.send(
                bilingual_text("Lobby gagal diperbarui. Coba lagi.", "Could not update the lobby. Please try again."),
                ephemeral=True
            )

    @discord.ui.button(label="Mulai / Start", style=discord.ButtonStyle.primary, emoji="▶️", row=0)
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.session["host"].id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya host atau moderator yang dapat memulai.", "Only the host or a moderator can start."),
                ephemeral=True
            )
        if self.session.get("started") or self.is_finished():
            return await interaction.response.send_message(
                bilingual_text("Game ini sudah dimulai.", "This game has already started."),
                ephemeral=True
            )
        if len(self.session["players"]) < self.session["min_players"]:
            return await interaction.response.send_message(
                bilingual_text(
                    f"Minimal {self.session['min_players']} pemain harus bergabung.",
                    f"At least {self.session['min_players']} players must join."
                ),
                ephemeral=True
            )
        self.session["started"] = True
        self.stop()
        await interaction.response.defer()
        try:
            await self.cog.launch_new_game(self.session)
        except Exception:
            log.exception("Failed to start %s in channel %s", self.session["game"], self.session["channel_id"])
            await self.cog.end_game_cleanup(self.session["channel_id"], interaction.channel)
            await interaction.followup.send(
                bilingual_text("Game gagal dimulai. Coba buka lobby baru.", "The game could not start. Please open a new lobby."),
                ephemeral=True
            )

    @discord.ui.button(label="Batalkan / Cancel", style=discord.ButtonStyle.danger, emoji="✖️", row=0)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.session["host"].id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya host atau moderator yang dapat membatalkan.", "Only the host or a moderator can cancel."),
                ephemeral=True
            )
        if self.session.get("started"):
            return await interaction.response.send_message(
                bilingual_text("Lobby sudah dimulai.", "The lobby has already started."),
                ephemeral=True
            )
        self.stop()
        await interaction.response.defer()
        card = build_v2_card(
            title="Lobby dibatalkan / Lobby canceled",
            description="Buat lobby baru dari menu game jika ingin mencoba lagi.\nOpen a new game lobby from the catalog to try again.",
            color=0xe74c3c
        )
        try:
            await edit_v2_message(
                self.cog.bot,
                self.session["channel_id"],
                self.session["message_id"],
                [card]
            )
        finally:
            await self.cog.end_game_cleanup(self.session["channel_id"], interaction.channel)

    async def on_timeout(self):
        if not self.session.get("started"):
            card = build_v2_card(
                title="Lobby kedaluwarsa / Lobby expired",
                description=bilingual_text(
                    "Lobby ditutup karena tidak dimulai tepat waktu.",
                    "The lobby closed because it was not started in time."
                ),
                color=0xe67e22
            )
            message_id = self.session.get("message_id")
            try:
                if message_id:
                    await edit_v2_message(
                        self.cog.bot,
                        self.session["channel_id"],
                        message_id,
                        [card]
                    )
            finally:
                await self.cog.end_game_cleanup(
                    self.session["channel_id"],
                    self.cog.bot.get_channel(self.session["channel_id"])
                )


class EscapeRoomView(discord.ui.View):
    def __init__(self, cog, session, timeout=900):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.session = session

    @discord.ui.button(label="Jawab / Answer", style=discord.ButtonStyle.primary, emoji="✍️", row=0)
    async def answer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.session["players"]:
            return await interaction.response.send_message(
                bilingual_text("Hanya pemain lobby yang dapat menjawab.", "Only lobby players can answer."),
                ephemeral=True
            )
        if self.session.get("phase") != "escape":
            return await interaction.response.send_message(
                bilingual_text("Tahap ini sudah selesai.", "This stage has ended."),
                ephemeral=True
            )
        await interaction.response.send_modal(EscapeAnswerModal(self.cog, self.session))

    @discord.ui.button(label="Petunjuk / Hint", style=discord.ButtonStyle.secondary, emoji="💡", row=0)
    async def hint_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.request_escape_hint(self.session, interaction)

    @discord.ui.button(label="Akhiri / End", style=discord.ButtonStyle.danger, emoji="⏹️", row=0)
    async def end_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.session["host"].id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya host atau moderator yang dapat mengakhiri game.", "Only the host or a moderator can end the game."),
                ephemeral=True
            )
        self.session["ended"] = True
        self.session["stage_event"].set()
        await interaction.response.send_message(
            bilingual_text("Game akan diakhiri.", "The game is ending."),
            ephemeral=True
        )


class EscapeAnswerModal(discord.ui.Modal, title="Jawaban / Answer"):
    answer = discord.ui.TextInput(
        label="Jawaban / Answer",
        placeholder="Ketik jawabanmu / Enter your answer",
        max_length=100
    )

    def __init__(self, cog, session):
        super().__init__(timeout=120)
        self.cog = cog
        self.session = session

    async def on_submit(self, interaction: discord.Interaction):
        await self.cog.submit_escape_answer(self.session, interaction, self.answer.value)


class CodebreakerView(discord.ui.View):
    def __init__(self, cog, session, timeout=360):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.session = session

    @discord.ui.button(label="Masukkan Tebakan / Enter Guess", style=discord.ButtonStyle.primary, emoji="🔢", row=0)
    async def guess_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.session["players"]:
            return await interaction.response.send_message(
                bilingual_text("Hanya pemain lobby yang dapat menebak.", "Only lobby players can guess."),
                ephemeral=True
            )
        if self.session.get("phase") != "codebreaker":
            return await interaction.response.send_message(
                bilingual_text("Game sudah selesai.", "The game has ended."),
                ephemeral=True
            )
        builder = CodeGuessBuilderView(self.cog, self.session, interaction.user.id)
        card = builder.card()
        await send_v2_interaction(self.cog.bot, interaction, card, view=builder, ephemeral=True)

    @discord.ui.button(label="Akhiri / End", style=discord.ButtonStyle.danger, emoji="⏹️", row=0)
    async def end_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.session["host"].id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya host atau moderator yang dapat mengakhiri game.", "Only the host or a moderator can end the game."),
                ephemeral=True
            )
        self.session["ended"] = True
        self.session["guess_event"].set()
        await interaction.response.send_message(
            bilingual_text("Game akan diakhiri.", "The game is ending."),
            ephemeral=True
        )


class CodeDigitButton(discord.ui.Button):
    def __init__(self, digit):
        super().__init__(label=str(digit), style=discord.ButtonStyle.secondary, row=(digit - 1) // 3)
        self.digit = str(digit)

    async def callback(self, interaction: discord.Interaction):
        view = self.view
        if interaction.user.id != view.player_id:
            return await interaction.response.send_message(
                bilingual_text("Tebakan ini bukan milikmu.", "This guess is not yours."),
                ephemeral=True
            )
        if self.digit in view.digits:
            return await interaction.response.send_message(
                bilingual_text("Setiap angka hanya boleh dipilih sekali.", "Each digit can only be selected once."),
                ephemeral=True
            )
        if len(view.digits) >= 4:
            return await interaction.response.send_message(
                bilingual_text("Kode sudah berisi 4 angka.", "The code already has 4 digits."),
                ephemeral=True
            )
        view.digits.append(self.digit)
        await view.refresh(interaction)


class CodeGuessBuilderView(discord.ui.View):
    def __init__(self, cog, session, player_id, timeout=120):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.session = session
        self.player_id = player_id
        self.digits = []
        for digit in range(1, 7):
            self.add_item(CodeDigitButton(digit))
        clear_button = discord.ui.Button(label="Hapus / Clear", style=discord.ButtonStyle.secondary, row=2)
        submit_button = discord.ui.Button(label="Kirim / Submit", style=discord.ButtonStyle.success, row=2)
        clear_button.callback = self.clear_callback
        submit_button.callback = self.submit_callback
        self.add_item(clear_button)
        self.add_item(submit_button)

    def card(self):
        selection = " ".join(self.digits) if self.digits else "—"
        return build_v2_card(
            title="Tebak Kode / Enter a Code",
            description=(
                f"Pilih 4 angka berbeda dari 1–6, lalu tekan Kirim.\n"
                f"Choose 4 unique digits from 1–6, then press Submit.\n\n"
                f"**Pilihan / Selection:** `{selection}`"
            ),
            color=0x3498db
        )

    async def refresh(self, interaction):
        await update_v2_interaction(self.cog.bot, interaction, self.card(), view=self)

    async def clear_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.player_id:
            return await interaction.response.send_message(
                bilingual_text("Tebakan ini bukan milikmu.", "This guess is not yours."),
                ephemeral=True
            )
        self.digits.clear()
        await self.refresh(interaction)

    async def submit_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.player_id:
            return await interaction.response.send_message(
                bilingual_text("Tebakan ini bukan milikmu.", "This guess is not yours."),
                ephemeral=True
            )
        if len(self.digits) != 4:
            return await interaction.response.send_message(
                bilingual_text("Pilih tepat 4 angka.", "Choose exactly 4 digits."),
                ephemeral=True
            )
        await interaction.response.defer(ephemeral=True)
        result = await self.cog.submit_codebreaker_guess(
            self.session,
            interaction.user.id,
            "".join(self.digits)
        )
        self.stop()
        message = {
            "correct": bilingual_text("Kode benar! Tim berhasil memecahkannya.", "Correct code! The team cracked it."),
            "incorrect": bilingual_text("Tebakan dicatat. Lihat petunjuk di pesan game.", "Guess recorded. Check the game message for clues."),
            "duplicate": bilingual_text("Tebakan itu sudah pernah dikirim.", "That guess has already been submitted."),
            "ended": bilingual_text("Game sudah selesai.", "The game has ended.")
        }.get(result, bilingual_text("Tebakan tidak dapat dikirim.", "The guess could not be submitted."))
        await interaction.followup.send(message, ephemeral=True)


class MemoryGameView(discord.ui.View):
    def __init__(self, cog, session, timeout=900):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.session = session

    @discord.ui.button(label="Masukkan Urutan / Enter Sequence", style=discord.ButtonStyle.primary, emoji="🧠", row=0)
    async def sequence_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.session["alive"]:
            return await interaction.response.send_message(
                bilingual_text("Kamu sudah tereliminasi atau tidak ikut bermain.", "You are eliminated or not in this game."),
                ephemeral=True
            )
        if self.session.get("phase") != "memory_answer":
            return await interaction.response.send_message(
                bilingual_text("Fase menjawab belum dibuka.", "The answer phase is not open yet."),
                ephemeral=True
            )
        if interaction.user.id in self.session["submitted"]:
            return await interaction.response.send_message(
                bilingual_text("Jawabanmu untuk ronde ini sudah dicatat.", "Your answer for this round is already recorded."),
                ephemeral=True
            )
        builder = MemorySequenceBuilderView(self.cog, self.session, interaction.user.id)
        await send_v2_interaction(
            self.cog.bot,
            interaction,
            builder.card(),
            view=builder,
            ephemeral=True
        )

    @discord.ui.button(label="Akhiri / End", style=discord.ButtonStyle.danger, emoji="⏹️", row=0)
    async def end_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.session["host"].id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya host atau moderator yang dapat mengakhiri game.", "Only the host or a moderator can end the game."),
                ephemeral=True
            )
        self.session["ended"] = True
        event = self.session.get("round_event")
        if event:
            event.set()
        await interaction.response.send_message(
            bilingual_text("Game akan diakhiri.", "The game is ending."),
            ephemeral=True
        )


class MemorySymbolButton(discord.ui.Button):
    def __init__(self, symbol, emoji, index):
        super().__init__(label=emoji, style=discord.ButtonStyle.secondary, row=index // 4)
        self.symbol = symbol

    async def callback(self, interaction: discord.Interaction):
        view = self.view
        if interaction.user.id != view.player_id:
            return await interaction.response.send_message(
                bilingual_text("Urutan ini bukan milikmu.", "This sequence is not yours."),
                ephemeral=True
            )
        if len(view.sequence) >= view.session["sequence_length"]:
            return await interaction.response.send_message(
                bilingual_text("Urutan sudah lengkap. Hapus pilihan untuk mengubahnya.", "The sequence is full. Clear it to change your selection."),
                ephemeral=True
            )
        view.sequence.append(self.symbol)
        await view.refresh(interaction)


class MemorySequenceBuilderView(discord.ui.View):
    SYMBOLS = (
        ("apple", "🍎"),
        ("moon", "🌙"),
        ("key", "🔑"),
        ("fish", "🐟"),
        ("star", "⭐"),
        ("bell", "🔔"),
        ("leaf", "🍃"),
        ("sun", "☀️")
    )

    def __init__(self, cog, session, player_id, timeout=120):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.session = session
        self.player_id = player_id
        self.sequence = []
        for index, (symbol, emoji) in enumerate(self.SYMBOLS):
            self.add_item(MemorySymbolButton(symbol, emoji, index))
        clear_button = discord.ui.Button(label="Hapus / Clear", style=discord.ButtonStyle.secondary, row=2)
        submit_button = discord.ui.Button(label="Kirim / Submit", style=discord.ButtonStyle.success, row=2)
        clear_button.callback = self.clear_callback
        submit_button.callback = self.submit_callback
        self.add_item(clear_button)
        self.add_item(submit_button)

    def card(self):
        emoji_map = dict(self.SYMBOLS)
        selection = " ".join(emoji_map[symbol] for symbol in self.sequence) if self.sequence else "—"
        return build_v2_card(
            title="Ulangi Urutan / Repeat the Sequence",
            description=(
                f"Pilih {self.session['sequence_length']} emoji sesuai urutan.\n"
                f"Select {self.session['sequence_length']} emojis in the correct order.\n\n"
                f"**Pilihan / Selection:** {selection}"
            ),
            color=0x2ecc71
        )

    async def refresh(self, interaction):
        await update_v2_interaction(self.cog.bot, interaction, self.card(), view=self)

    async def clear_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.player_id:
            return await interaction.response.send_message(
                bilingual_text("Urutan ini bukan milikmu.", "This sequence is not yours."),
                ephemeral=True
            )
        self.sequence.clear()
        await self.refresh(interaction)

    async def submit_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.player_id:
            return await interaction.response.send_message(
                bilingual_text("Urutan ini bukan milikmu.", "This sequence is not yours."),
                ephemeral=True
            )
        if len(self.sequence) != self.session["sequence_length"]:
            return await interaction.response.send_message(
                bilingual_text("Pilih semua simbol sebelum mengirim.", "Select all symbols before submitting."),
                ephemeral=True
            )
        await interaction.response.defer(ephemeral=True)
        result = await self.cog.submit_memory_sequence(
            self.session,
            interaction,
            list(self.sequence)
        )
        self.stop()
        message = {
            "correct": bilingual_text("Benar! Jawabanmu dicatat.", "Correct! Your answer has been recorded."),
            "incorrect": bilingual_text("Urutan salah. Kamu tereliminasi.", "Wrong sequence. You are eliminated."),
            "duplicate": bilingual_text("Jawabanmu untuk ronde ini sudah dicatat.", "Your answer for this round is already recorded."),
            "ended": bilingual_text("Fase menjawab sudah selesai.", "The answer phase has ended.")
        }.get(result, bilingual_text("Jawaban tidak dapat dikirim.", "The answer could not be submitted."))
        await interaction.followup.send(message, ephemeral=True)
