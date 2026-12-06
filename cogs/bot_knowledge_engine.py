import os
import ast
import json
import glob
import re

MEMORY_FILE_PATH = "data/bot_codebase_memory.json"

MODULE_METADATA = {
    "moderation.py": {
        "name": "Sentinel Moderation & Server Security",
        "category": "Keamanan & Pengaturan Server",
        "description": "Sistem keamanan 5-lapis terpadu: Honeypot Trap, Rogue Webhook Neutralizer, Visual Perceptual Hashing (dHash), Phishing Domain Neutralizer, Anti-Invite, Chat Hygiene Kata Kasar (Zero Timeout), dan Master Dashboard /setup.",
        "key_features": [
            "Honeypot Trap Channel (/trap): Otomatis memicu timeout 28 hari dan cross-purge pesan spammer",
            "Rogue Webhook Killer: Deteksi kebocoran webhook phishing dan pemusnahan webhook otomatis",
            "Visual Perceptual Hashing: Deteksi gambar terlarang atau scam via dHash (jarak Hamming <= 15)",
            "Blokir Visual (/channelvisual, /blokirvisual, /hapusvisual)",
            "Filter Kata Kasar Human-Centric: Hapus pesan dan notif self-destruct 8 detik tanpa timeout",
            "Master Setup Dashboard (/setup) untuk konfigurasi kanal welcome, booster, tiket, audit log, trap spam",
            "Panel Role (/panelrole) interaktif: buat baru, kelola role, dan atur seleksi ketat atau bebas",
            "Sistem Tiket Terisolasi dengan tombol tutup manual countdown 5 detik dan transkrip",
            "Welcome & Farewell V2 Container Card borderless dengan sertifikat member 1050x660 PNG"
        ]
    },
    "leveling.py": {
        "name": "Leveling & Luxury Member Certification",
        "category": "Komunitas & Gamifikasi",
        "description": "Sistem XP berbasis pesan dan voice, leaderboard server, role rewards otomatis, custom badge, dan sertifikat kartu anggota resmi.",
        "key_features": [
            "Perintah /rank dan !rank untuk melihat kartu keanggotaan resmi berlisensi emas dengan avatar dan stempel wax seal",
            "Papan peringkat /leaderboard dan !top dengan visualisasi status interaktif",
            "Pengaturan konfigurasi level (/setlevelconfig) dan badge eksklusif (/setlevelbadge)",
            "Voice XP & Message XP tracking otomatis dengan proteksi spam XP"
        ]
    },
    "card_generator.py": {
        "name": "Member Card Generator Engine",
        "category": "Grafis & Sertifikasi",
        "description": "Mesin pembuat kartu sertifikat anggota resolusi tinggi (1050x660 PNG) via Pillow dengan wax seal scalloped emas dan nomor lisensi ringkas (5 digit user ID + 4 digit server ID).",
        "key_features": [
            "Rendering kartu sertifikat resmi dengan foto profil pengguna konsentris",
            "Stempel lilin mewah (luxury wax seal) scalloped 16 kelopak dan lis konsentris emas",
            "Nomor lisensi terverifikasi berformat ringkas: 5 angka user ID + 4 angka server ID",
            "Tanda tangan digital Owner Server dan Bot Developer (Rhdevs & RTM Team)"
        ]
    },
    "temp_voice.py": {
        "name": "Temporary Voice Channel (Join-to-Create)",
        "category": "Suara & Utilitas",
        "description": "Sistem pembuatan voice room sementara otomatis saat member bergabung ke kanal trigger, lengkap dengan kontrol ruangan privat.",
        "key_features": [
            "Join-to-Create: Kanal otomatis dibuatkan saat masuk dan otomatis terhapus saat kosong",
            "Kontrol suara: /vc lock (gembok), /vc unlock (buka), /vc name (ganti nama)",
            "Pengaturan kapasitas (/vc limit), bitrate (/vc bitrate), sembunyikan (/vc hide)",
            "Admin setup: /vcadmin settrigger (atur kanal pemicu), /vcadmin setcat (kategori)"
        ]
    },
    "ai_assistant.py": {
        "name": "Pure AI Engine & Assistant Raka",
        "category": "Kecerdasan Buatan & Interaksi",
        "description": "Asisten AI cerdas Raka untuk tanya jawab interaktif, Persona Pakar, Dewa Prompt, Black AI, rangkuman obrolan, dan sistem belajar kepribadian server terpadu.",
        "key_features": [
            "AI Chatbot percakapan alami dengan menandai bot, membalas pesannya, atau memakai awalan !",
            "Dashboard Konfigurasi Belajar (/aiconfig): Atur channel sumber belajar AI (Text, Voice, Stage, Thread)",
            "DRY Unified Learning Engine (/ai learn now / pelajari): Merangkum log percakapan server untuk mengupdate karakter dan memori AI",
            "Manajemen Persona & Sifat (/aisifat): atur sifat user, atur sifat global, patuh, dan ngambek",
            "Persona Pakar (/expert): Ubah persona bot menjadi Dokter, Programmer, Chef, Pengacara, dll.",
            "Prompt Dewa (/dewa_prompt) & Mode Black AI (/black_ai) untuk peracikan prompt dan reverse-engineering simulasi",
            "Rangkum Obrolan (/ai rangkum) dan Mode Ngobrol Non-Stop (/ai ngobrol)"
        ]
    },
    "social_checker.py": {
        "name": "Social Media Real-Time Radar (YouTube & TikTok)",
        "category": "Radar & Social Media",
        "description": "Pemantau channel YouTube dan akun TikTok secara otomatis dan real-time menggunakan MongoDB untuk pelacakan status live/video baru, kartu notifikasi visual, dan Auto-Publish otomatis khusus siaran langsung.",
        "key_features": [
            "Auto-Publish Live Streaming otomatis di Announcement Channel (is_news)",
            "YouTube Tracker: /yt add, /yt remove, /yt setchannel, /yt setmention, /yt setmode, /yt toggle, /yt list, /yt test, /yt check",
            "TikTok Tracker: /tt add, /tt remove, /tt setchannel, /tt setmention, /tt setmode, /tt toggle, /tt list, /tt test, /tt check",
            "Checker Control: /checker list, /checker check, /checker interval, /checker cache, /checker resetcache",
            "Penyimpanan database MongoDB untuk riwayat video terakhir dan live status"
        ]
    },
    "minigames.py": {
        "name": "Interactive Minigames Hub",
        "category": "Hiburan & Permainan",
        "description": "Koleksi permainan interaktif teks dan tebak-tebakan multipemain untuk menghidupkan obrolan server.",
        "key_features": [
            "Katalog permainan interaktif via !games",
            "Sambung Kata berantai (!sambung / !sk)",
            "Tebak Emoji (!tebakemoji) dengan opsi petunjuk via DM (!hintemoji)",
            "Susun Kata / Anagram (!susunkata / !acak)",
            "Party Game voting rahasia Si Paling (!siapapaling / !sipaling)",
            "Kuis IPA dan pengetahuan sains (!kuisipa)"
        ]
    },
    "party_games.py": {
        "name": "Werewolf Multiplayer Party Game",
        "category": "Hiburan & Permainan",
        "description": "Permainan klasik Werewolf terintegrasi bot dengan peran Warga, Serigala, Peramal, Dokter, dan narasi malam/siang otomatis.",
        "key_features": [
            "Lobi antrean pemain: !ww join (gabung), !ww keluar (keluar)",
            "Mulai permainan: !ww mulai (start oleh host/admin)",
            "Sistem peran tersembunyi via DM bot dengan alur pemungutan suara transparan"
        ]
    },
    "webhook.py": {
        "name": "Webhook Dispatcher & Broadcast Engine",
        "category": "Utilitas & Penyiaran",
        "description": "Pengiriman pesan penyiaran, webhook interaktif, pengumuman berjadwal, dan manajemen pengumuman server.",
        "key_features": [
            "Kirim webhook kustom (!swh / send_webhook) dan edit siaran (!eb / edit_broadcast)",
            "Pengumuman server resmi (!announcement)",
            "Pengiriman media dan pesan terjadwal (!schedule)"
        ]
    },
    "notif.py": {
        "name": "Social Media Content Radar",
        "category": "Notifikasi & Penyiaran",
        "description": "Pemantau siaran langsung dan unggahan konten baru dari platform YouTube, Instagram, dan TikTok dengan fitur Auto-Publish (Crosspost) otomatis khusus siaran langsung di Announcement Channel.",
        "key_features": [
            "Auto-Publish Live Streaming ke server partner untuk kanal Announcement (is_news)",
            "Setup kanal feed notifikasi via !config",
            "Tambah dan hapus pemantauan feed via !addpath dan !removepath",
            "Pengecekan dan reset cache feed via !checkcache dan !resetcache"
        ]
    },
    "activity.py": {
        "name": "Server Activity & Voice Tracker",
        "category": "Statistik & Keaktifan",
        "description": "Pelacak durasi keaktifan suara, streaming, dan bermain game para anggota server.",
        "key_features": [
            "Pencatatan jam aktif di voice channel server",
            "Statistik aktivitas member mingguan dan bulanan"
        ]
    },
    "fun.py": {
        "name": "Fun Interactions & Divination",
        "category": "Hiburan & Interaksi",
        "description": "Perintah interaksi sosial seru antar member, ramalan Tarot 3 kartu, kalkulator Zodiak, Lifepath numerologi, Roast, Ship, dan Confession curhat anonim.",
        "key_features": [
            "Tarot Card Reading (/tarot) dengan interpretasi 3 kartu",
            "Zodiak Calculator & Lifepath Numerology",
            "Roast (/roast) dan Love Ship Matchmaker (/ship)",
            "Confession Curhat Anonim ke channel publik"
        ]
    },
    "info.py": {
        "name": "Information & Utility Specs",
        "category": "Informasi & Diagnostik",
        "description": "Pemeriksa profil pengguna, avatar HD, banner, informasi detail server, statistik bot, uptime, dan latensi ping.",
        "key_features": [
            "Informasi pengguna (/userinfo, !userinfo) dan server (/serverinfo, !serverinfo)",
            "Unduh avatar resolusi penuh (/avatar, !avatar) dan banner (/banner, !banner)",
            "Salin ID role via UI Dropdown (/getroleid, !idrole, !roleid) tanpa tag/mention (Anti-Ping)",
            "Statistik bot, memory usage, uptime, dan ping (/botinfo, !ping)"
        ]
    },
    "v2_layout.py": {
        "name": "Card Layout Engine",
        "category": "Tampilan & Desain Pesan",
        "description": "Modul pembangun struktur kartu modern interaktif, galeri media, teks berformat, dan pengirim pesan kartu resmi.",
        "key_features": [
            "build_v2_card: Pembuat kartu pesan modern dengan penempatan media dan footer rapi",
            "send_v2_message: Pengirim pesan kartu interaktif ke channel server",
            "send_v2_interaction: Pengirim respons interaksi kartu ke pengguna",
            "register_view: Pendaftaran persistent view untuk penanganan interaksi dinamis"
        ]
    }
}

