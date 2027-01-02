from .common import *
from .common import _get_proxy_for_platform
from .views import *


async def _read_aiohttp_limited(resp, max_bytes: int) -> Optional[bytes]:
    """Baca seluruh body aiohttp sampai EOF tanpa melampaui batas byte."""
    c_len = getattr(resp, "content_length", None)
    if c_len is not None and c_len > max_bytes:
        return None
    if hasattr(resp, "content") and hasattr(resp.content, "iter_chunked"):
        chunks = []
        total = 0
        async for chunk in resp.content.iter_chunked(65536):
            total += len(chunk)
            if total > max_bytes:
                return None
            chunks.append(chunk)
        raw = b"".join(chunks)
    else:
        raw = await resp.read()
        if raw and len(raw) > max_bytes:
            return None
    if not raw:
        return None
    if c_len is not None and len(raw) < int(c_len):
        return None
    return raw


def _validate_or_convert_preview_image(raw: Optional[bytes]) -> Optional[bytes]:
    """Pastikan bytes gambar utuh (tidak terpotong) dan valid untuk Discord."""
    if not raw:
        return None
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as img:
            img.load()
            fmt = (img.format or "").upper()
            if fmt in ("JPEG", "PNG", "GIF", "WEBP"):
                if fmt == "JPEG" and raw.rfind(b"\xff\xd9") == -1:
                    return None
                return raw
            out = io.BytesIO()
            rgb = img.convert("RGB") if img.mode not in ("RGB", "L") else img
            rgb.save(out, format="JPEG", quality=90)
            converted = out.getvalue()
            return converted if converted else None
    except Exception:
        return None


