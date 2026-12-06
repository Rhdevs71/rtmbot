from ..common import *


class DonationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.load_donation_buttons()

    def load_donation_buttons(self):
        donation_buttons_data = load_json_from_root('data/donation_buttons.json')
        if not donation_buttons_data:
            default_buttons = [
                {"label": "Dukung via Bagi-Bagi!", "url": "https://bagibagi.co/Rh7155"},
                {"label": "Donasi via Saweria!", "url": "https://saweria.co/RH7155"}
            ]
            donation_buttons_data = default_buttons
        for button_info in donation_buttons_data:
            if "label" in button_info and "url" in button_info:
                button = discord.ui.Button(
                    label=button_info["label"],
                    style=discord.ButtonStyle.link,
                    url=button_info["url"]
                )
                self.add_item(button)

class GameCatalogView(discord.ui.View):
    def __init__(self, cog, ctx):
        super().__init__(timeout=120)
        self.cog = cog
        self.ctx = ctx
        self.selected_game = None

        options = [
            discord.SelectOption(label="Tebak Emoji / Emoji Quiz", value="tebakemoji", description="Tebak frasa dari emoji / Guess the emoji phrase", emoji="🧩"),
            discord.SelectOption(label="Kuis IPA / Science Quiz", value="kuisipa", description="Tebak istilah sains / Guess science terms", emoji="🔬"),
            discord.SelectOption(label="Siapa Aku? / Who Am I?", value="siapaaku", description="Tebak dari petunjuk / Guess from clues", emoji="🕵️"),
            discord.SelectOption(label="Susun Kata / Word Scramble", value="susunkata", description="Susun huruf acak / Unscramble the letters", emoji="🔤"),
            discord.SelectOption(label="Sambung Kata / Word Chain", value="sambung", description="Sambungkan kata / Continue the word chain", emoji="🔗"),
            discord.SelectOption(label="Si Paling / Most Likely", value="siapapaling", description="Voting siapa yang paling cocok / Vote who fits best", emoji="🗳️"),
            discord.SelectOption(label="Hitung Cepat / Quick Math", value="hitungcepat", description="Adu cepat matematika / Race to solve math", emoji="⚡"),
            discord.SelectOption(label="Pernah Gak / Never Have I Ever", value="pernahgak", description="Jawab dengan tombol / Answer using buttons", emoji="🤔"),
            discord.SelectOption(label="Hangman / Tebak Kata", value="hangman", description="Tebak dengan dua petunjuk / Guess with two clues", emoji="🪢"),
            discord.SelectOption(label="Mata-Mata / Spyfall", value="matamata", description="Temukan mata-mata / Find the spy", emoji="🎭"),
            discord.SelectOption(label="Escape Room / Ruang Terkunci", value="escape_room", description="Pecahkan puzzle bersama / Solve puzzles together", emoji="🔐"),
            discord.SelectOption(label="Codebreaker / Kode Rahasia", value="codebreaker", description="Tebak kode rahasia / Crack the secret code", emoji="🔢"),
            discord.SelectOption(label="Rantai Ingatan / Memory Chain", value="memory_chain", description="Ingat urutan simbol / Remember the symbol sequence", emoji="🧠"),
        ]

        select = discord.ui.Select(
            placeholder="Pilih game / Choose a game...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="game_catalog_select"
        )
        select.callback = self.select_callback
        self.add_item(select)

        self.start_btn = discord.ui.Button(label="Mulai / Start", style=discord.ButtonStyle.success, emoji="▶️", custom_id="game_catalog_start", disabled=True)
        self.start_btn.callback = self.start_callback
        self.add_item(self.start_btn)

        reset_btn = discord.ui.Button(label="Reset Game / Reset", style=discord.ButtonStyle.secondary, emoji="🧹", custom_id="game_catalog_reset")
        reset_btn.callback = self.reset_callback
        self.add_item(reset_btn)

    async def select_callback(self, interaction: discord.Interaction):
        val = interaction.data['values'][0]
        self.selected_game = val
        self.start_btn.disabled = False
        catalog_info = {
            "sambung": {
                "title": "🔗 Sambung Kata (Multiplayer)",
                "cmd": "`!sambung` (alias: `!sk`, `!sambungkata`)",
                "rules": "1. Pemain bergantian memasukkan kata kamus yang belum pernah dipakai dan diawali **2 huruf terakhir** kata sebelumnya.\n2. Waktu berpikir **20 detik** per giliran.\n3. Kata tidak valid, berulang, atau salah sambung membuat pemain tereliminasi.\n4. Pemain terakhir yang bertahan menjadi juara.",
                "reward": "50-150 RSWN & 100-300 EXP (Tergantung Combo)",
                "color": 0xe91e63
            },
            "siapapaling": {
                "title": "🗳️ Si Paling... (Party Voting Game)",
                "cmd": "`!siapapaling` (alias: `!paling`, `!vote`, `!wholikely`)",
                "rules": "1. Minimal 2 pemain bergabung di lobby.\n2. Bot memberikan pertanyaan lucu/relatable seputar tongkrongan.\n3. Semua pemain memilih 1 orang yang paling cocok secara rahasia via tombol/menu.\n4. Bot merekap hasil voting dengan grafik bar suara dan menobatkan 'Si Paling...' ronde tersebut!",
                "reward": "Juara Voting: 60 RSWN & 120 EXP | Partisipan: 25 RSWN & 50 EXP",
                "color": 0x9b59b6
            },
            "tebakemoji": {
                "title": "🧩 Tebak Emoji & Frasa",
                "cmd": "`!tebakemoji` (alias: `!emoji`, `!tebakgambar`)",
                "rules": "1. Bot menampilkan kombinasi emoji misterius.\n2. Tebak makna kata atau frasa yang dimaksud dalam 60 detik.\n3. Tersedia bantuan hint via `!hintemoji`.",
                "reward": "30 RSWN & 60 EXP per jawaban benar",
                "color": 0x8e44ad
            },
            "susunkata": {
                "title": "🔤 Susun Kata (Anagram)",
                "cmd": "`!susunkata` (alias: `!acak`)",
                "rules": "1. Bot mengacak huruf-huruf dari suatu kata.\n2. Tebak kata aslinya secepat mungkin berdasarkan kategori dan kisi-kisi.\n3. Terdiri dari 10 ronde seru.",
                "reward": "50 RSWN & 100 EXP per ronde",
                "color": 0x2ecc71
            },
            "kuisipa": {
                "title": "🔬 Kuis IPA & Sains",
                "cmd": "`!kuisipa` (alias: `!ipa`)",
                "rules": "1. Bot menyajikan teka-teki istilah ilmiah/sains.\n2. Jawab dengan benar berdasarkan kisi-kisi dalam batas waktu 30 detik.",
                "reward": "50 RSWN & 100 EXP per ronde",
                "color": 0x1abc9c
            },
            "hangman": {
                "title": "🪢 Hangman (Tebak Kata)",
                "cmd": "`!hangman` (alias: `!tebakkata`)",
                "rules": f"1. Bot menampilkan kata tersembunyi, kategori, dan dua petunjuk berurutan.\n2. Petunjuk kedua muncul setelah {self.cog.hangman_second_clue_delay} detik; waktu menjawab {self.cog.hangman_time_limit} detik.\n3. Gunakan `!bantuanhangman` untuk melihat jawaban via DM.",
                "reward": "30 RSWN & 60 EXP per ronde",
                "color": 0x34495e
            },
            "siapaaku": {
                "title": "🕵️ Siapa Aku? (Tebak Karakter)",
                "cmd": "`!siapaaku` (alias: `!tebaksiapa`)",
                "rules": "1. Bot memberikan 3 petunjuk bertahap (setiap 10 detik).\n2. Setiap pemain memiliki maksimal 2 kesempatan menebak per petunjuk.\n3. Terdiri dari 10 ronde teka-teki tokoh, hewan, dan objek.",
                "reward": "50 RSWN & 100 EXP per tebakan tepat",
                "color": 0x3498db
            },
            "hitungcepat": {
                "title": "⚡ Hitung Cepat (Matematika)",
                "cmd": "`!hitungcepat` (alias: `!math`, `!hitung`)",
                "rules": "1. Bot menyajikan 10 soal perhitungan aritmatika dasar.\n2. Pemain pertama yang menjawab angka dengan benar dalam 15 detik mendapatkan poin.",
                "reward": "50 RSWN & 100 EXP per soal benar",
                "color": 0xe74c3c
            },
            "pernahgak": {
                "title": "🤔 Pernah Gak Pernah (Never Have I Ever)",
                "cmd": "`!pernahgak` (alias: `!nhie`)",
                "rules": "1. Bot membagikan 10 pernyataan unik/lucu.\n2. Jawab jujur menggunakan tombol interaktif [Pernah] atau [Gak Pernah].\n3. Ringkasan hasil kejujuran akan ditampilkan di akhir sesi.",
                "reward": "Hadiah koin RSWN & EXP partisipasi per ronde",
                "color": 0xf1c40f
            },
            "matamata": {
                "title": "🎭 Mata-Mata (Spyfall)",
                "cmd": "`!matamata` (alias: `!spyfall`)",
                "rules": "1. Minimal 3 pemain berada di Voice Channel.\n2. Semua pemain mendapat lokasi rahasia via DM, KECUALI 1 orang yang menjadi Mata-Mata.\n3. Ikuti dua ronde pemberian clue bergiliran oleh bot.\n4. Gunakan `!tuduh @user` untuk menuduh. Tuduhan benar langsung mengakhiri game; tuduhan salah membuat game berlanjut.",
                "reward": "Kemenangan tim Warga / Mata-Mata: Hadiah besar RSWN & EXP",
                "color": 0x7289da
            },
            "escape_room": {
                "title": "🔐 Escape Room / Ruang Terkunci",
                "rules": "Bekerja sama menyelesaikan 5 puzzle berurutan sebelum waktu tiap tahap habis. Tekan Jawab untuk mengirim tebakan dan Minta Petunjuk untuk membuka bantuan dengan pengurangan skor.",
                "reward": "Hadiah RSWN & EXP untuk tim yang berhasil menyelesaikan semua tahap.",
                "color": 0x8e44ad
            },
            "codebreaker": {
                "title": "🔢 Codebreaker / Kode Rahasia",
                "rules": "Bekerja sama menebak kode 4 angka berbeda dari 1–6. Gunakan tombol angka, lalu kirim tebakan. Bot menunjukkan angka yang tepat posisinya dan angka yang benar tetapi salah posisi.",
                "reward": "Hadiah RSWN & EXP untuk tim jika kode berhasil dipecahkan.",
                "color": 0x3498db
            },
            "memory_chain": {
                "title": "🧠 Rantai Ingatan / Memory Chain",
                "rules": "Ingat urutan emoji yang ditampilkan sebentar, lalu tekan Masukkan Urutan dan pilih emoji dengan tombol. Urutan bertambah setiap ronde; jawaban salah atau waktu habis mengeliminasi pemain.",
                "reward": "Hadiah RSWN & EXP untuk pemain terakhir yang bertahan.",
                "color": 0x2ecc71
            },
        }
        english_rules = {
            "sambung": "Players take turns with an unused dictionary word beginning with the previous word's last two letters. Each turn lasts 20 seconds. An invalid, repeated, or incorrectly chained word eliminates the player. The last player standing wins.",
            "siapapaling": "At least 2 players join the lobby. The bot asks 3 fun questions. Everyone votes privately using the dropdown. The bot announces the winner of each round.",
            "tebakemoji": "Guess the word or phrase represented by the emojis within 60 seconds. Use `!hintemoji` to buy a hint.",
            "susunkata": "Unscramble the letters using the category and clue. The game has 10 rounds.",
            "kuisipa": "Solve 10 science word puzzles using the clue before the 30-second timer expires.",
            "hangman": "Guess the hidden word using two clues revealed 12 seconds apart. You have 45 seconds. Use `!bantuanhangman` to buy the answer.",
            "siapaaku": "The bot reveals clues every 10 seconds. Each player gets up to 2 guesses per clue. Play up to 10 rounds.",
            "hitungcepat": "Solve 10 arithmetic questions. The first player to answer correctly within 15 seconds wins the round.",
            "pernahgak": "Answer 10 statements honestly using the buttons. The bot shows a summary at the end.",
            "matamata": "At least 3 players join a voice channel. Everyone receives the secret location by DM except the spy. Follow two bot-guided clue rounds, then accuse with `!tuduh @user`.",
            "escape_room": "Work together to solve 5 linked puzzles before each stage timer expires. Press Answer to submit a guess or Request Hint to reveal help and reduce the score.",
            "codebreaker": "Work together to guess a 4-digit code with unique digits from 1–6. Use the number buttons and submit your guess. The bot reports how many digits are in the correct position and how many are correct but misplaced.",
            "memory_chain": "Remember the emoji sequence shown briefly, then press Enter Sequence and select the emojis using buttons. The sequence grows each round; a wrong answer or timeout eliminates that player."
        }

        info = catalog_info.get(val)
        if not info:
            return await interaction.response.send_message("Informasi game tidak ditemukan / Game information not found.", ephemeral=True)

        fields = []
        if info.get("cmd"):
            fields.append({"name": "⌨️ Perintah", "value": info["cmd"]})
        fields.extend([
            {"name": "📜 Aturan Main", "value": info["rules"]},
            {"name": "🌐 English Guide", "value": english_rules[val]},
            {"name": "💰 Hadiah / Reward", "value": info["reward"]}
        ])
        card = build_v2_card(
            title=info["title"],
            fields=fields,
            color=info["color"],
            footer="Tekan Mulai / Start untuk membuka lobby tombol / to open the button lobby."
        )
        await update_v2_interaction(self.cog.bot, interaction, card, view=self)

    async def start_callback(self, interaction: discord.Interaction):
        if not self.selected_game:
            return await interaction.response.send_message("Pilih salah satu game terlebih dahulu / Choose a game first.", ephemeral=True)
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("Hanya pemanggil menu yang dapat memulai / Only the menu caller can start the game.", ephemeral=True)

        for child in self.children:
            child.disabled = True
        card = build_v2_card(
            title="🎮 Game Dimulai / Game Starting",
            description=f"Memulai / Starting **{self.selected_game}**... Bersiaplah / Get ready!",
            color=0x2ecc71
        )
        try:
            await update_v2_interaction(self.cog.bot, interaction, card, view=self)
        except Exception:
            pass

        game_map = {
            "tebakemoji": self.cog.tebak_emoji_cmd,
            "kuisipa": self.cog.kuisipa_cmd,
            "siapaaku": self.cog.siapa_aku_cmd,
            "susunkata": self.cog.susunkata_cmd,
            "sambung": self.cog.sambung_kata_cmd,
            "siapapaling": self.cog.siapa_paling_cmd,
            "hangman": self.cog.hangman_cmd,
            "hitungcepat": self.cog.hitung_cepat_cmd,
            "pernahgak": self.cog.pernah_gak_cmd,
            "matamata": self.cog.matamata_cmd,
            "escape_room": self.cog.start_escape_room,
            "codebreaker": self.cog.start_codebreaker,
            "memory_chain": self.cog.start_memory_chain,
        }
        selected_game = self.selected_game
        handler = game_map.get(selected_game)
        if handler:
            async def run_selected_game():
                try:
                    await handler(self.ctx)
                except Exception:
                    log.exception("Failed to start selected minigame %s", selected_game)
                    card = build_v2_card(
                        title="Game gagal dimulai / Game failed to start",
                        description="Coba mulai ulang dari katalog minigame.\nPlease try again from the minigame catalog.",
                        color=0xe74c3c
                    )
                    await send_v2_message(self.cog.bot, self.ctx.channel.id, [card])

            asyncio.create_task(run_selected_game())

    async def reset_callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        await self.cog.end_game_cleanup(interaction.channel_id, interaction.channel)
        card = build_v2_card(
            title="🧹 Status Game Direset",
            description=f"Status permainan di channel {interaction.channel.mention} telah berhasil dibersihkan!\nSekarang kamu bisa memulai permainan baru.",
            color=0x2ecc71
        )
        await send_v2_interaction(self.cog.bot, interaction, card, ephemeral=False)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True

