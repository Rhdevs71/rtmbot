from .common import *
from .views import *


class MessageFilterMixin:
    @commands.hybrid_command(name="blokirvisual", aliases=["tambah_blokir_gambar"], description="Tambah visual hash gambar terlarang ke database cyber")
    @commands.has_permissions(administrator=True)
    async def tambah_blokir_gambar(self, ctx: commands.Context, *, visual_hash_target: str):
        cfg = load_data(CYBER_CONFIG_FILE)
        hashes = cfg.setdefault("blocked_image_hashes", [])
        if visual_hash_target not in hashes:
            hashes.append(visual_hash_target)
            save_data(CYBER_CONFIG_FILE, cfg)
            await ctx.send(f"✅ Target gambar `{visual_hash_target}` berhasil ditambahkan ke database blokir visual.", ephemeral=True)
        else:
            await ctx.send("⚠️ Target gambar tersebut sudah ada di database blokir.", ephemeral=True)

    @commands.hybrid_command(name="hapusvisual", aliases=["hapus_blokir_gambar"], description="Hapus visual hash gambar terlarang dari database cyber")
    @commands.has_permissions(administrator=True)
    async def hapus_blokir_gambar(self, ctx: commands.Context, *, visual_hash_target: str):
        cfg = load_data(CYBER_CONFIG_FILE)
        hashes = cfg.get("blocked_image_hashes", [])
        descs = cfg.get("blocked_image_descriptions", [])
        removed = False
        if visual_hash_target in hashes:
            hashes.remove(visual_hash_target)
            removed = True
        if visual_hash_target in descs:
            descs.remove(visual_hash_target)
            removed = True
        if removed:
            save_data(CYBER_CONFIG_FILE, cfg)
            await ctx.send(f"🗑️ `{visual_hash_target}` berhasil dihapus dari database blokir gambar.", ephemeral=True)
        else:
            await ctx.send("⚠️ Target gambar tidak ditemukan di database blokir.", ephemeral=True)

    @commands.hybrid_command(name="channelvisual", aliases=["set_channel_blokir_gambar"], description="Set channel tempat menaruh gambar yang dilarang (Blacklist Visual)")
    @commands.has_permissions(administrator=True)
    async def set_channel_blokir_gambar(self, ctx: commands.Context, channel: discord.TextChannel):
        cfg = load_data(CYBER_CONFIG_FILE)
        cfg["image_block_channel_id"] = channel.id
        save_data(CYBER_CONFIG_FILE, cfg)
        await ctx.send(f"✅ Channel gambar blacklist diatur ke {channel.mention}. Unggah gambar ke channel tersebut untuk langsung mengekstrak visual hash ke database.", ephemeral=True)

    @commands.hybrid_command(name="webhookguard", description="Aktifkan atau matikan penjagaan webhook asing di server ini")
    @app_commands.describe(mode="on untuk mengaktifkan, off untuk mematikan")
    @commands.has_permissions(administrator=True)
    async def webhook_guard_cmd(self, ctx: commands.Context, mode: str = None):
        settings = self.get_guild_settings(ctx.guild.id)
        if mode is None:
            return await self.send_webhook_panel(ctx)
        normalized = mode.strip().lower()
        if normalized in {"on", "aktif", "enable", "true", "1"}:
            settings["block_unknown_webhooks"] = True
        elif normalized in {"off", "mati", "disable", "false", "0"}:
            settings["block_unknown_webhooks"] = False
        else:
            return await ctx.send("❌ Gunakan `on` atau `off`.", ephemeral=True)
        self.save_settings()
        state = "AKTIF" if settings["block_unknown_webhooks"] else "MATI"
        await ctx.send(f"✅ Penjagaan webhook asing sekarang **{state}**.", ephemeral=True)

    @commands.hybrid_command(name="trustwebhook", description="Tandai webhook pihak ketiga sebagai tepercaya")
    @app_commands.describe(webhook_id="ID webhook yang boleh mengirim pesan")
    @commands.has_permissions(administrator=True)
    async def trust_webhook_cmd(self, ctx: commands.Context, webhook_id: str):
        if not webhook_id.strip().isdigit():
            return await ctx.send("❌ ID webhook harus berupa angka.", ephemeral=True)
        webhook_id = webhook_id.strip()
        settings = self.get_guild_settings(ctx.guild.id)
        trusted = settings.setdefault("trusted_webhook_ids", [])
        if webhook_id in trusted:
            return await ctx.send("⚠️ Webhook itu sudah ada di daftar tepercaya.", ephemeral=True)
        trusted.append(webhook_id)
        self.save_settings()
        await ctx.send(f"✅ Webhook `{webhook_id}` ditambahkan ke daftar tepercaya.", ephemeral=True)

    @commands.hybrid_command(name="untrustwebhook", description="Hapus webhook dari daftar tepercaya")
    @app_commands.describe(webhook_id="ID webhook yang dihapus dari daftar tepercaya")
    @commands.has_permissions(administrator=True)
    async def untrust_webhook_cmd(self, ctx: commands.Context, webhook_id: str):
        settings = self.get_guild_settings(ctx.guild.id)
        trusted = settings.get("trusted_webhook_ids") or []
        webhook_id = webhook_id.strip()
        if webhook_id not in trusted:
            return await ctx.send("⚠️ Webhook itu tidak ada di daftar tepercaya.", ephemeral=True)
        trusted.remove(webhook_id)
        self.save_settings()
        await ctx.send(f"🗑️ Webhook `{webhook_id}` dihapus dari daftar tepercaya.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild:
            return

        if message.type in (
            discord.MessageType.premium_guild_subscription,
            discord.MessageType.premium_guild_tier_1,
            discord.MessageType.premium_guild_tier_2,
            discord.MessageType.premium_guild_tier_3,
        ):
            if isinstance(message.author, discord.Member):
                self.bot.loop.create_task(self.send_booster_announcement(message.guild, message.author))

        channel_rules = self.get_channel_rules(message.guild.id, message.channel.id)
        auto_delete_delay = channel_rules.get("auto_delete_seconds", 0)

        if message.author.id == self.bot.user.id:
            if auto_delete_delay > 0:
                self.bot.loop.create_task(self._safe_delete_message(message, auto_delete_delay))
            return

        is_webhook = message.webhook_id is not None

        if message.author.bot or is_webhook:
            if channel_rules.get("disallow_bots"):
                self.bot.loop.create_task(self._safe_delete_message(message, 0))
                return

            if auto_delete_delay > 0:
                self.bot.loop.create_task(self._safe_delete_message(message, auto_delete_delay))

            if is_webhook:
                if await self.handle_webhook_message(message):
                    return

                guild_settings = self.get_guild_settings(message.guild.id)
                trigger_channels = guild_settings.get("trigger_channels", [])
                first_media = message.attachments[0].url if message.attachments else None

                if message.channel.id in trigger_channels:
                    try: await message.delete()
                    except: pass
                    try:
                        wh = await self.bot.fetch_webhook(message.webhook_id)
                        await wh.delete(reason="Rogue Webhook: Mengirim pesan di Honeypot Channel")
                    except Exception: pass
                    await self.send_spam_log_v2(
                        message.guild, message.author, message.channel.mention,
                        "🚨 Rogue Webhook di Honeypot Channel",
                        "Webhook terdeteksi mengirim pesan di channel jebakan honeypot. Pesan dan Webhook telah dicabut otomatis.",
                        str(message.id), message_content=message.content, media_url=first_media, is_webhook=True
                    )
                    return

                wh_content_lower = message.content.lower()
                scam_keywords = ['nitro', 'gift', 'airdrop', 'free steam', 'disocrd', 'dlscord', 'discrod', 't.me/']
                urls = re.findall(r'(https?://[^\s]+)', wh_content_lower)
                if urls and any(any(kw in u for kw in scam_keywords) for u in urls):
                    try: await message.delete()
                    except: pass
                    try:
                        wh = await self.bot.fetch_webhook(message.webhook_id)
                        await wh.delete(reason="Rogue Webhook: Terdeteksi mengirim link Phishing")
                    except Exception: pass
                    await self.send_spam_log_v2(
                        message.guild, message.author, message.channel.mention,
                        "🚨 Rogue Webhook Phishing Link",
                        f"Webhook terdeteksi menyebarkan link scam/phising: `{', '.join(urls)[:150]}`. Pesan dan Webhook telah dicabut.",
                        str(message.id), message_content=message.content, media_url=first_media, is_webhook=True
                    )
                    return
                return
            return

        guild_settings = self.get_guild_settings(message.guild.id)
        whitelist_roles = guild_settings.get("spam_whitelist_roles", [])
        is_whitelisted = any(r.id in whitelist_roles for r in message.author.roles)
        user_id_str = str(message.author.id)
        is_command = message.content.startswith(tuple(await self.bot.get_prefix(message)))

        if auto_delete_delay > 0:
            self.bot.loop.create_task(self._safe_delete_message(message, auto_delete_delay))

        trigger_channels = guild_settings.get("trigger_channels", [])
        cyber_config = load_data(CYBER_CONFIG_FILE)
        block_channel_id = cyber_config.get("image_block_channel_id")
        candidate_image_urls = extract_candidate_image_urls(message.content) if message.content else []

        # === PENEGAKAN ATURAN SALURAN (CHANNEL RULES) ===
        rules = channel_rules
        if rules:
            if rules.get("disallow_prefix"):
                starts_with_prefix = message.content.startswith(self.common_prefixes) or is_command
                if starts_with_prefix:
                    try:
                        await message.delete()
                    except (discord.Forbidden, discord.NotFound):
                        pass
                    try:
                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention}, penggunaan perintah bot/prefix tidak diizinkan di sini. / Bot commands/prefixes are not allowed here.",
                                color=self.color_warning
                            ),
                            delete_after=10
                        )
                    except Exception:
                        pass
                    return

            if rules.get("disallow_media"):
                has_media = bool(message.attachments or getattr(message, 'stickers', None) or candidate_image_urls)
                if has_media:
                    try:
                        await message.delete()
                    except (discord.Forbidden, discord.NotFound):
                        pass
                    try:
                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention}, media, gambar, dan file tidak diizinkan di sini. / Media, images, and files are not allowed here.",
                                color=self.color_warning
                            ),
                            delete_after=10
                        )
                    except Exception:
                        pass
                    return

            if rules.get("disallow_url"):
                has_url = bool(URL_REGEX.search(message.content) or self.url_regex.search(message.content))
                if has_url:
                    try:
                        await message.delete()
                    except (discord.Forbidden, discord.NotFound):
                        pass
                    try:
                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention}, tautan tidak diizinkan di sini. / Links are not allowed here.",
                                color=self.color_warning
                            ),
                            delete_after=10
                        )
                    except Exception:
                        pass
                    return


        if block_channel_id and message.channel.id == block_channel_id and (message.attachments or candidate_image_urls):
            is_admin_or_owner = message.author.guild_permissions.administrator or (await self.bot.is_owner(message.author)) or str(message.author.id) == os.getenv("BOT_OWNER_ID", "1000737066822410311")
            if is_admin_or_owner:
                valid_images = await self.get_images_from_message(message)
                if valid_images:
                    cyber_config.setdefault("blocked_image_hashes", [])
                    new_hashes = 0
                    for img in valid_images:
                        img_hash = await asyncio.to_thread(calculate_dhash, img)
                        if img_hash not in cyber_config["blocked_image_hashes"]:
                            cyber_config["blocked_image_hashes"].append(img_hash)
                            new_hashes += 1
                    save_data(CYBER_CONFIG_FILE, cyber_config)
                    try:
                        await message.reply(
                            f"✅ {new_hashes} visual hash baru tersimpan. Total blacklist: {len(cyber_config['blocked_image_hashes'])} hash."
                        )
                    except Exception:
                        pass
            return
        if message.channel.id in trigger_channels:
            trap_media_bytes = None
            trap_media_filename = None
            if message.attachments:
                try:
                    trap_media_bytes = await message.attachments[0].read()
                    trap_media_filename = message.attachments[0].filename or "evidence.png"
                except Exception:
                    pass

            try:
                await message.delete()
            except discord.Forbidden:
                pass

            is_owner = (await self.bot.is_owner(message.author)) or str(message.author.id) == os.getenv("BOT_OWNER_ID", "1000737066822410311")
            is_immune = is_whitelisted or message.author.guild_permissions.administrator or message.author.guild_permissions.kick_members or is_owner
            if is_immune:
                return

            try:
                timeout_duration = timedelta(days=27, hours=23, minutes=59)
                timeout_reason = "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)"
                now_utc = datetime.now(timezone.utc)

                for guild_obj in self.bot.guilds:
                    member_in_guild = guild_obj.get_member(message.author.id)
                    if member_in_guild:
                        should_apply = True
                        if member_in_guild.is_timed_out() and member_in_guild.timed_out_until:
                            remaining = member_in_guild.timed_out_until - now_utc
                            if remaining >= timeout_duration:
                                should_apply = False
                        if should_apply:
                            try:
                                await member_in_guild.timeout(timeout_duration, reason=timeout_reason)
                            except Exception:
                                pass
            except Exception as e:
                print(f"Global timeout failed: {e}")

            if user_id_str in self.cross_channel_spam_history:
                messages_to_delete = self.cross_channel_spam_history.pop(user_id_str, [])
                delete_tasks = []
                for entry in messages_to_delete:
                    try:
                        channel_to_purge = message.guild.get_channel(entry['channel_id'])
                        if channel_to_purge and channel_to_purge.permissions_for(message.guild.me).manage_messages:
                            delete_tasks.append(channel_to_purge.delete_messages([discord.Object(id=entry['message_id'])], reason="Trigger Channel Trap Activated"))
                    except Exception:
                        continue
                if delete_tasks:
                    try:
                        await asyncio.gather(*delete_tasks, return_exceptions=True)
                    except Exception:
                        pass

            try:
                await self.send_spam_log_v2(
                    message.guild, message.author, message.channel.mention,
                    "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)",
                    "Pengguna terdeteksi mengirim pesan di channel jebakan (Honey-Pot). Sistem telah menjatuhkan sanksi Timeout 28 Hari secara otomatis.",
                    str(message.id),
                    message_content=message.content,
                    media_bytes=trap_media_bytes,
                    media_filename=trap_media_filename
                )
            except Exception:
                pass

            await self.increment_timeout_counter(message.channel.id, user_id=message.author.id, guild_id=message.guild.id)
            return

        current_time = time.time()
        message_content_lower = message.content.lower()

        is_owner = (await self.bot.is_owner(message.author)) or str(message.author.id) == os.getenv("BOT_OWNER_ID", "1000737066822410311")
        is_immune = is_whitelisted or message.author.guild_permissions.administrator or message.author.guild_permissions.kick_members or is_owner or message.author.id in cyber_config.get("whitelist_users", [])

        if not is_immune and (message.attachments or candidate_image_urls):
            blocked_hashes = cyber_config.get("blocked_image_hashes", [])
            if blocked_hashes:
                target_images = await self.get_images_from_message(message)
                violation_found = False
                for img in target_images:
                    img_hash = await asyncio.to_thread(calculate_dhash, img)
                    for b_hash in blocked_hashes:
                        if hamming_distance(img_hash, b_hash) <= 15:
                            violation_found = True
                            break
                    if violation_found:
                        break
                if violation_found:
                    try:
                        await message.delete()
                    except Exception:
                        pass
                    timeout_duration = timedelta(days=27, hours=23, minutes=59)
                    try:
                        await message.author.timeout(timeout_duration, reason="Terdeteksi mengirim gambar terlarang atau phising (Visual Hash Match)")
                    except Exception:
                        pass
                    ev_bytes = None
                    ev_filename = None
                    if message.attachments:
                        try:
                            ev_bytes = await message.attachments[0].read()
                            ev_filename = message.attachments[0].filename or "evidence.png"
                        except Exception:
                            pass
                    await self.send_spam_log_v2(
                        message.guild, message.author, message.channel.mention,
                        "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)",
                        "Pengguna terdeteksi mengirim gambar yang cocok dengan database visual hash terlarang. Sanksi timeout 28 hari telah diterapkan otomatis.",
                        str(message.id),
                        message_content=message.content,
                        media_bytes=ev_bytes,
                        media_filename=ev_filename
                    )
                    return

        if not is_immune and not is_command:
            if message.attachments:
                dangerous_exts = {'.exe', '.scr', '.bat', '.cmd', '.vbs', '.ps1', '.apk', '.jar', '.com', '.pif', '.hta'}
                has_dangerous_file = any(any(att.filename.lower().endswith(ext) for ext in dangerous_exts) for att in message.attachments)
                if has_dangerous_file:
                    try:
                        await message.delete()
                    except Exception:
                        pass
                    timeout_duration = timedelta(days=27, hours=23, minutes=59)
                    try:
                        await message.author.timeout(timeout_duration, reason="Terdeteksi mengunggah berkas executable/script berbahaya (Anti-Token Grabber)")
                    except Exception:
                        pass
                    bad_names = [att.filename for att in message.attachments if any(att.filename.lower().endswith(ext) for ext in dangerous_exts)]
                    await self.send_spam_log_v2(
                        message.guild, message.author, message.channel.mention,
                        "🚨 Berkas Berbahaya Terdeteksi (Anti-Token Grabber)",
                        f"Pengguna terdeteksi mengunggah berkas berbahaya: `{', '.join(bad_names)}`. Pesan telah dihapus dan sanksi timeout 28 hari diterapkan otomatis.",
                        str(message.id),
                        message_content=message.content
                    )
                    return

            is_unauthorized_everyone = message.mention_everyone and not message.author.guild_permissions.mention_everyone
            is_mass_mention = len(message.mentions) > 5
            if is_unauthorized_everyone or is_mass_mention:
                try:
                    await message.delete()
                except Exception:
                    pass
                timeout_duration = timedelta(hours=24)
                try:
                    await message.author.timeout(timeout_duration, reason="Percobaan Mass Mention / Raid tanpa izin")
                except Exception:
                    pass
                reason_txt = "mention @everyone/@here tanpa izin" if is_unauthorized_everyone else f"mention {len(message.mentions)} member sekaligus"
                await self.send_spam_log_v2(
                    message.guild, message.author, message.channel.mention,
                    "🚨 Percobaan Raid / Mass Mention Terdeteksi",
                    f"Pengguna terdeteksi melakukan {reason_txt}. Pesan telah dihapus dan sanksi timeout 24 jam diterapkan otomatis.",
                    str(message.id),
                    message_content=message.content
                )
                return

            if INVITE_REGEX.search(message.content):
                try:
                    await message.delete()
                except Exception:
                    pass
                try:
                    await message.author.kick(reason="Unauthorized Discord Invite Link")
                except Exception:
                    pass
                await self.send_spam_log_v2(
                    message.guild, message.author, message.channel.mention,
                    "Terdeteksi link undangan Discord liar (Anti-Invite)",
                    "Pengguna terdeteksi mengirim link undangan Discord tanpa izin. Pesan telah dihapus dan sanksi kick diterapkan otomatis.",
                    str(message.id),
                    message_content=message.content
                )
                return

        if not is_immune and not is_command:
            urls = URL_REGEX.findall(message.content)
            for url in urls:
                if self.is_phishing_url(url) or self.detect_suspicious_links(url):
                    try:
                        await message.delete()
                    except Exception:
                        pass
                    timeout_duration = timedelta(days=27, hours=23, minutes=59)
                    try:
                        await message.author.timeout(timeout_duration, reason="Terdeteksi menyebarkan link phishing atau scam")
                    except Exception:
                        pass
                    await self.send_spam_log_v2(
                        message.guild, message.author, message.channel.mention,
                        "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)",
                        f"Pengguna terdeteksi mengirim link phishing/scam berbahaya: `{url[:150]}`. Sanksi timeout 28 hari telah diterapkan otomatis.",
                        str(message.id),
                        message_content=message.content
                    )
                    return



        if not message.author.guild_permissions.kick_members and not is_whitelisted and not is_command:

            if user_id_str not in self.cross_channel_spam_history:
                self.cross_channel_spam_history[user_id_str] = []

            self.cross_channel_spam_history[user_id_str].append({
                'channel_id': message.channel.id,
                'message_id': message.id,
                'timestamp': current_time,
                'content': message.content[:100]
            })

            self.cross_channel_spam_history[user_id_str] = [
                entry for entry in self.cross_channel_spam_history[user_id_str]
                if current_time - entry['timestamp'] <= 30
            ]

            global_bucket = self.global_spam_cooldown.get_bucket(message)
            global_retry_after = global_bucket.update_rate_limit()

            if global_retry_after:
                messages_to_delete = self.cross_channel_spam_history.pop(user_id_str, [])

                delete_tasks = []
                for entry in messages_to_delete:
                    try:
                        channel = message.guild.get_channel(entry['channel_id'])
                        if channel and channel.permissions_for(message.guild.me).manage_messages:
                            tasks.append(channel.delete_messages([discord.Object(id=entry['message_id'])], reason="Global Cross-Channel Spam Detected"))
                    except Exception:
                        continue

                if delete_tasks:
                    try:
                        await asyncio.gather(*delete_tasks, return_exceptions=True)
                    except discord.Forbidden:
                       await self.log_action(message.guild, "❌ PENGHAPUSAN SPAM LINTAS CHANNEL GAGAL",
                           {"Member": message.author.mention, "Channel Pemicu": message.channel.mention, "Error": "Gagal menghapus beberapa pesan (Forbidden/Izin)."}, self.color_error)

                if not message.author.is_timed_out():
                    duration = timedelta(minutes=30)
                    reason = "Global Cross-Channel Spam Detection (Auto-Timeout 30m)"

                    try:
                        await message.author.timeout(duration, reason=reason)
                        await self.increment_timeout_counter(user_id=message.author.id, guild_id=message.guild.id)

                        spam_count = len(messages_to_delete)
                        channels_affected = len(set(entry['channel_id'] for entry in messages_to_delete))

                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention} telah di-**TIMEOUT 30 MENIT** karena **Spam Massal Lintas Channel** ({spam_count} pesan di {channels_affected} channel).",
                                color=self.color_error
                            ),
                            delete_after=15
                        )

                        await self.log_action(
                            message.guild,
                            "🚫 Global Cross-Channel Spam Detected",
                            {
                                "Member": message.author.mention,
                                "Total Pesan": spam_count,
                                "Channel Terlibat": channels_affected,
                                "Aksi": "Timeout (30m) + Hapus Semua Pesan"
                            },
                            self.color_error
                        )

                    except discord.Forbidden:
                        await self.send_spam_log_v2(message.guild, message.author, message.channel.mention, "Spam Massal (Gagal Timeout)", "Izin bot tidak cukup.", str(message.id))

                return

            self.spam_history.setdefault(user_id_str, []).append({
                'channel_id': message.channel.id,
                'message_id': message.id,
                'timestamp': current_time
            })

            bucket = self.fast_spam_cooldown.get_bucket(message)
            retry_after = bucket.update_rate_limit()

            if retry_after:

                messages_to_delete = self.spam_history.pop(user_id_str, [])

                tasks = []
                for entry in messages_to_delete:
                    try:
                        channel = message.guild.get_channel(entry['channel_id'])
                        if channel and channel.permissions_for(message.guild.me).manage_messages:
                            tasks.append(channel.delete_messages([discord.Object(id=entry['message_id'])], reason="Global Spam Detected"))
                    except Exception:
                        pass

                if tasks:
                    try:
                        await asyncio.gather(*tasks, return_exceptions=True)
                    except discord.Forbidden:
                       await self.send_spam_log_v2(message.guild, message.author, message.channel.mention, "Gagal Menghapus Pesan Spam", "Bot kekurangan izin Manage Messages.", str(message.id))


                now_utc = datetime.now(timezone.utc)
                should_timeout = True
                if message.author.is_timed_out() and message.author.timed_out_until:
                    if (message.author.timed_out_until - now_utc) >= timedelta(minutes=10):
                        should_timeout = False

                if should_timeout:
                    duration = timedelta(minutes=10)
                    reason = "Global Fast Spam: >5 messages in 10 seconds (Auto-Timeout 10m)."
                    try:
                        await message.author.timeout(duration, reason=reason)
                        await self.increment_timeout_counter(user_id=message.author.id, guild_id=message.guild.id)
                        try:
                            await message.author.send(embed=self._create_embed(description=f"⚠️ Anda telah di-timeout selama 10 Menit oleh sistem keamanan karena Spam Massal.\n\n*Anda dapat mengajukan banding atas aksi ini dengan mengirim DM ke admin/moderator server.*", color=self.color_error))
                        except: pass
                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention} telah di-**TIMEOUT** selama 10 menit karena **Spam Massal**.",
                                color=self.color_error
                            ),
                            delete_after=10
                        )
                        await self.send_spam_log_v2(
                            message.guild, message.author, message.channel.mention,
                            "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)",
                            "Pengguna terdeteksi mengirim pesan teks berisi spam secara beruntun (Fast Spam). Sistem telah menjatuhkan sanksi Timeout 10 Menit secara otomatis.",
                            str(message.id),
                            message_content=message.content
                        )
                    except discord.Forbidden:
                        await self.send_spam_log_v2(
                            message.guild, message.author, message.channel.mention,
                            "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)",
                            "Pengguna terdeteksi mengirim pesan teks berisi spam secara beruntun (Fast Spam). Sistem gagal menjatuhkan sanksi karena kekurangan izin.",
                            str(message.id),
                            message_content=message.content
                        )

                return

            cooldown_duration = self.fast_spam_cooldown._cooldown.per

            if user_id_str in self.spam_history:
                self.spam_history[user_id_str] = [
                    entry for entry in self.spam_history[user_id_str]
                    if current_time - entry['timestamp'] <= cooldown_duration
                ]
                if not self.spam_history[user_id_str]:
                    del self.spam_history[user_id_str]

        if not message.author.guild_permissions.kick_members and not is_whitelisted:
            if self.detect_suspicious_links(message.content):
                try:
                    await message.delete()

                    await message.channel.send(
                        embed=self._create_embed(
                            description=f"🛡️ {message.author.mention}, pesan Anda dihapus karena mengandung link mencurigakan yang berpotensi phising.",
                            color=self.color_warning
                        ),
                        delete_after=10
                    )

                    now_utc = datetime.now(timezone.utc)
                    should_timeout = True
                    if message.author.is_timed_out() and message.author.timed_out_until:
                        if (message.author.timed_out_until - now_utc) >= timedelta(hours=1):
                            should_timeout = False

                    if should_timeout:
                        try:
                            await message.author.timeout(
                                timedelta(hours=1),
                                reason="Automatic timeout for suspicious/phishing links"
                            )
                            await self.increment_timeout_counter(user_id=message.author.id, guild_id=message.guild.id)
                            try:
                                await message.author.send(embed=self._create_embed(description=f"⚠️ Anda telah di-timeout selama 1 Jam oleh sistem keamanan karena mengirim link mencurigakan/phising.\n\n*Anda dapat mengajukan banding atas aksi ini dengan mengirim DM ke admin/moderator server.*", color=self.color_error))
                            except: pass
                        except discord.Forbidden:
                            pass

                    await self.log_action(
                        message.guild,
                        "🛡️ Suspicious Link Detected & Blocked",
                        {
                            "Member": message.author.mention,
                            "Channel": message.channel.mention,
                            "Content Preview": message.content[:100] + "..." if len(message.content) > 100 else message.content,
                            "Action": "Message Deleted + Auto-Timeout"
                        },
                        self.color_warning
                    )

                except discord.Forbidden:
                    pass

                return

        if message.attachments and not message.author.guild_permissions.kick_members and not is_whitelisted:
            total_size = sum(att.size for att in message.attachments)
            media_count = len(message.attachments)

            for attachment in message.attachments:
                if not self.is_allowed_file_type(attachment.filename):
                    try:
                        await message.delete()
                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention}, tipe file `{attachment.filename}` tidak diizinkan.",
                                color=self.color_error
                            ),
                            delete_after=10
                        )
                        return
                    except discord.Forbidden:
                        pass
                    return

            heavy_bucket = self.media_spam_heavy_cooldown.get_bucket(message)
            heavy_retry_after = heavy_bucket.update_rate_limit()

            if heavy_retry_after:
                try:
                    ev_bytes = None
                    ev_filename = None
                    if message.attachments:
                        try:
                            ev_bytes = await message.attachments[0].read()
                            ev_filename = message.attachments[0].filename or "evidence.png"
                        except Exception: pass

                    await message.delete()

                    now_utc = datetime.now(timezone.utc)
                    should_timeout = True
                    if message.author.is_timed_out() and message.author.timed_out_until:
                        if (message.author.timed_out_until - now_utc) >= timedelta(minutes=30):
                            should_timeout = False

                    if should_timeout:
                        await message.author.timeout(timedelta(minutes=30), reason="Heavy media spam (8+ media in 60 seconds)")
                        await self.increment_timeout_counter(user_id=message.author.id, guild_id=message.guild.id)
                        try:
                            await message.author.send(embed=self._create_embed(description=f"⚠️ Anda telah di-timeout selama 30 Menit oleh sistem keamanan karena spam media berat.\n\n*Anda dapat mengajukan banding atas aksi ini dengan mengirim DM ke admin/moderator server.*", color=self.color_error))
                        except: pass
                        await self.send_spam_log_v2(
                            message.guild, message.author, message.channel.mention,
                            "Terdeteksi mengirim pesan berisi spam atau phising (Sistem Anti-Spam)",
                            "Pengguna terdeteksi mengirim pesan gambar berisi spam secara massal (Heavy Spam). Sistem telah menjatuhkan sanksi Timeout 30 Menit secara otomatis.",
                            str(message.id),
                            message_content=message.content,
                            media_bytes=ev_bytes,
                            media_filename=ev_filename
                        )

                        await message.channel.send(
                            embed=self._create_embed(
                                description=f"🚫 {message.author.mention} di-**TIMEOUT 30 MENIT** karena spam media berat.",
                                color=self.color_error
                            ),
                            delete_after=10
                        )
                    return
                except discord.Forbidden:
                    pass

            if len(message.attachments) > 5 or total_size > 50 * 1024 * 1024:
                try:
                    await message.delete()
                    await message.channel.send(
                        embed=self._create_embed(
                            description=f"📁 {message.author.mention}, batas maksimal: 5 file atau total 50MB per pesan.",
                            color=self.color_warning
                        ),
                        delete_after=10
                    )
                    return
                except discord.Forbidden:
                    pass

        if is_command:
            return

        guild_filters = self.get_guild_filters(message.guild.id)
        for bad_word in guild_filters.get("bad_words", []):
            if bad_word.lower() in message_content_lower:
                try:
                    await message.delete()
                except discord.Forbidden:
                    pass
                await message.channel.send(
                    embed=self._create_embed(description=f"🤬 Pesan dari {message.author.mention} dihapus karena mengandung kata kasar.", color=self.color_warning),
                    delete_after=8
                )
                return

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if payload.guild_id is None or payload.member is None or payload.member.bot: return

        guild = self.bot.get_guild(payload.guild_id)
        if not guild:
            return

        guild_settings = self.get_guild_settings(payload.guild_id)
        role_map = guild_settings.get("reaction_roles", {}).get(str(payload.message_id))

        if role_map and (role_id := role_map.get(str(payload.emoji))):
            if (role := guild.get_role(role_id)):
                try:
                    await payload.member.add_roles(role, reason="Reaction Role")
                except discord.Forbidden:
                    pass
                except Exception as e:
                    pass
            else:
                pass
        else:
            pass

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        if payload.guild_id is None: return
        guild = self.bot.get_guild(payload.guild_id)
        if not guild or not (member := guild.get_member(payload.user_id)) or member.bot: return

        guild_settings = self.get_guild_settings(payload.guild_id)
        role_map = guild_settings.get("reaction_roles", {}).get(str(payload.message_id))

        if role_map and (role_id := role_map.get(str(payload.emoji))):
            if (role := guild.get_role(role_id)):
                if role in member.roles:
                    try:
                        await member.remove_roles(role, reason="Reaction Role Removed")
                    except discord.Forbidden:
                        pass
                    except Exception as e:
                        pass
                else:
                    pass
            else:
                pass
        else:
            pass
