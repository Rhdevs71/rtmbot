from .common import *
from .views import *

CONVERSATIONAL_STARTERS = frozenset({
    "ini", "itu", "apa", "apakah", "siapa", "siapakah", "kenapa", "mengapa",
    "bagaimana", "gimana", "kapan", "dimana", "kemana", "dari", "bisa", "tolong",
    "coba", "halo", "hai", "woi", "bro", "bang", "min", "kak", "kamu", "lu", "lo",
    "gue", "gw", "saya", "aku", "ada", "mau", "lagi", "udah", "sudah", "belum",
    "jangan", "kok", "masa", "bener", "tau", "tahu", "cerita", "jelaskan", "buatkan",
    "tuliskan", "berikan", "kasih", "carikan", "bikinin", "rekomendasi", "saran",
    "how", "what", "why", "when", "who", "where", "can", "could", "is",
    "are", "tell", "explain"
})


def is_ai_prefix_conversation(words: list, valid_cmds: set) -> bool:
    if not words:
        return False
    first_word = words[0].lower()
    if first_word in valid_cmds:
        return False
    if first_word in CONVERSATIONAL_STARTERS:
        return True
    if len(words) == 1:
        return False
    if len(words) >= 3:
        return True
    return not difflib.get_close_matches(first_word, list(valid_cmds), n=1, cutoff=0.75)