class StartGameView(discord.ui.View):
    def __init__(self, cog, channel_id, author_id, on_start, timeout=60):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.channel_id = channel_id
        self.author_id = author_id
        self.on_start = on_start
        self.started = False

    @discord.ui.button(label="Mulai / Start", style=discord.ButtonStyle.primary, emoji="▶️")
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(
                bilingual_text("Hanya pemanggil perintah yang bisa menekan tombol mulai.", "Only the command caller can start this game."),
                ephemeral=True
            )
        if self.channel_id not in self.cog.active_games:
            self.stop()
            return await interaction.response.send_message(
                bilingual_text("Sesi game ini sudah dihentikan.", "This game session has ended."),
                ephemeral=True
            )
        await interaction.response.defer()
        self.started = True
        self.stop()
        self.cog.track_game_task(self.channel_id)
        try:
            await interaction.message.delete()
        except Exception:
            pass
        await self.on_start()

    async def on_timeout(self):
        if not self.started:
            self.cog.active_games.discard(self.channel_id)

class SambungKataLobbyView(discord.ui.View):
    def __init__(self, cog, channel_id, host: discord.Member, on_start, timeout=45):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.channel_id = channel_id
        self.host = host
        self.on_start = on_start
        self.players = {host.id: host}
        self.started = False

        if host.voice and host.voice.channel:
            for member in host.voice.channel.members:
                if not member.bot:
                    self.players[member.id] = member

    @discord.ui.button(label="Ikut / Join", style=discord.ButtonStyle.success, emoji="⚔️")
    async def join_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.guild_id != self.host.guild.id:
            return await interaction.response.send_message("This lobby belongs to another server.", ephemeral=True)
        if interaction.user.id in self.players:
            return await interaction.response.send_message(
                bilingual_text("Kamu sudah bergabung di dalam lobby!", "You are already in this lobby."),
                ephemeral=True
            )
        if self.started or self.is_finished():
            return await interaction.response.send_message(
                bilingual_text("Lobby ini sudah tidak menerima pemain.", "This lobby is no longer accepting players."),
                ephemeral=True
            )
        await interaction.response.defer()
        self.players[interaction.user.id] = interaction.user
        player_list = ", ".join([p.mention for p in self.players.values()])
        fields = [
            {"name": f"👥 Pemain bergabung / Players joined ({len(self.players)})", "value": player_list}
        ]
        card = build_v2_card(
            title="🔗 ARENA SAMBUNG KATA / WORD CHAIN",
            description=bilingual_text(
                        "Tantang kecepatan berpikir dan kosakatamu bersama teman-teman!\n\n"
                        "**Aturan Permainan:**\n"
                        "1. Pemain bergantian menyambung kata berdasarkan **2 huruf terakhir**.\n"
                        "2. Batas waktu menjawab **20 detik** per giliran.\n"
                        "3. Kata valid yang belum digunakan akan menambah combo.\n"
                        "4. Kata salah, berulang, atau tidak valid membuat pemain tereliminasi.\n\n"
                        "Klik tombol **⚔️ Ikut Bermain** untuk bergabung (minimal 2 pemain)!",
                        "Test your quick thinking and vocabulary with friends!\n\n"
                        "**How to play:**\n"
                        "1. Take turns with a word beginning with the last **two letters** of the previous word.\n"
                        "2. You have **20 seconds** per turn.\n"
                        "3. Valid, unused words build your combo multiplier.\n"
                        "4. A wrong, repeated, or invalid word eliminates the player.\n\n"
                        "Click **⚔️ Join** to play (at least 2 players)!"),
            fields=fields,
            color=0xe91e63,
            footer=bilingual_text("Host atau moderator dapat memulai saat semua siap.", "The host or a moderator can start when everyone is ready.")
        )
        try:
            result = await update_v2_interaction(self.cog.bot, interaction, card, view=self)
            if result is None or (isinstance(result, dict) and result.get("error_msg")):
                self.players.pop(interaction.user.id, None)
                await interaction.followup.send(
                    bilingual_text("Lobby gagal diperbarui. Coba bergabung lagi.", "Could not update the lobby. Please try again."),
                    ephemeral=True
                )
        except Exception:
            self.players.pop(interaction.user.id, None)
            log.exception("Failed to update Sambung Kata lobby after join")
            await interaction.followup.send(
                bilingual_text("Lobby gagal diperbarui. Coba bergabung lagi.", "Could not update the lobby. Please try again."),
                ephemeral=True
            )

    @discord.ui.button(label="Mulai / Start", style=discord.ButtonStyle.primary, emoji="▶️")
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya host atau moderator yang bisa memulai permainan.", "Only the host or a moderator can start the game."),
                ephemeral=True
            )
        if len(self.players) < 2:
            return await interaction.response.send_message(
                "⚠️ Permainan Sambung Kata membutuhkan minimal 2 pemain! / Word Chain needs at least 2 players!",
                ephemeral=True
            )
        if self.channel_id not in self.cog.active_games:
            self.stop()
            return await interaction.response.send_message(
                bilingual_text("Sesi game ini sudah dihentikan.", "This game session has ended."),
                ephemeral=True
            )
        await interaction.response.defer()
        self.started = True
        self.stop()
        self.cog.track_game_task(self.channel_id)
        try:
            await interaction.message.delete()
        except Exception:
            pass
        async def run_game():
            try:
                await self.on_start(list(self.players.values()))
            except Exception:
                log.exception("Sambung Kata session failed in channel %s", self.channel_id)
                await self.cog.end_game_cleanup(self.channel_id)

        self.cog.track_game_task(self.channel_id, asyncio.create_task(run_game()))

    async def on_timeout(self):
        if not self.started:
            self.cog.active_games.discard(self.channel_id)

