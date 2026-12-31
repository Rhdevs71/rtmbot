from .common import *
from .views import *
from .new_year_card import (
    NewYearBroadcastStore,
    NewYearStudioView,
    WIB_TZ,
    _is_owner_user,
    dispatch_newyear_broadcast,
    edit_newyear_card_v2_message,
    find_safe_public_channel,
    parse_wib_datetime_input,
    send_newyear_card_v2_to_channel,
)


class BroadcastPublishingMixin:
    @commands.command(aliases=['swh'])
    @commands.has_permissions(manage_webhooks=True)
    async def send_webhook(self, ctx, *channels: str):
        try: await ctx.message.delete()
        except: pass
        targets = []
        for c in channels:
            cid = re.sub(r'\D', '', c)
            if cid:
                ch = self.bot.get_channel(int(cid)) or await self.bot.fetch_channel(int(cid))
                if ch: targets.append(ch)
        if not targets: targets = [ctx.channel]
        view = WebhookConfigView(self.bot, targets)
        msg = await ctx.send(embed=view.build_embed(), view=view)
        view.message = msg

    @commands.command(aliases=['eb'])
    @commands.has_permissions(manage_messages=True)
    async def edit_broadcast(self, ctx, msg_id: int, channel_id: str = None):
        try: await ctx.message.delete()
        except: pass
        cid = int(re.sub(r'\D', '', channel_id)) if channel_id else ctx.channel.id
        ch = self.bot.get_channel(cid) or await self.bot.fetch_channel(cid)
        try:
            msg = await ch.fetch_message(msg_id)
            cfg = {'content': msg.content}
            if msg.embeds:
                e = msg.embeds[0]
                cfg.update({'title': e.title, 'desc': e.description, 'color': f"#{e.color.value:06x}" if e.color else None, 'media_url': e.image.url if e.image else None})
            view = WebhookConfigView(self.bot, [ch], cfg, msg_id)
            m = await ctx.send(embed=view.build_embed(), view=view)
            view.message = m
        except:
            await ctx.send("Pesan gagal diambil.", ephemeral=True, delete_after=5)

    @commands.command(name='announcement')
    @commands.has_permissions(manage_messages=True)
    async def announcement(self, ctx, channel_id: str = None):
        try: await ctx.message.delete()
        except Exception: pass
        target = await self.get_target_channel(ctx, channel_id)
        if not target or not isinstance(target, discord.TextChannel):
            return await ctx.send("Kanal tidak valid.", ephemeral=True, delete_after=5)
        view = AnnouncementConfigView(self.bot, target)
        msg = await ctx.send(embed=view.build_embed(), view=view)
        view.message = msg

    @commands.command(name='send_media', aliases=['sm'])
    @commands.has_permissions(manage_messages=True)
    async def send_media(self, ctx, channel_id: str = None):
        target = await self.get_target_channel(ctx, channel_id)
        if not target:
            return await ctx.send("Kanal tujuan tidak valid.", delete_after=5)

        source_msg = None

        if ctx.message.attachments:
            source_msg = ctx.message
        elif ctx.message.reference:
            try:
                source_msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                if not source_msg.attachments:
                    return await ctx.send("Pesan yang dibalas tidak memiliki media.", delete_after=5)
            except Exception:
                return await ctx.send("Pesan yang dibalas tidak ditemukan.", delete_after=5)
        else:
            prompt_msg = await ctx.send(f"Kirim foto/video kamu sekarang di sini untuk diteruskan ke {target.mention}.\nWaktu tunggumu **3 menit** (biar aman pas upload).\nKetik `batal` buat cancel.")

            def check(m):
                return m.author == ctx.author and m.channel == ctx.channel

            try:
                msg = await self.bot.wait_for('message', timeout=180.0, check=check)
                if msg.content.strip().lower() == 'batal':
                    try: await prompt_msg.delete()
                    except: pass
                    try: await msg.delete()
                    except: pass
                    return await ctx.send("Operasi dibatalkan.", delete_after=5)

                if not msg.attachments:
                    try: await prompt_msg.delete()
                    except: pass
                    return await ctx.send("Gagal: Pesanmu barusan gak ada file/media-nya.", delete_after=5)

                source_msg = msg
                try: await prompt_msg.delete()
                except: pass
            except asyncio.TimeoutError:
                try: await prompt_msg.delete()
                except: pass
                return await ctx.send("Waktu habis. Proses dibatalkan otomatis.", delete_after=5)

        processing_msg = await ctx.send("Sedang memproses dan mengirim media...")
        try:
            files = []
            for attachment in source_msg.attachments:
                files.append(await attachment.to_file())

            content_to_send = source_msg.content
            if content_to_send and content_to_send.startswith(('!send_media', '!sm')):
                if channel_id:
                    content_to_send = content_to_send.replace(f'!send_media {channel_id}', '').replace(f'!sm {channel_id}', '').strip()
                else:
                    content_to_send = content_to_send.replace('!send_media', '').replace('!sm', '').strip()
                if not content_to_send:
                    content_to_send = None

            await target.send(content=content_to_send, files=files)
            await processing_msg.edit(content=f"✅ Media berhasil terkirim ke {target.mention}!", delete_after=5)

            try: await ctx.message.delete()
            except: pass
            if source_msg.id != ctx.message.id:
                try: await source_msg.delete()
                except: pass
        except Exception as e:
            await processing_msg.edit(content=f"❌ Gagal mengirim media: {e}", delete_after=10)

    async def _resolve_tahunbaru_edit_target(self, ctx, raw_arg: str):
        text = (raw_arg or "").strip()
        link_match = re.search(
            r"https?://(?:[\w.-]+\.)?discord(?:app)?\.com/channels/\d+/(\d+)/(\d+)",
            text,
        )
        if link_match:
            ch_id = int(link_match.group(1))
            msg_id = int(link_match.group(2))
            ch = self.bot.get_channel(ch_id)
            if not ch:
                try:
                    ch = await self.bot.fetch_channel(ch_id)
                except Exception:
                    ch = None
            return ch, msg_id

        ch_mention = re.search(r"<#(\d+)>", text)
        target_ch = None
        if ch_mention:
            ch_id = int(ch_mention.group(1))
            target_ch = self.bot.get_channel(ch_id)
            if not target_ch:
                try:
                    target_ch = await self.bot.fetch_channel(ch_id)
                except Exception:
                    target_ch = None
            text = (text[:ch_mention.start()] + " " + text[ch_mention.end():]).strip()

        snowflakes = re.findall(r"\b(\d{15,22})\b", text)
        if len(snowflakes) >= 2 and not target_ch:
            first_id, second_id = int(snowflakes[0]), int(snowflakes[1])
            ch1 = self.bot.get_channel(first_id)
            ch2 = self.bot.get_channel(second_id)
            if ch1 and not ch2:
                return ch1, second_id
            if ch2 and not ch1:
                return ch2, first_id
            return ctx.channel, first_id

        if len(snowflakes) == 1:
            return (target_ch or ctx.channel), int(snowflakes[0])

        if getattr(ctx.message, "reference", None) and getattr(ctx.message.reference, "message_id", None):
            return (target_ch or ctx.channel), int(ctx.message.reference.message_id)

        return None, None

    @commands.command(name='tahunbaru', aliases=['newyear', 'nycard'])
    async def tahunbaru_cmd(self, ctx, action: str = None, *, arg: str = None):
        if not _is_owner_user(self.bot, ctx.author):
            return

        store = getattr(self, 'newyear_store', None) or NewYearBroadcastStore(self.bot)
        cfg = await asyncio.to_thread(store.load_config)
        act = (action or "").strip().lower()

        if act in ('test', 'tes', 'preview'):
            if not ctx.guild:
                return await ctx.send("Jalankan `!tahunbaru test` di dalam server untuk melihat preview kartu.")
            test_cfg = dict(cfg)
            test_cfg['ping_everyone'] = False
            ok = await send_newyear_card_v2_to_channel(self.bot, ctx.guild, ctx.channel.id, test_cfg)
            if not ok:
                await ctx.send("❌ Gagal mengirim preview Kartu Tahun Baru di channel ini.")
            return

        if act == 'reset':
            cfg['sent_guilds'] = []
            await asyncio.to_thread(store.save_config, cfg)
            return await ctx.send("✅ Daftar status terkirim (`sent_guilds`) berhasil direset.")

        if act in ('set', 'channel'):
            target_ch = None
            raw_target = (arg or "").strip()
            cid = re.sub(r'\D', '', raw_target)
            if cid:
                target_ch = self.bot.get_channel(int(cid))
                if not target_ch:
                    try:
                        target_ch = await self.bot.fetch_channel(int(cid))
                    except Exception:
                        target_ch = None
            elif ctx.guild and raw_target:
                clean_name = raw_target.lstrip('#').lower()
                target_ch = discord.utils.get(ctx.guild.text_channels, name=clean_name)
            elif ctx.guild:
                target_ch = ctx.channel

            if not target_ch or not getattr(target_ch, 'guild', None):
                return await ctx.send("❌ Channel tidak ditemukan. Gunakan `!tahunbaru set #channel` atau `!tahunbaru set <channel_id>`.")

            gid_str = str(target_ch.guild.id)
            cfg.setdefault('channel_map', {})[gid_str] = target_ch.id
            cfg['skipped_guilds'] = [x for x in cfg.get('skipped_guilds', []) if str(x) != gid_str]
            await asyncio.to_thread(store.save_config, cfg)
            return await ctx.send(f"✅ Tujuan Kartu Tahun Baru untuk **{target_ch.guild.name}** ditetapkan ke {target_ch.mention}.")

        if act == 'skip':
            target_gid = re.sub(r'\D', '', arg or '') or (str(ctx.guild.id) if ctx.guild else '')
            if not target_gid:
                return await ctx.send("❌ Sebutkan ID server atau jalankan di dalam server (`!tahunbaru skip`).")
            skips = [str(x) for x in cfg.get('skipped_guilds', [])]
            if target_gid in skips:
                cfg['skipped_guilds'] = [x for x in skips if x != target_gid]
                await asyncio.to_thread(store.save_config, cfg)
                return await ctx.send(f"✅ Server `{target_gid}` kembali diikutsertakan dalam broadcast Tahun Baru.")
            skips.append(target_gid)
            cfg['skipped_guilds'] = skips
            await asyncio.to_thread(store.save_config, cfg)
            return await ctx.send(f"⏭️ Server `{target_gid}` ditandai untuk dilewati.")

        if act in ('jadwal', 'schedule', 'jam'):
            raw_time = (arg or "").strip()
            if not raw_time:
                return await ctx.send("Format: `!tahunbaru jadwal 00:00` atau `!tahunbaru jadwal 01-01-2027 00:00`")
            parsed = parse_wib_datetime_input(raw_time)
            if not parsed:
                return await ctx.send("❌ Format jam WIB tidak valid. Contoh: `!tahunbaru jadwal 00:00` atau `!tahunbaru jadwal 01-01-2027 00:00`.")
            cfg['scheduled_wib'] = parsed.isoformat()
            cfg['enabled'] = True
            await asyncio.to_thread(store.save_config, cfg)
            return await ctx.send(f"✅ Jadwal kirim otomatis Kartu Tahun Baru **AKTIF** pada `{parsed.strftime('%d-%m-%Y %H:%M WIB')}`.")

        if act in ('kirim', 'send', 'broadcast', 'semua'):
            status_msg = await ctx.send("🚀 Memulai kirim manual serentak Kartu Tahun Baru ke semua server target...")
            sent_ok, failed = await dispatch_newyear_broadcast(self.bot, store, cfg, respect_sent=True)
            cfg['enabled'] = False
            await asyncio.to_thread(store.save_config, cfg)
            return await status_msg.edit(
                content=(
                    f"✅ Broadcast manual selesai! Terkirim ke **{sent_ok}** server"
                    + (f" (gagal: {failed})" if failed else "")
                    + ".\n⏸️ Jadwal loop otomatis WIB telah **dimatikan** agar tidak mengirim ulang."
                )
            )

        if act in ('edit', 'fix', 'perbaiki'):
            target_ch, msg_id = await self._resolve_tahunbaru_edit_target(ctx, arg)
            if not target_ch or not msg_id:
                return await ctx.send(
                    "❌ Target pesan tidak ditemukan.\n"
                    "Gunakan salah satu:\n"
                    "• `!tahunbaru edit <link_pesan_discord>`\n"
                    "• `!tahunbaru edit <message_id>` *(di channel yang sama)*\n"
                    "• `!tahunbaru edit <message_id> <#channel>`\n"
                    "• Balas pesan target lalu ketik `!tahunbaru edit`"
                )
            try:
                target_msg = await target_ch.fetch_message(int(msg_id))
            except Exception as e:
                return await ctx.send(f"❌ Pesan `{msg_id}` di {target_ch.mention} tidak dapat diakses: `{e}`")

            if self.bot.user and getattr(target_msg.author, 'id', None) != self.bot.user.id:
                return await ctx.send("❌ Pesan target bukan dikirim oleh bot ini sehingga tidak bisa diedit.")

            target_guild = getattr(target_ch, 'guild', None) or ctx.guild
            if not target_guild:
                return await ctx.send("❌ Server target tidak ditemukan.")

            had_everyone = "@everyone" in (target_msg.content or "")
            if not had_everyone and getattr(target_msg, 'components', None):
                try:
                    comp_dump = " ".join(str(getattr(c, 'to_dict', lambda: c)()) for c in target_msg.components)
                    had_everyone = "@everyone" in comp_dump
                except Exception:
                    had_everyone = False

            ok = await edit_newyear_card_v2_message(
                self.bot,
                target_guild,
                target_ch.id,
                target_msg.id,
                cfg,
                keep_everyone_text=had_everyone,
            )
            if ok:
                return await ctx.send(
                    f"✅ Kartu Tahun Baru pada pesan `{target_msg.id}` di {target_ch.mention} (**{target_guild.name}**) berhasil diperbarui tanpa ping ulang."
                )
            return await ctx.send(f"❌ Gagal mengedit pesan `{target_msg.id}` di {target_ch.mention}.")

        if act in ('cek', 'list', 'status'):
            view = NewYearStudioView(self.bot, store, ctx.guild, ctx.author)
            lines = []
            sent_set = set(str(x) for x in cfg.get('sent_guilds', []))
            for idx, g in enumerate(getattr(self.bot, 'guilds', []), 1):
                mode_k, ch_obj = view._resolve_guild_target_info(g)
                sent_tag = " [TERKIRIM]" if str(g.id) in sent_set else ""
                if mode_k == 'skipped':
                    st = "⏭️ Dilewati"
                elif mode_k == 'manual' and ch_obj:
                    st = f"✅ <#{ch_obj.id}> (Manual)"
                elif mode_k == 'auto' and ch_obj:
                    st = f"🪄 <#{ch_obj.id}> (Auto)"
                else:
                    st = "⚠️ Belum ada channel publik"
                lines.append(f"`{idx}.` **{g.name}** (`{g.id}`) → {st}{sent_tag}")
            embed = discord.Embed(
                title="📋 Status Target Kartu Tahun Baru",
                description="\n".join(lines)[:4000] if lines else "Bot belum berada di server mana pun.",
                color=0xEED595,
            )
            return await ctx.send(embed=embed)

        view = NewYearStudioView(self.bot, store, ctx.guild, ctx.author)
        await ctx.send(embed=view.build_embed(), view=view)