class SocialCheckerPublishingMixin:
    async def _download_media_bytes(
        self,
        media_url: str,
        referer: Optional[str] = None,
        max_bytes: int = 10 * 1024 * 1024,
        timeout_sec: float = 10.0,
        curl_fallback: bool = False,
        accept: Optional[str] = None,
        require_image: bool = False,
        proxy: Optional[str] = None,
    ) -> Optional[bytes]:
        """Unduh bytes media dari CDN via aiohttp, dengan fallback curl_cffi bila perlu."""
        if not media_url:
            return None
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        }
        if referer:
            headers["Referer"] = referer
        if accept:
            headers["Accept"] = accept
        try:
            timeout = aiohttp.ClientTimeout(total=timeout_sec)
            async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                async with session.get(media_url, proxy=proxy) as resp:
                    if resp.status == 200:
                        raw = await _read_aiohttp_limited(resp, max_bytes)
                        if raw:
                            if require_image:
                                img_b = _validate_or_convert_preview_image(raw)
                                if img_b:
                                    return img_b
                            else:
                                return raw
                        elif not require_image:
                            return None
        except Exception:
            pass
        if not curl_fallback:
            return None

        def _curl_dl():
            try:
                from curl_cffi import requests as cffi_requests
                with cffi_requests.Session(impersonate="chrome") as sess:
                    if proxy:
                        sess.proxies = {"http": proxy, "https": proxy}
                    r = sess.get(media_url, headers=headers, timeout=int(timeout_sec))
                    if r.status_code == 200 and r.content and len(r.content) <= max_bytes:
                        raw_c = bytes(r.content)
                        cl_hdr = r.headers.get("Content-Length")
                        if cl_hdr and str(cl_hdr).isdigit() and len(raw_c) < int(cl_hdr):
                            return None
                        return _validate_or_convert_preview_image(raw_c) if require_image else raw_c
            except Exception:
                pass
            return None

        return await self._run_blocking(_curl_dl)

    async def _send_content_card(self, target: dict, content_data: dict):
        if self._is_social_blocked() and not content_data.get("force_test", False):
            return False
        target_ch_id = target.get("target_channel_id")
        if not target_ch_id:
            return False
        channel = self.bot.get_channel(target_ch_id)
        if not channel:
            try:
                channel = await self.bot.fetch_channel(target_ch_id)
            except Exception:
                return False

        creator = html_lib.unescape(str(content_data.get("creator") or "")).strip()
        if creator in ("Instagram Creator", "Creator"):
            creator = ""
        if not creator and str(target.get("platform") or "") not in ("instagram", "threads"):
            creator = str(target.get("display_name") or "Creator")
        title = html_lib.unescape(str(content_data.get("title", "") or ""))
        url = content_data.get("url", "")
        platform = target.get("platform", "youtube")
        is_live = content_data.get("is_live", False)
        is_story = content_data.get("is_story", False)
        is_reel = content_data.get("is_reel", False)
        is_short = content_data.get("is_short", False) or "/shorts/" in url
        is_premiere = content_data.get("is_premiere", False)
        is_upcoming = content_data.get("is_upcoming", False)
        is_community = content_data.get("content_type") == "community_post"
        thumbnail = content_data.get("thumbnail")

        if not content_data.get("force_test", False):
            if platform == "instagram":
                if is_story and not target.get("stories_enabled", True):
                    return False
                if is_reel and not target.get("reels_enabled", True):
                    return False
                if not is_story and not is_reel and not target.get("feed_enabled", True):
                    return False
            elif platform == "tiktok":
                if is_live and (target.get("is_clipper") or not target.get("live_enabled", True)):
                    return False
                if not is_live and not target.get("video_enabled", True):
                    return False
            elif platform == "youtube":
                if is_community:
                    if not target.get("community_enabled", True):
                        return False
                elif is_live:
                    if not target.get("live_enabled", True):
                        return False
                elif is_short:
                    if not target.get("shorts_enabled", True):
                        return False
                elif not target.get("video_enabled", True):
                    return False

        if platform == "instagram" and not is_story and not content_data.get("_ig_enriched"):
            enriched = await self._enrich_instagram_media(content_data)
            if enriched:
                content_data.update(enriched)
                thumbnail = content_data.get("thumbnail") or thumbnail
                is_reel = content_data.get("is_reel", is_reel)
                if not creator and enriched.get("creator"):
                    creator = html_lib.unescape(str(enriched["creator"])).strip()
                    if creator in ("Instagram Creator", "Creator"):
                        creator = ""
                if (not title or title in ("Reels Baru", "Postingan Baru")) and enriched.get("description"):
                    title = html_lib.unescape(str(enriched["description"])).strip()

        tt_enriched_done = False
        if platform == "tiktok" and not is_live:
            if not thumbnail or not title or title.startswith("TikTok Video by @"):
                enriched = await self._enrich_tiktok_media(content_data)
                tt_enriched_done = True
                if enriched and (enriched.get("thumbnail") or enriched.get("title")):
                    content_data.update(enriched)
                    thumbnail = content_data.get("thumbnail") or thumbnail
                    title = content_data.get("title") or title
                    creator = content_data.get("creator") or creator
                else:
                    return False

        if platform == "instagram" and is_story and not content_data.get("video_url") and not thumbnail:
            story_media_url, is_v = await self._try_fetch_story_media(creator or target.get("identifier"))
            if story_media_url:
                if is_v:
                    content_data["video_url"] = story_media_url
                else:
                    content_data["thumbnail"] = story_media_url
                    thumbnail = story_media_url

        desc = html_lib.unescape(str(content_data.get("description") or title or url))
        desc = clean_hyperlink_title(desc) if desc else ""

        if platform == "threads":
            clean_card_title = f"Postingan Threads @{creator}" if creator else "Postingan Threads Baru"
        elif platform == "instagram":
            if is_story:
                clean_card_title = f"Story Baru @{creator}" if creator else "Story Baru"
            elif is_reel:
                clean_card_title = f"Reels Baru @{creator}" if creator else "Reels Baru"
            else:
                clean_card_title = f"Postingan Baru @{creator}" if creator else "Postingan Baru"
        elif platform == "tiktok":
            clean_card_title = f"Live Streaming @{creator}" if is_live else (clean_hyperlink_title(title) if title and not title.startswith("TikTok Video by @") else f"Video TikTok @{creator}")
        else:
            if is_community:
                clean_card_title = f"Post Komunitas {creator}"
            elif is_premiere and is_upcoming:
                clean_card_title = clean_hyperlink_title(title) or f"Premiere YouTube {creator}"
            elif is_live:
                clean_card_title = clean_hyperlink_title(title) or f"Live Streaming {creator}"
                if content_data.get("is_members_only") and "member" not in clean_card_title.lower():
                    clean_card_title = f"[Members-Only] {clean_card_title}"
            elif is_short:
                clean_card_title = clean_hyperlink_title(title) or f"Shorts YouTube {creator}"
            else:
                clean_card_title = clean_hyperlink_title(title) or f"Video YouTube {creator}"
        clean_card_title = clean_hyperlink_title(clean_card_title)

        preview_img_bytes = None
        media_list = content_data.get("media_list") or []
        candidate_img_urls = []
        seen_img_urls = set()

        def _push_img_candidate(u):
            if isinstance(u, str):
                su = u.strip()
                if su.startswith(("http://", "https://")) and su not in seen_img_urls:
                    seen_img_urls.add(su)
                    candidate_img_urls.append(su)

        _push_img_candidate(thumbnail)
        for cu in (content_data.get("thumbnail_candidates") or []):
            _push_img_candidate(cu)
        if not candidate_img_urls and media_list:
            first_m = media_list[0]
            _push_img_candidate(first_m.get("url") if isinstance(first_m, dict) else str(first_m))

        img_proxy = _get_proxy_for_platform(platform) if platform in ("tiktok", "instagram", "threads") else None
        img_accept = "image/jpeg,image/png,image/webp,image/gif,*/*;q=0.8"

        async def _try_download_candidates(urls_to_try):
            for cand_url in urls_to_try:
                img_ref = None
                low_u = cand_url.lower()
                if "tiktok" in low_u or "tikwm" in low_u:
                    img_ref = "https://www.tiktok.com/"
                elif "instagram" in low_u or "cdninstagram" in low_u:
                    img_ref = "https://www.instagram.com/"
                b = await self._download_media_bytes(
                    cand_url,
                    referer=img_ref,
                    max_bytes=8 * 1024 * 1024,
                    timeout_sec=8.0,
                    curl_fallback=(platform in ("instagram", "threads", "tiktok")),
                    accept=img_accept,
                    require_image=True,
                    proxy=img_proxy,
                )
                if b:
                    return b, cand_url
            return None, None

        if candidate_img_urls:
            preview_img_bytes, ok_url = await _try_download_candidates(candidate_img_urls)
            if ok_url:
                thumbnail = ok_url

        if preview_img_bytes is None and platform == "tiktok" and not is_live:
            enriched_retry = await self._enrich_tiktok_media(
                content_data,
                force_refresh=bool(tt_enriched_done or candidate_img_urls),
            )
            if enriched_retry:
                retry_urls = []
                for ru in [enriched_retry.get("thumbnail")] + list(enriched_retry.get("thumbnail_candidates") or []):
                    if isinstance(ru, str):
                        sru = ru.strip()
                        if sru.startswith(("http://", "https://")) and sru not in seen_img_urls:
                            seen_img_urls.add(sru)
                            retry_urls.append(sru)
                if retry_urls:
                    preview_img_bytes, ok_url = await _try_download_candidates(retry_urls)
                    if ok_url:
                        thumbnail = ok_url

        is_clipper_target = bool(target.get("is_clipper", False))
        raw_content = target.get("content") or target.get("custom_template")
        mention_role_cfg = "none" if is_clipper_target else target.get("mention_role")
        role_mention_str = ""
        if mention_role_cfg and str(mention_role_cfg).lower() != "none":
            m_str = str(mention_role_cfg).strip()
            if m_str.isdigit():
                role_mention_str = f"<@&{m_str}>"
            elif m_str.startswith("<@&") or m_str in ["@everyone", "@here"]:
                role_mention_str = m_str
            else:
                role_mention_str = f"@{m_str}"

        if is_clipper_target:
            raw_content = strip_mass_mentions(raw_content or "{ai_hype}")
            if not raw_content:
                raw_content = "{ai_hype}"
            allow_everyone = False
            allow_roles = False
            v2_allowed_mentions = {"parse": []}
            dpy_allowed_mentions = discord.AllowedMentions.none()
        else:
            if not raw_content:
                if role_mention_str:
                    raw_content = f"{role_mention_str} {{ai_hype}}"
                else:
                    raw_content = "@everyone {ai_hype}"
            else:
                if "{mention_role}" in raw_content:
                    raw_content = raw_content.replace("{mention_role}", role_mention_str)
                if "{role}" in raw_content:
                    raw_content = raw_content.replace("{role}", role_mention_str)
                if "@everyone" in raw_content and role_mention_str and role_mention_str != "@everyone":
                    raw_content = raw_content.replace("@everyone", role_mention_str)

            allow_everyone = ("@everyone" in raw_content or "@here" in raw_content)
            allow_roles = ("<@&" in raw_content)
            allowed_parse = []
            if allow_everyone:
                allowed_parse.append("everyone")
            if allow_roles:
                allowed_parse.append("roles")
            v2_allowed_mentions = {"parse": allowed_parse}
            dpy_allowed_mentions = discord.AllowedMentions(everyone=allow_everyone, roles=allow_roles, users=False)

        intro_text = raw_content
        if "{ai_hype}" in intro_text or "{aihype}" in intro_text:
            ai_text = await self._generate_ai_hype(
                creator=creator,
                title=clean_card_title,
                platform=platform,
                is_live=is_live,
                is_story=is_story,
                is_reel=is_reel,
                is_short=is_short,
                is_community=is_community,
                is_premiere=is_premiere,
                image_bytes=preview_img_bytes,
                description=desc,
                is_members_only=content_data.get("is_members_only", False),
            )
            intro_text = intro_text.replace("{ai_hype}", ai_text).replace("{aihype}", ai_text)

        intro_text = (
            intro_text
            .replace("{judul}", clean_card_title)
            .replace("{creator}", creator)
            .replace("{username}", creator)
            .replace("{uploader}", creator)
            .replace("{channel}", creator)
            .replace("{url}", url)
            .strip()
        )
        if is_clipper_target:
            intro_text = strip_mass_mentions(intro_text) or f"🎬 Konten TikTok terbaru dari **{creator}**!"

        if platform == "threads":
            default_btn = "Buka di Threads"
        elif platform == "tiktok":
            default_btn = "Tonton Live TikTok" if is_live else "Tonton di TikTok"
        elif platform == "instagram":
            if is_story:
                default_btn = "Buka Story di Instagram"
            elif is_reel:
                default_btn = "Tonton Reel di Instagram"
            else:
                default_btn = "Buka di Instagram"
        else:
            if is_community:
                default_btn = "Buka di YouTube"
            elif is_premiere and is_upcoming:
                default_btn = "Tonton Premiere"
            elif is_live:
                default_btn = "Tonton Live"
            elif is_short:
                default_btn = "Tonton Shorts"
            else:
                default_btn = "Tonton Video"
        btn_label = target.get("button_label") or default_btn
        card_title_template = target.get("card_title") or "[{judul}]({url})"
        card_desc_template = target.get("card_desc") or "{deskripsi}"
        use_card = target.get("use_card", True)

        safe_creator = clean_hyperlink_title(creator)
        final_card_title = (
            card_title_template
            .replace("{judul}", clean_card_title)
            .replace("{creator}", safe_creator)
            .replace("{username}", safe_creator)
            .replace("{uploader}", safe_creator)
            .replace("{channel}", safe_creator)
            .replace("{url}", url)
        )
        final_card_desc = (
            card_desc_template
            .replace("{deskripsi}", desc if desc else url)
            .replace("{judul}", clean_card_title)
            .replace("{creator}", creator)
            .replace("{username}", creator)
            .replace("{uploader}", creator)
            .replace("{channel}", creator)
            .replace("{url}", url)
            .strip()
        )
        if not final_card_desc:
            final_card_desc = url
        if is_clipper_target:
            final_card_title = strip_mass_mentions(final_card_title) or clean_card_title or creator
            final_card_desc = strip_mass_mentions(final_card_desc) or url

        buttons = [{
            "label": btn_label,
            "style": 5,
            "url": url,
        }]

        files = None
        attachment_fn = None
        attachment_fns = None
        card_media_url = None if platform in ("instagram", "threads", "tiktok") else thumbnail  # CDN ketat gagal unduh = tanpa media, bukan placeholder URL

        video_url = content_data.get("video_url")
        media_list = content_data.get("media_list") or []

        if not is_community and platform != "threads":
            guild_obj = getattr(channel, "guild", None)
            guild_limit = getattr(guild_obj, "filesize_limit", None) or (10 * 1024 * 1024)
            max_upload = min(10 * 1024 * 1024, int(guild_limit))
            if video_url and platform == "instagram":
                import io
                v_bytes = await self._download_media_bytes(
                    video_url,
                    referer="https://www.instagram.com/",
                    max_bytes=max_upload,
                    timeout_sec=25.0,
                    curl_fallback=(platform in ("instagram", "threads")),
                )
                if v_bytes:
                    files = [discord.File(io.BytesIO(v_bytes), filename="instagram_video.mp4")]
                    attachment_fn = "instagram_video.mp4"

            if not files and media_list and len(media_list) > 1:
                try:
                    import io
                    timeout = aiohttp.ClientTimeout(total=20)
                    dl_headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "Referer": "https://www.instagram.com/"
                    }
                    c_files = []
                    c_fns = []
                    async with aiohttp.ClientSession(timeout=timeout, headers=dl_headers) as session:
                        for idx, m_item in enumerate(media_list[:10]):
                            m_u = m_item.get("url") if isinstance(m_item, dict) else str(m_item)
                            is_v = m_item.get("is_video") if isinstance(m_item, dict) else False
                            ext = "mp4" if is_v else "jpg"
                            fn = f"slide_{idx+1}.{ext}"
                            try:
                                async with session.get(m_u) as m_resp:
                                    if m_resp.status == 200:
                                        b = await _read_aiohttp_limited(m_resp, max_upload)
                                        if b:
                                            c_files.append(discord.File(io.BytesIO(b), filename=fn))
                                            c_fns.append(fn)
                            except Exception:
                                pass
                    if c_files:
                        files = c_files
                        if c_fns:
                            attachment_fns = c_fns
                            attachment_fn = c_fns[0]
                except Exception:
                    pass

        if is_community:
            try:
                from .renderers.yt_community_card import render_youtube_community_card
                card_buf = await render_youtube_community_card(
                    channel_name=creator,
                    avatar_url=content_data.get("avatar_url"),
                    post_text=content_data.get("description", ""),
                    published_time=content_data.get("published_time", "Baru saja"),
                    media_url=content_data.get("media_url") or thumbnail,
                    likes_str=content_data.get("likes_str", "0"),
                    comments_str=content_data.get("comments_str", "0")
                )
                if card_buf:
                    files = [discord.File(card_buf, filename="youtube_post.png")]
                    attachment_fn = "youtube_post.png"
            except Exception as e:
                print(f"[SocialChecker] Error rendering YouTube community card: {e}")
        elif platform == "threads":
            try:
                from .renderers.threads_card import render_threads_card
                ts_val = int(content_data.get("timestamp") or 0)
                time_label = "Baru saja"
                if ts_val > 0:
                    diff = max(0, int(datetime.now(timezone.utc).timestamp()) - ts_val)
                    if diff >= 86400:
                        time_label = f"{diff // 86400}h"
                    elif diff >= 3600:
                        time_label = f"{diff // 3600}j"
                    elif diff >= 60:
                        time_label = f"{diff // 60}m"
                card_buf = await render_threads_card(
                    username=content_data.get("username") or creator,
                    avatar_url=content_data.get("avatar_url"),
                    post_text=content_data.get("description", ""),
                    time_str=time_label,
                    media_url=content_data.get("media_url"),
                    likes_str=content_data.get("likes_str", "0"),
                    replies_str=content_data.get("replies_str", "0")
                )
                if card_buf:
                    files = [discord.File(card_buf, filename="threads_post.png")]
                    attachment_fn = "threads_post.png"
            except Exception as e:
                print(f"[SocialChecker] Error rendering Threads card: {e}")

        if preview_img_bytes and not attachment_fn and not attachment_fns:
            import io
            thumb_ext = "jpg"
            if preview_img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
                thumb_ext = "png"
            elif preview_img_bytes[:4] == b"GIF8":
                thumb_ext = "gif"
            elif preview_img_bytes[:4] == b"RIFF":
                thumb_ext = "webp"
            thumb_fn = f"thumbnail.{thumb_ext}"
            thumb_file = discord.File(io.BytesIO(preview_img_bytes), filename=thumb_fn)
            if files is None:
                files = [thumb_file]
            else:
                files.append(thumb_file)
            attachment_fn = thumb_fn

        if self._is_social_blocked() and not content_data.get("force_test", False):
            return False

        from .views.clipper import schedule_clipper_panel_reposition

        if use_card:
            card = build_v2_card(
                title=final_card_title,
                description=final_card_desc,
                color=None,
                buttons=buttons,
                attachment_filename=attachment_fn if not attachment_fns else None,
                attachment_filenames=attachment_fns,
                media_url=card_media_url if not (attachment_fn or attachment_fns) else None,
            )
            res = await send_v2_message(self.bot, channel.id, [card], files=files, content=intro_text, allowed_mentions=v2_allowed_mentions)
            if not (isinstance(res, dict) and "error_msg" in res):
                if is_live:
                    await self._try_auto_publish(channel, res)
                await self._log_notification_dispatch(channel, platform, title or url, url, content_data.get("video_id"))
                schedule_clipper_panel_reposition(self, getattr(channel, "guild", None), channel, delay=2.5)
                return True

        if files:
            for f in files:
                if hasattr(f, "fp") and hasattr(f.fp, "seek"):
                    try:
                        f.fp.seek(0)
                    except Exception:
                        pass

        fallback_view = discord.ui.View()
        fallback_btn = discord.ui.Button(label=btn_label, style=discord.ButtonStyle.link, url=url)
        fallback_view.add_item(fallback_btn)
        send_content = intro_text
        if url not in send_content:
            send_content = f"{send_content}\n{url}"
        try:
            sent_fallback = await channel.send(content=send_content, files=files, view=fallback_view, allowed_mentions=dpy_allowed_mentions)
            if is_live:
                await self._try_auto_publish(channel, sent_fallback)
            await self._log_notification_dispatch(channel, platform, title or url, url, content_data.get("video_id"))
            schedule_clipper_panel_reposition(self, getattr(channel, "guild", None), channel, delay=2.5)
            return True
        except Exception:
            try:
                sent_fallback = await channel.send(content=send_content, view=fallback_view, allowed_mentions=dpy_allowed_mentions)
                if is_live:
                    await self._try_auto_publish(channel, sent_fallback)
                await self._log_notification_dispatch(channel, platform, title or url, url, content_data.get("video_id"))
                schedule_clipper_panel_reposition(self, getattr(channel, "guild", None), channel, delay=2.5)
                return True
            except Exception:
                return False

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

    async def _log_notification_dispatch(self, channel, platform, title, url, unique_id):
        logger_fn = getattr(self.bot, "send_notification_dispatch_log", None)
        if logger_fn:
            try:
                ch_name = getattr(channel, "name", str(getattr(channel, "id", "Unknown")))
                g_name = getattr(channel.guild, "name", "N/A") if hasattr(channel, "guild") and channel.guild else "N/A"
                await logger_fn(
                    source="SocialChecker (cogs.social_checker)",
                    platform=platform or "Unknown",
                    title=title or url or "Konten Baru",
                    url=url or "",
                    content_id=unique_id or "N/A",
                    channel_name=ch_name,
                    guild_name=g_name
                )
            except Exception:
                pass

    async def _check_active_premieres_for_target(self, target: dict):
        """
        Tahap 2 Premiere YouTube:
        Memeriksa daftar premiere aktif di cache. Jika status YouTube video sudah beralih menjadi Live
        (isLiveNow == True), kirim pesan seruan Live Alert (AI vision membaca thumbnail) + mention role,
        tanpa menyertakan tautan URL di dalam isi teks pesan (URL dipasang di link view button).
        Setelah terkirim, rekam ke posted_ids dan bersihkan dari antrean active_premieres.
        """
        if self._is_social_blocked():
            return
        active_dict = self.cache.get("active_premieres", {})
        if not active_dict or not isinstance(active_dict, dict):
            return

        target_identifier = target.get("identifier")
        target_id = target.get("id")
        channel_id = target.get("target_channel_id")
        channel = self.bot.get_channel(channel_id)
        if not channel:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except Exception:
                return

        vids_to_check = []
        for vid, p_info in list(active_dict.items()):
            if p_info.get("identifier") == target_identifier or p_info.get("target_id") == target_id:
                vids_to_check.append((vid, p_info))

        for vid, p_info in vids_to_check:
            if self._is_social_blocked():
                return
            try:
                meta = await self._fetch_youtube_metadata(vid, is_live_hint=False)
                is_live = meta.get("is_live", False)
                is_upcoming = meta.get("is_upcoming", False)

                now_ts = datetime.now(timezone.utc).timestamp()
                announced_at = p_info.get("announced_at")
                age_seconds = 0
                if announced_at:
                    try:
                        age_seconds = now_ts - datetime.fromisoformat(announced_at).timestamp()
                    except Exception:
                        pass

                # Jika Premiere sekarang sudah resmi LIVE:
                if is_live:
                    creator = meta.get("creator") or p_info.get("creator") or target.get("display_name", "Creator")
                    title = meta.get("title") or p_info.get("title", "")
                    video_url = meta.get("url") or p_info.get("url") or f"https://www.youtube.com/watch?v={vid}"
                    thumb_url = meta.get("thumbnail") or p_info.get("thumbnail")
                    desc = meta.get("description") or title

                    # 1. Download thumbnail untuk AI Vision multimodal
                    preview_img_bytes = None
                    if thumb_url:
                        try:
                            timeout = aiohttp.ClientTimeout(total=8)
                            async with aiohttp.ClientSession(timeout=timeout) as session:
                                async with session.get(thumb_url) as img_resp:
                                    if img_resp.status == 200:
                                        b = await img_resp.read()
                                        if b and len(b) <= 8 * 1024 * 1024:
                                            preview_img_bytes = b
                        except Exception:
                            preview_img_bytes = None

                    # 2. Generate Pesan Live Alert via AI Vision (tanpa URL di teks pesan)
                    ai_alert = await self._generate_premiere_live_alert(
                        creator=creator,
                        title=title,
                        image_bytes=preview_img_bytes,
                        description=desc
                    )

                    # 3. Format mention role (hormati template jika user menghapus @everyone)
                    raw_tmpl = target.get("content") or target.get("custom_template")
                    has_tmpl_mention = bool(
                        raw_tmpl and (
                            "@everyone" in raw_tmpl
                            or "@here" in raw_tmpl
                            or "{mention_role}" in raw_tmpl
                            or "{role}" in raw_tmpl
                            or "<@&" in raw_tmpl
                        )
                    )
                    role_cfg = target.get("mention_role")
                    if raw_tmpl is not None and not has_tmpl_mention and (not role_cfg or str(role_cfg).strip().lower() in ("@everyone", "@here")):
                        role_cfg = "none"
                    elif not role_cfg:
                        role_cfg = "@everyone"
                    role_mention = ""
                    if role_cfg and str(role_cfg).lower() != "none":
                        r_str = str(role_cfg).strip()
                        if r_str.isdigit():
                            role_mention = f"<@&{r_str}>"
                        elif r_str.startswith("<@&") or r_str in ["@everyone", "@here"]:
                            role_mention = r_str
                        else:
                            role_mention = f"@{r_str}"

                    # 4. Susun pesan teks biasa (tanpa URL mentah di kalimatnya)
                    final_msg_text = f"{role_mention} {ai_alert}".strip() if role_mention else ai_alert.strip()
                    live_allow_everyone = role_mention in ("@everyone", "@here")
                    live_allow_roles = role_mention.startswith("<@&")
                    live_allowed = discord.AllowedMentions(everyone=live_allow_everyone, roles=live_allow_roles, users=False)

                    # 5. Link View Button agar pengguna langsung merapat dengan klik tombol
                    view = discord.ui.View()
                    btn = discord.ui.Button(label="Tonton Live Sekarang", style=discord.ButtonStyle.link, url=video_url)
                    view.add_item(btn)

                    # 6. Kirim pesan ke Discord
                    if self._is_social_blocked():
                        return
                    sent_msg = await channel.send(content=final_msg_text, view=view, allowed_mentions=live_allowed)
                    await self._try_auto_publish(channel, sent_msg)
                    await self._log_notification_dispatch(channel, "youtube", f"[Live Alert] {title}", video_url, vid)

                    # 7. Selesai: Hapus dari antrean aktif dan catat ke posted_ids
                    self.cache.get("active_premieres", {}).pop(vid, None)
                    self._mark_posted_id_mem(vid)
                    await self._flush_cache_async(force=True)
                    print(f"[SocialChecker] [youtube-premiere] Channel: {target_identifier} | Successfully dispatched Stage 2 Live Alert for {vid}")
                    await asyncio.sleep(2)

                elif not is_upcoming and not is_live:
                    # Premiere selesai atau batal tayang
                    self.cache.get("active_premieres", {}).pop(vid, None)
                    self._mark_posted_id_mem(vid)
                    await self._flush_cache_async(force=True)
                    print(f"[SocialChecker] [youtube-premiere] Channel: {target_identifier} | Premiere {vid} finished or ended without live trigger. Cleaned up.")

                elif age_seconds > 48 * 3600:
                    # Timeout proteksi 48 jam
                    self.cache.get("active_premieres", {}).pop(vid, None)
                    self._mark_posted_id_mem(vid)
                    await self._flush_cache_async(force=True)
                    print(f"[SocialChecker] [youtube-premiere] Channel: {target_identifier} | Premiere {vid} expired (>48h). Cleaned up.")

            except Exception as e:
                print(f"[SocialChecker] [youtube-premiere] Error checking premiere {vid}: {e}")

    async def _process_single_target(self, target: dict):
        if self._is_social_blocked():
            return 0
        platform = target.get("platform")
        identifier = target.get("identifier")
        new_count = 0
        config_dirty = False

        try:
            if platform == "youtube":
                is_uc_target = hasattr(self, "_is_valid_yt_channel_id") and self._is_valid_yt_channel_id(identifier)
                is_post_target = isinstance(identifier, str) and identifier.startswith("Ugkx")
                if not is_uc_target and not is_post_target:
                    print(f"[SocialChecker] [youtube] Skipping invalid/out-of-scope target identifier: {identifier}")
                    return 0

                if is_uc_target:
                    await self._check_active_premieres_for_target(target)

                    items = await self._fetch_youtube_content(identifier)
                else:
                    items = []
                now_wib = datetime.now(WIB_TZ)
                unposted_items = []
                for it_idx, it in enumerate(items):
                    vid = it["video_id"]
                    if self._is_id_posted(vid):
                        continue
                    is_live = it.get("is_live", False)
                    if not is_live:
                        ts = it.get("timestamp") or 0
                        if ts and (not is_same_wib_day(ts, now_wib) or self._is_before_reset_cutoff(ts)):
                            if it_idx < 3:
                                quick_meta = await self._fetch_youtube_metadata(vid, False)
                                if quick_meta.get("is_upcoming"):
                                    it["_cached_meta"] = quick_meta
                                    unposted_items.append(it)
                                    continue
                            self._mark_posted_id_mem(vid)
                            continue
                    unposted_items.append(it)

                if len(unposted_items) > 1:
                    live_vids = [x for x in unposted_items if x.get("is_live")]
                    vod_vids = [x for x in unposted_items if not x.get("is_live")]
                    if vod_vids:
                        candidate_vod = vod_vids[0]
                        for older_it in vod_vids[1:]:
                            if not (older_it.get("_cached_meta", {}).get("is_upcoming")):
                                self._mark_posted_id_mem(older_it["video_id"])
                        items_to_process = live_vids + [x for x in vod_vids if x == candidate_vod or x.get("_cached_meta", {}).get("is_upcoming")]
                    else:
                        items_to_process = live_vids
                else:
                    items_to_process = unposted_items

                for item in items_to_process:
                    if self._is_social_blocked():
                        break
                    vid = item["video_id"]
                    meta = item.get("_cached_meta") or await self._fetch_youtube_metadata(
                        vid,
                        item.get("is_live", False),
                        item.get("is_members_only", False),
                    )
                    if is_uc_target:
                        if meta.get("channel_id") != identifier:
                            print(f"[SocialChecker] [youtube] Blocked out-of-scope video {vid} (meta.channel_id={meta.get('channel_id')}, expected={identifier})")
                            continue
                    elif meta.get("channel_id") and meta["channel_id"] != identifier:
                        continue

                    is_live = meta.get("is_live", False)
                    is_short = meta.get("is_short", False) or "/shorts/" in meta.get("url", "")
                    is_premiere = meta.get("is_premiere", False)
                    is_upcoming = meta.get("is_upcoming", False)

                    if is_live and not target.get("live_enabled", True):
                        self._mark_posted_id_mem(vid)
                        continue
                    if is_short and not target.get("shorts_enabled", True):
                        self._mark_posted_id_mem(vid)
                        continue
                    if not is_live and not is_short and not target.get("video_enabled", True):
                        self._mark_posted_id_mem(vid)
                        continue

                    if not is_live and not (is_premiere and is_upcoming):
                        item_ts = meta.get("timestamp") or item.get("timestamp") or 0
                        if not is_same_wib_day(item_ts, now_wib) or self._is_before_reset_cutoff(item_ts):
                            if item_ts > 0:
                                self._mark_posted_id_mem(vid)
                            continue

                    # Premiere Tahap 1: Pengumuman jadwal & ajakan standby pantau premiere
                    if is_premiere and is_upcoming:
                        success = await self._send_content_card(target, meta)
                        if success:
                            active_dict = self.cache.setdefault("active_premieres", {})
                            active_dict[vid] = {
                                "vid": vid,
                                "target_id": target.get("id"),
                                "identifier": identifier,
                                "title": meta.get("title", ""),
                                "creator": meta.get("creator") or target.get("display_name", "Creator"),
                                "thumbnail": meta.get("thumbnail"),
                                "url": meta.get("url", f"https://www.youtube.com/watch?v={vid}"),
                                "scheduled_start_time": meta.get("scheduled_start_time"),
                                "announced_at": datetime.now(timezone.utc).isoformat(),
                            }
                            prem_announced = self.cache.setdefault("premiere_announced_ids", [])
                            if vid not in prem_announced:
                                prem_announced.append(vid)
                            await self._flush_cache_async(force=True)
                            new_count += 1
                            print(f"[SocialChecker] [youtube-premiere] Channel: {identifier} | Sent PREMIERE Stage 1 (Standby): {vid}")
                            await asyncio.sleep(2)
                        continue

                    # Konten biasa (Live reguler, Shorts, atau Video VOD)
                    notif_cog = self.bot.get_cog("Content Radar & Feed") or self.bot.get_cog("ContentRadar")
                    notif_key = f"yt_{vid}"
                    if notif_cog and hasattr(notif_cog, "_get_processing_ids"):
                        p_ids = notif_cog._get_processing_ids()
                        if vid in p_ids or notif_key in p_ids or notif_cog._is_uid_cached(notif_key):
                            continue
                        p_ids.add(notif_key)
                    try:
                        success = await self._send_content_card(target, meta)
                    finally:
                        if notif_cog and hasattr(notif_cog, "_get_processing_ids"):
                            notif_cog._get_processing_ids().discard(notif_key)
                    if success:
                        self._mark_posted_id_mem(vid)
                        await self._flush_cache_async()
                        new_count += 1
                        print(f"[SocialChecker] [youtube] Channel: {identifier} | Sent NEW video: {vid}")
                        await asyncio.sleep(2)

                if target.get("community_enabled", True):
                    try:
                        comm_items = await self._fetch_youtube_community_posts(identifier)
                        unposted_comm = []
                        for it in comm_items:
                            c_vid = it["video_id"]
                            if self._is_id_posted(c_vid):
                                continue
                            c_ts = it.get("timestamp") or parse_relative_wib_timestamp(it.get("published_time", ""), now_wib)
                            if not is_same_wib_day(c_ts, now_wib) or self._is_before_reset_cutoff(c_ts):
                                if c_ts > 0 or it.get("published_time"):
                                    self._mark_posted_id_mem(c_vid)
                                continue
                            unposted_comm.append(it)
                        if len(unposted_comm) > 1:
                            for older_it in unposted_comm[1:]:
                                self._mark_posted_id_mem(older_it["video_id"])
                            comm_to_send = [unposted_comm[0]]
                        else:
                            comm_to_send = unposted_comm

                        for c_item in comm_to_send:
                            c_id = c_item["video_id"]
                            success = await self._send_content_card(target, c_item)
                            if success:
                                self._mark_posted_id_mem(c_id)
                                await self._flush_cache_async()
                                new_count += 1
                                print(f"[SocialChecker] [youtube-community] Channel: {identifier} | Sent NEW post: {c_id}")
                                await asyncio.sleep(2)
                    except Exception as e:
                        print(f"[SocialChecker] [youtube-community] Error checking community posts: {e}")


            elif platform == "tiktok":
                items = await self._fetch_tiktok_content(identifier, target.get("sec_uid"))
                now_wib = datetime.now(WIB_TZ)
                unposted_items = []
                for item in items:
                    if item.get("sec_uid") and not target.get("sec_uid"):
                        target["sec_uid"] = item["sec_uid"]
                        config_dirty = True
                    vid = item["video_id"]
                    if self._is_id_posted(vid):
                        continue

                    is_live = item.get("is_live", False)
                    if not is_live:
                        ts = item.get("timestamp") or 0
                        if not ts and vid.isdigit() and len(vid) >= 15:
                            try:
                                ts = int(vid) >> 32
                                item["timestamp"] = ts
                            except Exception:
                                pass
                        if not is_same_wib_day(ts, now_wib) or self._is_before_reset_cutoff(ts):
                            if ts > 0:
                                self._mark_posted_id_mem(vid)
                            continue

                    unposted_items.append(item)

                if len(unposted_items) > 1:
                    live_items = [x for x in unposted_items if x.get("is_live")]
                    vod_items = [x for x in unposted_items if not x.get("is_live")]
                    if vod_items:
                        vod_items.sort(key=lambda x: x.get("timestamp") or 0, reverse=True)
                        candidate_vod = vod_items[0]
                        for older_item in vod_items[1:]:
                            self._mark_posted_id_mem(older_item["video_id"])
                        items_to_process = live_items + [candidate_vod]
                    else:
                        items_to_process = live_items
                else:
                    items_to_process = unposted_items

                for item in items_to_process:
                    if self._is_social_blocked():
                        break
                    vid = item["video_id"]
                    is_live = item.get("is_live", False)
                    if is_live and (target.get("is_clipper") or not target.get("live_enabled", True)):
                        continue
                    if not is_live and not target.get("video_enabled", True):
                        self._mark_posted_id_mem(vid)
                        continue

                    target_id = str(target.get("id") or target.get("target_channel_id") or "")
                    clean_tt_user = normalize_tiktok_username(identifier)
                    room_id = str(item.get("room_id") or "").strip()
                    if not room_id and vid.startswith(f"live_{clean_tt_user}_"):
                        room_id = vid[len(f"live_{clean_tt_user}_"):]

                    if is_live and self._is_tiktok_live_blocked(target_id, clean_tt_user, room_id):
                        continue

                    inflight = getattr(self, "_live_dispatch_inflight", None)
                    if inflight is None:
                        inflight = set()
                        self._live_dispatch_inflight = inflight
                    inflight_key = f"{target_id}:{clean_tt_user}:{vid}"
                    if is_live and inflight_key in inflight:
                        continue

                    notif_cog = self.bot.get_cog("Content Radar & Feed") or self.bot.get_cog("ContentRadar")
                    notif_key = f"tk_{vid}_{target_id}" if is_live else f"tk_{vid}"
                    if notif_cog and hasattr(notif_cog, "_get_processing_ids"):
                        p_ids = notif_cog._get_processing_ids()
                        if (not is_live and vid in p_ids) or notif_key in p_ids or (not is_live and notif_cog._is_uid_cached(notif_key)):
                            continue
                        p_ids.add(notif_key)
                    if is_live:
                        inflight.add(inflight_key)
                    try:
                        success = await self._send_content_card(target, item)
                    finally:
                        if is_live:
                            inflight.discard(inflight_key)
                        if notif_cog and hasattr(notif_cog, "_get_processing_ids"):
                            notif_cog._get_processing_ids().discard(notif_key)
                    if success:
                        if is_live:
                            self._mark_tiktok_live_sent(target_id, clean_tt_user, room_id)
                            await self._flush_cache_async(force=True)
                        else:
                            self._mark_posted_id_mem(vid)
                            await self._flush_cache_async()
                        new_count += 1
                        print(f"[SocialChecker] [tiktok] User: @{identifier} | Sent NEW {'live' if is_live else 'video'}: {vid}")
                        await asyncio.sleep(2)
                    else:
                        if not is_live:
                            self._mark_posted_id_mem(vid)


            elif platform in ("instagram", "threads"):
                # Deteksi IG/Threads oleh fetcher GitHub; bot hanya membaca antrean Mongo.
                return await self._process_social_queue(platform)
        except Exception as e:
            print(f"[SocialChecker] [{platform}] Target: {identifier} | Error: {e}")
        finally:
            if config_dirty:
                try:
                    await self._save_config_async()
                except Exception:
                    pass
            try:
                await self._flush_cache_async()
            except Exception:
                pass

        return new_count