class SiPalingLobbyView(discord.ui.View):
    def __init__(self, cog, channel_id, host: discord.Member, on_start, timeout=45):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.channel_id = channel_id
        self.host = host
        self.on_start = on_start
        self.players = {host.id: host}
        self.started = False
        self.join_button.label = "Ikut / Join"
        self.start_button.label = "Mulai / Start"

        if host.voice and host.voice.channel:
            for member in host.voice.channel.members:
                if not member.bot and len(self.players) < 25:
                    self.players[member.id] = member

    @discord.ui.button(label="Ikut Main", style=discord.ButtonStyle.success, emoji="🙋")
    async def join_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.players:
            return await interaction.response.send_message("Kamu sudah bergabung dalam permainan!", ephemeral=True)
        if len(self.players) >= 25:
            return await interaction.response.send_message("Lobby sudah penuh (maksimal 25 pemain).", ephemeral=True)
        self.players[interaction.user.id] = interaction.user
        player_list = ", ".join([p.mention for p in self.players.values()])
        fields = [
            {"name": f"👥 Pemain Terdaftar ({len(self.players)})", "value": player_list}
        ]
        card = build_v2_card(
            title="👑 ARENA SI PALING / MOST LIKELY TO",
            description="Siapa yang paling cocok dengan gelar unik malam ini?\nWho best fits tonight's fun title?\n\n"
                        "**Aturan / How to play:**\n"
                        "1. Semua pemain menjadi kandidat dan pemilih. / Everyone is both a candidate and voter.\n"
                        "2. Ada 3 ronde pertanyaan. / There are 3 question rounds.\n"
                        "3. Pilih kandidat lewat menu voting. / Vote for a candidate using the dropdown.\n"
                        "4. Peraih suara terbanyak menang ronde dan mendapat RSWN & EXP. / The top-voted player wins the round and earns RSWN & EXP.\n\n"
                        "Tekan **🙋 Ikut / Join** untuk bergabung (minimal 2 pemain / at least 2 players)!",
            fields=fields,
            color=0x9b59b6,
            footer="Host atau moderator tekan Mulai / Start saat siap."
        )
        await update_v2_interaction(self.cog.bot, interaction, card, view=self)

    @discord.ui.button(label="Mulai / Start", style=discord.ButtonStyle.primary, emoji="▶️")
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id and not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                bilingual_text("Hanya pemanggil game atau moderator yang bisa memulai.", "Only the host or a moderator can start."),
                ephemeral=True
            )
        if len(self.players) < 2:
            return await interaction.response.send_message(
                "⚠️ Butuh minimal 2 pemain / At least 2 players are required to start!",
                ephemeral=True
            )
        if self.channel_id not in self.cog.active_games:
            self.stop()
            return await interaction.response.send_message(
                bilingual_text("Sesi game ini sudah dihentikan.", "This game session has ended."),
                ephemeral=True
            )
        await interaction.response.defer()
        self.started = True
        self.stop()
        self.cog.track_game_task(self.channel_id)
        try:
            await interaction.message.delete()
        except Exception:
            pass
        await self.on_start(list(self.players.values()))

    async def on_timeout(self):
        if not self.started:
            self.cog.active_games.discard(self.channel_id)