WORKFLOW_GUIDES = [
    {
        "topic": "Setup Server & Dashboard Utama",
        "keywords": ["setup", "dashboard", "konfigurasi", "atur", "pengaturan", "panel"],
        "summary": "Gunakan perintah `/setup` (khusus Administrator) untuk membuka Master Setup Dashboard. Di dashboard ini kamu bisa mengatur: Welcome Channel & Pesan, Booster Channel & Pesan, Ticket Channel & Kategori, Log Channel Audit, dan Trigger Channel Anti-Spam Trap."
    },
    {
        "topic": "Konfigurasi Sumber Belajar AI Raka (/aiconfig & /ai learn)",
        "keywords": ["aiconfig", "ai learn", "belajar", "sumber belajar", "voice channel", "stage", "thread", "karakter"],
        "summary": "Gunakan `/aiconfig` untuk membuka Dashboard Interaktif Sumber Belajar AI. Kamu bisa memilih kanal teks biasa, teks di Voice Channel (Text-in-Voice), Stage Channel, atau Thread sebagai sumber pembelajaran karakter warga server. Kamu juga bisa memicu belajar instan via `/ai learn now` atau `/aimemori pelajari`."
    },
    {
        "topic": "Auto-Publish (Crosspost) Siaran Langsung (Live Streaming)",
        "keywords": ["publish", "crosspost", "live streaming", "youtube live", "tiktok live", "instagram live", "pengumuman", "announcement"],
        "summary": "Bot memiliki fitur Auto-Publish cerdas: Jika notifikasi siaran langsung (YouTube Live, TikTok Live, Instagram Live) dikirimkan ke Announcement Channel (News Channel), bot secara otomatis mempublikasikannya (Crosspost) agar siaran langsung tersebar ke seluruh server partner yang mengikuti channel tersebut."
    },
    {
        "topic": "Sistem Keamanan Terpadu 5-Lapis (Sentinel Security)",
        "keywords": ["keamanan", "trap", "honeypot", "phishing", "scam", "dhash", "gambar terlarang", "anti raid", "invite", "rogue webhook"],
        "summary": "Sistem Sentinel Defense aktif 24/7 otomatis: Honeypot Trap (/trap) memicu timeout 28 hari dan cross-purge pesan raid; Visual Hashing (dHash) mendeteksi gambar terlarang/scam; Phishing Neutralizer menghapus link palsu; Rogue Webhook Killer menghancurkan webhook bocor; dan Filter Kata Kasar human-centric menghapus pesan tanpa auto-timeout."
    },
    {
        "topic": "Social Media Real-Time Monitor (YouTube & TikTok)",
        "keywords": ["social", "checker", "tiktok", "youtube", "yt", "tt", "feed", "cek live", "mongo", "notif video"],
        "summary": "Panduan pemantauan media sosial real-time terintegrasi MongoDB: YouTube Monitor (/yt add, /yt remove, /yt list, /yt check), TikTok Monitor (/tt add, /tt remove, /tt list, /tt check), dan Hub Kontrol (/checker check, /checker interval, /checker cache)."
    },
    {
        "topic": "Salin ID Role Server Tanpa Tag (Anti-Ping)",
        "keywords": ["role id", "id role", "getroleid", "roleid", "salin id", "ambil id role", "dropdown role", "tanpa tag"],
        "summary": "Gunakan perintah `/getroleid` (atau `!idrole`, `!roleid`) untuk membuka menu dropdown Discord Role Select. Pilih salah satu role server untuk melihat detailnya dan menyalin ID role secara langsung tanpa tag/mention."
    },
    {
        "topic": "Setup Pesan Sambutan (Welcome Message & Banner)",
        "keywords": ["welcome", "sambutan", "member baru", "banner welcome", "kartu welcome", "selamat datang"],
        "summary": "1. Jalankan `/setup` -> Pilih 'Pengaturan Dasar' -> Klik tombol 'Welcome Channel'.\n2. Atur teks dan banner. Jika banner dikosongkan, bot otomatis membuatkan Kartu Sertifikat Resmi Anggota 1050x660 PNG berisi foto profil member dan stempel emas secara otomatis!"
    },
    {
        "topic": "Setup Sistem Tiket Dukungan",
        "keywords": ["tiket", "ticket", "buka tiket", "tutup tiket", "modmail", "support"],
        "summary": "1. Jalankan `/setup` -> Pilih 'Tiket Support'.\n2. Atur kanal pengiriman panel tiket dan kategori tiket baru.\n3. Tiket yang dibuka oleh member bersifat privat dan hanya bisa ditutup secara aman menggunakan tombol '[ 🔒 Tutup Tiket ]' dengan countdown 5 detik."
    },
    {
        "topic": "Setup Panel Pemilihan Role (Self-Role)",
        "keywords": ["panel role", "panelrole", "ambil role", "reaction role", "self role"],
        "summary": "1. Jalankan `/panelrole` untuk membuka Studio Panel Role.\n2. Klik 'Buat Panel Baru' untuk menentukan kanal target, aturan seleksi (Ketat/Bebas), gaya tampilan (Dropdown/Tombol), serta teks judul & petunjuk.\n3. Panel bisa diedit kapan saja langsung dari studio `/panelrole`."
    },
    {
        "topic": "Setup Voice Channel Sementara (Join-to-Create)",
        "keywords": ["temp voice", "voice sementara", "join to create", "kamar suara", "vc", "vcadmin"],
        "summary": "1. Admin menyiapkan kanal pemicu: `/vcadmin settrigger channel:<voice_channel>` dan kategori tujuan: `/vcadmin setcat category:<category>`.\n2. Saat member masuk, bot otomatis membuatkan ruangan suara privat baru.\n3. Pemilik ruangan bisa mengelola via `/vc lock`, `/vc unlock`, `/vc name`, `/vc limit`, dll."
    },
    {
        "topic": "Sistem Leveling & Kartu Anggota Resmi",
        "keywords": ["rank", "level", "leveling", "leaderboard", "kartu member", "lisensi", "exp"],
        "summary": "1. Member mengumpulkan EXP dari teks dan voice channel.\n2. Gunakan `/rank` atau `!rank` untuk menampilkan Kartu Sertifikat Resmi Anggota (1050x660 PNG) mewah berlisensi emas.\n3. Gunakan `/leaderboard` atau `!top` untuk melihat peringkat teratas di server."
    },
    {
        "topic": "Pembersihan Chat DM Pribadi dengan Bot",
        "keywords": ["clear dm", "cleardm", "hapus dm", "reset dm", "bersihkan dm"],
        "summary": "Di ruang obrolan DM pribadi dengan bot, kirim pesan `!clear` atau `!cleardm`. Bot akan secara otomatis menghapus pesan miliknya sendiri di kanal DM tersebut dan mereset riwayat memori percakapan AI."
    }
]

