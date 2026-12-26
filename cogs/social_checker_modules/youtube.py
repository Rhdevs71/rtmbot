from collections import deque
from contextlib import asynccontextmanager
import html as html_lib
from .common import *
from .common import _get_proxy_for_platform
from .views import *


_YT_CHANNEL_ID_RE = re.compile(r"^UC[a-zA-Z0-9_-]{22}$")


class YouTubeMixin:
    def _is_valid_yt_channel_id(self, channel_id: Optional[str]) -> bool:
        if not isinstance(channel_id, str):
            return False
        return bool(_YT_CHANNEL_ID_RE.match(channel_id.strip()))

    def _extract_yt_json_var(self, html_text: str, var_name: str) -> Optional[dict]:
        if not html_text or not var_name:
            return None
        markers = (
            f"var {var_name} =",
            f'window["{var_name}"] =',
            f"{var_name} =",
        )
        decoder = json.JSONDecoder()
        for marker in markers:
            idx = html_text.find(marker)
            if idx != -1:
                brace_idx = html_text.find("{", idx + len(marker))
                if brace_idx != -1:
                    try:
                        obj, _ = decoder.raw_decode(html_text[brace_idx:])
                        if isinstance(obj, dict):
                            return obj
                    except Exception:
                        pass
        return None

    def _extract_yt_channel_external_id(self, html_text: str, data: Optional[dict] = None) -> Optional[str]:
        parsed = data if isinstance(data, dict) else self._extract_yt_initial_data(html_text)
        if isinstance(parsed, dict):
            ext = ((parsed.get("metadata") or {}).get("channelMetadataRenderer") or {}).get("externalId")
            if isinstance(ext, str) and _YT_CHANNEL_ID_RE.match(ext.strip()):
                return ext.strip()
        if not html_text:
            return None
        for pat in (
            r'"channelMetadataRenderer"\s*:\s*\{[^{}]*"externalId"\s*:\s*"(UC[a-zA-Z0-9_-]{22})"',
            r'<meta\s+itemprop="identifier"\s+content="(UC[a-zA-Z0-9_-]{22})"',
            r'<link\s+rel="canonical"\s+href="https://www\.youtube\.com/channel/(UC[a-zA-Z0-9_-]{22})"',
            r'"externalId"\s*:\s*"(UC[a-zA-Z0-9_-]{22})"',
        ):
            m = re.search(pat, html_text)
            if m:
                return m.group(1)
        return None

    def _extract_youtube_id(self, url: str):
        if not url:
            return None
        clean_url = url.replace("\\", "")
        pattern = r"(?:https?:\/\/)?(?:[a-zA-Z0-9-]+\.)?(?:youtube(?:-nocookie)?\.com\/(?:[^\/\n\s]+\/\S+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=|watch\?.*&v=|live\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})"
        match = re.search(pattern, clean_url)
        return match.group(1) if match else None

    def _yt_request_headers(self) -> dict:
        return {
            **self.http_headers,
            "Cookie": "CONSENT=PENDING+999; SOCS=CAESEwgDEgk0ODE3Nzk3MjQaAmVuIAEaBgiA_LyaBg",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        }

    def _sync_yt_cffi_get(self, url: str, headers: dict) -> Optional[str]:
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("youtube")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                r = s.get(url, headers=headers, timeout=9, allow_redirects=True)
                if r.status_code == 200:
                    return r.text
            finally:
                s.close()
        except Exception:
            pass
        return None

    @asynccontextmanager
    async def _yt_http_ctx(self):
        getter = getattr(self, "_get_shared_http_session", None)
        if getter:
            yield getter()
            return
        async with aiohttp.ClientSession() as temp_sess:
            yield temp_sess

    def _yt_get_kwargs(self, headers: dict, timeout_sec: int, **extra) -> dict:
        kw = {"headers": headers, "timeout": aiohttp.ClientTimeout(total=timeout_sec), **extra}
        proxy = _get_proxy_for_platform("youtube")
        if proxy:
            kw["proxy"] = proxy
        return kw

    def _get_youtube_websub_callback(self) -> Optional[str]:
        base = (os.getenv("WEBSUB_BASE_URL") or os.getenv("RAILWAY_PUBLIC_DOMAIN") or "").strip()
        if not base:
            return None
        if not base.startswith(("http://", "https://")):
            base = f"https://{base}"
        return f"{base.rstrip('/')}/websub/youtube"

    async def _sync_youtube_websub(self):
        if self._is_social_blocked():
            return
        callback_url = self._get_youtube_websub_callback()
        if not callback_url:
            return
        targets = [
            t for t in self.config.get("targets", [])
            if t.get("enabled", True) and t.get("platform") == "youtube" and t.get("identifier")
        ]
        channel_ids = list(dict.fromkeys(str(t["identifier"]).strip() for t in targets))
        if not channel_ids:
            return
        try:
            async with self._yt_http_ctx() as session:
                for cid in channel_ids:
                    if not cid.startswith("UC"):
                        continue
                    data = {
                        "hub.callback": callback_url,
                        "hub.topic": f"https://www.youtube.com/xml/feeds/videos.xml?channel_id={cid}",
                        "hub.verify": "async",
                        "hub.mode": "subscribe",
                        "hub.lease_seconds": "432000",
                    }
                    try:
                        kw = self._yt_get_kwargs(self.http_headers, 8)
                        async with session.post("https://pubsubhubbub.appspot.com/subscribe", data=data, **kw):
                            pass
                    except Exception:
                        pass
        except Exception:
            pass

    async def _handle_youtube_websub_push(self, channel_id: str, video_id: str):
        if not channel_id or not video_id:
            return
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        if hasattr(self, "_is_id_posted") and self._is_id_posted(video_id):
            return
        if hasattr(self.bot, "leader_manager") and not self.bot.leader_manager.is_leader:
            return
        targets = [
            t for t in self.config.get("targets", [])
            if t.get("enabled", True)
            and t.get("platform") == "youtube"
            and t.get("identifier") == channel_id
        ]
        for t in targets:
            if self._is_social_blocked():
                return
            try:
                await asyncio.wait_for(self._process_single_target(t), timeout=90.0)
            except Exception:
                pass

    async def _yt_fetch_text(self, url: str, timeout_sec: int = 8) -> Optional[str]:
        headers = self._yt_request_headers()
        try:
            async with self._yt_http_ctx() as session:
                async with session.get(url, **self._yt_get_kwargs(headers, timeout_sec, allow_redirects=True)) as resp:
                    if resp.status == 200:
                        text = await resp.text()
                        if text and len(text) > 500 and "consent.youtube.com" not in str(resp.url):
                            return text
        except Exception:
            pass

        return await run_in_cog_pool(self, self._sync_yt_cffi_get, url, headers)

    def _sync_yt_cffi_post(self, url: str, payload: dict, headers: dict) -> Optional[dict]:
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("youtube")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                r = s.post(url, json=payload, headers=headers, timeout=9)
                if r.status_code == 200:
                    return r.json()
            finally:
                s.close()
        except Exception:
            pass
        return None

    async def _yt_post_innertube(self, endpoint: str, payload: dict) -> Optional[dict]:
        url = f"https://www.youtube.com/youtubei/v1/{endpoint}?prettyPrint=false"
        headers = {
            **self._yt_request_headers(),
            "Content-Type": "application/json",
            "Origin": "https://www.youtube.com",
            "Referer": "https://www.youtube.com/",
        }
        try:
            timeout = aiohttp.ClientTimeout(total=8)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=payload, headers=headers) as resp:
                    if resp.status == 200:
                        return await resp.json()
        except Exception:
            pass

        return await run_in_cog_pool(self, self._sync_yt_cffi_post, url, payload, headers)

    async def _resolve_youtube_channel(self, identifier: str):
        clean_id = identifier.strip().rstrip("/")
        if "youtube.com/post/" in clean_id or clean_id.startswith("Ugkx"):
            post_id_m = re.search(r"Ugkx[a-zA-Z0-9_-]+", clean_id)
            if post_id_m:
                pid = post_id_m.group(0)
                html_text = await self._yt_fetch_text(f"https://www.youtube.com/post/{pid}")
                if html_text:
                    cid_m = re.search(r'"browseId":"(UC[a-zA-Z0-9_-]{22})"', html_text)
                    name_m = re.search(r'<meta property="og:title" content="(.*?)"', html_text)
                    name = html_lib.unescape(name_m.group(1)) if name_m else "YouTube Creator"
                    if cid_m:
                        return cid_m.group(1), name
                    return pid, name
                return pid, "YouTube Post"

        if re.match(r"^UC[a-zA-Z0-9_-]{22}$", clean_id):
            name = await self._fetch_yt_name_from_rss(clean_id)
            return clean_id, name or "YouTube Channel"

        match = re.search(r"youtube\.com\/channel\/(UC[a-zA-Z0-9_-]{22})", clean_id)
        if match:
            cid = match.group(1)
            name = await self._fetch_yt_name_from_rss(cid)
            return cid, name or "YouTube Channel"

        handle_match = re.search(r"@([a-zA-Z0-9_.-]+)", clean_id)
        if handle_match:
            target_url = f"https://www.youtube.com/@{handle_match.group(1)}"
        elif not clean_id.startswith("http"):
            target_url = f"https://www.youtube.com/@{clean_id}"
        else:
            parsed_u = urllib.parse.urlparse(clean_id)
            path_l = (parsed_u.path or "").strip().lower()
            if path_l in ("", "/", "/live", "/watch", "/shorts", "/results") or path_l.startswith(("/watch", "/live/", "/feed/")):
                return None, None
            target_url = clean_id

        html_text = await self._yt_fetch_text(target_url)
        if html_text:
            cid = self._extract_yt_channel_external_id(html_text)
            if cid:
                name_match = re.search(r'<meta property="og:title" content="(.*?)"', html_text)
                name = html_lib.unescape(name_match.group(1)) if name_match else "YouTube Creator"
                return cid, name
        return None, None

    async def _fetch_yt_name_from_rss(self, channel_id: str):
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        try:
            timeout = aiohttp.ClientTimeout(total=6)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, headers=self.http_headers) as resp:
                    if resp.status == 200:
                        content = await resp.read()
                        root = ET.fromstring(content)
                        elem = root.find("{http://www.w3.org/2005/Atom}title")
                        if elem is not None and elem.text:
                            return elem.text.strip()
        except Exception:
            pass
        return None

    async def _fetch_youtube_rss(self, channel_id: str) -> list:
        if not self._is_valid_yt_channel_id(channel_id):
            return []
        rss_items = []
        rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        try:
            async with self._yt_http_ctx() as session:
                async with session.get(rss_url, **self._yt_get_kwargs(self.http_headers, 6)) as resp:
                    if resp.status == 200:
                        content = await resp.read()
                        root = ET.fromstring(content)
                        ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
                        for entry in root.findall("atom:entry", ns):
                            elem = entry.find("yt:videoId", ns)
                            if elem is not None and elem.text:
                                vid = elem.text.strip()
                                pub_ts = 0
                                pub_elem = entry.find("atom:published", ns)
                                if pub_elem is not None and pub_elem.text:
                                    try:
                                        clean_pub = pub_elem.text.strip().replace("Z", "+00:00")
                                        pub_dt = datetime.fromisoformat(clean_pub)
                                        pub_ts = int(pub_dt.timestamp())
                                    except Exception:
                                        pass
                                rss_items.append({"video_id": vid, "is_live": False, "timestamp": pub_ts})
        except Exception:
            pass
        return rss_items

    async def _fetch_youtube_content(self, channel_id: str):
        if not self._is_valid_yt_channel_id(channel_id):
            return []
        results = []
        seen_ids = set()

        direct_live_id, streams_live, direct_shorts, videos_tab, rss_items = await asyncio.gather(
            self._check_youtube_direct_live(channel_id),
            self._check_youtube_streams_tab(channel_id),
            self._check_youtube_direct_shorts(channel_id),
            self._check_youtube_videos_tab(channel_id),
            self._fetch_youtube_rss(channel_id),
            return_exceptions=True,
        )

        if isinstance(direct_live_id, str) and direct_live_id:
            seen_ids.add(direct_live_id)
            results.append({"video_id": direct_live_id, "is_live": True, "is_members_only": False})

        if isinstance(streams_live, list):
            for st_item in streams_live:
                st_vid = st_item["video_id"]
                if st_vid not in seen_ids:
                    seen_ids.add(st_vid)
                    results.append(st_item)
                elif st_item.get("is_members_only"):
                    for existing in results:
                        if existing.get("video_id") == st_vid:
                            existing["is_members_only"] = True

        if isinstance(direct_shorts, list):
            for s_item in direct_shorts:
                s_vid = s_item["video_id"]
                if s_vid not in seen_ids:
                    seen_ids.add(s_vid)
                    results.append(s_item)

        if isinstance(videos_tab, list):
            for v_item in videos_tab:
                v_vid = v_item["video_id"]
                if v_vid not in seen_ids:
                    seen_ids.add(v_vid)
                    results.append(v_item)

        if isinstance(rss_items, list):
            by_vid = {it["video_id"]: it for it in results}
            for r_item in rss_items:
                vid = r_item["video_id"]
                if vid not in seen_ids:
                    seen_ids.add(vid)
                    results.append(r_item)
                elif r_item.get("timestamp") and not by_vid[vid].get("is_live"):
                    by_vid[vid]["timestamp"] = r_item["timestamp"]

        return results[:10]

    def _clean_yt_thumb(self, thumbnails: list) -> Optional[str]:
        if not thumbnails or not isinstance(thumbnails, list):
            return None
        last = thumbnails[-1]
        u = last.get("url") if isinstance(last, dict) else None
        if u and u.startswith("//"):
            return "https:" + u
        return u

    def _extract_yt_initial_data(self, html_text: str) -> Optional[dict]:
        if not html_text:
            return None
        markers = [
            "var ytInitialData =",
            'window["ytInitialData"] =',
            "ytInitialData =",
        ]
        decoder = json.JSONDecoder()
        for marker in markers:
            idx = html_text.find(marker)
            if idx != -1:
                brace_idx = html_text.find("{", idx + len(marker))
                if brace_idx != -1:
                    try:
                        obj, _ = decoder.raw_decode(html_text[brace_idx:])
                        if isinstance(obj, dict):
                            return obj
                    except Exception:
                        pass
        m = re.search(r'(?:var\s+ytInitialData|window\["ytInitialData"\])\s*=\s*(\{.*?\});\s*</script>', html_text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                pass
        return None

    def _find_yt_backstage_renderers(self, obj) -> list:
        found = []
        if isinstance(obj, dict):
            if "backstagePostRenderer" in obj and isinstance(obj["backstagePostRenderer"], dict):
                found.append(obj["backstagePostRenderer"])
                return found
            if "sharedPostRenderer" in obj and isinstance(obj["sharedPostRenderer"], dict):
                found.append(obj["sharedPostRenderer"])
                return found
            for v in obj.values():
                found.extend(self._find_yt_backstage_renderers(v))
        elif isinstance(obj, list):
            for it in obj:
                found.extend(self._find_yt_backstage_renderers(it))
        return found

    def _parse_yt_backstage_post(self, p: dict, fallback_post_id: Optional[str] = None) -> Optional[dict]:
        pid = p.get("postId") or fallback_post_id
        if not pid:
            return None

        c_obj = p.get("contentText") or p.get("content") or {}
        c_runs = c_obj.get("runs", []) if isinstance(c_obj, dict) else []
        txt = "".join(r.get("text", "") for r in c_runs if isinstance(r, dict))

        orig = {}
        if "originalPost" in p and isinstance(p["originalPost"], dict):
            orig = p["originalPost"].get("backstagePostRenderer") or {}
            orig_runs = (orig.get("contentText") or {}).get("runs", [])
            orig_txt = "".join(r.get("text", "") for r in orig_runs if isinstance(r, dict))
            if orig_txt:
                orig_author = ((orig.get("authorText") or {}).get("runs") or [{}])[0].get("text", "")
                prefix = f"\n\n🔁 Dibagikan dari {orig_author}:\n" if orig_author else "\n\n🔁 "
                txt = (txt + prefix + orig_txt).strip()

        pub_runs = (p.get("publishedTimeText") or {}).get("runs") or []
        pub = pub_runs[0].get("text", "Baru saja") if pub_runs and isinstance(pub_runs[0], dict) else "Baru saja"

        auth_runs = (p.get("authorText") or {}).get("runs") or []
        author = auth_runs[0].get("text", "YouTube Creator") if auth_runs and isinstance(auth_runs[0], dict) else "YouTube Creator"

        avatar_url = self._clean_yt_thumb((p.get("authorThumbnail") or {}).get("thumbnails", []))

        media_url = None
        media_list = []
        att = p.get("backstageAttachment") or orig.get("backstageAttachment") or {}
        if isinstance(att, dict):
            if "backstageImageRenderer" in att:
                media_url = self._clean_yt_thumb((att["backstageImageRenderer"].get("image") or {}).get("thumbnails", []))
            elif "postMultiImageRenderer" in att:
                imgs = att["postMultiImageRenderer"].get("images") or []
                for im in imgs:
                    bir = im.get("backstageImageRenderer") if isinstance(im, dict) else None
                    if bir:
                        u = self._clean_yt_thumb((bir.get("image") or {}).get("thumbnails", []))
                        if u:
                            media_list.append({"url": u, "is_video": False})
                if media_list:
                    media_url = media_list[0]["url"]
            elif "videoRenderer" in att:
                vr = att["videoRenderer"]
                media_url = self._clean_yt_thumb((vr.get("thumbnail") or {}).get("thumbnails", []))
                v_runs = (vr.get("title") or {}).get("runs") or []
                v_title = v_runs[0].get("text", "") if v_runs else (vr.get("title") or {}).get("simpleText", "")
                vid = vr.get("videoId")
                if v_title or vid:
                    vid_line = f"\n\n🎬 {v_title}".rstrip()
                    if vid:
                        vid_line += f"\nhttps://youtu.be/{vid}"
                    txt = (txt + vid_line).strip()
            elif "pollRenderer" in att:
                choices = att["pollRenderer"].get("choices") or []
                poll_lines = []
                for ch in choices:
                    ch_runs = (ch.get("text") or {}).get("runs") or []
                    ch_txt = "".join(r.get("text", "") for r in ch_runs) or (ch.get("text") or {}).get("simpleText", "")
                    if ch_txt:
                        poll_lines.append(f"• {ch_txt}")
                if poll_lines:
                    txt = (txt + "\n\n📊 Polling:\n" + "\n".join(poll_lines)).strip()
            elif "quizRenderer" in att:
                choices = att["quizRenderer"].get("choices") or []
                quiz_lines = []
                for ch in choices:
                    ch_runs = (ch.get("text") or {}).get("runs") or []
                    ch_txt = "".join(r.get("text", "") for r in ch_runs) or (ch.get("text") or {}).get("simpleText", "")
                    if ch_txt:
                        quiz_lines.append(f"• {ch_txt}")
                if quiz_lines:
                    txt = (txt + "\n\n❓ Kuis:\n" + "\n".join(quiz_lines)).strip()

        likes_str = (p.get("voteCount") or {}).get("simpleText") or "0"
        comments_str = "0"
        btn_text = (
            (p.get("actionButtons") or {})
            .get("commentActionButtonsRenderer", {})
            .get("replyButton", {})
            .get("buttonRenderer", {})
            .get("text", {})
        )
        if isinstance(btn_text, dict):
            c_runs = btn_text.get("runs") or []
            comments_str = btn_text.get("simpleText") or (c_runs[0].get("text") if c_runs else None) or "0"

        return {
            "video_id": f"ytpost_{pid}",
            "post_id": pid,
            "url": f"https://www.youtube.com/post/{pid}",
            "creator": author,
            "avatar_url": avatar_url,
            "description": txt,
            "title": f"Post Komunitas Baru dari {author}",
            "published_time": pub,
            "timestamp": parse_relative_wib_timestamp(pub),
            "media_url": media_url,
            "media_list": media_list,
            "thumbnail": media_url or avatar_url,
            "likes_str": likes_str,
            "comments_str": comments_str,
            "content_type": "community_post",
            "platform": "youtube",
            "is_live": False,
            "is_short": False
        }

    def _extract_yt_post_og_fallback(self, html_text: str, post_id: str) -> Optional[dict]:
        if not html_text:
            return None
        author = extract_meta_content(html_text, "og:title") or "YouTube Creator"
        desc = extract_meta_content(html_text, "og:description", "description")
        if not desc:
            return None
        if " - YouTube" in author:
            author = author.replace(" - YouTube", "").strip()
        media_url = extract_meta_content(html_text, "og:image") or None

        return {
            "video_id": f"ytpost_{post_id}",
            "post_id": post_id,
            "url": f"https://www.youtube.com/post/{post_id}",
            "creator": author,
            "avatar_url": None,
            "description": desc,
            "title": f"Post Komunitas Baru dari {author}",
            "published_time": "Baru saja",
            "media_url": media_url,
            "media_list": [],
            "thumbnail": media_url,
            "likes_str": "0",
            "comments_str": "0",
            "content_type": "community_post",
            "platform": "youtube",
            "is_live": False,
            "is_short": False
        }

    async def _fetch_single_youtube_post(self, post_id: str) -> Optional[dict]:
        url = f"https://www.youtube.com/post/{post_id}"
        html_text = await self._yt_fetch_text(url)
        if html_text:
            data = self._extract_yt_initial_data(html_text)
            if data:
                for p in self._find_yt_backstage_renderers(data):
                    parsed = self._parse_yt_backstage_post(p, fallback_post_id=post_id)
                    if parsed:
                        return parsed

        resolved = await self._yt_post_innertube("navigation/resolve_url", {
            "context": {"client": {"clientName": "WEB", "clientVersion": "2.20241101.00.00", "hl": "id", "gl": "ID"}},
            "url": url,
        })
        if isinstance(resolved, dict):
            ep = resolved.get("endpoint", {}).get("browseEndpoint") or {}
            b_id = ep.get("browseId")
            b_params = ep.get("params")
            if b_id:
                browse_data = await self._yt_post_innertube("browse", {
                    "context": {"client": {"clientName": "WEB", "clientVersion": "2.20241101.00.00", "hl": "id", "gl": "ID"}},
                    "browseId": b_id,
                    **({"params": b_params} if b_params else {})
                })
                if isinstance(browse_data, dict):
                    for p in self._find_yt_backstage_renderers(browse_data):
                        parsed = self._parse_yt_backstage_post(p, fallback_post_id=post_id)
                        if parsed:
                            return parsed

        if html_text:
            return self._extract_yt_post_og_fallback(html_text, post_id)
        return None

    async def _fetch_youtube_community_posts(self, channel_id: str) -> list:
        results = []
        seen_pids = set()

        if "Ugkx" in channel_id:
            pid_m = re.search(r"Ugkx[a-zA-Z0-9_-]+", channel_id)
            if pid_m:
                item = await self._fetch_single_youtube_post(pid_m.group(0))
                if item:
                    results.append(item)
                return results

        urls_to_try = [
            f"https://www.youtube.com/channel/{channel_id}/posts",
            f"https://www.youtube.com/channel/{channel_id}/community",
        ]

        for u in urls_to_try:
            html_text = await self._yt_fetch_text(u)
            if not html_text:
                continue
            data = self._extract_yt_initial_data(html_text)
            if not data:
                continue
            for p in self._find_yt_backstage_renderers(data):
                parsed = self._parse_yt_backstage_post(p)
                if parsed and parsed["post_id"] not in seen_pids:
                    seen_pids.add(parsed["post_id"])
                    results.append(parsed)
            if results:
                return results

        browse_data = await self._yt_post_innertube("browse", {
            "context": {"client": {"clientName": "WEB", "clientVersion": "2.20241101.00.00", "hl": "id", "gl": "ID"}},
            "browseId": channel_id,
            "params": "EgVwb3N0c_IGBAoCEgA%3D",
        })
        if isinstance(browse_data, dict):
            for p in self._find_yt_backstage_renderers(browse_data):
                parsed = self._parse_yt_backstage_post(p)
                if parsed and parsed["post_id"] not in seen_pids:
                    seen_pids.add(parsed["post_id"])
                    results.append(parsed)

        return results

    async def _check_youtube_direct_live(self, channel_id: str):
        if not self._is_valid_yt_channel_id(channel_id):
            return None
        ts = int(datetime.now(timezone.utc).timestamp())
        url = f"https://www.youtube.com/channel/{channel_id}/live?t={ts}"
        headers = {
            **self._yt_request_headers(),
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache"
        }
        try:
            async with self._yt_http_ctx() as session:
                async with session.get(url, **self._yt_get_kwargs(headers, 7, allow_redirects=True)) as resp:
                    if resp.status != 200:
                        return None
                    final_url = str(resp.url)
                    if "consent.youtube.com" in final_url:
                        return None
                    html = await resp.text()
                    if not html:
                        return None

                    canon_m = re.search(r'<link\s+rel="canonical"\s+href="([^"]+)"', html)
                    canon_url = canon_m.group(1) if canon_m else ""
                    watch_vid = self._extract_youtube_id(final_url) or self._extract_youtube_id(canon_url)
                    is_watch_page = bool(
                        watch_vid
                        or '"twoColumnWatchNextResults"' in html
                    )

                    if not is_watch_page:
                        streams_items = await run_in_cog_pool(self, self._parse_streams_tab_html, html, channel_id)
                        if streams_items:
                            return streams_items[0]["video_id"]
                        return None

                    player_resp = self._extract_yt_json_var(html, "ytInitialPlayerResponse")
                    vd = player_resp.get("videoDetails") if isinstance(player_resp, dict) and isinstance(player_resp.get("videoDetails"), dict) else {}
                    mf = ((player_resp.get("microformat") or {}).get("playerMicroformatRenderer") or {}) if isinstance(player_resp, dict) else {}

                    page_cid = vd.get("channelId") or mf.get("externalChannelId")
                    if not page_cid and isinstance(player_resp, dict):
                        cid_match = re.search(r'"channelId":"(UC[a-zA-Z0-9_-]{22})"', json.dumps(player_resp))
                        page_cid = cid_match.group(1) if cid_match else None
                    if page_cid != channel_id:
                        return None

                    vid = watch_vid or vd.get("videoId")
                    if not vid or not re.match(r"^[a-zA-Z0-9_-]{11}$", str(vid)):
                        return None

                    has_live_ended = bool(re.search(r'"endTimestamp"\s*:\s*"[^"]+"', html)) or 'itemprop="endDate"' in html
                    if has_live_ended:
                        return None

                    has_live_now = bool(vd.get("isLive")) or bool(re.search(r'"isLiveNow"\s*:\s*true', html)) or bool(re.search(r'"isLive"\s*:\s*true', html))
                    is_upcoming = (
                        bool(vd.get("isUpcoming")) or
                        bool(re.search(r'"isUpcoming"\s*:\s*true', html)) or
                        bool(re.search(r'"status"\s*:\s*"LIVE_STREAM_OFFLINE"', html)) or
                        bool(re.search(r'"status"\s*:\s*"UPCOMING"', html)) or
                        "upcomingEventData" in html or
                        bool(re.search(r'"playabilityStatus"[^}]+"reason"\s*:\s*"Premiere', html, re.IGNORECASE))
                    )

                    if has_live_now or is_upcoming:
                        return vid
        except Exception:
            pass
        return None

    async def _check_youtube_streams_tab(self, channel_id: str) -> list:
        """Scan tab /streams untuk mendeteksi live publik maupun live Members-Only."""
        if not self._is_valid_yt_channel_id(channel_id):
            return []
        ts = int(datetime.now(timezone.utc).timestamp())
        url = f"https://www.youtube.com/channel/{channel_id}/streams?t={ts}"
        headers = {
            **self._yt_request_headers(),
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        }
        html = None
        try:
            async with self._yt_http_ctx() as session:
                async with session.get(url, **self._yt_get_kwargs(headers, 8, allow_redirects=True)) as resp:
                    if resp.status == 200 and "consent.youtube.com" not in str(resp.url):
                        text = await resp.text()
                        if text and '"twoColumnWatchNextResults"' not in text:
                            html = text
        except Exception:
            html = None

        if not html:
            fetched = await self._yt_fetch_text(url)
            if fetched and '"twoColumnWatchNextResults"' not in fetched:
                html = fetched
        if not html:
            return []

        return await run_in_cog_pool(self, self._parse_streams_tab_html, html, channel_id)

    def _collect_renderer_browse_ids(self, node, out: set):
        if isinstance(node, dict):
            be = node.get("browseEndpoint")
            if isinstance(be, dict):
                bid = be.get("browseId")
                if isinstance(bid, str) and bid.startswith("UC"):
                    out.add(bid)
            for v in node.values():
                if isinstance(v, (dict, list)):
                    self._collect_renderer_browse_ids(v, out)
        elif isinstance(node, list):
            for it in node:
                if isinstance(it, (dict, list)):
                    self._collect_renderer_browse_ids(it, out)

    def _parse_streams_tab_html(self, html: str, expected_channel_id: Optional[str] = None) -> list:
        data = self._extract_yt_initial_data(html)
        if not data:
            return []

        contents = data.get("contents") or {}
        if "twoColumnWatchNextResults" in contents:
            return []

        if expected_channel_id:
            page_ext_id = self._extract_yt_channel_external_id(html, data=data)
            if page_ext_id != expected_channel_id:
                return []

        tabs = (contents.get("twoColumnBrowseResultsRenderer") or {}).get("tabs") or []
        scan_root = None
        for t in tabs:
            if not isinstance(t, dict):
                continue
            tr = t.get("tabRenderer") or {}
            if not tr.get("selected"):
                continue
            tab_title = str(tr.get("title") or "").strip().lower()
            tab_url = str((((tr.get("endpoint") or {}).get("commandMetadata") or {}).get("webCommandMetadata") or {}).get("url") or "").lower()
            if tab_url.endswith("/streams") or tab_url.endswith("/live") or tab_title in ("live", "streams", "siaran langsung"):
                scan_root = tr.get("content")
            break
        if scan_root is None:
            return []

        live_items = []
        seen = set()
        queue = deque([scan_root])
        while queue and len(live_items) < 5:
            cur = queue.popleft()
            if isinstance(cur, dict):
                lvm = cur.get("lockupViewModel")
                if isinstance(lvm, dict) and lvm.get("contentId"):
                    vid = str(lvm["contentId"]).strip()
                    ctype = str(lvm.get("contentType") or "")
                    if vid and len(vid) == 11 and vid not in seen and ("VIDEO" in ctype or not ctype):
                        if expected_channel_id:
                            owner_ids = set()
                            meta_vm_chk = (lvm.get("metadata") or {}).get("lockupMetadataViewModel") or {}
                            self._collect_renderer_browse_ids(meta_vm_chk.get("image"), owner_ids)
                            self._collect_renderer_browse_ids(((meta_vm_chk.get("metadata") or {}).get("contentMetadataViewModel") or {}), owner_ids)
                            if owner_ids and expected_channel_id not in owner_ids:
                                continue

                        is_live_badge = False
                        is_members = False
                        is_upcoming = False

                        overlays = ((lvm.get("contentImage") or {}).get("thumbnailViewModel") or {}).get("overlays") or []
                        for ov in overlays:
                            if not isinstance(ov, dict):
                                continue
                            bottom_ov = ov.get("thumbnailBottomOverlayViewModel") or {}
                            for b in (bottom_ov.get("badges") or []):
                                if not isinstance(b, dict):
                                    continue
                                tb = b.get("thumbnailBadgeViewModel") or {}
                                b_style = str(tb.get("badgeStyle") or "").upper()
                                b_text = str(tb.get("text") or "").strip().upper()
                                if b_style == "THUMBNAIL_OVERLAY_BADGE_STYLE_LIVE" or b_text == "LIVE":
                                    is_live_badge = True

                        meta_vm = ((lvm.get("metadata") or {}).get("lockupMetadataViewModel") or {})
                        rows = (((meta_vm.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or [])
                        for row in rows:
                            if not isinstance(row, dict):
                                continue
                            for b in (row.get("badges") or []):
                                if not isinstance(b, dict):
                                    continue
                                bv = b.get("badgeViewModel") or {}
                                b_style = str(bv.get("badgeStyle") or "").upper()
                                b_text = str(bv.get("badgeText") or "").lower()
                                if "MEMBERS_ONLY" in b_style or "member" in b_text or "pelanggan" in b_text or "khusus" in b_text:
                                    is_members = True
                            for part in (row.get("metadataParts") or []):
                                if not isinstance(part, dict):
                                    continue
                                txt_obj = part.get("text") or {}
                                candidate = (part.get("accessibilityLabel") or txt_obj.get("content") or "").lower()
                                if "member" in candidate or "pelanggan" in candidate or "khusus" in candidate:
                                    is_members = True
                                if "scheduled" in candidate or "upcoming" in candidate or "dijadwalkan" in candidate or "premiere" in candidate or "tayang perdana" in candidate:
                                    is_upcoming = True

                        if is_live_badge and not is_upcoming:
                            seen.add(vid)
                            live_items.append({
                                "video_id": vid,
                                "is_live": True,
                                "is_members_only": is_members,
                            })
                    continue

                vr = cur.get("videoRenderer") or cur.get("gridVideoRenderer")
                if isinstance(vr, dict) and vr.get("videoId"):
                    vid = str(vr["videoId"]).strip()
                    if vid and vid not in seen:
                        if expected_channel_id:
                            owner_ids = set()
                            for fld in ("ownerText", "shortBylineText", "longBylineText", "channelThumbnailSupportedRenderers"):
                                self._collect_renderer_browse_ids(vr.get(fld), owner_ids)
                            if owner_ids and expected_channel_id not in owner_ids:
                                continue

                        overlays = vr.get("thumbnailOverlays") or []
                        is_live_badge = False
                        for ov in overlays:
                            if isinstance(ov, dict):
                                t_ov = ov.get("thumbnailOverlayTimeStatusRenderer") or {}
                                if str(t_ov.get("style", "")).upper() == "LIVE":
                                    is_live_badge = True
                        badges = vr.get("badges") or []
                        is_members = False
                        for b in badges:
                            if isinstance(b, dict):
                                mbr = b.get("metadataBadgeRenderer") or {}
                                style = str(mbr.get("style", ""))
                                label = str(mbr.get("label", "")).lower()
                                if "MEMBERS_ONLY" in style or "member" in label or "pelanggan" in label:
                                    is_members = True
                                if style == "BADGE_STYLE_TYPE_LIVE_NOW" or label == "live":
                                    is_live_badge = True
                        is_upcoming = bool(vr.get("upcomingEventData"))
                        if is_live_badge and not is_upcoming:
                            seen.add(vid)
                            live_items.append({
                                "video_id": vid,
                                "is_live": True,
                                "is_members_only": is_members,
                            })
                    continue
                for v in cur.values():
                    if isinstance(v, (dict, list)):
                        queue.append(v)
            elif isinstance(cur, list):
                for item in cur:
                    if isinstance(item, (dict, list)):
                        queue.append(item)
        return live_items[:5]

    def _parse_videos_tab_html(self, html: str) -> list:
        data = self._extract_yt_initial_data(html)
        if not data:
            return []
        if "twoColumnWatchNextResults" in (data.get("contents") or {}):
            return []

        video_items = []
        seen = set()
        now_wib = datetime.now(WIB_TZ)
        queue = deque([data])
        while queue and len(video_items) < 6:
            cur = queue.popleft()
            if isinstance(cur, dict):
                lvm = cur.get("lockupViewModel")
                if isinstance(lvm, dict) and lvm.get("contentId"):
                    vid = str(lvm["contentId"]).strip()
                    ctype = str(lvm.get("contentType") or "")
                    if vid and len(vid) == 11 and vid not in seen and ("VIDEO" in ctype or not ctype):
                        seen.add(vid)
                        meta_vm = ((lvm.get("metadata") or {}).get("lockupMetadataViewModel") or {})
                        rows = (((meta_vm.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or [])
                        pub_ts = 0
                        is_upcoming = False
                        is_members = False
                        for row in rows:
                            if not isinstance(row, dict):
                                continue
                            for part in (row.get("metadataParts") or []):
                                if not isinstance(part, dict):
                                    continue
                                txt_obj = part.get("text") or {}
                                candidate = part.get("accessibilityLabel") or txt_obj.get("content") or ""
                                low_c = candidate.lower()
                                if "member" in low_c or "khusus" in low_c:
                                    is_members = True
                                if "premiere" in low_c or "tayang perdana" in low_c or "scheduled" in low_c:
                                    is_upcoming = True
                                if not pub_ts and candidate:
                                    pub_ts = parse_relative_wib_timestamp(candidate, now_wib)
                        video_items.append({
                            "video_id": vid,
                            "is_live": False,
                            "is_upcoming": is_upcoming,
                            "is_members_only": is_members,
                            "timestamp": pub_ts,
                        })
                    continue

                vr = cur.get("videoRenderer") or cur.get("gridVideoRenderer")
                if isinstance(vr, dict) and vr.get("videoId"):
                    vid = str(vr["videoId"]).strip()
                    if vid and vid not in seen:
                        seen.add(vid)
                        pub_obj = vr.get("publishedTimeText") or {}
                        pub_text = pub_obj.get("simpleText") or ""
                        if not pub_text and isinstance(pub_obj.get("runs"), list):
                            pub_text = "".join(r.get("text", "") for r in pub_obj["runs"] if isinstance(r, dict))
                        pub_ts = parse_relative_wib_timestamp(pub_text, now_wib) if pub_text else 0
                        is_upcoming = bool(vr.get("upcomingEventData"))
                        is_members = any(
                            isinstance(b, dict) and (
                                "MEMBERS_ONLY" in str((b.get("metadataBadgeRenderer") or {}).get("style", ""))
                                or "member" in str((b.get("metadataBadgeRenderer") or {}).get("label", "")).lower()
                            )
                            for b in (vr.get("badges") or [])
                        )
                        video_items.append({
                            "video_id": vid,
                            "is_live": False,
                            "is_upcoming": is_upcoming,
                            "is_members_only": is_members,
                            "timestamp": pub_ts,
                        })
                    continue
                for v in cur.values():
                    if isinstance(v, (dict, list)):
                        queue.append(v)
            elif isinstance(cur, list):
                for item in cur:
                    if isinstance(item, (dict, list)):
                        queue.append(item)
        return video_items

    async def _check_youtube_videos_tab(self, channel_id: str) -> list:
        if not self._is_valid_yt_channel_id(channel_id):
            return []
        ts = int(datetime.now(timezone.utc).timestamp())
        url = f"https://www.youtube.com/channel/{channel_id}/videos?t={ts}"
        headers = {
            **self._yt_request_headers(),
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        }
        html = None
        try:
            async with self._yt_http_ctx() as session:
                async with session.get(url, **self._yt_get_kwargs(headers, 6, allow_redirects=True)) as resp:
                    if resp.status == 200:
                        text = await resp.text()
                        if "consent.youtube.com" not in str(resp.url) and self._extract_yt_channel_external_id(text) == channel_id:
                            html = text
        except Exception:
            html = None

        if not html:
            fetched = await self._yt_fetch_text(url, timeout_sec=6)
            if fetched and self._extract_yt_channel_external_id(fetched) == channel_id:
                html = fetched
        if not html:
            return []
        return await run_in_cog_pool(self, self._parse_videos_tab_html, html)

    async def _check_youtube_direct_shorts(self, channel_id: str) -> list:
        if not self._is_valid_yt_channel_id(channel_id):
            return []
        ts = int(datetime.now(timezone.utc).timestamp())
        url = f"https://www.youtube.com/channel/{channel_id}/shorts?t={ts}"
        headers = {
            **self._yt_request_headers(),
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache"
        }
        try:
            async with self._yt_http_ctx() as session:
                async with session.get(url, **self._yt_get_kwargs(headers, 7, allow_redirects=True)) as resp:
                    if resp.status != 200 or "consent.youtube.com" in str(resp.url):
                        return []
                    html = await resp.text()
                    if self._extract_yt_channel_external_id(html) != channel_id:
                        return []
                    raw_shorts = re.findall(r'/shorts/([a-zA-Z0-9_-]{11})', html)
                    if not raw_shorts:
                        raw_shorts = re.findall(r'\"videoId\":\"([a-zA-Z0-9_-]{11})\"', html)
                    unique_vids = list(dict.fromkeys(raw_shorts))
                    candidate_vids = [
                        vid for vid in unique_vids[:3]
                        if not (hasattr(self, "_is_id_posted") and self._is_id_posted(vid))
                    ]
                    if not candidate_vids:
                        return []
                    metas = await asyncio.gather(
                        *[self._fetch_youtube_metadata(vid, False) for vid in candidate_vids],
                        return_exceptions=True,
                    )
                    results = []
                    for vid, meta in zip(candidate_vids, metas):
                        if isinstance(meta, Exception) or not isinstance(meta, dict):
                            continue
                        real_ts = meta.get("timestamp") or 0
                        results.append({
                            "video_id": vid,
                            "is_live": False,
                            "is_short": True,
                            "timestamp": real_ts,
                            "_cached_meta": meta,
                        })
                    return results
        except Exception:
            pass
        return []

    async def _fetch_youtube_metadata(self, video_id: str, is_live_hint: bool = False, is_members_only_hint: bool = False):
        watch_url = f"https://www.youtube.com/watch?v={video_id}"
        shorts_url = f"https://www.youtube.com/shorts/{video_id}"
        oembed_url = f"https://www.youtube.com/oembed?url={watch_url}&format=json"

        meta = {
            "video_id": str(video_id),
            "title": f"Video #{video_id}",
            "creator": "YouTube Creator",
            "channel_id": None,
            "url": watch_url,
            "thumbnail": f"https://img.youtube.com/vi/{video_id}/maxresdefault.jpg",
            "is_live": is_live_hint,
            "is_members_only": is_members_only_hint,
            "is_short": False,
            "is_premiere": False,
            "is_upcoming": False,
            "scheduled_start_time": None,
            "description": "",
            "timestamp": 0,
        }

        async def _probe_shorts():
            try:
                async with self._yt_http_ctx() as session:
                    async with session.get(shorts_url, **self._yt_get_kwargs(self._yt_request_headers(), 5, allow_redirects=False)) as s_resp:
                        return s_resp.status == 200
            except Exception:
                return False

        async def _probe_oembed():
            try:
                async with self._yt_http_ctx() as session:
                    async with session.get(oembed_url, **self._yt_get_kwargs(self.http_headers, 5)) as resp:
                        if resp.status == 200:
                            return await resp.json()
            except Exception:
                pass
            return None

        async def _probe_watch_html():
            headers = self._yt_request_headers()
            try:
                async with self._yt_http_ctx() as session:
                    async with session.get(watch_url, **self._yt_get_kwargs(headers, 8, allow_redirects=True)) as resp:
                        if resp.status == 200 and "consent.youtube.com" not in str(resp.url):
                            text = await resp.text()
                            if text and ('"channelId"' in text or '"externalChannelId"' in text):
                                return text
            except Exception:
                pass
            return await self._yt_fetch_text(watch_url, timeout_sec=8)

        is_short_res, oembed_data, html = await asyncio.gather(
            _probe_shorts(),
            _probe_oembed(),
            _probe_watch_html(),
        )

        if is_short_res:
            meta["is_short"] = True
            meta["url"] = shorts_url
            meta["is_live"] = False

        if isinstance(oembed_data, dict):
            raw_title = oembed_data.get("title", "")
            if not raw_title and "html" in oembed_data:
                t_match = re.search(r'title=["\'](.*?)["\']', oembed_data["html"])
                if t_match:
                    raw_title = t_match.group(1)
            if raw_title:
                meta["title"] = clean_hyperlink_title(raw_title)
            if oembed_data.get("author_name"):
                meta["creator"] = oembed_data["author_name"]
            if oembed_data.get("thumbnail_url"):
                meta["thumbnail"] = oembed_data["thumbnail_url"]

        if html:
            player_resp = self._extract_yt_json_var(html, "ytInitialPlayerResponse")
            vd = player_resp.get("videoDetails") if isinstance(player_resp, dict) and isinstance(player_resp.get("videoDetails"), dict) else {}
            mf = ((player_resp.get("microformat") or {}).get("playerMicroformatRenderer") or {}) if isinstance(player_resp, dict) else {}
            cid_val = vd.get("channelId") or mf.get("externalChannelId")
            if not cid_val:
                cid_match = re.search(r'"(?:channelId|externalChannelId)":"(UC[a-zA-Z0-9_-]{22})"', html)
                cid_val = cid_match.group(1) if cid_match else None
            if cid_val:
                meta["channel_id"] = cid_val

            has_live_now = (
                bool(re.search(r'"isLiveNow"\s*:\s*true', html))
                or bool(re.search(r'"isLive"\s*:\s*true', html))
                or (bool(re.search(r'"isLiveContent"\s*:\s*true', html)) and not bool(re.search(r'"endTimestamp"\s*:\s*"[^"]+"', html)))
            )
            has_live_ended = bool(re.search(r'"endTimestamp"\s*:\s*"[^"]+"', html)) or 'itemprop="endDate"' in html

            if "BADGE_STYLE_TYPE_MEMBERS_ONLY" in html or "Join this channel to get access" in html or "members-only" in html.lower():
                meta["is_members_only"] = True

            is_upcoming = (
                bool(re.search(r'"isUpcoming"\s*:\s*true', html)) or
                bool(re.search(r'"status"\s*:\s*"LIVE_STREAM_OFFLINE"', html)) or
                bool(re.search(r'"status"\s*:\s*"UPCOMING"', html)) or
                bool(re.search(r'"playabilityStatus"[^}]+"reason"\s*:\s*"Premiere', html, re.IGNORECASE))
            )
            is_premiere = is_upcoming or bool(re.search(r'"isPremiere"\s*:\s*true', html)) or "upcomingEventData" in html

            meta["is_premiere"] = is_premiere
            meta["is_upcoming"] = is_upcoming

            sched_m = re.search(r'"scheduledStartTime"\s*:\s*"(\d+)"', html)
            if sched_m:
                try:
                    meta["scheduled_start_time"] = int(sched_m.group(1))
                except Exception:
                    pass

            if is_upcoming:
                meta["is_live"] = False
            else:
                if not meta.get("is_short") and not meta["is_live"]:
                    if has_live_now and not has_live_ended:
                        meta["is_live"] = True
                elif meta["is_live"] and has_live_ended:
                    meta["is_live"] = False
                elif meta["is_live"] and not has_live_now and not meta.get("is_members_only"):
                    meta["is_live"] = False

            date_match = re.search(r'\"(?:uploadDate|datePublished)\"\s*:\s*\"([^\"]+)\"', html)
            if date_match:
                try:
                    dt = datetime.fromisoformat(date_match.group(1).replace("Z", "+00:00"))
                    meta["timestamp"] = int(dt.timestamp())
                except Exception:
                    pass

            desc_match = re.search(r'<meta property=\"og:description\" content=\"(.*?)\"', html)
            if desc_match:
                meta["description"] = desc_match.group(1)

        return meta

    @commands.hybrid_group(name="yt", description="Manajemen pemantauan YouTube")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def yt_group(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await self.yt_setup(ctx)

    @yt_group.command(name="setup", description="Dashboard All-in-One konfigurasi pemantauan YouTube")
    @app_commands.describe(target="Nama channel atau ID YouTube yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def yt_setup(self, ctx: commands.Context, target: Optional[str] = None):
        found = None
        if target:
            clean = target.strip().lower()
            for t in self.config.get("targets", []):
                if t.get("platform") == "youtube" and (t.get("identifier", "").lower() == clean or clean in t.get("display_name", "").lower() or t.get("id") == clean):
                    found = t
                    break
            if not found:
                return await ctx.send(f"Channel `{target}` tidak ditemukan.", ephemeral=True)

        view = YouTubeStudioView(self, ctx.guild, ctx.author, initial_target=found)
        await ctx.send(embed=view.build_embed(), view=view, ephemeral=True)

    @yt_group.command(name="studio", description="Buka panel All-in-One Studio YouTube")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def yt_studio(self, ctx: commands.Context, target: Optional[str] = None):
        await self.yt_setup(ctx, target)

    @yt_group.command(name="add", description="Tambah channel YouTube untuk dipantau")
    @commands.is_owner()
    async def yt_add(self, ctx: commands.Context, identifier: str, target_channel: discord.TextChannel = None):
        channel_to_use = target_channel or ctx.channel
        cid, name = await self._resolve_youtube_channel(identifier)
        if not cid:
            return await ctx.send(f"Channel YouTube `{identifier}` tidak ditemukan.", ephemeral=True)

        for t in self.config["targets"]:
            if t.get("platform") == "youtube" and t.get("identifier") == cid:
                t["target_channel_id"] = channel_to_use.id
                t["target_guild_id"] = ctx.guild.id if ctx.guild else None
                t["display_name"] = name
                self._save_config()
                return await ctx.send(f"Channel **{name}** (`{cid}`) sudah terdaftar, target diperbarui ke {channel_to_use.mention}.", ephemeral=True)

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "youtube",
            "identifier": cid,
            "display_name": name,
            "target_guild_id": ctx.guild.id if ctx.guild else None,
            "target_channel_id": channel_to_use.id,
            "content": "@everyone {ai_hype}",
            "custom_template": "@everyone {ai_hype}",
            "card_title": "[{judul}]({url})",
            "card_desc": "{deskripsi}",
            "button_label": None,
            "use_card": True,
            "enabled": True,
            "video_enabled": True,
            "live_enabled": True,
            "shorts_enabled": True,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        self.config["targets"].append(new_target)
        self._save_config()

        current_items = await self._fetch_youtube_content(cid)
        for it in current_items:
            if not it.get("is_live"):
                if it["video_id"] not in self.cache["posted_ids"]:
                    self.cache["posted_ids"].append(it["video_id"])
        self._save_cache()

        await ctx.send(f"Berhasil menambahkan channel **{name}** (`{cid}`) ke pemantauan di {channel_to_use.mention}.", ephemeral=True)

    @yt_group.command(name="remove", description="Hapus channel YouTube dari pemantauan")
    @commands.is_owner()
    async def yt_remove(self, ctx: commands.Context, identifier: str):
        before_count = len(self.config["targets"])
        self.config["targets"] = [
            t for t in self.config["targets"]
            if not (t.get("platform") == "youtube" and (t.get("identifier") == identifier or identifier in t.get("display_name", "")))
        ]
        if len(self.config["targets"]) < before_count:
            self._save_config()
            return await ctx.send(f"Channel YouTube `{identifier}` berhasil dihapus dari pemantauan.", ephemeral=True)
        await ctx.send(f"Channel `{identifier}` tidak ditemukan di daftar pemantauan.", ephemeral=True)

    @yt_group.command(name="config", description="Buka panel pengaturan untuk channel YouTube")
    @app_commands.describe(target="Nama channel atau ID YouTube yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def yt_config(self, ctx: commands.Context, target: Optional[str] = None):
        await self.yt_setup(ctx, target)

    @yt_group.command(name="clearcache", description="Bersihkan cache riwayat video YouTube agar bot mendeteksi ulang")
    @app_commands.describe(target="Channel ID atau nama channel yang ingin dibersihkan cachenya (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def yt_clearcache(self, ctx: commands.Context, target: Optional[str] = None):
        await ctx.defer(ephemeral=True)
        count = await self._clear_target_cache("youtube", target)
        if target:
            await ctx.send(f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk YouTube target `{target}`! Video berikutnya akan dianggap baru.", ephemeral=True)
        else:
            await ctx.send(f"🧹 Berhasil membersihkan seluruh cache YouTube (**{count}** video)! Seluruh channel YouTube akan diperiksa ulang.", ephemeral=True)

    @yt_group.command(name="list", description="Daftar channel YouTube yang dipantau")
    @commands.is_owner()
    async def yt_list(self, ctx: commands.Context):
        yt_targets = [t for t in self.config["targets"] if t.get("platform") == "youtube"]
        if not yt_targets:
            return await ctx.send("Belum ada channel YouTube yang dipantau.", ephemeral=True)

        lines = ["**Daftar Pemantauan YouTube:**"]
        for idx, t in enumerate(yt_targets, 1):
            status = "AKTIF" if t.get("enabled", True) else "NONAKTIF"
            ch_mention = f"<#{t['target_channel_id']}>"
            lines.append(f"{idx}. **{t['display_name']}** (`{t['identifier']}`) - {ch_mention} [{status}] Mode: `{t.get('message_mode', 'ai')}` Mention: `{t.get('mention_role')}`")
        await ctx.send("\n".join(lines), ephemeral=True)

    @yt_group.command(name="test", description="Kirim uji coba notifikasi untuk URL YouTube")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def yt_test(self, ctx: commands.Context, url: str, channel: discord.TextChannel = None):
        target_channel = channel or ctx.channel
        await ctx.defer(ephemeral=True)

        pid_m = re.search(r"Ugkx[a-zA-Z0-9_-]+", url or "")
        if pid_m or "/post/" in (url or ""):
            if not pid_m:
                return await ctx.send("URL Post Komunitas YouTube tidak valid.", ephemeral=True)
            pid = pid_m.group(0)
            meta = await self._fetch_single_youtube_post(pid)
            if not meta:
                return await ctx.send("❌ Gagal mengambil data Post Komunitas YouTube dari URL tersebut.", ephemeral=True)
            vid = meta.get("video_id", pid)
        else:
            vid = self._extract_youtube_id(url)
            if not vid:
                return await ctx.send("URL YouTube tidak valid.", ephemeral=True)
            meta = await self._fetch_youtube_metadata(vid)

        meta = dict(meta)
        meta["force_test"] = True
        existing_target = None
        cid = meta.get("channel_id")
        for t in self.config.get("targets", []):
            if t.get("platform") == "youtube" and (t.get("identifier") == cid or (cid and cid in str(t.get("identifier", "")))):
                existing_target = t
                break

        dummy_target = {
            "platform": "youtube",
            "identifier": meta.get("channel_id") or "test",
            "display_name": meta.get("creator", "Creator"),
            "target_channel_id": target_channel.id,
            "content": existing_target.get("content", "@everyone {ai_hype}") if existing_target else "{ai_hype}",
            "mention_role": existing_target.get("mention_role", "none") if existing_target else "none",
            "message_mode": existing_target.get("message_mode", "ai") if existing_target else "ai",
            "custom_template": existing_target.get("custom_template") if existing_target else None,
            "card_title": existing_target.get("card_title") if existing_target else None,
            "card_desc": existing_target.get("card_desc") if existing_target else None,
            "button_label": existing_target.get("button_label") if existing_target else None,
            "use_card": existing_target.get("use_card", True) if existing_target else True,
        }
        card_sent = await self._send_content_card(dummy_target, meta)
        embed = discord.Embed(
            title="🎬 Preview Pengujian Notifikasi YouTube",
            description="Pengujian notifikasi berhasil diproses dengan detail konten di bawah ini:",
            color=0xFF0000
        )
        embed.add_field(name="👤 Channel / Kreator", value=f"**{meta.get('creator', 'Creator')}**", inline=True)
        embed.add_field(name="🆔 ID Konten", value=f"`{meta.get('video_id', vid)}`", inline=True)
        embed.add_field(name="📢 Saluran Target", value=target_channel.mention, inline=True)
        embed.add_field(name="📝 Judul / Konten", value=(meta.get('title') or meta.get('description') or 'Konten')[:250], inline=False)
        embed.add_field(name="🔗 Tautan", value=f"[Buka di YouTube]({meta.get('url', url)})", inline=False)
        status_text = f"✅ Notifikasi berhasil dikirim ke {target_channel.mention}." if card_sent else f"⚠️ Gagal mengirim notifikasi ke {target_channel.mention}."
        embed.add_field(name="⚡ Status Pengiriman", value=status_text, inline=False)
        if meta.get("thumbnail"):
            embed.set_thumbnail(url=meta["thumbnail"])
        embed.set_footer(text="Gunakan link video atau post komunitas YouTube untuk preview format notifikasi.")
        await ctx.send(embed=embed, ephemeral=True)

    @yt_group.command(name="check", description="Paksa cek pembaruan YouTube sekarang")
    @commands.is_owner()
    async def yt_check(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        targets = [t for t in self.config["targets"] if t.get("platform") == "youtube" and t.get("enabled", True)]
        found_any = 0
        for t in targets:
            res = await self._process_single_target(t)
            if isinstance(res, int):
                found_any += res
        await ctx.send(f"Pengecekan selesai. Ditemukan dan dikirim: {found_any} konten baru.", ephemeral=True)
