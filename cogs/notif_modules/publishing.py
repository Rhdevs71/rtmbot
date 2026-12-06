from .common import *
from .common import _extract_instagram_info, _extract_instagram_timestamp, _extract_tiktok_info, _extract_tiktok_timestamp, _extract_youtube_info, _get_youtube_video_id, is_same_wib_day
from .views import *


def _match_cache_id(target_id: str, id_list: list) -> bool:
    if not target_id or not id_list:
        return False
    if target_id in id_list:
        return True
    clean = target_id
    for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
        if target_id.startswith(pfx):
            clean = target_id[len(pfx):]
            break
    if clean in id_list:
        return True
    for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
        if f"{pfx}{clean}" in id_list:
            return True
    return False


class RadarPublishingMixin:
    async def _generate_jarkasih_hype(self, link_type, channel_name=None, video_title=None, video_desc=None, is_members_only=False):
        tipe_konten_map = {
            "live": "Live Streaming YouTube (Khusus Membership)" if is_members_only else "Live Streaming YouTube",
            "upload": "Video Baru YouTube (Khusus Membership)" if is_members_only else "Video Baru YouTube",
            "premier": "Premiere YouTube",
            "shorts": "YouTube Shorts",
            "tiktok": "Video TikTok",
            "tiktok_live": "Live Streaming TikTok",
            "instagram": "Postingan/Reel Instagram",
            "instagram_live": "Live Streaming Instagram"
        }
        tipe_konten = tipe_konten_map.get(link_type, "Konten Terbaru")

        info_lines = []
        if channel_name:
            info_lines.append(f"- Channel/Kreator: {channel_name}")
        if video_title:
            info_lines.append(f"- Judul: {video_title}")
        if video_desc:
            short_desc = video_desc.strip()[:300].replace("\n", " ")
            info_lines.append(f"- Ringkasan/Deskripsi: {short_desc}")

        context_str = "\n".join(info_lines) if info_lines else "Belum ada detail khusus."

        bot_name = self.bot.user.display_name if self.bot.user else "asisten server"
        prompt = f"""Kamu adalah {bot_name}, bot Discord server ini.
Tugas kamu membuat 1 kalimat notifikasi/sapaan santai dan asik buat warga server tentang {tipe_konten} yang baru rilis/dimulai.

Informasi konten:
{context_str}

Panduan gaya & aturan mutlak:
1. Hubungkan sapaan kamu secara alami dengan judul atau topik kontennya di atas. Jangan buat pujian kosong yang tidak nyambung dengan isi videonya.
2. Gunakan bahasa obrolan Discord/tongkrongan Indonesia yang asik, santai, dan luwes.
3. Sesuaikan dengan situasinya:
   - Kalau video santai/keseharian/vlog, sapa warga server dengan santai dan ajak nonton.
   - Kalau live streaming, ajak warga server langsung merapat ke live chat.
   - Kalau premiere, ajak warga server untuk standby dan pantau jadwal tayangnya sebelum mulai.
   - Kalau YouTube Shorts, ajak warga server nonton video pendek seru ini.
4. Singkat, padat (cukup 1-2 kalimat). Jangan pakai hashtag dan jangan tulis URL link di dalam teks karena link sudah disediakan di tombol.
5. PENTING: DILARANG KERAS menyertakan kalimat pembuka/basa-basi apapun seperti "Siap!", "Berikut adalah...", "Ini dia pengumumannya:", "Tentu!", atau tanda kutip pembuka/penutup.
6. LANGSUNG tulis isi kalimat notifikasinya dari kata pertama tanpa kata pengantar atau judul sama sekali.

Tulis LANGSUNG teks pengumumannya sekarang:"""

        if channel_name and video_title:
            if link_type == "live":
                fallback_text = f"Ada live streaming baru nih dari {channel_name} dengan judul '{video_title}'. Yuk langsung gabung ke live chat!"
            elif link_type == "premier":
                fallback_text = f"{channel_name} mau premiere video baru '{video_title}'. Jangan sampai kelewatan, yuk standby dan pantau jadwalnya!"
            elif link_type == "shorts":
                fallback_text = f"Ada YouTube Shorts baru nih dari {channel_name}: '{video_title}'. Yuk langsung tonton video pendek seru ini!"
            else:
                fallback_text = f"{channel_name} baru aja upload video baru: '{video_title}'. Yuk langsung tonton sekarang!"
        elif channel_name:
            fallback_text = f"Ada konten baru dari {channel_name}. Yuk langsung dicek dan tonton!"
        else:
            fallback_text = f"Ada {tipe_konten} baru nih. Yuk langsung cek dan tonton sekarang!"

        models_to_try = ['gemini-2.5-flash', 'gemini-3-flash-preview', 'gemini-2.5-flash-lite']

        for model_name in models_to_try:
            attempts = max(1, len(API_KEYS))
            for _ in range(attempts):
                try:
                    model = genai.GenerativeModel(model_name)
                    response = await asyncio.wait_for(model.generate_content_async(prompt), timeout=60.0)
                    if response and response.text:
                        cleaned = clean_ai_hype_text(response.text)
                        if cleaned:
                            return cleaned
                except asyncio.TimeoutError:
                    return fallback_text
                except google_exceptions.ResourceExhausted:
                    if rotate_api_key():
                        await asyncio.sleep(1)
                        continue
                    else:
                        break
                except Exception:
                    break

        return fallback_text

    def _get_processing_ids(self) -> set:
        if not hasattr(self, "_processing_ids") or self._processing_ids is None:
            self._processing_ids = set()
        return self._processing_ids

    def _is_uid_cached(self, unique_id: str) -> bool:
        if not unique_id:
            return False
        recent_ids = self.config.get("recent_video_ids", [])
        if _match_cache_id(unique_id, recent_ids):
            return True
        social_cog = self.bot.get_cog("SocialChecker")
        if social_cog and hasattr(social_cog, "cache"):
            if _match_cache_id(unique_id, social_cog.cache.get("posted_ids", [])):
                return True
        try:
            sc_cache_file = "data/social_checker_cache.json"
            if os.path.exists(sc_cache_file):
                with open(sc_cache_file, "r", encoding="utf-8") as f:
                    sc_data = json.load(f)
                    if _match_cache_id(unique_id, sc_data.get("posted_ids", [])):
                        return True
        except Exception:
            pass
        return False

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.id == self.bot.user.id or not message.guild:
            return

        paths_to_send = [data for data in self.config["notification_paths"].values() if data["source_id"] == message.channel.id]
        if not paths_to_send:
            return

        processing_ids = self._get_processing_ids()
        reserved_ids = []

        pre_url = self._extract_url_sync(message)
        if not pre_url:
            return
        pre_uid = self._get_unique_video_id(pre_url)
        if pre_uid:
            if pre_uid in processing_ids:
                return
            if self._is_uid_cached(pre_uid):
                if not getattr(message.author, "bot", False):
                    try:
                        await message.reply("⚠️ Tautan ini sudah pernah dikirim sebelumnya dan ada dalam cache. Tidak akan dikirim ulang untuk menghindari duplikasi.")
                    except Exception:
                        pass
                return
            processing_ids.add(pre_uid)
            reserved_ids.append(pre_uid)

        try:
            await self._process_notif_message(message, paths_to_send, pre_uid, processing_ids, reserved_ids)
        finally:
            for rid in reserved_ids:
                processing_ids.discard(rid)

    async def _process_notif_message(self, message, paths_to_send, pre_uid, processing_ids, reserved_ids):
        link_type, link_for_send = await self._get_link_from_url(message)
        if not link_type:
            return

        unique_id = self._get_unique_video_id(link_for_send)

        if unique_id and unique_id != pre_uid:
            if unique_id in processing_ids:
                return
            if self._is_uid_cached(unique_id):
                if not getattr(message.author, "bot", False):
                    try:
                        await message.reply("⚠️ Tautan ini sudah pernah dikirim sebelumnya dan ada dalam cache. Tidak akan dikirim ulang untuk menghindari duplikasi.")
                    except Exception:
                        pass
                return
            processing_ids.add(unique_id)
            reserved_ids.append(unique_id)

        if await self._should_skip_outdated_content(message, link_type, link_for_send, unique_id):
            return

        source_embed = message.embeds[0] if message.embeds else None

        youtube_title = None
        youtube_description = None
        youtube_thumbnail = None
        video_url = link_for_send
        youtube_channel = None

        if source_embed:
            if source_embed.title:
                youtube_title = source_embed.title
            if source_embed.description:
                youtube_description = source_embed.description
            if source_embed.thumbnail and source_embed.thumbnail.url:
                youtube_thumbnail = source_embed.thumbnail.url
            elif source_embed.image and source_embed.image.url:
                youtube_thumbnail = source_embed.image.url
            if source_embed.author and source_embed.author.name:
                youtube_channel = source_embed.author.name

        if link_type in ["live", "upload", "premier", "shorts"]:
            if not youtube_title or not youtube_thumbnail:
                import asyncio
                yt_t, yt_d, yt_th, yt_u, yt_c = await asyncio.to_thread(_extract_youtube_info, link_for_send)
                if not youtube_title and yt_t:
                    youtube_title = yt_t
                if not youtube_description and yt_d:
                    youtube_description = yt_d
                if not youtube_thumbnail and yt_th:
                    youtube_thumbnail = yt_th
                if not youtube_channel and yt_c:
                    youtube_channel = yt_c
        elif link_type in ["tiktok", "tiktok_live"]:
            if not youtube_title or not youtube_thumbnail:
                import asyncio
                tt_t, tt_d, tt_th, tt_u, tt_c = await asyncio.to_thread(_extract_tiktok_info, link_for_send)
                if not youtube_title and tt_t:
                    youtube_title = tt_t
                if not youtube_description and tt_d:
                    youtube_description = tt_d
                if not youtube_thumbnail and tt_th:
                    youtube_thumbnail = tt_th
                if not youtube_channel and tt_c:
                    youtube_channel = tt_c
        elif link_type in ["instagram", "instagram_live"]:
            if not youtube_title or not youtube_thumbnail:
                import asyncio
                ig_t, ig_d, ig_th, ig_u, ig_c = await asyncio.to_thread(_extract_instagram_info, link_for_send)
                if not youtube_title and ig_t:
                    youtube_title = ig_t
                if not youtube_description and ig_d:
                    youtube_description = ig_d
                if not youtube_thumbnail and ig_th:
                    youtube_thumbnail = ig_th
                if not youtube_channel and ig_c:
                    youtube_channel = ig_c

        clean_title = youtube_title if youtube_title else None
        if youtube_title:
            date_patterns = [
                r'\d{4}-\d{2}-\d{2}',
                r'\d{2}:\d{2}',
                r'\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4}'
            ]
            for pattern in date_patterns:
                clean_title = re.sub(pattern, '', clean_title).strip()

        desc_lower = f"{youtube_description or ''} {message.content or ''}".lower()
        is_members_only = (
            "membership" in desc_lower
            or "members-only" in desc_lower
            or "members only" in desc_lower
            or "/join" in desc_lower
        )

        ai_hype_text = await self._generate_jarkasih_hype(
            link_type,
            channel_name=youtube_channel,
            video_title=clean_title,
            video_desc=youtube_description,
            is_members_only=is_members_only,
        )

        sent_any = False
        for path_data in paths_to_send:
            target_channel_id = path_data["target_id"]
            config_msg = path_data.get("custom_messages", {}).get(link_type) or self.default_messages.get(link_type) or self.default_messages.get("upload")
            if not config_msg: continue

            try:
                target_channel = self.bot.get_channel(target_channel_id)
                if not target_channel:
                    try:
                        target_channel = await self.bot.fetch_channel(target_channel_id)
                    except Exception:
                        target_channel = None
                if not target_channel: continue

                final_content = config_msg.get('content')
                final_embed_title = config_msg.get('title')
                final_embed_description = config_msg.get('description')
                use_embed = config_msg.get('use_embed', True)

                if final_content and "{ai_hype}" in final_content:
                    final_content = final_content.replace("{ai_hype}", ai_hype_text)

                if link_type in ["live", "upload", "premier", "shorts", "tiktok", "tiktok_live"]:
                    default_title_fallback = "YouTube Shorts" if link_type == "shorts" else ("Video TikTok" if "tiktok" in link_type else "Video YouTube")
                    clean_title = youtube_title if youtube_title else default_title_fallback
                    if clean_title:
                        date_patterns = [
                            r'\d{4}-\d{2}-\d{2}',
                            r'\d{2}:\d{2}',
                            r'\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4}'
                        ]
                        for pattern in date_patterns:
                            clean_title = re.sub(pattern, '', clean_title).strip()
                        clean_title = re.sub(r'[\[\]]', '', clean_title)
                        try:
                            clean_title = emoji.replace_emoji(clean_title, replace='')
                        except Exception:
                            pass
                        clean_title = " ".join(clean_title.split())

                    if not final_content or final_content.strip() == "Ada video TikTok baru nih!":
                        final_content = "{ai_hype}"
                    if "{ai_hype}" in final_content:
                        final_content = final_content.replace("{ai_hype}", ai_hype_text)

                    if final_content:
                        final_content = final_content.replace("{judul}", clean_title)
                        final_content = final_content.replace("{url}", video_url if self._is_valid_url(video_url) else "")

                    if final_embed_title:
                        fallback_title = clean_title if clean_title else default_title_fallback
                        fallback_channel = youtube_channel if youtube_channel else ("Kreator TikTok" if "tiktok" in link_type else "Channel YouTube")
                        final_embed_title = final_embed_title.replace("{judul}", fallback_title).replace("$judul", fallback_title)
                        final_embed_title = final_embed_title.replace("{channel}", fallback_channel).replace("$channel", fallback_channel)
                        final_embed_title = final_embed_title.replace("{url}", video_url if self._is_valid_url(video_url) else "").replace("$url", video_url if self._is_valid_url(video_url) else "")
                        final_embed_title = final_embed_title.replace("{ai_hype}", ai_hype_text).replace("$ai_hype", ai_hype_text)
                    else:
                        final_embed_title = f"[{clean_title}]({video_url})" if self._is_valid_url(video_url) else clean_title

                    if final_embed_description:
                        fallback_title = clean_title if clean_title else default_title_fallback
                        fallback_channel = youtube_channel if youtube_channel else ("Kreator TikTok" if "tiktok" in link_type else "Channel YouTube")
                        fallback_desc = youtube_description if youtube_description else ""
                        desc_sub = fallback_desc[:1900] + ('...' if len(fallback_desc) > 1900 else '')
                        final_embed_description = final_embed_description.replace("{deskripsi}", desc_sub).replace("$deskripsi", desc_sub)
                        final_embed_description = final_embed_description.replace("{judul}", fallback_title).replace("$judul", fallback_title)
                        final_embed_description = final_embed_description.replace("{channel}", fallback_channel).replace("$channel", fallback_channel)
                        final_embed_description = final_embed_description.replace("{url}", video_url if self._is_valid_url(video_url) else "").replace("$url", video_url if self._is_valid_url(video_url) else "")
                        final_embed_description = final_embed_description.replace("{ai_hype}", ai_hype_text).replace("$ai_hype", ai_hype_text)
                    else:
                        final_embed_description = youtube_description[:1900] if youtube_description else link_for_send

                elif link_type in ["instagram", "instagram_live"]:
                    tipe_str = "Postingan Instagram"
                    if link_type == "instagram_live": tipe_str = "Instagram Live"
                    clean_title = youtube_title if youtube_title else tipe_str
                    clean_title = re.sub(r'[\[\]]', '', clean_title)
                    try:
                        clean_title = emoji.replace_emoji(clean_title, replace='')
                    except Exception:
                        pass
                    clean_title = " ".join(clean_title.split())

                    if not final_content:
                        final_content = "{ai_hype}"
                    if "{ai_hype}" in final_content:
                        final_content = final_content.replace("{ai_hype}", ai_hype_text)

                    if final_content:
                        final_content = final_content.replace("{judul}", clean_title)
                        if self._is_valid_url(link_for_send):
                            final_content = final_content.replace("{url}", link_for_send)

                    if final_embed_title:
                        fallback_channel = youtube_channel if youtube_channel else "Akun Instagram"
                        final_embed_title = final_embed_title.replace("{judul}", clean_title).replace("$judul", clean_title)
                        final_embed_title = final_embed_title.replace("{channel}", fallback_channel).replace("$channel", fallback_channel)
                        final_embed_title = final_embed_title.replace("{url}", video_url if self._is_valid_url(video_url) else "").replace("$url", video_url if self._is_valid_url(video_url) else "")
                        final_embed_title = final_embed_title.replace("{ai_hype}", ai_hype_text).replace("$ai_hype", ai_hype_text)
                    else:
                        final_embed_title = f"[{clean_title}]({link_for_send})" if self._is_valid_url(link_for_send) else clean_title

                    if final_embed_description:
                        fallback_desc = youtube_description if youtube_description else ""
                        desc_sub = fallback_desc[:1900] + ('...' if len(fallback_desc) > 1900 else '')
                        final_embed_description = final_embed_description.replace("{deskripsi}", desc_sub).replace("$deskripsi", desc_sub)
                        final_embed_description = final_embed_description.replace("{judul}", clean_title).replace("$judul", clean_title)
                        final_embed_description = final_embed_description.replace("{url}", video_url if self._is_valid_url(video_url) else "").replace("$url", video_url if self._is_valid_url(video_url) else "")
                    else:
                        final_embed_description = youtube_description[:1900] if youtube_description else link_for_send

                if use_embed:
                    message_content = final_content if final_content else ai_hype_text
                else:
                    if final_content and "{url}" not in final_content:
                        message_content = f"{final_content}\n{link_for_send}"
                    elif not final_content:
                        message_content = f"{ai_hype_text}\n{link_for_send}"
                    else:
                        message_content = final_content

                button_label = config_msg.get('button_label', 'Tonton Konten')
                button_style_value = config_msg.get('button_style', discord.ButtonStyle.primary.value)
                try:
                    button_style = discord.ButtonStyle(button_style_value)
                except ValueError:
                    button_style = discord.ButtonStyle.primary

                if link_type in ["live", "upload", "premier", "shorts", "tiktok", "tiktok_live", "instagram", "instagram_live"] and use_embed:
                    from cogs.v2_layout import build_v2_card, send_v2_message

                    desc_text = ""
                    if final_embed_description:
                        desc_text += f"{final_embed_description}"

                    desc_text = desc_text.strip()
                    if not desc_text:
                        desc_text = link_for_send

                    if "tiktok" in link_type:
                        default_btn_label = "Tonton di TikTok"
                    elif "instagram" in link_type:
                        default_btn_label = "Lihat di Instagram"
                    else:
                        default_btn_label = "Tonton Shorts" if link_type == "shorts" else ("Tonton di YouTube" if link_type in ["live", "upload", "premier"] else "Tonton Konten")
                    actual_button_label = config_msg.get('button_label') or default_btn_label

                    buttons = [{
                        "style": 5,
                        "label": actual_button_label,
                        "url": link_for_send
                    }]

                    if link_type in ["live", "upload", "premier", "shorts"]:
                        vid_id = _get_youtube_video_id(link_for_send)
                        if vid_id and not youtube_thumbnail and config_msg.get('embed_thumbnail', True):
                            youtube_thumbnail = f"https://img.youtube.com/vi/{vid_id}/maxresdefault.jpg"

                    files = None
                    attachment_fn = None
                    if youtube_thumbnail and config_msg.get('embed_thumbnail', True):
                        try:
                            import io
                            dl_headers = {
                                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                            }
                            if "tiktok" in link_type:
                                dl_headers["Referer"] = "https://www.tiktok.com/"
                            elif "instagram" in link_type:
                                dl_headers["Referer"] = "https://www.instagram.com/"
                            timeout = aiohttp.ClientTimeout(total=10)
                            async with aiohttp.ClientSession(timeout=timeout, headers=dl_headers) as session:
                                async with session.get(youtube_thumbnail) as img_resp:
                                    if img_resp.status == 200:
                                        img_bytes = await img_resp.read()
                                        if img_bytes:
                                            files = [discord.File(io.BytesIO(img_bytes), filename="thumbnail.jpg")]
                                            attachment_fn = "thumbnail.jpg"
                        except Exception:
                            files = None
                            attachment_fn = None

                    try:
                        final_embed_title = emoji.replace_emoji(final_embed_title, replace="").strip()
                        final_embed_title = re.sub(r"\[\s+", "[", final_embed_title)
                        final_embed_title = re.sub(r"\s+\]", "]", final_embed_title)
                    except Exception:
                        pass

                    card = build_v2_card(
                        title=final_embed_title,
                        description=desc_text,
                        fields=None,
                        color=None,
                        buttons=buttons,
                        attachment_filename=attachment_fn,
                        media_url=youtube_thumbnail if not attachment_fn else None
                    )
                    v2_sent = False
                    try:
                        resp = await send_v2_message(self.bot, target_channel.id, [card], files=files, content=message_content)
                        if resp and not (isinstance(resp, dict) and "error_msg" in resp):
                            v2_sent = True
                            if link_type in ["live", "tiktok_live", "instagram_live"]:
                                await self._try_auto_publish(target_channel, resp)
                            await self._log_notification_dispatch(target_channel, link_type, clean_title or youtube_title or video_title, link_for_send, unique_id)
                    except Exception as err:
                        with open("notif_v2_error.txt", "a") as f:
                            f.write(f"V2 Error: {err}\n")

                    if not v2_sent:
                        fallback_view = discord.ui.View()
                        fallback_btn = discord.ui.Button(label=actual_button_label, style=button_style, url=link_for_send)
                        fallback_view.add_item(fallback_btn)
                        send_text = message_content if message_content else ai_hype_text
                        if link_for_send not in send_text:
                            send_text = f"{send_text}\n{link_for_send}"
                        fallback_msg = await target_channel.send(content=send_text, view=fallback_view)
                        if link_type in ["live", "tiktok_live", "instagram_live"]:
                            await self._try_auto_publish(target_channel, fallback_msg)
                        await self._log_notification_dispatch(target_channel, link_type, clean_title or youtube_title or video_title, link_for_send, unique_id)
                    sent_any = True
                else:
                    embed = None
                    if use_embed:
                        embed_color_hex = config_msg.get('embed_color', '#3498db')
                        try:
                            embed_color = discord.Color(int(embed_color_hex.strip("#"), 16))
                        except:
                            embed_color = discord.Color.blue()

                        if final_embed_title or final_embed_description:
                             embed = discord.Embed(title=final_embed_title, description=final_embed_description, color=embed_color)

                             if link_type in ["live", "upload", "premier"] and config_msg.get('embed_thumbnail', True) and youtube_thumbnail:
                                  embed.set_image(url=youtube_thumbnail)

                             if message_content is None:
                                 message_content = None
                        else:
                             message_content = final_content if final_content else link_for_send
                             if not final_content:
                                  message_content = link_for_send
                             embed = None

                    view = discord.ui.View()
                    button = discord.ui.Button(label=button_label, style=button_style, url=link_for_send)
                    view.add_item(button)

                    embed_msg = await target_channel.send(content=message_content, embed=embed, view=view)
                    if link_type in ["live", "tiktok_live", "instagram_live"]:
                        await self._try_auto_publish(target_channel, embed_msg)
                    await self._log_notification_dispatch(target_channel, link_type, clean_title or youtube_title or video_title, link_for_send, unique_id)
                    sent_any = True

            except Exception as e:
                import traceback
                print(f"[NOTIF ERROR] {e}")
                traceback.print_exc()

        if unique_id and sent_any:
            await self._commit_uid_to_caches(unique_id)

    async def _commit_uid_to_caches(self, unique_id: str):
        if "recent_video_ids" not in self.config:
            self.config["recent_video_ids"] = []
        if not _match_cache_id(unique_id, self.config["recent_video_ids"]):
            self.config["recent_video_ids"].append(unique_id)
            if len(self.config["recent_video_ids"]) > 999:
                self.config["recent_video_ids"].pop(0)
            if hasattr(self, "save_config_async"):
                await self.save_config_async()
            else:
                await asyncio.to_thread(self.save_config)

        social_cog = self.bot.get_cog("SocialChecker")
        if social_cog:
            try:
                clean_id = unique_id
                for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
                    if unique_id.startswith(pfx):
                        clean_id = unique_id[len(pfx):]
                        break
                if hasattr(social_cog, "_mark_posted_id_mem") and hasattr(social_cog, "_flush_cache_async"):
                    social_cog._mark_posted_id_mem(clean_id)
                    await social_cog._flush_cache_async()
                elif hasattr(social_cog, "_record_posted_id"):
                    await asyncio.to_thread(social_cog._record_posted_id, clean_id)
            except Exception:
                pass

    async def _should_skip_outdated_content(self, message, link_type: str, link_for_send: str, unique_id: Optional[str]) -> bool:
        pub_ts = 0
        skip_reason = "Konten ini"
        if link_type in ["live", "upload", "premier", "shorts"]:
            vid = _get_youtube_video_id(link_for_send)
            if vid:
                yt_status = await self._fetch_youtube_publish_status(vid)
                if yt_status.get("is_live_active"):
                    return False
                if link_type == "premier" and yt_status.get("is_upcoming"):
                    return False
                pub_ts = yt_status.get("timestamp", 0)
        elif link_type == "tiktok":
            pub_ts = await asyncio.to_thread(_extract_tiktok_timestamp, link_for_send)
            skip_reason = "Video TikTok ini"
        elif link_type == "instagram":
            pub_ts = await asyncio.to_thread(_extract_instagram_timestamp, link_for_send)
            skip_reason = "Postingan Instagram ini"

        if pub_ts > 0 and not is_same_wib_day(pub_ts):
            if unique_id:
                await self._commit_uid_to_caches(unique_id)
            if not getattr(message.author, "bot", False):
                try:
                    await message.reply(f"⏭️ {skip_reason} dirilis bukan pada tanggal hari ini (WIB), dilewati agar tidak terjadi repost setelah reset cache.")
                except Exception:
                    pass
            return True
        return False

    async def _log_notification_dispatch(self, channel, link_type, title, url, unique_id):
        logger_fn = getattr(self.bot, "send_notification_dispatch_log", None)
        if logger_fn:
            try:
                ch_name = getattr(channel, "name", str(getattr(channel, "id", "Unknown")))
                g_name = getattr(channel.guild, "name", "N/A") if hasattr(channel, "guild") and channel.guild else "N/A"
                await logger_fn(
                    source="Content Radar (cogs.notif)",
                    platform=link_type or "Unknown",
                    title=title or url or "Konten Baru",
                    url=url or "",
                    content_id=unique_id or "N/A",
                    channel_name=ch_name,
                    guild_name=g_name
                )
            except Exception:
                pass

    async def _try_auto_publish(self, channel, message_or_id):
        is_news = False
        if hasattr(channel, "is_news") and callable(channel.is_news):
            is_news = channel.is_news()
        elif hasattr(channel, "type"):
            is_news = str(channel.type) == "news" or getattr(channel.type, "name", "") == "news"

        if not is_news:
            return

        try:
            await asyncio.sleep(0.5)
            msg = None
            if isinstance(message_or_id, discord.Message):
                msg = message_or_id
            elif isinstance(message_or_id, (int, str)):
                msg = await channel.fetch_message(int(message_or_id))
            elif isinstance(message_or_id, dict) and "id" in message_or_id:
                msg = await channel.fetch_message(int(message_or_id["id"]))

            if msg and hasattr(msg, "publish"):
                my_perms = channel.permissions_for(channel.guild.me) if hasattr(channel, "guild") and channel.guild else None
                if my_perms is None or (my_perms.send_messages and my_perms.manage_messages):
                    await msg.publish()
        except Exception:
            pass