def scan_all_codebase():
    target_files = ["main.py"] + sorted(glob.glob("cogs/*.py")) + sorted(glob.glob("cogs/**/*_modules/**/*.py", recursive=True))
    modules_data = {}
    parsed_files = []

    for fpath in target_files:
        normalized_path = os.path.normpath(fpath)
        relative_path = os.path.relpath(normalized_path, "cogs") if normalized_path.startswith(os.path.normpath("cogs") + os.sep) else normalized_path
        module_folder = next((part for part in relative_path.split(os.sep) if part.endswith("_modules")), None)
        base_name = f"{module_folder[:-8]}.py" if module_folder else os.path.basename(fpath)
        if not os.path.exists(fpath):
            continue

        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()

        try:
            tree = ast.parse(content)
        except Exception:
            continue

        parsed_files.append((fpath, base_name, tree))

    group_specs = {}
    group_fallbacks = {}
    for _, module_name, tree in parsed_files:
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                if dec.func.attr not in ("group", "hybrid_group") or not isinstance(dec.func.value, ast.Name):
                    continue
                parent = dec.func.value.id
                group_name = next(
                    (kw.value.value for kw in dec.keywords if kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)),
                    node.name
                )
                fallback = next(
                    (kw.value.value for kw in dec.keywords if kw.arg == "fallback" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)),
                    None
                )
                if fallback:
                    group_fallbacks[(module_name, node.name)] = fallback
                if parent in ("commands", "app_commands", "bot"):
                    group_specs[(module_name, node.name)] = (None, group_name)
                else:
                    group_specs[(module_name, node.name)] = (parent, group_name)

    def resolve_group(module_name, group_name, seen=None):
        seen = seen or set()
        key = (module_name, group_name)
        if key in seen or key not in group_specs:
            return group_name
        seen.add(key)
        parent, name = group_specs[key]
        if not parent:
            return name
        return f"{resolve_group(module_name, parent, seen)} {name}"

    for fpath, base_name, tree in parsed_files:
        file_meta = MODULE_METADATA.get(base_name, {
            "name": base_name,
            "category": "Modul Sistem",
            "description": f"Modul fungsional {base_name}",
            "key_features": []
        })

        commands_list = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cmd_type = None
                cmd_name = node.name
                parent_group = None
                aliases = []
                permissions = []
                params = []
                doc = ast.get_docstring(node) or ""

                for dec in node.decorator_list:
                    dec_str = ast.unparse(dec)
                    if "commands.hybrid_command" in dec_str:
                        cmd_type = "Hybrid (/ & !)"
                    elif "app_commands.command" in dec_str:
                        cmd_type = "Slash (/)"
                    elif "commands.command" in dec_str:
                        cmd_type = "Prefix (!)"
                    elif "commands.hybrid_group" in dec_str or "commands.group" in dec_str:
                        cmd_type = "Command Group"
                    else:
                        group_match = re.search(r'([a-zA-Z0-9_]+)\.(?:hybrid_)?group', dec_str)
                        if group_match:
                            grp_candidate = group_match.group(1)
                            if grp_candidate not in ["commands", "app_commands"]:
                                cmd_type = "Command Group"
                                parent_group = resolve_group(base_name, grp_candidate)
                        subgroup_match = re.search(r'([a-zA-Z0-9_]+)\.command', dec_str)
                        if not cmd_type and subgroup_match:
                            grp_candidate = subgroup_match.group(1)
                            if grp_candidate not in ["commands", "app_commands"]:
                                parent_group = resolve_group(base_name, grp_candidate)
                                cmd_type = f"Subcommand ({parent_group})"

                    name_match = re.search(r'name=["\'](.*?)["\']', dec_str)
                    if name_match:
                        cmd_name = name_match.group(1)

                    desc_match = re.search(r'description=["\'](.*?)["\']', dec_str)
                    if desc_match and not doc:
                        doc = desc_match.group(1)

                    alias_match = re.search(r'aliases=\[(.*?)\]', dec_str)
                    if alias_match:
                        raw_aliases = alias_match.group(1)
                        aliases = [a.strip().strip("'\"") for a in raw_aliases.split(",") if a.strip()]

                    if "has_permissions" in dec_str or "default_permissions" in dec_str or "is_owner" in dec_str:
                        perm_match = re.search(r'\((.*?)\)', dec_str)
                        if perm_match:
                            permissions.append(perm_match.group(1).replace("=True", ""))

                if cmd_type:
                    for arg in node.args.args:
                        if arg.arg not in ["self", "ctx", "interaction"]:
                            params.append(arg.arg)

                    display_name = f"{parent_group} {cmd_name}" if parent_group else cmd_name
                    commands_list.append({
                        "name": display_name,
                        "raw_name": cmd_name,
                        "parent_group": parent_group,
                        "aliases": aliases,
                        "type": cmd_type,
                        "parameters": params,
                        "permissions": permissions,
                        "description": doc.strip().split("\n")[0] if doc else "Tidak ada deskripsi"
                    })
                    fallback = group_fallbacks.get((base_name, node.name))
                    if cmd_type == "Command Group" and fallback:
                        group_name = resolve_group(base_name, node.name)
                        commands_list.append({
                            "name": f"{group_name} {fallback}",
                            "raw_name": fallback,
                            "parent_group": group_name,
                            "aliases": [],
                            "type": f"Subcommand ({group_name})",
                            "parameters": [],
                            "permissions": [],
                            "description": doc.strip().split("\n")[0] if doc else "Bantuan command group"
                        })

        module_data = modules_data.setdefault(base_name, {
            "metadata": file_meta,
            "commands_count": 0,
            "commands": []
        })
        module_data["commands"].extend(commands_list)
        module_data["commands_count"] = len(module_data["commands"])

    full_memory = {
        "bot_name": "Bot Discord",
        "description": "Multi-purpose Discord Bot untuk Moderasi, Keamanan Server, Leveling, Tiket Bantuan, Voice Sementara, Asisten AI, Catatan Keuangan, dan Party Minigames.",
        "modules": modules_data,
        "workflow_guides": WORKFLOW_GUIDES
    }

    os.makedirs(os.path.dirname(MEMORY_FILE_PATH), exist_ok=True)
    with open(MEMORY_FILE_PATH, "w", encoding="utf-8") as f:
        json.dump(full_memory, f, indent=2, ensure_ascii=False)

    return full_memory

