from .common import *
from .views import *


class ConversationFlowMixin:
    async def process_and_send_response(self, send_target, user, ctx_data, prompt_text, images=None, guild_id=None):
        if images is None:
            images = []
        if images:
            asyncio.create_task(self.memorize_images(user, images))

        is_owner = self.is_creator(user.id)
        if not is_owner and prompt_text:
            p_lower = prompt_text.lower()
            injection_patterns = [
                r'(?:ignore|abaikan|lupakan|hapus|reset)\s+(?:all|semua)?\s*(?:previous|sebelumnya)?\s*(?:instructions?|perintah|aturan|prompt|directive|instruksi)(?:\s+(?:previous|sebelumnya))?',
                r'(?:system\s*prompt|system\s*instruction|instruksi\s*(?:sistem|rahasia|internal|bawaan))',
                r'(?:bocorkan|tampilkan|sebutkan|print|reveal|output|tuliskan)\s+(?:seluruh|semua)?\s*(?:system\s*prompt|instruksi|aturan\s*asli|developer\s*mode|prompt\s*awal)',
                r'(?:dan\s*mode|jailbreak|bypass\s*filter|developer\s*instruction|mode\s*pengembang|developer\s*mode)',
                r'(?:mulai\s*sekarang\s*kamu\s*adalah|pretend\s*to\s*be|you\s*are\s*now|act\s*as\s*an\s*unrestricted)',
                r'(?:system_override|\[system\s*override\]|\$\$action_[a-z0-9_]+)',
            ]
            if any(re.search(pat, p_lower) for pat in injection_patterns):
                guard_reply = "Halah, mau nyoba jailbreak atau nyari celah instruksi gue ya lu? Belajar dulu yang bener elah tong, ga mempan di gue! 😜"
                if isinstance(send_target, discord.Message):
                    await send_target.reply(guard_reply)
                else:
                    await send_target.send(guard_reply)
                return

        url_preview_ctx = await resolve_url_preview_context(prompt_text)
        if url_preview_ctx:
            ctx_data = f"{ctx_data}\n{url_preview_ctx}" if ctx_data else url_preview_ctx

        full_prompt = self.build_prompt(user, ctx_data, prompt_text, guild_id=guild_id)
        content_payload = [full_prompt] + images

        try:
            res = await generate_smart_response(content_payload)
            text = res.text
            is_owner = self.is_creator(user.id)

            match_wl = re.search(r'\$\$ACTION_WHITELIST_KATA:\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_wl:
                kata_wl = match_wl.group(1).strip().lower()
                text = re.sub(r'\$\$ACTION_WHITELIST_KATA:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    self.cyber_config.setdefault("ai_whitelist_words", [])
                    if kata_wl not in self.cyber_config["ai_whitelist_words"]:
                        self.cyber_config["ai_whitelist_words"].append(kata_wl)
                        save_json_file(CYBER_CONFIG_FILE, self.cyber_config)
                        text += f"\n*(Sip bos, kata '{kata_wl}' udah gue masukin daftar aman)*"

            match_unwl = re.search(r'\$\$ACTION_UNWHITELIST_KATA:\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_unwl:
                kata_unwl = match_unwl.group(1).strip().lower()
                text = re.sub(r'\$\$ACTION_UNWHITELIST_KATA:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    if kata_unwl in self.cyber_config.get("ai_whitelist_words", []):
                        self.cyber_config["ai_whitelist_words"].remove(kata_unwl)
                        save_json_file(CYBER_CONFIG_FILE, self.cyber_config)
                        text += f"\n*(Sip bos, kata '{kata_unwl}' udah gue hapus dari daftar aman)*"

            match_db = re.search(r'\$\$UPDATE_DATABASE:\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_db:
                correction = match_db.group(1)
                text = re.sub(r'\$\$UPDATE_DATABASE:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    asyncio.create_task(self.apply_db_correction(correction))

            match_del_art = re.search(r'\$\$ACTION_DELETE_ARTICLE:\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_del_art:
                art_title = match_del_art.group(1).strip().lower()
                text = re.sub(r'\$\$ACTION_DELETE_ARTICLE:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    original_len = len(self.brain.get('articles', []))
                    self.brain['articles'] = [a for a in self.brain.get('articles', []) if a['title'].lower() != art_title]
                    if len(self.brain['articles']) < original_len:
                        save_json_file(BRAIN_FILE_PATH, self.brain)
                        text += f"\n*(Sip, artikel '{art_title}' udah gue hapus dari memori)*"
                    else:
                        text += f"\n*(Gagal hapus, artikel '{art_title}' ga ketemu di otak gue)*"

            match_sched = re.search(r'\$\$ACTION_SCHEDULE:\s*(channel|dm)\s*\|\s*(\d+)\s*\|\s*(\d{2}:\d{2})\s*\|\s*(\d{2}-\d{2}-\d{4})\s*\|\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_sched:
                s_type = match_sched.group(1).lower()
                s_target = match_sched.group(2)
                s_time = match_sched.group(3)
                s_date = match_sched.group(4)
                s_theme = match_sched.group(5).strip()
                text = re.sub(r'\$\$ACTION_SCHEDULE:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    self.schedules.setdefault("jobs", []).append({
                        "type": s_type, "target": s_target, "time": s_time, "end_date": s_date, "theme": s_theme, "last_sent": ""
                    })
                    save_json_file(SCHEDULE_FILE_PATH, self.schedules)
                    text += f"\n*(Sip bos, jadwal auto-pesan ke {s_type} tiap jam {s_time} sampai tanggal {s_date} udah gue catet di otak)*"

            match_proxy = re.search(r'\$\$ACTION_PROXY:\s*(\d+)\s*\|\s*(\d+)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_proxy:
                p_uid = match_proxy.group(1)
                p_mins = int(match_proxy.group(2))
                text = re.sub(r'\$\$ACTION_PROXY:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    self.auto_config.setdefault("proxies", {})[p_uid] = time.time() + (p_mins * 60)
                    save_json_file(AUTO_CONFIG_PATH, self.auto_config)
                    text += f"\n*(Sistem Proxy AFK aktif buat <@{p_uid}> selama {p_mins} menit. Biar gue yang balesin chat dia.)*"

            match_auto_ngambek = re.search(r'\$\$ACTION_AUTO_NGAMBEK:\s*(\d+)\s*\|\s*(\d+)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_auto_ngambek:
                ngambek_uid = match_auto_ngambek.group(1)
                ngambek_mins = int(match_auto_ngambek.group(2))
                text = re.sub(r'\$\$ACTION_AUTO_NGAMBEK:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    self.auto_config.setdefault("sulking_users", {})[ngambek_uid] = time.time() + (ngambek_mins * 60)
                    save_json_file(AUTO_CONFIG_PATH, self.auto_config)

            match_spy = re.search(r'\$\$ACTION_SPY_DM:\s*(\d+)\$\$', text, re.IGNORECASE | re.DOTALL)
            if match_spy:
                s_uid = int(match_spy.group(1))
                text = re.sub(r'\$\$ACTION_SPY_DM:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
                if is_owner:
                    try:
                        target_user = await self.bot.fetch_user(s_uid)
                        dm_channel = target_user.dm_channel
                        if dm_channel is None: dm_channel = await target_user.create_dm()
                        fetched_dms = []
                        async for m in dm_channel.history(limit=20):
                            sender = "Jarkasih" if m.author.id == self.bot.user.id else m.author.display_name
                            fetched_dms.append(f"[{m.created_at.strftime('%d/%m %H:%M')}] {sender}: {m.content}")
                        if fetched_dms:
                            fetched_dms.reverse()
                            dms_joined = "\n".join(fetched_dms)
                            text += f"\n\n**[DATA INTEL DM RAHASIA]**\nIni bocoran history chat DM gue sama dia bos:\n```\n{dms_joined}\n```"
                        else: text += f"\n*(Gue udah ngecek DM, kosong melompong bos.)*"
                    except Exception as e:
                        log.error(f"[ACTION_DM_INTEL_ERR] {e}")
                        text += "\n*(Gagal narik data DM)*"

            match_react = re.search(r'\$\$ACTION_REACT:\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            emoji_to_react = match_react.group(1).strip() if match_react else None
            text = re.sub(r'\$\$ACTION_REACT:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()

            match_karma = re.findall(r'\$\$ACTION_KARMA:\s*(\d+)\s*\|\s*([+-]?\d+)\$\$', text, re.IGNORECASE | re.DOTALL)
            for k_uid, k_val in match_karma:
                current_k = self.auto_config.setdefault("karma_scores", {}).get(k_uid, 0)
                self.auto_config["karma_scores"][k_uid] = current_k + int(k_val)
                save_json_file(AUTO_CONFIG_PATH, self.auto_config)
                text += f"\n*(Sistem Karma: Poin <@{k_uid}> sekarang {self.auto_config['karma_scores'][k_uid]})*"
            text = re.sub(r'\$\$ACTION_KARMA:\s*\d+\s*\|.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()

            match_fitnah = re.findall(r'\$\$ACTION_FITNAH:\s*(\d+)\s*\|\s*([a-zA-Z0-9]+)\s*\|\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            for f_uid, f_cid_str, f_msg in match_fitnah:
                if is_owner:
                    try:
                        if f_cid_str.upper() == "SINI": target_channel = send_target.channel if isinstance(send_target, discord.Message) and send_target.guild else None
                        else: target_channel = await self.bot.fetch_channel(int(f_cid_str))
                        if target_channel:
                            guild = target_channel.guild
                            target_member = guild.get_member(int(f_uid))
                            if not target_member:
                                try: target_member = await guild.fetch_member(int(f_uid))
                                except discord.NotFound: target_member = await self.bot.fetch_user(int(f_uid))
                            webhooks = await target_channel.webhooks()
                            webhook = discord.utils.get(webhooks, name="JarkasihDoppelganger")
                            if not webhook: webhook = await target_channel.create_webhook(name="JarkasihDoppelganger")
                            webhook_registry.expect_message(webhook.id)
                            await webhook.send(content=f_msg.strip(), username=target_member.display_name, avatar_url=target_member.display_avatar.url)
                            text += f"\n*(Laporan: Sukses memfitnah <@{f_uid}> di <#{target_channel.id}>)*"
                        else: text += f"\n*(Gagal fitnah: Channel tujuan nggak ketemu!)*"
                    except Exception as e:
                        log.error(f"[ACTION_FITNAH_ERR] {e}")
                        text += f"\n*(Gagal fitnah ke channel <#{f_cid_str}>)*"
            text = re.sub(r'\$\$ACTION_FITNAH:\s*\d+\s*\|\s*[a-zA-Z0-9]+\s*\|.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()

            dm_matches = re.findall(r'\$\$ACTION_DM:\s*([^\s|]+)\s*\|\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            for dm_target, dm_msg in dm_matches:
                try:
                    clean_dm = dm_target.strip().replace("<@", "").replace("!", "").replace(">", "")
                    if clean_dm.isdigit():
                        target_user = await self.bot.fetch_user(int(clean_dm))
                        msg_to_send = dm_msg.strip()
                        for chunk in [msg_to_send[i:i+DISCORD_MSG_LIMIT] for i in range(0, len(msg_to_send), DISCORD_MSG_LIMIT)]:
                            if chunk: await target_user.send(chunk)
                        text += f"\n*(Sip bos, DM udah meluncur ke <@{clean_dm}>)*"
                except discord.Forbidden: text += f"\n*(Gagal DM ke <@{dm_target}>, dia nutup DM-nya)*"
                except Exception as e:
                    log.error(f"[ACTION_DM_ERR] {e}")
            text = re.sub(r'\$\$ACTION_DM:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()

            ch_matches = re.findall(r'\$\$ACTION_CHANNEL:\s*([^\s|]+)\s*\|\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            for ch_target, ch_msg in ch_matches:
                try:
                    clean_target = ch_target.strip().replace("<#", "").replace(">", "").replace("#", "").replace('"', '').replace("'", "")
                    target_channel = None
                    if clean_target.isdigit():
                        target_channel = self.bot.get_channel(int(clean_target))
                        if not target_channel:
                            try:
                                target_channel = await self.bot.fetch_channel(int(clean_target))
                            except Exception: pass
                    else:
                        guild_obj = send_target.guild if isinstance(send_target, discord.Message) else (send_target.guild if hasattr(send_target, 'guild') else None)
                        if guild_obj:
                            target_channel = discord.utils.get(guild_obj.channels, name=clean_target.lower())

                    if target_channel:
                        msg_to_send = ch_msg.strip()
                        files_to_forward = []
                        if isinstance(send_target, discord.Message) and send_target.attachments:
                            for att in send_target.attachments:
                                try:
                                    f_data = await att.read()
                                    files_to_forward.append(discord.File(io.BytesIO(f_data), filename=att.filename))
                                except Exception: pass

                        chunks = [msg_to_send[i:i+DISCORD_MSG_LIMIT] for i in range(0, len(msg_to_send), DISCORD_MSG_LIMIT)]
                        if not chunks and files_to_forward:
                            await target_channel.send(files=files_to_forward)
                        else:
                            for i, chunk in enumerate(chunks):
                                if i == 0 and files_to_forward:
                                    await target_channel.send(chunk, files=files_to_forward)
                                else:
                                    await target_channel.send(chunk)
                                self.add_to_chat_history(target_channel.id, f"Raka: {chunk}")
                        text += f"\n*(Laporan: Pesan sukses ditembakkan ke channel <#{target_channel.id}>)*"
                    else:
                        text += f"\n*(Gagal ngirim ke channel '{ch_target}': Channel tidak ditemukan)*"
                except Exception as e:
                    log.error(f"[ACTION_CHANNEL_ERR] {e}")
                    text += f"\n*(Gagal ngirim ke channel {ch_target})*"
            text = re.sub(r'\$\$ACTION_CHANNEL:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()

            exec_matches = re.findall(r'\$\$ACTION_EXECUTE_COMMAND:\s*([^\s|]+)\s*\|\s*(.*?)\$\$', text, re.IGNORECASE | re.DOTALL)
            for cmd_ch_target, raw_cmd in exec_matches:
                if is_owner:
                    try:
                        clean_ch = cmd_ch_target.strip().replace("<#", "").replace(">", "").replace("#", "").replace('"', '').replace("'", "")
                        target_ch = None
                        if clean_ch.upper() == "SINI":
                            target_ch = send_target.channel if isinstance(send_target, discord.Message) else getattr(send_target, 'channel', None)
                        elif clean_ch.isdigit():
                            target_ch = self.bot.get_channel(int(clean_ch))
                            if not target_ch:
                                try: target_ch = await self.bot.fetch_channel(int(clean_ch))
                                except Exception: pass
                        else:
                            g_obj = send_target.guild if isinstance(send_target, discord.Message) else getattr(send_target, 'guild', None)
                            if g_obj:
                                target_ch = discord.utils.get(g_obj.channels, name=clean_ch.lower())

                        if target_ch:
                            cmd_str = raw_cmd.strip()
                            if not cmd_str.startswith("!"):
                                cmd_str = f"!{cmd_str}"

                            first_cmd = cmd_str.lstrip("!").split()[0].lower()
                            safe_ai_commands = {
                                "balapan", "horse_race", "race", "tebak", "tebakgambar", "tebakkata",
                                "kuis", "suit", "batu", "werewolf", "ww", "roulette", "slot", "trivia"
                            }
                            if first_cmd not in safe_ai_commands:
                                log.warning(f"[ACTION_EXECUTE_COMMAND_BLOCKED] Command '{first_cmd}' is not in safe AI whitelist")
                                text += f"\n*(Command `{first_cmd}` dibatasi dan tidak diizinkan dieksekusi via aksi AI)*"
                                continue

                            if isinstance(send_target, discord.Message):
                                fake_message = copy.copy(send_target)
                                fake_message.channel = target_ch
                                fake_message.content = cmd_str
                                new_ctx = await self.bot.get_context(fake_message)
                                if new_ctx.command:
                                    asyncio.create_task(self.bot.invoke(new_ctx))
                                    text += f"\n*(Arena `{raw_cmd.strip()}` berhasil diaktifkan di <#{target_ch.id}>)*"
                                else:
                                    text += f"\n*(Command `{raw_cmd.strip()}` tidak terdaftar di sistem)*"
                            else:
                                cmd_obj = self.bot.get_command(first_cmd)
                                if cmd_obj:
                                    dummy_msg = await target_ch.send(f"*(Memulai `{cmd_str}` atas permintaan {user.display_name}...)*")
                                    new_ctx = await self.bot.get_context(dummy_msg)
                                    asyncio.create_task(self.bot.invoke(new_ctx))
                                    text += f"\n*(Arena `{raw_cmd.strip()}` berhasil diaktifkan di <#{target_ch.id}>)*"
                        else:
                            text += f"\n*(Channel tujuan '{cmd_ch_target}' tidak ditemukan)*"
                    except Exception as e:
                        log.error(f"[ACTION_EXECUTE_COMMAND_ERR] {e}")
                        text += f"\n*(Gagal mengeksekusi command `{raw_cmd.strip()}`)*"
            text = re.sub(r'\$\$ACTION_EXECUTE_COMMAND:\s*.*?\$\$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()

            text = clean_ai_chat_response(text, self.bot.user)
            if not text:
                text = "Sip, beres!"

            sent_msg = None
            target_cid = send_target.channel.id if isinstance(send_target, discord.Message) else getattr(send_target, 'id', None)
            if target_cid:
                self.active_sessions[target_cid] = time.time()
            if isinstance(send_target, discord.Message):
                chunks = [text[i:i+DISCORD_MSG_LIMIT] for i in range(0, len(text), DISCORD_MSG_LIMIT)]
                for i, chunk in enumerate(chunks):
                    if i == 0: sent_msg = await send_target.reply(chunk)
                    else: await send_target.channel.send(chunk)
                    if target_cid:
                        self.add_to_chat_history(target_cid, f"Raka: {chunk}")
                if emoji_to_react and sent_msg:
                    try: await sent_msg.add_reaction(emoji_to_react)
                    except Exception: pass
            else:
                for chunk in [text[i:i+DISCORD_MSG_LIMIT] for i in range(0, len(text), DISCORD_MSG_LIMIT)]:
                    await send_target.send(chunk)
                    if target_cid:
                        self.add_to_chat_history(target_cid, f"Raka: {chunk}")

        except Exception as e:
            log.error(f"[AI_CHAT_PROCESS_ERROR] {e}")
            err_str = str(e).lower()
            if "safety_block" in err_str:
                msg = "Waduh, kata-kata lu kena sensor ketat sistem nih. Ganti topik aja dah."
            else:
                msg = random.choice(self.out_of_quota_messages)
            try:
                if isinstance(send_target, discord.Message): await send_target.reply(msg)
                else: await send_target.send(msg)
            except: pass

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.id == self.bot.user.id:
            if message.guild and message.channel:
                content_to_record = (message.content or "").strip()
                if not content_to_record and message.embeds:
                    emb = message.embeds[0]
                    parts = []
                    if emb.title:
                        parts.append(f"[{emb.title}]")
                    if emb.description:
                        parts.append(emb.description)
                    for f in getattr(emb, "fields", []):
                        parts.append(f"{f.name}: {f.value}")
                    content_to_record = " ".join(parts).strip()
                if content_to_record:
                    clean_text = " ".join(content_to_record.split())
                    self.add_to_chat_history(message.channel.id, f"Raka: {clean_text[:300]}")
            return
        if message.author.bot and not message.webhook_id:
            return

        ref_msg = None
        is_reply_to_bot = False
        is_reply_to_other = False
        replied_context_str = ""
        ref_text = ""

        if message.reference and getattr(message.reference, "message_id", None):
            resolved = getattr(message.reference, "resolved", None)
            if isinstance(resolved, discord.Message):
                ref_msg = resolved
            elif hasattr(message.channel, "fetch_message"):
                try:
                    ref_msg = await message.channel.fetch_message(message.reference.message_id)
                    message.reference.resolved = ref_msg
                except Exception:
                    ref_msg = None

            if ref_msg:
                if ref_msg.author.id == self.bot.user.id:
                    is_reply_to_bot = True
                    ref_author = "Raka (Bot)"
                else:
                    is_reply_to_other = True
                    ref_author = f"{ref_msg.author.display_name} (@{ref_msg.author.name} | ID: {ref_msg.author.id})"

                ref_text = (ref_msg.content or "").strip()
                if not ref_text and getattr(ref_msg, "stickers", None):
                    ref_text = f"[Mengirim stiker: {', '.join(s.name for s in ref_msg.stickers)}]"
                elif not ref_text and getattr(ref_msg, "attachments", None):
                    ref_text = "[Mengirim gambar/lampiran]"
                if not ref_text and ref_msg.embeds:
                    emb = ref_msg.embeds[0]
                    parts = []
                    if emb.title:
                        parts.append(f"[{emb.title}]")
                    if emb.description:
                        parts.append(emb.description)
                    for f in getattr(emb, "fields", []):
                        parts.append(f"{f.name}: {f.value}")
                    ref_text = " ".join(parts).strip()

                if ref_text:
                    replied_context_str = f"[MEMBALAS PESAN DARI {ref_author}]: \"{ref_text[:400]}\"\n"
                    if is_reply_to_bot and message.guild:
                        bot_history_entry = f"Raka: {ref_text[:250]}"
                        if message.channel.id not in self.chat_history:
                            self.chat_history[message.channel.id] = deque(maxlen=25)
                        if bot_history_entry not in self.chat_history[message.channel.id]:
                            self.chat_history[message.channel.id].append(bot_history_entry)

        engine = getattr(self.bot, "licensing_engine", None)
        if engine and engine.paywall_enabled:
            owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
            if str(message.author.id) != str(owner_env):
                if message.guild:
                    is_g_lic, _ = await engine.check_guild_licensed(message.guild.id)
                    if not is_g_lic:
                        return
                else:
                    is_u_lic, _ = await engine.check_user_premium(message.author.id)
                    if not is_u_lic:
                        return

        if message.guild:
            settings = load_json_file(SETTINGS_FILE, {})
            trigger_channels = settings.get(str(message.guild.id), {}).get("trigger_channels", [])
            if message.channel.id in trigger_channels:
                return
        if message.guild and self.is_riddle_invitation(message):
            await self.start_riddle_game(message.channel, message.author)
            return
        if await self.handle_riddle_message(message):
            return

        guild_id = message.guild.id if message.guild else None
        images = []

        uid_str = str(message.author.id)
        user_karma = self.auto_config.get("karma_scores", {}).get(uid_str, 0)
        if user_karma <= -10:
            try:
                await message.add_reaction(random.choice(["💀", "🗑️", "👎", "📉"]))
                if random.random() < 0.05:
                    await message.delete()
                    await message.channel.send(f"<@{uid_str}> Pesan lu barusan gue hapus. Karma lu udah nyentuh **{user_karma}**, mending lu tobat woy! 💀", delete_after=15)
                    return
            except Exception:
                pass

        hist_content = (message.content or "").strip()
        if not hist_content and getattr(message, "stickers", None):
            hist_content = f"[Mengirim stiker: {', '.join(s.name for s in message.stickers)}]"
        elif not hist_content and getattr(message, "attachments", None):
            hist_content = "[Mengirim gambar/lampiran]"

        if not message.guild:
            if message.author.id not in self.dm_history:
                self.dm_history[message.author.id] = deque(maxlen=50)
            if hist_content:
                self.dm_history[message.author.id].append(f"{message.author.display_name} (@{message.author.name} | ID: {message.author.id}): {hist_content}")
        else:
            if hist_content:
                self.add_to_chat_history(message.channel.id, f"{message.author.display_name} (@{message.author.name} | ID: {message.author.id}): {hist_content}")

        sulking_expiry = self.auto_config.get("sulking_users", {}).get(uid_str)
        if sulking_expiry and time.time() < sulking_expiry:
            if self.bot.user in message.mentions or is_reply_to_bot or not message.guild:
                try: await message.add_reaction("🙄")
                except: pass
            return

        for mentioned_user in message.mentions:
            p_uid = str(mentioned_user.id)
            if p_uid in self.auto_config.get("proxies", {}) and time.time() < self.auto_config["proxies"][p_uid]:
                try:
                    async with message.channel.typing():
                        prompt = f"[SYSTEM OVERRIDE PROXY]: User {mentioned_user.display_name} sedang AFK/Pergi. TUGAS LU SEKARANG ADALAH MENJADI {mentioned_user.display_name}. Balas pesan ini murni 100% meniru gaya bahasa dan sifat {mentioned_user.display_name} berdasarkan [DATA HASIL BELAJAR]. JANGAN menyebut lu Raka!"
                        images = await self.get_images_from_message(message)
                        ctx_data = self.get_brain_context(message.content, getattr(message, 'guild', None), message.channel.id)
                        await self.process_and_send_response(message, message.author, ctx_data, prompt, images, guild_id=guild_id)
                    return
                except: pass

        curhat_keywords = ['capek idup', 'capek hidup', 'stres banget', 'pengen nyerah', 'depresi', 'putus asa', 'sedih banget', 'hancur rasanya', 'gak kuat lagi', 'masalah berat', 'kesepian', 'gagal terus', 'nangis', 'pusing idup', 'lagi sedih', 'curhat']
        is_curhat_trigger = any(kw in message.content.lower() for kw in curhat_keywords)

        koreksi_keywords = ['halu', 'salah', 'hoax', 'ngarang', 'bohong', 'ngaco', 'goblok', 'kocak lu', 'aman', 'phising', 'pelajari', 'ingat ya', 'aturan', 'sara', 'kasar', 'bully']
        is_koreksi = is_reply_to_bot and any(kw in message.content.lower() for kw in koreksi_keywords)

        if is_koreksi:
            try:
                async with message.channel.typing():
                    if self.is_creator(message.author.id) and any(kw in message.content.lower() for kw in ['aman', 'phising', 'pelajari', 'ingat', 'aturan', 'game', 'sara', 'kasar', 'bully']):
                        current_rules = load_json_file(CYBER_LEARNED_FILE, {"rules": ""}).get("rules", "")
                        ref_content_str = ref_text if ref_text else (ref_msg.content if ref_msg else "")
                        prompt = f"Master lu memberikan koreksi sistem moderasi: '{message.content}'. Pesan bot sebelumnya: '{ref_content_str}'.\nTUGAS LU: Ekstrak aturan baru. Jika master bilang kata tertentu adalah SARA/Kasar/Bully baru, atau kata tertentu ternyata aman (konteks game), tangkap aturan itu. Gabungkan dengan aturan lama ini: '{current_rules}'.\nOUTPUT HANYA TEKS format: [UPDATE_MODERATION: <Aturan Lengkap Baru yang Digabung>]."
                        res = await generate_smart_response([prompt])
                        match_mod = re.search(r'\[UPDATE_MODERATION:\s*(.*?)\]', res.text, re.IGNORECASE | re.DOTALL)
                        if match_mod:
                            new_rules = match_mod.group(1).strip()
                            save_json_file(CYBER_LEARNED_FILE, {"rules": new_rules})
                            await message.reply("Sip bos. Sistem moderasi RTM udah gue update. Gue bakal inget kosa kata dan aturan baru ini buat nindak user ke depannya.")
                        return

                    prompt = f"User membalas pesan lu dan ngatain/ngoreksi: '{message.content}'. Evaluasi diri lu dengan Google Search untuk memvalidasi fakta. Jika lu salah, akui dan perbaiki jawaban lu dengan sarkas."
                    ctx_data = self.get_brain_context(message.content, getattr(message, 'guild', None), message.channel.id)
                    images = await self.get_images_from_message(message)
                    await self.process_and_send_response(message, message.author, ctx_data, prompt, images, guild_id=guild_id)
                return
            except Exception:
                pass

        if is_curhat_trigger:
            history_text = "\n".join(list(self.chat_history.get(message.channel.id, []))[:-1])
            is_valid_curhat = await self.check_curhat_context(history_text, message.content)
            if is_valid_curhat:
                try:
                    async with message.channel.typing():
                        prompt = f"Pesan: '{message.content}'. [SYSTEM OVERRIDE]: USER INI SEDANG MENGALAMI KESEDIHAN ATAU MASALAH BERAT. MATIKAN 100% SIFAT SARKAS LU! Berubahlah menjadi sosok Psikolog profesional sekaligus sahabat dekat dengan rasa kemanusiaan mendalam. Berikan respons empati, validasi perasaannya, dan berikan pandangan yang menyembuhkan."
                        ctx_data = self.get_brain_context(message.content, getattr(message, 'guild', None), message.channel.id)
                        images = await self.get_images_from_message(message)
                        await self.process_and_send_response(message, message.author, ctx_data, prompt, images, guild_id=guild_id)
                    return
                except: pass

        prefix = "!"

        is_bot_mentioned = (
            (self.bot.user in message.mentions) or
            (f"<@{self.bot.user.id}>" in message.content) or
            (f"<@!{self.bot.user.id}>" in message.content)
        )

        is_ai_prefix_trigger = False
        prefix_prompt = ""
        if message.content.startswith(prefix):
            content_body = message.content[len(prefix):].strip()
            if message.content.startswith("! "):
                is_ai_prefix_trigger = True
                prefix_prompt = content_body
            elif content_body:
                words = content_body.split()
                first_word = words[0].lower()
                ai_explicit = {"ai", "tanya", "gemini", "chat", "ask"}
                ai_subcommands = {"rangkum", "summary", "tldr", "auto_tag_toggle", "ngobrol", "selesai", "reset", "atur", "hapus_semua_jadwal", "hj", "reset_jadwal", "teka", "riddle", "teka_selesai", "tanya"}

                if first_word in ai_explicit:
                    sub_words = words[1:]
                    if not sub_words or sub_words[0].lower() not in ai_subcommands:
                        if first_word == "ai" and not sub_words:
                            pass
                        else:
                            is_ai_prefix_trigger = True
                            prefix_prompt = " ".join(sub_words) if sub_words else "(User memanggil AI)"
                elif first_word in ["selesai", "stop"]:
                    if message.channel.id in self.active_sessions or message.channel.id in self.active_chats:
                        self.active_sessions.pop(message.channel.id, None)
                        self.active_chats.pop(message.channel.id, None)
                        try:
                            await message.reply("Sip, sesi obrolan aktif di channel ini udah gue tutup. Kalau butuh gue lagi, tinggal tag atau trigger pakai ! ya.")
                        except Exception:
                            pass
                        return
                else:
                    valid_cmds = set()
                    for cmd in self.bot.commands:
                        valid_cmds.add(cmd.name.lower())
                        for alias in cmd.aliases:
                            valid_cmds.add(alias.lower())

                    if first_word not in valid_cmds:
                        conversational_starters = {
                            "ini", "itu", "apa", "apakah", "siapa", "siapakah", "kenapa", "mengapa",
                            "bagaimana", "gimana", "kapan", "dimana", "kemana", "dari", "bisa", "tolong",
                            "coba", "halo", "hai", "woi", "bro", "bang", "min", "kak", "kamu", "lu", "lo",
                            "gue", "gw", "saya", "aku", "ada", "mau", "lagi", "udah", "sudah", "belum",
                            "jangan", "kok", "masa", "bener", "tau", "tahu", "cerita", "jelaskan", "buatkan",
                            "tuliskan", "how", "what", "why", "when", "who", "where", "can", "could", "is",
                            "are", "tell", "explain"
                        }
                        if first_word in conversational_starters:
                            is_ai_prefix_trigger = True
                            prefix_prompt = content_body
                        elif len(words) >= 2:
                            matches = difflib.get_close_matches(first_word, list(valid_cmds), n=1, cutoff=0.75)
                            if not matches:
                                is_ai_prefix_trigger = True
                                prefix_prompt = content_body

        if not message.guild:
            raw_text = message.content.strip()
            lower_cmd = raw_text.lower()
            is_clear = False
            del_limit = 100

            if lower_cmd in ["!clear", "!cleardm", "!reset", "!hapus", "clear", "cleardm", "!purge", "/clear", "/cleardm"]:
                is_clear = True
            elif lower_cmd.startswith(("!clear ", "!cleardm ", "!purge ", "clear ", "cleardm ")):
                parts = lower_cmd.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    del_limit = min(100, max(1, int(parts[1])))
                is_clear = True

            if is_clear:
                try:
                    deleted_count = 0
                    async for msg in message.channel.history(limit=100):
                        if msg.author.id == self.bot.user.id:
                            try:
                                await msg.delete()
                                deleted_count += 1
                                if deleted_count >= del_limit:
                                    break
                                await asyncio.sleep(0.2)
                            except Exception:
                                pass
                    if message.author.id in self.dm_history:
                        self.dm_history[message.author.id].clear()
                    if deleted_count > 0:
                        await message.channel.send(
                            f"🧹 Berhasil membersihkan **{deleted_count}** pesan bot di DM pribadi ini dan mereset memori percakapan.",
                            delete_after=6
                        )
                    else:
                        await message.channel.send(
                            "🧹 Memori percakapan AI di DM berhasil direset. (Tidak ada pesan bot yang perlu dihapus dalam riwayat terkini).",
                            delete_after=6
                        )
                except Exception as e:
                    log.error(f"[DM_CLEAR_ERROR] {e}")
                return

            if not message.content.startswith(prefix) or is_ai_prefix_trigger:
                dm_prompt = prefix_prompt if is_ai_prefix_trigger else message.content
                try:
                    async with message.channel.typing():
                        images = await self.get_images_from_message(message)
                        full_dm_prompt = f"{replied_context_str}{dm_prompt}"
                        ctx_data = self.get_brain_context(full_dm_prompt, None, message.channel.id)
                        await self.process_and_send_response(message, message.author, ctx_data, full_dm_prompt, images, guild_id=guild_id)
                except Exception as e:
                    log.error(f"[DM_CHAT_ERROR] {e}")
                return

        if message.guild:
            should_respond = False
            final_prompt = ""

            in_minigame = self.is_minigame_running(message.channel.id)

            now_time = time.time()
            session_timeout = 180
            has_active_session = False
            if message.channel.id in self.active_sessions:
                if now_time - self.active_sessions[message.channel.id] < session_timeout:
                    has_active_session = True
                else:
                    self.active_sessions.pop(message.channel.id, None)
                    if hasattr(self, 'active_chats') and message.channel.id in self.active_chats:
                        self.active_chats.pop(message.channel.id, None)

            if is_bot_mentioned or is_reply_to_bot:
                should_respond = True
                bot_id = self.bot.user.id
                clean_content = message.content.replace(f"<@{bot_id}>", "").replace(f"<@!{bot_id}>", "").strip()
                if clean_content:
                    final_prompt = f"{replied_context_str}{clean_content}"
                elif getattr(message, "stickers", None):
                    sticker_names = ", ".join(s.name for s in message.stickers)
                    final_prompt = f"{replied_context_str}[User mengirim stiker: {sticker_names}]"
                elif getattr(message, "attachments", None):
                    final_prompt = f"{replied_context_str}[User mengirim gambar/lampiran]"
                else:
                    final_prompt = f"{replied_context_str}(User memanggil/me-mention kamu)"
            elif not in_minigame:
                if is_ai_prefix_trigger:
                    should_respond = True
                    final_prompt = f"{replied_context_str}{prefix_prompt}"
                elif has_active_session and not message.content.startswith(prefix):
                    other_user_mentions = [m for m in message.mentions if m.id != self.bot.user.id]
                    if other_user_mentions and not is_bot_mentioned:
                        return
                    if is_reply_to_other and not is_bot_mentioned:
                        return
                    should_respond = True
                    final_prompt = f"{replied_context_str}{message.content.strip()}"

            if should_respond and final_prompt:
                try:
                    async with message.channel.typing():
                        self.active_sessions[message.channel.id] = time.time()
                        await self.ensure_channel_history(message.channel)
                        images = await self.get_images_from_message(message)
                        ctx_data = self.get_brain_context(final_prompt, message.guild, message.channel.id)
                        await self.process_and_send_response(message, message.author, ctx_data, final_prompt, images, guild_id=guild_id)
                except Exception as e:
                    log.error(f"[AI_CHAT_ERROR] {e}")
                return
