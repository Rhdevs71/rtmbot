# RTmbot

RTmbot adalah bot Discord serbaguna modern dan modular yang dibangun menggunakan Python 3.10+ dan library `discord.py` versi 2.x. Bot ini dirancang untuk komunitas Discord interaktif dengan integrasi kecerdasan buatan Google Gemini (didukung Google Search Grounding), sistem pemantauan multi-platform sosial media (YouTube Shorts/Live/VOD, Instagram Stories/Reels/Feed, dan TikTok), automasi moderasi canggih dengan perceptual hash visual (pHash), sistem leveling EXP teks & suara dengan generator kartu profil Pillow, temporary voice channel otomatis, mini-games interaktif, serta layout antarmuka pesan Discord modern (Card Type 17).

---

## Daftar Isi
- [Fitur Utama](#fitur-utama)
- [Struktur 12 Ekstensi (Cogs) Aktif](#struktur-12-ekstensi-cogs-aktif)
- [Arsitektur & Alur Data](#arsitektur--alur-data)
- [Persyaratan Sistem](#persyaratan-sistem)
- [Panduan Instalasi & Menjalankan](#panduan-instalasi--menjalankan)
- [Konfigurasi Lingkungan (.env)](#konfigurasi-lingkungan-env)
- [Perintah Populer & Cara Pakai](#perintah-populer--cara-pakai)

---

## Fitur Utama

### 1. Multi-Platform Social Media Checker (`cogs/social_checker.py`)
- **YouTube Monitoring**: Mendeteksi secara akurat video baru, VOD, siaran **Live Streaming**, dan probe khusus **YouTube Shorts** (`/shorts/{id}`) tanpa tertukar atau memicu false positive.
- **Instagram Tracking**: Memantau postingan feed, Reels, dan Instagram Stories (dengan auto-fetch media video/foto beresolusi tinggi).
- **TikTok Checker**: Memantau video TikTok terbaru serta siaran Live Streaming kreator dengan sistem bypass user-agent & signature.
- **AI Hype & Custom Branding**: Sapaan notifikasi dibuat otomatis oleh AI yang relevan dengan judul dan gambar konten, dilengkapi tombol interaktif dan auto-publish ke announcement channel.

### 2. AI Assistant Terpadu "Raka" (`cogs/ai_assistant.py`)
- **Google Search Grounding**: Menggunakan SDK `google-genai` dengan tools pencarian Google asli, sehingga AI mampu menjawab pertanyaan seputar berita terkini, update game, rumor, dan informasi real-time tanpa halusinasi.
- **Multi-Modal Visual Analysis**: Mampu melihat, membaca, dan menganalisis gambar/meme yang dikirimkan member server.
- **Dukungan Channel & Voice**: Melayani chat mention, percakapan kontekstual, filter kata (aifilter), serta interaksi teks di dalam voice channel.
- **Rotasi Multi-API Key**: Pergantian kunci API otomatis saat terjadi kuota limit (`ResourceExhausted`).

### 3. Moderasi Server & Anti-Spam Visual (`cogs/moderation.py`)
- **Filter Spam Media via Perceptual Hash (pHash)**: Memeriksa kemiripan gambar spam menggunakan algoritma ImageHash visual, bukan hanya mencocokkan URL atau nama file.
- **Honeypot & Trap Channel**: Menjaring akun bot spam yang masuk ke server secara instan.
- **Tindakan Moderasi Lengkap**: `warn`, `unwarn`, `timeout` (mute), `removetimeout`, `kick`, `ban`, `softban`, `clear` (purge), serta `lock`/`unlock` channel.
- **Log Insiden Webhook**: Melaporkan bukti pelanggaran ke channel staf lengkap dengan salinan teks dan media asli.

### 4. Leveling, Voice Tracker & Generator Kartu Pillow (`cogs/leveling.py` & `card_generator.py`)
- **Dual-EXP Tracking**: Akumulasi poin pengalaman dari obrolan teks dan durasi aktif berbicara di voice channel.
- **Kartu Profil Dinamis**: Pembuatan kartu profil (*Rank Card*) dan Leaderboard visual Top-3 / Top-10 menggunakan rendering Pillow berbasis threadpool asinkron.
- **Voice Session Logger**: Panel berkala statistik aktivitas ruang obrolan suara.

### 5. Webhook, Pengumuman & Card Type 17 (`cogs/webhook.py` & `v2_layout.py`)
- **Unifikasi Pengumuman**: Integrasi penuh antara `!swh` dan `!announcement` menggunakan UI Form interaktif (Modal).
- **Card Type 17**: Tata letak pengumuman modern bergaya card tanpa embel-embel backend kaku, mendukung polling, tombol link/interaksi, serta mode pesan media-only.

### 6. Hiburan, Mini-Games & Party Games (`cogs/minigames.py`, `party_games.py`, `fun.py`)
- **Minigame bilingual**: Pertanyaan dan petunjuk tampil dalam Bahasa Indonesia dan English; jawaban menerima kedua bahasa kecuali puzzle huruf Susun Kata dan Kuis IPA, yang tetap mengikuti huruf kata Indonesia yang diacak. Hangman menampilkan dan menerima kata dalam kedua bahasa.
- **Game komunitas**: Tebak emoji, susun kata, kuis sains, Hangman, Siapa Aku, Sambung Kata, Si Paling, Never Have I Ever, Hitung Cepat, dan Spyfall.
- **Game baru di `/minigames`**: Escape Room berisi 100 puzzle bilingual dalam lima tahap, Codebreaker kooperatif, dan Rantai Ingatan multiplayer. Lobby, jawaban, petunjuk, serta kontrol permainan menggunakan tombol dan modal tanpa command jawaban.
- **Escape Room**: Tim menyelesaikan puzzle umum berurutan dari bank `data/escape_room_questions.json`; tiap puzzle memiliki petunjuk bilingual dan jawaban bahasa Indonesia maupun English.
- **Spyfall terpandu**: Bot mengatur urutan clue, menerima tuduhan, dan mengakhiri permainan saat tuduhan benar.
- **Teka-teki Raka**: `/ai teka` atau `!ai teka` memulai riddle bilingual dari bank jawaban statis; ketik `petunjuk` untuk hint dan `/ai teka_selesai` untuk mengakhiri sesi.
- **Party Games Komunitas**: Balapan kuda interaktif dengan sistem taruhan koin virtual dan game sosial.
- **Curhat Anonim (`/confess`)**: Pengiriman pesan rahasia ke channel curhat tanpa membocorkan identitas pengirim.

### 7. Temporary Voice Channels (`cogs/temp_voice.py`)
- Pembuatan ruang obrolan suara dinamis otomatis saat member bergabung ke channel pemicu (*Join to Create*).
- Panel kontrol izin ruang suara pribadi dan auto-cleanup saat channel kosong.

---

## Struktur 12 Ekstensi (Cogs) Aktif

```text
rtmbot/
├── main.py                     # Entry point bot, event gateway, load cogs, IPC queue
├── requirements.txt            # Dependensi Python utama
├── .env                        # Variabel environment rahasia (Token, API Keys, DB URI)
├── ARCHITECTURE.md             # Blueprint teknis arsitektur sistem
├── Rules_Agent.md              # Standar operasional pengembangan Agent
├── README.md                   # Dokumentasi proyek (dokumen ini)
│
├── cogs/                       # Direktori 12 Cog Aktif & Helper Modules
│   ├── activity.py             # Rich Presence & bot activity status dinamis
│   ├── ai_assistant.py         # AI Raka (Google Search Grounding, Vision, multi-turn chat)
│   ├── bot_knowledge_engine.py # Knowledge memory & semantic retrieval untuk AI
│   ├── card_generator.py       # Engine generator kartu rank & leaderboard Pillow
│   ├── fun.py                  # Fitur santai, kartu tarot, curhat anonim (confess)
│   ├── info.py                 # Informasi bot, server stats, user profile
│   ├── leveling.py             # Sistem EXP chat/voice, rank, leaderboard, quest harian
│   ├── minigames.py            # Kuis trivia, tebak gambar, tebak kata, asah otak
│   ├── moderation.py           # Moderasi server, anti-spam pHash, trap channel, audit log
│   ├── notif.py                # Sistem notifikasi & reminder jadwal
│   ├── party_games.py          # Game kelompok: Balapan kuda & permainan interaktif
│   ├── social_checker.py       # Engine monitor YouTube, Instagram, TikTok multi-target
│   ├── temp_voice.py           # Join-to-Create dynamic temporary voice channels
│   ├── v2_layout.py            # Builder komponen tampilan Card Type 17 modern
│   ├── webhook.py              # Broadcast builder, pengumuman modal UI, webhook dispatcher
│   └── archive/                # Modul arsip non-aktif
│
└── data/                       # Local persistent JSON data cache & state storage
```

---

## Arsitektur & Alur Data

1. **Non-Blocking Execution**: Seluruh event I/O, scraping web, dan network call diproses melalui `aiohttp` dan `asyncio.to_thread` agar gateway Discord tetap responsif.
2. **Dual-Layer Persistence**: Penyimpanan utama disinkronkan ke **MongoDB Atlas** dengan fallback otomatis ke berkas **JSON lokal** di folder `data/` saat database offline.
3. **Web Console IPC (`main.py`)**: Background task periodik yang memantau antrean perintah di MongoDB `rtmbot.bot_commands` untuk menerima instruksi dari dashboard web eksternal.

---

## Persyaratan Sistem

- **Sistem Operasi**: Windows 10/11, Linux (Ubuntu 22.04+ direkomendasikan), atau macOS.
- **Python**: Versi 3.10 atau 3.11.
- **Discord Bot Token**: Bot application dengan hak akses Privileged Gateway Intents aktif:
  * Presence Intent
  * Server Members Intent
  * Message Content Intent
- **Google Gemini API Key**: Kunci API dari Google AI Studio untuk fitur AI Assistant Raka.
- **MongoDB Atlas** (Disarankan) atau instance lokal.

---

## Panduan Instalasi & Menjalankan

1. **Kloning Repositori**:
   ```bash
   git clone https://github.com/Abogoboga04/RTmbot.git
   cd RTmbot
   ```

2. **Buat & Aktifkan Virtual Environment**:
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # Linux/macOS
   source .venv/bin/activate
   ```

3. **Install Dependensi**:
   ```bash
   pip install -r requirements.txt
   # atau menggunakan uv
   uv pip install -r requirements.txt
   ```

4. **Konfigurasi Berkas `.env`**:
   Salin dan isi variabel lingkungan yang dibutuhkan:
   ```env
   DISCORD_TOKEN=your_bot_token_here
   GEMINI_API_KEY=your_gemini_key_here
   MONGODB_URI=your_mongodb_connection_string
   BOT_OWNER_ID=your_discord_user_id
   ```

5. **Jalankan Bot**:
   ```bash
   python main.py
   # atau via starter batch
   run.bat
   ```

---

## Perintah Populer & Cara Pakai

| Perintah | Deskripsi |
| :--- | :--- |
| `!swh` / `!announcement` | Buka UI Modal pembuat pengumuman Card Type 17 interaktif |
| `!yt check` / `!social check` | Paksa pembaruan notifikasi YouTube, TikTok, dan Instagram |
| `!rank` / `/rank` | Lihat kartu progres level EXP chat dan voice channel |
| `!top` / `!leaderboard` | Tampilkan leaderboard Top member server |
| `/confess` | Kirim pesan curhat anonim ke channel rahasia |
| `!ask <pertanyaan>` | Tanya jawab cerdas ke AI Raka (didukung Google Search) |
| `!warn` / `!timeout` | Tindakan moderasi cepat terhadap pelanggar aturan |