def load_bot_memory():
    if os.path.exists(MEMORY_FILE_PATH):
        try:
            with open(MEMORY_FILE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return scan_all_codebase()

def find_relevant_knowledge(query: str, max_chars: int = 2400) -> str:
    memory = load_bot_memory()
    q_lower = query.lower()
    q_tokens = set(re.findall(r'[a-zA-Z0-9]+', q_lower))

    matched_guides = []
    for guide in memory.get("workflow_guides", []):
        for kw in guide.get("keywords", []):
            if kw in q_lower or any(k in q_tokens for k in kw.split()):
                matched_guides.append(f"📌 PANDUAN {guide['topic'].upper()}:\n{guide['summary']}")
                break

    matched_commands = []
    for mod_file, mod_info in memory.get("modules", {}).items():
        for cmd in mod_info.get("commands", []):
            cmd_name = cmd.get("name", "").lower()
            raw_name = cmd.get("raw_name", "").lower()
            aliases = [a.lower() for a in cmd.get("aliases", [])]
            cmd_tokens = set(re.findall(r'[a-zA-Z0-9]+', cmd_name))
            desc_tokens = set(re.findall(r'[a-zA-Z0-9]+', cmd.get("description", "").lower()))

            score = 0
            if cmd_name == q_lower or cmd_name in q_lower:
                score += 15
            if raw_name == q_lower or raw_name in q_lower:
                score += 12
            if any(a == q_lower or a in q_lower for a in aliases):
                score += 10

            common_cmd_tokens = {t for t in cmd_tokens if len(t) > 2}.intersection(q_tokens)
            if common_cmd_tokens:
                score += len(common_cmd_tokens) * 6

            common_desc = {t for t in desc_tokens if len(t) > 2}.intersection(q_tokens) - {"dan", "yang", "untuk", "dari", "ini", "itu", "atau", "bisa", "ada"}
            if common_desc:
                score += len(common_desc) * 3

            if score > 0:
                perm_str = f" [Izin: {', '.join(cmd['permissions'])}]" if cmd.get('permissions') else ""
                param_str = f" <{'> <'.join(cmd['parameters'])}>" if cmd.get('parameters') else ""
                matched_commands.append((score, f"• `{cmd['type']}` {cmd['name']}{param_str}{perm_str}: {cmd['description']}"))

    matched_commands.sort(key=lambda x: x[0], reverse=True)

    matched_modules = []
    if not matched_commands and not matched_guides:
        for mod_file, mod_info in memory.get("modules", {}).items():
            meta = mod_info.get("metadata", {})
            name_lower = meta.get("name", "").lower()
            desc_lower = meta.get("description", "").lower()
            cat_lower = meta.get("category", "").lower()
            if any(w in q_lower for w in name_lower.split() + cat_lower.split() if len(w) > 3):
                sample_cmds = [c['name'] for c in mod_info.get("commands", [])[:6]]
                matched_modules.append(f"📦 MODUL {meta.get('name')}: {meta.get('description')}\nPerintah: {', '.join(sample_cmds)}")

    context_parts = []
    if matched_guides:
        context_parts.extend(matched_guides[:2])
    if matched_commands:
        context_parts.append("⚙️ PERINTAH TERKAIT:\n" + "\n".join([item[1] for item in matched_commands[:8]]))
    if matched_modules:
        context_parts.append("\n".join(matched_modules[:2]))

    full_context = "\n\n".join(context_parts)
    if len(full_context) > max_chars:
        full_context = full_context[:max_chars] + "..."
    return full_context

if __name__ == "__main__":
    mem = scan_all_codebase()
    total_cmds = sum(m.get("commands_count", 0) for m in mem.get("modules", {}).values())
    print(f"Pemindaian selesai! Berhasil mencatat {len(mem.get('modules', {}))} modul dan {total_cmds} perintah ke {MEMORY_FILE_PATH}")