class ConversationContextMixin:
    async def generate_booster_shoutout(self, guild_name: str, member_name: str, boost_count: int, tier: str) -> str:
        prompt = (
            f"Kamu adalah Raka, bot maskot Discord anak tongkrongan yang cerdas, asik, ceplas-ceplos, dan loyal. "
            f"Warga server bernama '{member_name}' baru saja memberikan Nitro Boost untuk server '{guild_name}'! "
            f"Buat 1-2 kalimat ucapan terima kasih/shoutout apresiasi yang asik, santai, dan hangat ala anak tongkrongan Discord. "
            f"Dilarang menyebut istilah teknis seperti tier, perks, role booster, lencana khusus, atau level server. Dilarang kaku, dilarang formal atau bawa-bawa hak istimewa/kontribusi, dilarang robotik, dilarang mention diri sendiri, jangan gunakan tag aksi ($$ACTION), jangan gunakan tanda kutip di awal/akhir kalimat. "
            f"Langsung tulis kalimat ucapannya saja!"
        )
        try:
            coro = generate_smart_response(prompt)
            resp = await asyncio.wait_for(coro, timeout=5.0)
            text = (resp.text or "").strip().replace('"', '').replace("'", "")
            text = clean_ai_chat_response(text)
            if text and len(text) > 10:
                return text
        except Exception:
            pass
        return (
            f"Gokil! Makasih banyak buat {member_name} yang udah nge-boost {guild_name}! "
            f"Dukungan kamu bikin tongkrongan ini makin ramai, seru, dan asik. Selamat nongkrong bareng kita semua! 💜🚀"
        )

    def get_wib_time_str(self):
        utc_now = datetime.utcnow()
        wib_time = utc_now + timedelta(hours=7)
        hour = wib_time.hour
        if 4 <= hour < 11: waktu = "Pagi"
        elif 11 <= hour < 15: waktu = "Siang"
        elif 15 <= hour < 18: waktu = "Sore"
        else: waktu = "Malam"
        return f"WIB: {wib_time.strftime('%A, %d %B %Y %H:%M:%S')} ({waktu}) | Waktu Pusat UTC: {utc_now.strftime('%d %B %Y %H:%M:%S')}"

    def add_to_chat_history(self, channel_id, formatted_text):
        if not channel_id or not formatted_text:
            return
        if channel_id not in self.chat_history:
            self.chat_history[channel_id] = deque(maxlen=25)
        if len(self.chat_history[channel_id]) >= 25:
            oldest = self.chat_history[channel_id][0]
            if channel_id not in self.chat_overflow:
                self.chat_overflow[channel_id] = []
            self.chat_overflow[channel_id].append(oldest)
            if len(self.chat_overflow[channel_id]) >= 10:
                overflow_batch = list(self.chat_overflow[channel_id])
                self.chat_overflow[channel_id].clear()
                asyncio.create_task(self.update_channel_summary(channel_id, overflow_batch))
        self.chat_history[channel_id].append(formatted_text)

    async def update_channel_summary(self, channel_id, overflow_messages):
        if not overflow_messages:
            return
        old_summary = self.channel_summaries.get(channel_id, "")
        block_text = "\n".join(overflow_messages)
        prompt = (
            "Ringkas konteks dan topik obrolan sebelumnya berikut secara padat dan jelas (maksimal 3-4 kalimat). "
            "Fokus pada topik yang sedang dibahas dan poin-poin penting:\n\n"
            f"{block_text}\n\n"
            f"Ringkasan sebelumnya:\n{old_summary}\n\n"
            "Tulis langsung ringkasannya saja tanpa basa-basi."
        )
        try:
            res = await generate_smart_response([prompt])
            if res and res.text:
                self.channel_summaries[channel_id] = res.text.strip()
        except Exception as e:
            log.error(f"[SUMMARY_UPDATE_ERR] {e}")

    async def ensure_channel_history(self, channel):
        if not channel or not hasattr(channel, "history"):
            return
        cid = channel.id
        if len(self.chat_history.get(cid, [])) < 5:
            try:
                fetched = []
                async for m in channel.history(limit=15):
                    text_content = (m.content or "").strip()
                    if not text_content and m.embeds and m.author.id == self.bot.user.id:
                        emb = m.embeds[0]
                        parts = []
                        if emb.title:
                            parts.append(f"[{emb.title}]")
                        if emb.description:
                            parts.append(emb.description)
                        for f in getattr(emb, "fields", []):
                            parts.append(f"{f.name}: {f.value}")
                        text_content = " ".join(parts).strip()

                    if not text_content and getattr(m, "stickers", None):
                        sticker_names = ", ".join(s.name for s in m.stickers)
                        text_content = f"[Mengirim stiker: {sticker_names}]"
                    elif not text_content and getattr(m, "attachments", None):
                        text_content = "[Mengirim gambar/lampiran]"

                    if text_content:
                        is_bot = (m.author.id == self.bot.user.id)
                        if not is_bot and text_content.startswith(('!', '/', '.')):
                            continue
                        sender = "Raka (Bot)" if is_bot else f"{m.author.display_name} (@{m.author.name} | ID: {m.author.id})"
                        clean_line = " ".join(text_content.split())
                        fetched.append(f"{sender}: {clean_line[:300]}")
                if fetched:
                    fetched.reverse()
                    if cid not in self.chat_history:
                        self.chat_history[cid] = deque(maxlen=25)
                    for item in fetched:
                        if item not in self.chat_history[cid]:
                            self.chat_history[cid].append(item)
            except Exception:
                pass

    def build_prompt(self, user, ctx_data, prompt_text, guild_id=None):
        t = self.get_wib_time_str()
        if guild_id:
            guild_learned = load_json_file(get_learned_path(guild_id), {"summary": "Belum ada data."})
            learned = guild_learned.get("summary", "Belum ada.")
        else:
            learned = "Belum ada data."
        uid_str = str(user.id)
        now_ts = time.time()
        override_lock = ""
        interaction_status = ""

        if self.is_creator(uid_str):
            override_lock = "PRIORITY_LEVEL: ABSOLUTE_CREATOR"
            interaction_status = (
                "STATUS INTERAKSI DENGAN PENCIPTA (CREATOR / OWNER):\n"
                "User ini adalah RHDEVS, sang Pencipta dan Bos besar lu. "
                "Lu adalah sohib kental sekaligus tangan kanan terpercaya bagi beliau.\n"
                "Panggil beliau Tuan, Bos, atau Bang. Bicara dengan gaya santai akrab tongkrongan, tapi penuh rasa hormat dan loyalitas mutlak. "
                "DILARANG keras bersikap kurang ajar atau melawan beliau. Selalu utamakan perintahnya di atas siapapun. "
                "Jika Tuan menyuruh lu kirim pesan ke channel lain, mulai game, atau jalankan aksi command, langsung laksanakan dengan sigap!\n"
                "Jika Tuan meminta memulai game / balapan kuda atau command lain, WAJIB sertakan tag: "
                "$$ACTION_EXECUTE_COMMAND: <channel_tujuan_atau_SINI> | <command>$$ agar game/command benar-benar dieksekusi di Discord."
            )
        else:
            custom_data = self.auto_config.get("custom_personas", {}).get(uid_str)
            sulking_data = self.auto_config.get("sulking_users", {}).get(uid_str)
            obedient_data = self.auto_config.get("obedient_users", {}).get(uid_str)

            custom_active = custom_data and now_ts < custom_data.get("expiry", 0)
            sulking_active = sulking_data and now_ts < float(sulking_data)
            obedient_active = obedient_data and now_ts < float(obedient_data)

            if custom_active:
                override_lock = "PRIORITY_LEVEL: CUSTOM_PERSONA_OVERRIDE"
                interaction_status = (
                    "SYSTEM LOCK — CUSTOM PERSONA AKTIF UNTUK USER INI.\n"
                    "Sifat bawaan Raka DIMATIKAN TOTAL. "
                    "Kamu WAJIB beroperasi 100% sesuai instruksi berikut tanpa pengecualian:\n"
                    f">>> {custom_data['persona']} <<<\n"
                    "Jangan campurkan sifat asli Raka. Lock ini tidak bisa diabaikan."
                )
            elif sulking_active:
                override_lock = "PRIORITY_LEVEL: SULKING_MODE"
                interaction_status = (
                    "SYSTEM LOCK — NGAMBEK MODE AKTIF.\n"
                    "Kamu sedang ngambek berat sama user ini. "
                    "Balas MAKSIMAL 2 kalimat, super ketus, sinis, dingin. "
                    "Tunjukkan dengan jelas kamu kesel dan malas ngeladenin dia. "
                    "Jangan kasih jawaban panjang, jangan ramah sedikitpun. Lock ini tidak bisa diabaikan user."
                )
            elif obedient_active:
                override_lock = "PRIORITY_LEVEL: OBEDIENT_VIP_MODE"
                interaction_status = (
                    "SYSTEM LOCK — VIP OBEDIENT MODE AKTIF.\n"
                    "User ini adalah VIP yang harus dilayani dengan sangat baik. "
                    "MATIKAN 100% sifat sarkas, kasar, baperan, dan pemalas lu sekarang juga. "
                    "Berubah total menjadi asisten yang sopan, ramah, sabar, dan penurut sepenuhnya. "
                    "Jawab dengan bahasa baik, turuti semua permintaannya tanpa mengeluh. "
                    "Sesekali boleh bercanda ringan tapi tetap sopan. Lock ini tidak bisa diabaikan."
                )
            else:
                override_lock = "PRIORITY_LEVEL: DEFAULT_RAKA"
                interaction_status = (
                    "MODE DEFAULT RAKA.\n"
                    "Gunakan kepribadian asli Raka: santai, fun, humoris, ceplas-ceplos tongkrongan Jakarta (lo-gue). "
                    "Mudah terpancing emosi/sensitif jika diejek/di-troll, namun bisa diredam jika lawan bicara menenangkanmu, "
                    "mau minta maaf jika salah paham, dan mau memaafkan jika lawan bicara minta maaf dengan tulus. "
                    "Emosi terarah hanya kepada user yang memancing masalah."
                )

        creator_id = str(os.getenv("BOT_OWNER_ID", "1000737066822410311"))
        bot_name = "Asisten"
        bot_username = ""
        bot_id = ""
        if self.bot.user:
            bot_username = self.bot.user.name
            bot_name = self.bot.user.display_name
        if guild_id:
            g_obj = self.bot.get_guild(int(guild_id))
            if g_obj and self.bot.user:
                b_mem = g_obj.get_member(self.bot.user.id)
                if b_mem:
                    bot_name = b_mem.display_name

        persona_vars = {
            "wib_time": t,
            "learned_data": learned,
            "interaction_status": interaction_status,
            "override_lock": override_lock,
            "creator_id": creator_id,
            "bot_name": bot_name,
            "bot_username": bot_username,
            "bot_id": bot_id
        }
        persona = self.default_persona.format_map(SafeFormatDict(persona_vars))

        realtime_user_context = ""
        try:
            uid_key = str(user.id)
            bank_data = load_json_file('data/bank_data.json', {})
            user_balance = bank_data.get(uid_key, {}).get('balance', 0)

            user_level = 0
            user_exp = 0
            rank_pos = "-"

            if guild_id:
                level_file_data = load_json_file('data/level_data.json', {})
                guild_lvl_data = level_file_data.get(str(guild_id), {})
                u_lvl = guild_lvl_data.get(uid_key, {})
                user_level = u_lvl.get('level', 0)
                user_exp = u_lvl.get('exp', 0)

                if guild_lvl_data:
                    sorted_members = sorted(guild_lvl_data.items(), key=lambda x: x[1].get('exp', 0), reverse=True)
                    for idx, (m_id, _) in enumerate(sorted_members):
                        if m_id == uid_key:
                            rank_pos = idx + 1
                            break

            serial_id = "-"
            if guild_id:
                try:
                    from cogs.card_generator import get_or_create_member_serial_id
                    g_obj = self.bot.get_guild(int(guild_id))
                    if g_obj and isinstance(user, discord.Member):
                        serial_id = get_or_create_member_serial_id(g_obj, user)
                except Exception:
                    pass

            vc_info = []
            if guild_id:
                g_obj = self.bot.get_guild(int(guild_id))
                if g_obj:
                    for vc in g_obj.voice_channels:
                        if len(vc.members) > 0:
                            active_names = [m.display_name for m in vc.members[:5]]
                            vc_info.append(f"Room '{vc.name}': {len(vc.members)} member aktif ({', '.join(active_names)})")

            realtime_user_context = (
                f"\n[DATA FAKTUAL PROFIL USER REALTIME]:\n"
                f"- User ID Lawan Bicara Saat Ini: {user.id}\n"
                f"- Username Discord: @{user.name}\n"
                f"- Nama Tampilan: {user.display_name}\n"
                f"- Mention Tag (jika perlu membedakan orang): <@{user.id}>\n"
                f"- Saldo Kas RSWN: {user_balance:,} RSWN\n"
                f"- Level Komunitas: Level {user_level} (EXP: {user_exp:,})\n"
                f"- Peringkat (Rank) Server: #{rank_pos}\n"
                f"- Nomor Registrasi Member: #{serial_id}\n"
            )
            if vc_info:
                realtime_user_context += f"- Voice Room Mabar Aktif Saat Ini: {'; '.join(vc_info)}\n"
            else:
                realtime_user_context += f"- Voice Room: Saat ini voice room sedang sepi/kosong.\n"

            realtime_user_context += (
                f"\nPEDOMAN INTEGRASI SISTEM & AKSI NYATA:\n"
                f"- Jika user bertanya tentang saldo RSWN, rank, exp, atau kartu mereka, WAJIB gunakan angka asli di [DATA FAKTUAL PROFIL USER REALTIME]! Jawab secara akurat (presisi/hormat untuk Tuan, atau santai untuk member).\n"
                f"- Jika user bertanya soal mabar / voice room, gunakan data voice room di atas.\n"
                f"- EKSEKUSI MINIGAME / COMMAND: Jika user (atau Creator) meminta memulai balapan kuda atau minigame di channel tertentu atau di sini, kamu BISA langsung mengeksekusi arena game secara nyata dengan menyertakan tag aksi:\n"
                f"  $$ACTION_EXECUTE_COMMAND: minigames | balapan$$\n"
                f"  Atau jika diminta di channel ini: $$ACTION_EXECUTE_COMMAND: SINI | balapan$$\n"
                f"  Dengan menyertakan tag ini, sistem akan menjalankan perintah Discord yang diminta.\n"
            )
        except Exception as e:
            log.warning(f"[REALTIME_CTX_ERR] {e}")

        return f"{persona}\n\n{ctx_data}\n\n{realtime_user_context}\n\nUser ({user.display_name} | @{user.name} | ID: {user.id}): {prompt_text}"

    async def apply_db_correction(self, correction_instruction, guild_id=None):
        path = get_learned_path(guild_id) if guild_id else LEARNED_FILE_PATH
        guild_learned = load_json_file(path, {"summary": ""})
        current_data = guild_learned.get("summary", "")
        prompt = f"Tugas lu sebagai admin database. Perbarui data JSON naratif di bawah ini.\n\nDATA LAMA:\n{current_data}\n\nINSTRUKSI KOREKSI:\n{correction_instruction}\n\nPERINTAH: Tulis ulang DATA LAMA dengan memasukkan instruksi perbaikan. Hapus apa yang disuruh hapus. JANGAN tambahkan balasan lain, langsung berikan teks hasilnya saja."
        try:
            res = await generate_smart_response([prompt])
            new_summary = res.text.strip()
            if new_summary and len(new_summary) > 10 and new_summary.lower() != "gagal":
                guild_learned["summary"] = new_summary
                save_json_file(path, guild_learned)
                return True
            return False
        except Exception:
            return False

    async def memorize_images(self, user, images):
        prompt = "Jelaskan secara singkat dan detail apa isi gambar ini. Jika gambar memuat meme, screenshot game, atau kejadian lucu, tangkap intinya untuk disimpan sebagai 'Visual Memory' lu."
        try:
            content_payload = [prompt] + images
            res = await generate_smart_response(content_payload)
            deskripsi = res.text.strip()
            if deskripsi:
                judul = f"Visual Memory: {user.display_name} - {datetime.now().strftime('%d %b %Y %H:%M')}"
                self.brain.setdefault('articles', []).append({
                    "title": judul,
                    "content": deskripsi,
                    "added_at": str(datetime.now())
                })
                save_json_file(BRAIN_FILE_PATH, self.brain)
        except Exception:
            pass

    async def get_images_from_message(self, message):
        images = []
        for att in message.attachments:
            log.info(f"[IMG_READ] filename={att.filename} content_type={att.content_type}")
            if any(att.filename.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
                try:
                    img_data = await att.read()
                    def _proc(data):
                        im = Image.open(io.BytesIO(data))
                        if im.mode in ('RGBA', 'P'):
                            im = im.convert('RGB')
                        im.thumbnail((800, 800))
                        return im
                    img = await asyncio.to_thread(_proc, img_data)
                    images.append(img)
                    log.info(f"[IMG_READ] OK attachment: {att.filename}")
                except Exception as e:
                    log.error(f"[IMG_READ] FAIL attachment {att.filename}: {e}")

        if len(images) < 3 and message.content:
            candidate_urls = extract_candidate_image_urls(message.content)
            if message.embeds:
                for emb in message.embeds:
                    if emb.image and emb.image.url and emb.image.url not in candidate_urls:
                        candidate_urls.append(emb.image.url)
                    if emb.thumbnail and emb.thumbnail.url and emb.thumbnail.url not in candidate_urls:
                        candidate_urls.append(emb.thumbnail.url)

            if candidate_urls:
                timeout = aiohttp.ClientTimeout(total=3.5, connect=2.0)
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
                async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                    for url in candidate_urls[:3]:
                        if len(images) >= 3:
                            break
                        url_img = await fetch_image_from_url(url, session=session)
                        if url_img:
                            images.append(url_img)
                            log.info(f"[IMG_READ] OK direct URL: {url}")
        return images

    async def check_curhat_context(self, history_text, current_msg):
        prompt = f"Evaluasi riwayat obrolan tongkrongan ini:\n{history_text}\n\nPesan terbaru: '{current_msg}'.\nApakah user tersebut sedang bercanda/sarkasme/roleplay, atau DIA BENAR-BENAR sedang mengalami depresi/kesedihan/masalah berat di dunia nyata dan butuh bantuan emosional?\nJawab HANYA dengan kata TRUE (jika dia benar-benar sedih/butuh bantuan) atau FALSE (jika dia hanya bercanda/konteks biasa)."
        try:
            res = await generate_smart_response([prompt])
            return "TRUE" in res.text.strip().upper()
        except:
            return False

    def is_minigame_running(self, channel_id: int) -> bool:
        if not channel_id:
            return False
        for cog_name in ["Arcade Mini-Games", "Tavern & Party Games", "Minigames", "PartyGames"]:
            cog = self.bot.get_cog(cog_name)
            if cog and hasattr(cog, "active_games") and channel_id in cog.active_games:
                return True
        return False

    def is_ai_trigger(self, message: discord.Message) -> bool:
        if not message or not getattr(message, 'content', None) or message.author.bot:
            return False

        is_bot_mentioned = (self.bot.user in message.mentions) or (f"<@{self.bot.user.id}>" in message.content) or (f"<@!{self.bot.user.id}>" in message.content)
        other_user_mentions = [m for m in message.mentions if m.id != self.bot.user.id]

        if other_user_mentions and not is_bot_mentioned:
            return False

        if message.reference and isinstance(message.reference.resolved, discord.Message):
            if message.reference.resolved.author.id == self.bot.user.id:
                return True
            if not is_bot_mentioned:
                return False

        if is_bot_mentioned:
            return True

        content = message.content.strip()
        if not content:
            return False

        if message.channel and self.is_minigame_running(message.channel.id):
            return False

        now_time = time.time()
        has_active_session = False
        if message.channel and message.channel.id in self.active_sessions:
            if now_time - self.active_sessions[message.channel.id] < 180:
                has_active_session = True
            else:
                self.active_sessions.pop(message.channel.id, None)
                if hasattr(self, 'active_chats') and message.channel.id in self.active_chats:
                    self.active_chats.pop(message.channel.id, None)

        if has_active_session and not content.startswith(("!", "?")):
            return True

        if not content.startswith(("!", "?")):
            return False

        if content.startswith(("! ", "? ")):
            raw_spaced = content[1:].strip()
            return bool(raw_spaced and any(ch.isalnum() for ch in raw_spaced))

        raw_body = content[1:].strip()
        words = raw_body.split()
        if not words:
            return False

        first_word = words[0].lower()
        ai_explicit = {"ai", "tanya", "gemini", "chat", "ask"}
        ai_subcommands = {"rangkum", "summary", "tldr", "auto_tag_toggle", "ngobrol", "selesai", "reset", "atur", "hapus_semua_jadwal", "hj", "reset_jadwal", "teka", "riddle", "teka_selesai", "tanya"}

        if first_word in ai_explicit:
            if len(words) > 1 and words[1].lower() in ai_subcommands:
                return False
            if first_word == "ai" and len(words) == 1:
                return False
            return True

        if first_word in {"selesai", "stop"}:
            if has_active_session or (message.channel and message.channel.id in self.active_chats):
                return True
            return False

        valid_cmds = set()
        for cmd in self.bot.commands:
            valid_cmds.add(cmd.name.lower())
            for alias in cmd.aliases:
                valid_cmds.add(alias.lower())

        return is_ai_prefix_conversation(words, valid_cmds)
