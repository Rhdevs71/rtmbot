from .common import *
from .views import *


class RadarDetectionMixin:
    def _extract_url_sync(self, message):
        content_clean = message.content.replace('\\', '') if message.content else ''

        markdown_url_pattern = r'\[.*?\]\((https?://[^\)]+)\)'
        markdown_match = re.search(markdown_url_pattern, content_clean)
        if markdown_match:
            return markdown_match.group(1)

        general_url_pattern = re.compile(r'https?://[^\s<>"]+|www\.[^\s<>"]+')
        match = general_url_pattern.search(content_clean)
        if match:
            return match.group(0).rstrip(').,!')

        youtu_pattern = re.compile(r'youtu\.be/[a-zA-Z0-9_-]{11}')
        match2 = youtu_pattern.search(content_clean)
        if match2:
            return "https://" + match2.group(0)

        if message.embeds:
            for emb in message.embeds:
                if emb.url:
                    return emb.url
                if emb.description:
                    emb_match = general_url_pattern.search(emb.description)
                    if emb_match:
                        return emb_match.group(0).rstrip(').,!')
                if emb.fields:
                    for field in emb.fields:
                        f_match = general_url_pattern.search(field.value or "")
                        if f_match:
                            return f_match.group(0).rstrip(').,!')

        return None

    async def _extract_url_from_message(self, message):
        return self._extract_url_sync(message)

    def _parse_youtube_watch_status(self, html: str) -> dict:
        has_live_ended = bool(re.search(r'"endTimestamp"\s*:\s*"[^"]+"', html)) or 'itemprop="endDate"' in html
        is_live = (
            bool(re.search(r'"isLiveNow"\s*:\s*true', html)) or
            bool(re.search(r'"isLive"\s*:\s*true', html)) or
            (bool(re.search(r'"isLiveContent"\s*:\s*true', html)) and not has_live_ended) or
            ("liveBroadcastDetails" in html and not has_live_ended)
        )
        is_upcoming = (
            bool(re.search(r'"isUpcoming"\s*:\s*true', html)) or
            bool(re.search(r'"status"\s*:\s*"LIVE_STREAM_OFFLINE"', html)) or
            bool(re.search(r'"status"\s*:\s*"UPCOMING"', html)) or
            "upcomingEventData" in html or
            bool(re.search(r'"playabilityStatus"[^}]+"reason"\s*:\s*"Premiere', html, re.IGNORECASE))
        )
        pub_ts = 0
        date_match = re.search(r'"(?:uploadDate|datePublished)"\s*:\s*"([^"]+)"', html)
        if date_match:
            try:
                dt = datetime.datetime.fromisoformat(date_match.group(1).replace("Z", "+00:00"))
                pub_ts = int(dt.timestamp())
            except Exception:
                pass
        return {
            "fetched": True,
            "is_live_active": bool(is_live and not has_live_ended and not is_upcoming),
            "has_live_ended": has_live_ended,
            "is_upcoming": is_upcoming,
            "timestamp": pub_ts,
        }

    def _cache_yt_probe_status(self, vid: str, status: dict):
        if not hasattr(self, "_yt_probe_cache") or self._yt_probe_cache is None:
            self._yt_probe_cache = {}
        if len(self._yt_probe_cache) > 50:
            self._yt_probe_cache.clear()
        self._yt_probe_cache[vid] = status

    async def _fetch_youtube_publish_status(self, vid: str) -> dict:
        if not vid:
            return {"fetched": False, "timestamp": 0, "is_live_active": False, "has_live_ended": False, "is_upcoming": False}
        cached = getattr(self, "_yt_probe_cache", {}).get(vid)
        if cached:
            return cached
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept-Language': 'id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7'
        }
        watch_url = f"https://www.youtube.com/watch?v={vid}"
        try:
            timeout_html = aiohttp.ClientTimeout(total=6)
            async with aiohttp.ClientSession(timeout=timeout_html) as session:
                async with session.get(watch_url, headers=headers) as resp:
                    if resp.status == 200:
                        html = await resp.text()
                        status = self._parse_youtube_watch_status(html)
                        self._cache_yt_probe_status(vid, status)
                        return status
        except Exception:
            pass
        return {"fetched": False, "timestamp": 0, "is_live_active": False, "has_live_ended": False, "is_upcoming": False}

    async def _probe_youtube_type(self, vid: str, original_url: str) -> str:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept-Language': 'id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7'
        }
        # 1. Probe shorts endpoint
        shorts_url = f"https://www.youtube.com/shorts/{vid}"
        try:
            timeout_shorts = aiohttp.ClientTimeout(total=4)
            async with aiohttp.ClientSession(timeout=timeout_shorts) as session:
                async with session.get(shorts_url, headers=headers, allow_redirects=False) as s_resp:
                    if s_resp.status == 200:
                        return "shorts"
        except Exception:
            pass

        # 2. Probe watch HTML
        watch_url = f"https://www.youtube.com/watch?v={vid}"
        try:
            timeout_html = aiohttp.ClientTimeout(total=6)
            async with aiohttp.ClientSession(timeout=timeout_html) as session:
                async with session.get(watch_url, headers=headers) as resp:
                    if resp.status == 200:
                        html = await resp.text()
                        status = self._parse_youtube_watch_status(html)
                        self._cache_yt_probe_status(vid, status)
                        if status["is_upcoming"]:
                            return "premier"
                        if status["is_live_active"]:
                            return "live"
        except Exception:
            pass

        return "upload"

    async def _detect_youtube_link(self, url, message_content):
        url = url.replace('\\', '')
        content_clean = (message_content or "").replace('\\', '').lower()
        youtube_regex = r'(?:https?:\/\/)?(?:[a-zA-Z0-9-]+\.)?(?:youtube(?:-nocookie)?\.com\/(?:[^\/\n\s]+\/\S+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=|watch\?.*&v=|live\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})'

        match = re.search(youtube_regex, url)
        if match:
            vid = match.group(1)
            # URL-level explicit patterns
            if "/shorts/" in url:
                return "shorts", url
            if "/live/" in url or "youtube.com/live/" in url:
                return "live", url

            # Content & embed message hints (termasuk Pingcord/webhook bot lain)
            if re.search(r'\b(live|livestream|streaming|sedang live|is live|went live)\b', content_clean):
                return "live", url
            if "premier" in content_clean or "premiere" in content_clean:
                return "premier", url
            if re.search(r'\bshorts?\b', content_clean):
                return "shorts", url

            # Deep inspection asynchronously
            try:
                detected_type = await self._probe_youtube_type(vid, url)
                if detected_type:
                    return detected_type, url
            except Exception:
                pass

            return "upload", url

        return None, url

    async def _detect_tiktok_link(self, url):
        url = url.replace('\\', '')

        live_match = re.search(r'tiktok\.com/@([\w.-]+)/live', url, re.IGNORECASE)
        if live_match:
            return "tiktok_live", url

        tiktok_patterns = [
            r'(?:https?:\/\/)?(?:[\w-]+\.)?tiktok\.com/(?:@[\w.-]+\/)?video/(\d+)',
            r'(?:https?:\/\/)?(?:[\w-]+\.)?tiktok\.com/(?:@[\w.-]+\/)?t/(\w+)',
            r'(?:https?:\/\/)?(?:[\w-]+\.)?tiktok\.com/t/(\w+)',
            r'(?:https?:\/\/)?(?:vm|vt|m)\.tiktok\.com/(\w+)'
        ]

        for pattern in tiktok_patterns:
            if re.search(pattern, url, re.IGNORECASE):
                if "vm.tiktok.com" in url or "vt.tiktok.com" in url:
                    try:
                        timeout = aiohttp.ClientTimeout(total=10)
                        async with aiohttp.ClientSession(timeout=timeout) as session:
                            async with session.get(url, allow_redirects=True) as response:
                                final_url = str(response.url)
                                if "tiktok.com" in final_url:
                                    url = final_url
                    except Exception:
                        pass

                    resolved_live_match = re.search(r'tiktok\.com/@([\w.-]+)/live', url, re.IGNORECASE)
                    if resolved_live_match:
                        return "tiktok_live", url

                if "www.tiktok.com" not in url and "tiktok.com" in url:
                    url = url.replace("tiktok.com", "www.tiktok.com")

                return "tiktok", url

        return None, url

    async def _detect_instagram_link(self, url):
        url = url.replace('\\', '')

        live_match = re.search(r'instagram\.com/([A-Za-z0-9_.]+)/live', url, re.IGNORECASE)
        if live_match:
            return "instagram_live", url

        ig_patterns = [
            r'instagram\.com/p/([A-Za-z0-9_-]+)',
            r'instagram\.com/reel/([A-Za-z0-9_-]+)',
            r'instagram\.com/tv/([A-Za-z0-9_-]+)'
        ]

        for pattern in ig_patterns:
            if re.search(pattern, url, re.IGNORECASE):
                return "instagram", url

        return None, url

    def _collect_detection_text(self, message) -> str:
        parts = []
        if getattr(message, "content", None):
            parts.append(message.content)
        for emb in getattr(message, "embeds", None) or []:
            if getattr(emb, "author", None) and getattr(emb.author, "name", None):
                parts.append(emb.author.name)
            if getattr(emb, "title", None):
                parts.append(emb.title)
            if getattr(emb, "description", None):
                parts.append(emb.description)
            if getattr(emb, "footer", None) and getattr(emb.footer, "text", None):
                parts.append(emb.footer.text)
            for field in getattr(emb, "fields", None) or []:
                if getattr(field, "name", None):
                    parts.append(field.name)
                if getattr(field, "value", None):
                    parts.append(field.value)
        return "\n".join(parts)

    async def _get_link_from_url(self, message):
        url = await self._extract_url_from_message(message)
        if not url:
            return None, None

        full_text = self._collect_detection_text(message)
        link_type, final_url = await self._detect_youtube_link(url, full_text)
        if link_type:
            return link_type, final_url

        link_type, final_url = await self._detect_tiktok_link(url)
        if link_type:
            return link_type, final_url

        link_type, final_url = await self._detect_instagram_link(url)
        if link_type:
            return link_type, final_url

        return None, None

    def _get_unique_video_id(self, url):
        if not url: return None
        url = url.replace('\\', '')

        youtube_regex = r'(?:https?:\/\/)?(?:[a-zA-Z0-9-]+\.)?(?:youtube(?:-nocookie)?\.com\/(?:[^\/\n\s]+\/\S+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=|watch\?.*&v=|live\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})'
        match = re.search(youtube_regex, url)
        if match:
            return f"yt_{match.group(1)}"

        tk_live_match = re.search(r'tiktok\.com/@([\w.-]+)/live', url, re.IGNORECASE)
        if tk_live_match:
            return None

        tiktok_patterns = [
            r'(?:https?:\/\/)?(?:[\w-]+\.)?tiktok\.com/(?:@[\w.-]+\/)?video/(\d+)',
            r'(?:https?:\/\/)?(?:[\w-]+\.)?tiktok\.com/(?:@[\w.-]+\/)?t/(\w+)',
            r'(?:https?:\/\/)?(?:[\w-]+\.)?tiktok\.com/t/(\w+)',
            r'(?:https?:\/\/)?(?:vm|vt|m)\.tiktok\.com/(\w+)'
        ]

        for pattern in tiktok_patterns:
            match = re.search(pattern, url, re.IGNORECASE)
            if match:
                return f"tk_{match.group(1)}"

        ig_live_match = re.search(r'instagram\.com/([A-Za-z0-9_.]+)/live', url, re.IGNORECASE)
        if ig_live_match:
            return f"ig_live_{ig_live_match.group(1)}"

        ig_match = re.search(r'instagram\.com/(?:p|reel|tv)/([A-Za-z0-9_-]+)', url, re.IGNORECASE)
        if ig_match:
            return f"ig_{ig_match.group(1)}"

        return None

    def _get_default_messages(self):
        return {
            "live": {
                "title": "[{judul}]({url})",
                "description": "{deskripsi} {url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton Live",
                "button_style": discord.ButtonStyle.danger.value,
                "button_color": "#ed4245",
                "embed_color": "#e74c3c",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "upload": {
                "title": "[{judul}]({url})",
                "description": "{deskripsi} {url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton Video",
                "button_style": discord.ButtonStyle.primary.value,
                "button_color": "#5865f2",
                "embed_color": "#2ecc71",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "premier": {
                "title": "[{judul}]({url})",
                "description": "{deskripsi} {url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton Premiere",
                "button_style": discord.ButtonStyle.success.value,
                "button_color": "#57f287",
                "embed_color": "#9b59b6",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "shorts": {
                "title": "[{judul}]({url})",
                "description": "{deskripsi} {url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton Shorts",
                "button_style": discord.ButtonStyle.danger.value,
                "button_color": "#ff0000",
                "embed_color": "#ff0000",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "tiktok": {
                "title": "[{judul}]({url})",
                "description": "Cek video TikTok terbaru!\n\n{url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton di TikTok",
                "button_style": discord.ButtonStyle.primary.value,
                "button_color": "#000000",
                "embed_color": "#000000",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "tiktok_live": {
                "title": "[TikTok Live]({url})",
                "description": "Ada yang lagi live di TikTok nih!\n\n{url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton Live TikTok",
                "button_style": discord.ButtonStyle.danger.value,
                "button_color": "#ed4245",
                "embed_color": "#e74c3c",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "instagram": {
                "title": "[Instagram Post]({url})",
                "description": "Ada postingan atau Reels baru di Instagram!\n\n{url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Buka Instagram",
                "button_style": discord.ButtonStyle.primary.value,
                "button_color": "#E1306C",
                "embed_color": "#E1306C",
                "use_embed": True,
                "embed_thumbnail": True
            },
            "instagram_live": {
                "title": "[Instagram Live]({url})",
                "description": "Yuk join Instagram Live sekarang!\n\n{url}",
                "content": "@everyone {ai_hype}",
                "button_label": "Tonton IG Live",
                "button_style": discord.ButtonStyle.danger.value,
                "button_color": "#ed4245",
                "embed_color": "#e74c3c",
                "use_embed": True,
                "embed_thumbnail": True
            }
        }

    def _is_valid_url(self, url):
        try:
            result = urllib.parse.urlparse(url)
            return all([result.scheme in ['http', 'https'], result.netloc])
        except Exception:
            return False