class SiPalingVoteView(discord.ui.View):
    def __init__(self, players, timeout=25):
        super().__init__(timeout=timeout)
        self.players = players
        self.votes = {}

        options = [
            discord.SelectOption(
                label=p.display_name[:25],
                value=str(p.id),
                description=f"Pilih {p.display_name[:20]} / Choose {p.display_name[:20]} for this round",
                emoji="👉"
            )
            for p in players[:25]
        ]

        select = discord.ui.Select(
            placeholder="🗳️ Pilih yang paling cocok / Choose the best match...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="sipaling_vote_select"
        )
        select.callback = self.vote_callback
        self.add_item(select)

    async def vote_callback(self, interaction: discord.Interaction):
        voter_id = interaction.user.id
        target_id = int(interaction.data['values'][0])
        target_member = next((p for p in self.players if p.id == target_id), None)
        target_name = target_member.display_name if target_member else "Pemain terpilih / Selected player"

        self.votes[voter_id] = target_id
        await interaction.response.send_message(
            f"✅ Suaramu / Your vote for **{target_name}** telah dicatat secara rahasia / has been recorded privately.",
            ephemeral=True
        )

class PernahGakView(discord.ui.View):
    def __init__(self, participants, timeout=15):
        super().__init__(timeout=timeout)
        self.participants = {p.id: p for p in participants}
        self.answers = {}
        self.pernah_button.label = "Pernah / I have"
        self.gak_pernah_button.label = "Gak pernah / Never"

    @discord.ui.button(label="Pernah", style=discord.ButtonStyle.success, emoji="✅")
    async def pernah_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.participants:
            return await interaction.response.send_message("Kamu tidak terdaftar / You are not part of this poll.", ephemeral=True)
        self.answers[interaction.user.id] = "Pernah"
        await interaction.response.send_message("✅ Jawabanmu / Your answer: **Pernah / I have**!", ephemeral=True)

    @discord.ui.button(label="Gak Pernah", style=discord.ButtonStyle.danger, emoji="❌")
    async def gak_pernah_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.participants:
            return await interaction.response.send_message("Kamu tidak terdaftar / You are not part of this poll.", ephemeral=True)
        self.answers[interaction.user.id] = "Gak Pernah"
        await interaction.response.send_message("❌ Jawabanmu / Your answer: **Gak pernah / Never**!", ephemeral=True)
