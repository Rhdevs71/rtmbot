from .common import *
from .common import _SilentYDLLogger, _get_proxy_for_platform
from .views import *


def _collect_tiktok_covers(*raw_sources) -> list[str]:
    """Kumpulkan URL thumbnail/cover TikTok unik dan valid secara berurutan."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(val):
        if isinstance(val, dict):
            url_list = val.get("urlList") or val.get("url_list")
            if isinstance(url_list, list):
                for item in url_list:
                    _add(item)
            for k in ("url", "cover", "origin_cover", "originCover", "coverUrl", "originCoverUrl"):
                if k in val:
                    _add(val.get(k))
            return
        if isinstance(val, (list, tuple)):
            for item in val:
                _add(item)
            return
        if not isinstance(val, str):
            return
        u = html_lib.unescape(val.strip())
        if not u:
            return
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = "https://www.tikwm.com" + u
        if u.startswith(("http://", "https://")) and u not in seen:
            seen.add(u)
            candidates.append(u)

    for src in raw_sources:
        _add(src)
    return candidates


class TikTokMixin:
    def _sync_tiktok_web_profile(self, username: str):
        clean_user = normalize_tiktok_username(username)
        if not clean_user:
            return None, None, None, None
        url = f"https://www.tiktok.com/@{clean_user}"
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("tiktok")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                mobile_headers = {
                    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://www.tiktok.com/",
                }
                r = s.get(url, headers=mobile_headers, timeout=10)
            finally:
                s.close()
            if r.status_code == 200:
                text = r.text
                idx = text.find("__UNIVERSAL_DATA_FOR_REHYDRATION__")
                if idx != -1:
                    c_start = text.find(">", idx) + 1
                    c_end = text.find("</script>", c_start)
                    if c_start > 0 and c_end != -1:
                        data = json.loads(text[c_start:c_end])
                        scope = data.get("__DEFAULT_SCOPE__", {})
                        user_detail = scope.get("webapp.user-detail", {})
                        u_info = user_detail.get("userInfo", {})
                        user = u_info.get("user", {})
                        sec_uid = user.get("secUid")
                        display_name = user.get("nickname") or clean_user
                        avatar = user.get("avatarLarger") or user.get("avatarMedium") or user.get("avatarThumb")
                        room_id = str(user.get("roomId") or "").strip()
                        live_item = None
                        if room_id and room_id != "0":
                            signature = user.get("signature") or f"Sedang live streaming di TikTok: @{clean_user}"
                            live_item = {
                                "video_id": f"live_{clean_user}_{room_id}",
                                "room_id": room_id,
                                "title": f"Live Streaming TikTok - @{clean_user}",
                                "creator": display_name,
                                "url": f"https://www.tiktok.com/@{clean_user}/live",
                                "thumbnail": avatar,
                                "description": clean_hyperlink_title(signature) or f"Sedang siaran langsung di TikTok: @{clean_user}",
                                "is_live": True,
                                "sec_uid": sec_uid,
                            }
                        return live_item, sec_uid, display_name, avatar
        except Exception:
            pass
        return None, None, None, None

    def _sync_tiktok_live(self, username: str):
        clean_user = normalize_tiktok_username(username)
        if not clean_user:
            return None
        live_item, _, _, _ = self._sync_tiktok_web_profile(clean_user)
        if live_item:
            return live_item

        try:
            live_url = f"https://www.tiktok.com/@{clean_user}/live"
            ydl_opts = {
                "extract_flat": True,
                "quiet": True,
                "no_warnings": True,
                "socket_timeout": 8,
                "logger": _SilentYDLLogger(),
            }
            try:
                from yt_dlp.networking.impersonate import ImpersonateTarget
                ydl_opts["impersonate"] = ImpersonateTarget.from_str("chrome")
            except Exception:
                pass
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(live_url, download=False)
                if info and info.get("is_live"):
                    room_id = str(info.get("id") or "active")
                    display_name = info.get("creator") or info.get("uploader") or clean_user
                    title = clean_hyperlink_title(info.get("title")) or f"Live Streaming TikTok - @{clean_user}"
                    return {
                        "video_id": f"live_{clean_user}_{room_id}",
                        "room_id": room_id,
                        "title": title,
                        "creator": display_name,
                        "url": live_url,
                        "thumbnail": info.get("thumbnail"),
                        "description": title,
                        "is_live": True,
                    }
        except Exception:
            pass
        return None

    def _sync_tiktok_secuid_videos(self, sec_uid: str, username: str, display_name: Optional[str] = None):
        if not sec_uid:
            return []
        clean_user = normalize_tiktok_username(username)
        creator_name = display_name or clean_user
        ydl_opts = {
            "extract_flat": True,
            "quiet": True,
            "no_warnings": True,
            "socket_timeout": 10,
            "logger": _SilentYDLLogger(),
        }
        try:
            from yt_dlp.networking.impersonate import ImpersonateTarget
            ydl_opts["impersonate"] = ImpersonateTarget.from_str("chrome")
        except Exception:
            pass
        proxy = _get_proxy_for_platform("tiktok")
        if proxy:
            ydl_opts["proxy"] = proxy
        try:
            import itertools
            from yt_dlp.extractor.tiktok import TikTokUserIE
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ie = TikTokUserIE(ydl)
                entries = list(itertools.islice(ie._entries(sec_uid, clean_user), 5))
                if not entries:
                    return []
                results = []
                for entry in entries:
                    if not entry:
                        continue
                    vid = str(entry.get("id") or "")
                    if not vid:
                        continue
                    url = f"https://www.tiktok.com/@{clean_user}/video/{vid}"
                    uploader = entry.get("uploader") or entry.get("channel") or creator_name
                    raw_title = entry.get("title") or entry.get("description") or ""
                    cleaned_title = clean_hyperlink_title(raw_title) or f"TikTok Video by @{clean_user}"
                    t_url = entry.get("thumbnail")
                    if not t_url and entry.get("thumbnails"):
                        t_url = entry["thumbnails"][0].get("url")
                    results.append({
                        "video_id": vid,
                        "title": cleaned_title,
                        "creator": uploader,
                        "url": url,
                        "thumbnail": t_url,
                        "description": raw_title or cleaned_title,
                        "is_live": False,
                        "sec_uid": sec_uid,
                    })
                return results
        except Exception:
            return []

    def _sync_tiktok_embed(self, username: str):
        clean_user = normalize_tiktok_username(username)
        if not clean_user:
            return []
        url = f"https://www.tiktok.com/embed/@{clean_user}"
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("tiktok")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                s.headers.update({
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Referer": "https://www.tiktok.com/",
                    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8",
                })
                r = s.get(url, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                return []
            text = r.text
            idx = text.find("__FRONTITY_CONNECT_STATE__")
            if idx == -1:
                return []
            content_start = text.find(">", idx) + 1
            content_end = text.find("</script>", content_start)
            if content_start == 0 or content_end == -1:
                return []
            raw_json = text[content_start:content_end]
            data = json.loads(raw_json)
            src = data.get("source", {}).get("data", {})
            results = []
            for k, v in src.items():
                if isinstance(v, dict) and "videoList" in v:
                    u_info = v.get("userInfo") or {}
                    display_name = u_info.get("nickname") or clean_user
                    for item in v.get("videoList", []):
                        vid = str(item.get("id") or "")
                        if not vid:
                            continue
                        desc = item.get("desc") or ""
                        covers = _collect_tiktok_covers(
                            item.get("coverUrl"),
                            item.get("originCoverUrl"),
                            item.get("dynamicCoverUrl"),
                        )
                        cover = covers[0] if covers else None
                        results.append({
                            "video_id": vid,
                            "title": clean_hyperlink_title(desc) or f"TikTok Video by @{clean_user}",
                            "creator": display_name,
                            "url": f"https://www.tiktok.com/@{clean_user}/video/{vid}",
                            "thumbnail": cover,
                            "thumbnail_candidates": covers,
                            "description": desc or f"TikTok Video by @{clean_user}",
                            "is_live": False,
                        })
            results.sort(key=lambda x: int(x["video_id"]) if x["video_id"].isdigit() else 0, reverse=True)
            return results
        except Exception:
            return []

    def _sync_tiktok_profile(self, username: str):
        clean_user = normalize_tiktok_username(username)
        if not clean_user:
            return None
        url = f"https://www.tiktok.com/@{clean_user}/"

        ydl_opts = {
            "extract_flat": True,
            "quiet": True,
            "no_warnings": True,
            "playlist_items": "1:5",
            "socket_timeout": 10,
            "logger": _SilentYDLLogger(),
        }
        try:
            from yt_dlp.networking.impersonate import ImpersonateTarget
            ydl_opts["impersonate"] = ImpersonateTarget.from_str("chrome")
        except Exception:
            pass
        proxy = _get_proxy_for_platform("tiktok")
        if proxy:
            ydl_opts["proxy"] = proxy
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                return ydl.extract_info(url, download=False)
        except Exception:
            return None

    def _sync_tiktok_tikwm_feed(self, clean_user: str, display_name: Optional[str] = None):
        creator_name = display_name or clean_user
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("tiktok")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}

                try:
                    r_user = s.get(
                        f"https://www.tikwm.com/api/user/posts?unique_id={clean_user}&count=6",
                        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"},
                        timeout=8
                    )
                    if r_user.status_code == 200:
                        d_json = r_user.json()
                        if d_json.get("code") == 0 and d_json.get("data", {}).get("videos"):
                            u_res = []
                            for v_item in d_json["data"]["videos"]:
                                vid = str(v_item.get("video_id") or "")
                                if not vid:
                                    continue
                                raw_t = v_item.get("title") or ""
                                c_title = clean_hyperlink_title(raw_t) or f"TikTok Video by @{clean_user}"
                                covers = _collect_tiktok_covers(
                                    v_item.get("cover"),
                                    v_item.get("origin_cover"),
                                    v_item.get("ai_dynamic_cover"),
                                    v_item.get("dynamic_cover"),
                                )
                                cover = covers[0] if covers else None
                                nick = v_item.get("author", {}).get("nickname") or creator_name
                                ct_raw = v_item.get("create_time") or 0
                                try:
                                    ct_ts = int(ct_raw) if ct_raw else 0
                                except (TypeError, ValueError):
                                    ct_ts = 0
                                u_res.append({
                                    "video_id": vid,
                                    "title": c_title,
                                    "creator": nick,
                                    "url": f"https://www.tiktok.com/@{clean_user}/video/{vid}",
                                    "thumbnail": cover,
                                    "thumbnail_candidates": covers,
                                    "description": raw_t or c_title,
                                    "timestamp": ct_ts,
                                    "is_live": False,
                                })
                            if u_res:
                                return u_res
                except Exception:
                    pass

                url = f"https://www.tiktok.com/@{clean_user}"
                mobile_headers = {
                    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://www.tiktok.com/",
                }
                r = s.get(url, headers=mobile_headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                return []

            m_json = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', r.text, re.DOTALL)
            if m_json:
                try:
                    jd = json.loads(m_json.group(1))
                    scope = jd.get("__DEFAULT_SCOPE__", {})
                    items_struct = (
                        scope.get("webapp.user-detail", {}).get("itemStructList", []) or
                        scope.get("webapp.user-post", {}).get("itemStructList", []) or []
                    )
                    rehydrated_res = []
                    for itm in items_struct:
                        vid = str(itm.get("id") or "")
                        if not vid:
                            continue
                        c_title = clean_hyperlink_title(itm.get("desc") or "") or f"TikTok Video by @{clean_user}"
                        vid_obj = itm.get("video") or {}
                        img_post_cover = ((itm.get("imagePost") or {}).get("cover") or {}).get("imageURL")
                        covers = _collect_tiktok_covers(
                            vid_obj.get("cover"),
                            vid_obj.get("originCover"),
                            vid_obj.get("dynamicCover"),
                            img_post_cover,
                        )
                        cover = covers[0] if covers else None
                        nick = itm.get("author", {}).get("nickname") or creator_name
                        ct_raw = itm.get("createTime") or 0
                        try:
                            ct_ts = int(ct_raw) if ct_raw else 0
                        except (TypeError, ValueError):
                            ct_ts = 0
                        rehydrated_res.append({
                            "video_id": vid,
                            "title": c_title,
                            "creator": nick,
                            "url": f"https://www.tiktok.com/@{clean_user}/video/{vid}",
                            "thumbnail": cover,
                            "thumbnail_candidates": covers,
                            "description": itm.get("desc") or c_title,
                            "timestamp": ct_ts,
                            "is_live": False,
                        })
                    if rehydrated_res:
                        return rehydrated_res
                except Exception:
                    pass

            raw_vids = re.findall(r'/video/(\d{15,20})', r.text)
            found_vids = list(dict.fromkeys(raw_vids))
            results = []
            for vid in found_vids[:5]:
                post_url = f"https://www.tiktok.com/@{clean_user}/video/{vid}"
                results.append({
                    "video_id": vid,
                    "title": f"TikTok Video by @{clean_user}",
                    "creator": creator_name,
                    "url": post_url,
                    "thumbnail": None,
                    "description": f"TikTok Video by @{clean_user}",
                    "is_live": False,
                })
            return results
        except Exception:
            return []

    async def _enrich_tiktok_media(self, content_data: dict, force_refresh: bool = False) -> dict:
        url = content_data.get("url") or ""
        vid = content_data.get("video_id") or ""
        clean_user = normalize_tiktok_username(content_data.get("creator") or "")
        enriched = {}

        if not url and vid and clean_user:
            url = f"https://www.tiktok.com/@{clean_user}/video/{vid}"

        if not url:
            return enriched

        def _fetch_tikwm():
            try:
                import urllib.parse
                from curl_cffi import requests as cffi_requests
                s = cffi_requests.Session(impersonate="chrome")
                try:
                    proxy = _get_proxy_for_platform("tiktok")
                    if proxy:
                        s.proxies = {"http": proxy, "https": proxy}
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                        "Referer": "https://www.tiktok.com/",
                    }
                    api_url = f"https://www.tikwm.com/api/?url={urllib.parse.quote(url, safe='')}"
                    r = s.get(api_url, headers=headers, timeout=8)
                finally:
                    s.close()
                if r.status_code == 200:
                    data = r.json()
                    if data.get("code") == 0 and data.get("data"):
                        d = data["data"]
                        covers = _collect_tiktok_covers(
                            d.get("cover"),
                            d.get("origin_cover"),
                            d.get("ai_dynamic_cover"),
                            d.get("dynamic_cover"),
                        )
                        cover = covers[0] if covers else None
                        raw_desc = d.get("title") or ""
                        nickname = d.get("author", {}).get("nickname") or d.get("author", {}).get("unique_id")
                        play_url = d.get("play") or d.get("wmplay")
                        ret = {}
                        if cover:
                            ret["thumbnail"] = cover
                            ret["thumbnail_candidates"] = covers
                        if raw_desc:
                            clean_t = clean_hyperlink_title(raw_desc)
                            if clean_t:
                                ret["title"] = clean_t
                                ret["description"] = raw_desc
                        if nickname:
                            ret["creator"] = nickname
                        if play_url:
                            ret["video_url"] = play_url
                        return ret
            except Exception:
                pass
            return None

        def _fetch_web_html():
            try:
                from curl_cffi import requests as cffi_requests
                s = cffi_requests.Session(impersonate="chrome")
                try:
                    proxy = _get_proxy_for_platform("tiktok")
                    if proxy:
                        s.proxies = {"http": proxy, "https": proxy}
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
                        "Referer": "https://www.tiktok.com/",
                    }
                    r = s.get(url, headers=headers, timeout=10)
                finally:
                    s.close()
                if r.status_code != 200:
                    return None
                text = r.text
                ret = {}
                cover_sources = []
                og_img = extract_meta_content(text, "og:image")
                if og_img:
                    cover_sources.append(og_img)
                raw_desc = extract_meta_content(text, "og:description")
                if raw_desc:
                    clean_t = clean_hyperlink_title(raw_desc)
                    if clean_t:
                        ret["title"] = clean_t
                        ret["description"] = raw_desc
                og_author = extract_meta_content(text, "og:title")
                if og_author:
                    cand_nick = og_author.split("on TikTok")[0].strip()
                    if cand_nick:
                        ret["creator"] = cand_nick

                if force_refresh or not cover_sources or not ret.get("title"):
                    m_json = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', text, re.DOTALL)
                    if m_json:
                        try:
                            jd = json.loads(m_json.group(1))
                            item_struct = jd.get("__DEFAULT_SCOPE__", {}).get("webapp.video-detail", {}).get("itemInfo", {}).get("itemStruct", {})
                            if item_struct:
                                vid_obj = item_struct.get("video") or {}
                                img_post_cover = ((item_struct.get("imagePost") or {}).get("cover") or {}).get("imageURL")
                                cover_sources.extend([
                                    vid_obj.get("cover"),
                                    vid_obj.get("originCover"),
                                    vid_obj.get("dynamicCover"),
                                    img_post_cover,
                                ])
                                desc = item_struct.get("desc")
                                if desc:
                                    clean_t = clean_hyperlink_title(desc)
                                    if clean_t:
                                        ret["title"] = clean_t
                                        ret["description"] = desc
                                author_nick = item_struct.get("author", {}).get("nickname")
                                if author_nick:
                                    ret["creator"] = author_nick
                        except Exception:
                            pass
                covers = _collect_tiktok_covers(*cover_sources)
                if covers:
                    ret["thumbnail"] = covers[0]
                    ret["thumbnail_candidates"] = covers
                return ret if ret else None
            except Exception:
                pass
            return None

        res_tikwm = await run_in_cog_pool(self, _fetch_tikwm)
        if res_tikwm:
            enriched.update(res_tikwm)

        if force_refresh or not enriched.get("thumbnail") or not enriched.get("title"):
            res_html = await run_in_cog_pool(self, _fetch_web_html)
            if res_html:
                merged_covers = _collect_tiktok_covers(
                    enriched.get("thumbnail_candidates"),
                    enriched.get("thumbnail"),
                    res_html.get("thumbnail_candidates"),
                    res_html.get("thumbnail"),
                )
                for k, v in res_html.items():
                    if k == "thumbnail_candidates":
                        continue
                    if k not in enriched or not enriched[k]:
                        enriched[k] = v
                if merged_covers:
                    enriched["thumbnail_candidates"] = merged_covers
                    if not enriched.get("thumbnail"):
                        enriched["thumbnail"] = merged_covers[0]

        return enriched

    async def _fetch_tiktok_content(self, username: str, sec_uid: Optional[str] = None):
        clean_user = normalize_tiktok_username(username)
        if not clean_user:
            return []

        results = []
        known_sec_uid = sec_uid
        display_name = clean_user
        live_item = None
        profile_fetch_ok = False

        if known_sec_uid:
            sec_res, prof_res = await asyncio.gather(
                run_in_cog_pool(self, self._sync_tiktok_secuid_videos, known_sec_uid, clean_user, display_name),
                run_in_cog_pool(self, self._sync_tiktok_web_profile, clean_user),
                return_exceptions=True,
            )
            if isinstance(sec_res, list) and sec_res:
                results.extend(sec_res)
            if isinstance(prof_res, tuple) and len(prof_res) == 4:
                live_item, fetched_sec_uid, nick, _ = prof_res
                if fetched_sec_uid or nick or live_item is not None:
                    profile_fetch_ok = True
                if fetched_sec_uid and not known_sec_uid:
                    known_sec_uid = fetched_sec_uid
                if nick:
                    display_name = nick
        else:
            try:
                live_item, fetched_sec_uid, nick, _ = await run_in_cog_pool(self, self._sync_tiktok_web_profile, clean_user)
                if fetched_sec_uid or nick or live_item is not None:
                    profile_fetch_ok = True
                if fetched_sec_uid:
                    known_sec_uid = fetched_sec_uid
                if nick:
                    display_name = nick
            except Exception:
                pass

            if known_sec_uid:
                try:
                    sec_videos = await run_in_cog_pool(self, self._sync_tiktok_secuid_videos, known_sec_uid, clean_user, display_name)
                    if sec_videos:
                        results.extend(sec_videos)
                except Exception:
                    pass

        if not results:
            try:
                embed_results = await run_in_cog_pool(self, self._sync_tiktok_embed, clean_user)
                if embed_results:
                    if known_sec_uid:
                        for er in embed_results:
                            er["sec_uid"] = known_sec_uid
                    results.extend(embed_results)
            except Exception:
                pass

        if not results:
            try:
                data = await run_in_cog_pool(self, self._sync_tiktok_profile, clean_user)
                if data and "entries" in data:
                    for entry in data.get("entries", []):
                        if not entry:
                            continue
                        vid = str(entry.get("id") or "")
                        if not vid:
                            continue

                        url = entry.get("url")
                        if not url or not url.startswith("http"):
                            url = f"https://www.tiktok.com/@{clean_user}/video/{vid}"

                        t_url = entry.get("thumbnail")
                        if not t_url and entry.get("thumbnails"):
                            t_url = entry["thumbnails"][0].get("url")

                        results.append({
                            "video_id": vid,
                            "title": clean_hyperlink_title(entry.get("title")) or f"TikTok Video by @{clean_user}",
                            "creator": entry.get("uploader") or display_name,
                            "url": url,
                            "thumbnail": t_url,
                            "description": entry.get("title") or "",
                            "is_live": False,
                            "sec_uid": known_sec_uid,
                        })
            except Exception:
                pass

        if not results:
            try:
                tt_fallback = await run_in_cog_pool(self, self._sync_tiktok_tikwm_feed, clean_user, display_name)
                if tt_fallback:
                    results.extend(tt_fallback)
            except Exception:
                pass

        if known_sec_uid:
            for item in results:
                if not item.get("sec_uid"):
                    item["sec_uid"] = known_sec_uid

        misses = getattr(self, "_live_offline_misses", None)
        if misses is None:
            misses = {}
            self._live_offline_misses = misses

        was_live = bool(self.live_states.get(clean_user, False))
        if live_item:
            misses[clean_user] = 0
            self.live_states[clean_user] = True
            results.insert(0, live_item)
        elif profile_fetch_ok and was_live:
            miss_count = misses.get(clean_user, 0) + 1
            misses[clean_user] = miss_count
            if miss_count >= 3:
                self.live_states[clean_user] = False
                misses[clean_user] = 0

        return results

    @commands.hybrid_group(name="tt", description="Manajemen pemantauan TikTok")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def tt_group(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await self.tt_setup(ctx)

    @tt_group.command(name="setup", description="Dashboard All-in-One konfigurasi pemantauan TikTok")
    @app_commands.describe(target="Nama pengguna atau ID TikTok yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def tt_setup(self, ctx: commands.Context, target: Optional[str] = None):
        found = None
        if target:
            clean = await async_resolve_tiktok_username(target)
            for t in self.config.get("targets", []):
                if t.get("platform") == "tiktok" and (t.get("identifier", "").lower() == clean.lower() or clean.lower() in t.get("display_name", "").lower() or t.get("id") == clean):
                    found = t
                    break
            if not found:
                return await ctx.send(f"Akun TikTok `@{target}` tidak ditemukan.", ephemeral=True)

        view = TikTokStudioView(self, ctx.guild, ctx.author, initial_target=found)
        await ctx.send(embed=view.build_embed(), view=view, ephemeral=True)

    @tt_group.command(name="studio", description="Buka panel All-in-One Studio TikTok")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def tt_studio(self, ctx: commands.Context, target: Optional[str] = None):
        await self.tt_setup(ctx, target)

    @tt_group.command(name="add", description="Tambah akun TikTok untuk dipantau")
    @commands.is_owner()
    async def tt_add(self, ctx: commands.Context, username: str, target_channel: discord.TextChannel = None):
        channel_to_use = target_channel or ctx.channel
        clean_user = await async_resolve_tiktok_username(username)
        if not clean_user:
            return await ctx.send("Nama pengguna atau tautan akun TikTok tidak valid.", ephemeral=True)

        for t in self.config["targets"]:
            if t.get("platform") == "tiktok" and t.get("identifier").lower() == clean_user.lower():
                t["target_channel_id"] = channel_to_use.id
                t["target_guild_id"] = ctx.guild.id if ctx.guild else None
                self._save_config()
                return await ctx.send(f"Akun TikTok **@{clean_user}** sudah terdaftar, target diperbarui ke {channel_to_use.mention}.", ephemeral=True)

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "tiktok",
            "identifier": clean_user,
            "display_name": clean_user,
            "sec_uid": None,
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
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        self.config["targets"].append(new_target)
        self._save_config()

        current_items = await self._fetch_tiktok_content(clean_user)
        for it in current_items:
            if it.get("sec_uid") and not new_target.get("sec_uid"):
                new_target["sec_uid"] = it["sec_uid"]
            if it.get("creator") and new_target.get("display_name") == clean_user:
                new_target["display_name"] = it["creator"]
            if not it.get("is_live") and it["video_id"] not in self.cache["posted_ids"]:
                self.cache["posted_ids"].append(it["video_id"])
        self._save_config()
        self._save_cache()

        await ctx.send(f"Berhasil menambahkan TikTok **@{clean_user}** ke pemantauan di {channel_to_use.mention}.", ephemeral=True)

    @tt_group.command(name="remove", description="Hapus akun TikTok dari pemantauan")
    @commands.is_owner()
    async def tt_remove(self, ctx: commands.Context, username: str):
        clean_user = await async_resolve_tiktok_username(username)
        before_count = len(self.config["targets"])
        self.config["targets"] = [
            t for t in self.config["targets"]
            if not (t.get("platform") == "tiktok" and t.get("identifier").lower() == clean_user.lower())
        ]
        if len(self.config["targets"]) < before_count:
            self._save_config()
            return await ctx.send(f"Akun TikTok `@{clean_user}` berhasil dihapus dari pemantauan.", ephemeral=True)
        await ctx.send(f"Akun TikTok `@{clean_user}` tidak ditemukan.", ephemeral=True)

    @tt_group.command(name="config", description="Buka panel pengaturan untuk akun TikTok")
    @app_commands.describe(target="Nama pengguna atau ID TikTok yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def tt_config(self, ctx: commands.Context, target: Optional[str] = None):
        await self.tt_setup(ctx, target)

    @tt_group.command(name="clearcache", description="Bersihkan cache riwayat video/live TikTok agar bot mendeteksi ulang")
    @app_commands.describe(target="Username TikTok yang ingin dibersihkan cachenya (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def tt_clearcache(self, ctx: commands.Context, target: Optional[str] = None):
        await ctx.defer(ephemeral=True)
        count = await self._clear_target_cache("tiktok", target)
        if target:
            await ctx.send(f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk TikTok `@{target}`! Video/Live berikutnya akan dianggap baru.", ephemeral=True)
        else:
            await ctx.send(f"🧹 Berhasil membersihkan seluruh cache TikTok (**{count}** konten)! Seluruh akun TikTok akan diperiksa ulang.", ephemeral=True)

    @tt_group.command(name="list", description="Daftar akun TikTok yang dipantau")
    @commands.is_owner()
    async def tt_list(self, ctx: commands.Context):
        tt_targets = [t for t in self.config["targets"] if t.get("platform") == "tiktok"]
        if not tt_targets:
            return await ctx.send("Belum ada akun TikTok yang dipantau.", ephemeral=True)

        lines = ["**Daftar Pemantauan TikTok:**"]
        for idx, t in enumerate(tt_targets, 1):
            status = "AKTIF" if t.get("enabled", True) else "NONAKTIF"
            ch_mention = f"<#{t['target_channel_id']}>"
            lines.append(f"{idx}. **@{t['display_name']}** - {ch_mention} [{status}] Mode: `{t.get('message_mode', 'ai')}` Mention: `{t.get('mention_role')}`")
        await ctx.send("\n".join(lines), ephemeral=True)

    @tt_group.command(name="test", description="Kirim uji coba notifikasi untuk URL TikTok")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def tt_test(self, ctx: commands.Context, url: str, channel: discord.TextChannel = None):
        target_channel = channel or ctx.channel
        await ctx.defer(ephemeral=True)
        try:
            meta = await self._fetch_single_tiktok_metadata(url)
            if not meta or not meta.get("video_id"):
                return await ctx.send("❌ Gagal mengekstrak metadata TikTok. Pastikan URL valid dan video bersifat publik.", ephemeral=True)

            existing_target = None
            clean_creator = normalize_tiktok_username(meta["creator"]) or meta["creator"].lower().lstrip("@")
            for t in self.config.get("targets", []):
                if t.get("platform") == "tiktok" and t.get("identifier", "").lower() == clean_creator:
                    existing_target = t
                    break

            dummy_target = {
                "platform": "tiktok",
                "identifier": clean_creator,
                "display_name": meta["creator"],
                "target_channel_id": target_channel.id,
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
                title="🎬 Preview Pengujian Notifikasi TikTok",
                description="Pengujian notifikasi berhasil diproses dengan detail konten di bawah ini:",
                color=0x00F2FE
            )
            embed.add_field(name="👤 Kreator / Akun", value=f"**@{meta['creator']}**", inline=True)
            embed.add_field(name="🆔 ID Video", value=f"`{meta['video_id']}`", inline=True)
            embed.add_field(name="📢 Saluran Target", value=target_channel.mention, inline=True)
            caption_preview = meta['title'][:250] + ("..." if len(meta['title']) > 250 else "")
            embed.add_field(name="📝 Caption / Judul", value=caption_preview, inline=False)
            embed.add_field(name="🔗 Tautan Video", value=f"[Buka Video TikTok]({meta['url']})", inline=False)
            status_text = f"✅ Notifikasi berhasil dikirim ke {target_channel.mention}." if card_sent else f"⚠️ Gagal mengirim notifikasi ke {target_channel.mention}."
            embed.add_field(name="⚡ Status Pengiriman", value=status_text, inline=False)
            if meta.get("thumbnail"):
                embed.set_thumbnail(url=meta["thumbnail"])
            embed.set_footer(text="Gunakan link video TikTok siapapun untuk preview format notifikasi.")
            await ctx.send(embed=embed, ephemeral=True)
        except Exception as e:
            await ctx.send(f"❌ Terjadi kesalahan saat menguji URL TikTok: {e}", ephemeral=True)

    @tt_group.command(name="check", description="Paksa cek pembaruan TikTok sekarang")
    @commands.is_owner()
    async def tt_check(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        targets = [t for t in self.config["targets"] if t.get("platform") == "tiktok" and t.get("enabled", True)]
        found_any = 0
        for t in targets:
            items = await self._fetch_tiktok_content(t["identifier"], t.get("sec_uid"))
            for it in items:
                if it.get("sec_uid") and not t.get("sec_uid"):
                    t["sec_uid"] = it["sec_uid"]
                    self._save_config()
                vid = it["video_id"]
                if self._is_id_posted(vid):
                    continue
                if await self._send_content_card(t, it):
                    if not it.get("is_live"):
                        self._record_posted_id(vid)
                    found_any += 1
        await ctx.send(f"Pengecekan selesai. Ditemukan dan dikirim: {found_any} video TikTok baru.", ephemeral=True)

    @commands.command(name="ttadd", aliases=["addtt", "tiktokadd", "tambahtt"])
    @commands.is_owner()
    async def ttadd_cmd(self, ctx: commands.Context, username: str, target_channel: Optional[discord.TextChannel] = None):
        return await self.tt_add(ctx, username, target_channel)

    @commands.command(name="ttremove", aliases=["removett", "tiktokremove", "deltt", "ttdel", "hapustt"])
    @commands.is_owner()
    async def ttremove_cmd(self, ctx: commands.Context, username: str):
        return await self.tt_remove(ctx, username)

    @commands.command(name="ttconfig", aliases=["configtt", "tiktokconfig", "settingtt"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ttconfig_cmd(self, ctx: commands.Context, target: Optional[str] = None):
        return await self.tt_config(ctx, target)
