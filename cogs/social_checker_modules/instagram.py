import logging
import random
import time
from .common import *
from .common import _get_proxy_for_platform, _ig_pk_to_shortcode
from .views import *

log = logging.getLogger(__name__)


def _extract_ig_pk_and_ts(node: dict) -> tuple[str, int]:
    raw_pk = str(node.get("pk") or node.get("id") or "").replace("POLARIS_", "").strip()
    numeric_pk = raw_pk.split("_")[0] if "_" in raw_pk else raw_pk
    pk = numeric_pk if numeric_pk.isdigit() else raw_pk

    caption_obj = node.get("caption")
    cap_ts = None
    if isinstance(caption_obj, dict):
        cap_ts = caption_obj.get("created_at_utc") or caption_obj.get("created_at")

    post_ts = 0
    for candidate in (
        node.get("taken_at_timestamp"),
        node.get("taken_at"),
        node.get("device_timestamp"),
        cap_ts,
    ):
        if candidate is None:
            continue
        try:
            val = int(float(candidate))
        except (TypeError, ValueError):
            continue
        if val > 10**14:
            val //= 1_000_000
        elif val > 10**11:
            val //= 1000
        if val > 0:
            post_ts = val
            break

    if post_ts <= 0 and pk.isdigit():
        try:
            post_ts = int(((int(pk) >> 23) + 1314220021721) / 1000)
        except Exception:
            post_ts = 0

    return pk, post_ts


def _parse_ig_media_node(raw_obj, clean_user: str, display_name: str, force_reel: bool = False):
    if not isinstance(raw_obj, dict):
        return None
    node = raw_obj.get("node") if isinstance(raw_obj.get("node"), dict) else raw_obj
    if isinstance(node.get("media"), dict):
        node = node["media"]

    pk, post_ts = _extract_ig_pk_and_ts(node)
    code = node.get("code") or node.get("shortcode")
    if not code and pk.isdigit():
        code = _ig_pk_to_shortcode(pk)
    if not code:
        return None
    if not pk:
        pk = str(code)

    prod_type = str(node.get("product_type") or "")
    is_reel = bool(
        force_reel
        or node.get("is_video")
        or prod_type == "clips"
        or node.get("media_type") == 2
        or node.get("__typename") == "GraphVideo"
        or node.get("clips_metadata")
    )

    cap_edges = (node.get("edge_media_to_caption") or {}).get("edges") or []
    raw_caption = ""
    if cap_edges and isinstance(cap_edges[0], dict):
        raw_caption = (cap_edges[0].get("node") or {}).get("text", "")
    if not raw_caption:
        caption_obj = node.get("caption") or {}
        raw_caption = caption_obj.get("text", "") if isinstance(caption_obj, dict) else str(caption_obj or "")

    clean_caption = clean_hyperlink_title(raw_caption) or (
        f"Instagram Reel by @{clean_user}" if is_reel else f"Instagram Post by @{clean_user}"
    )

    thumb = node.get("display_uri") or node.get("display_url")
    if not thumb:
        candidates = (node.get("image_versions2") or {}).get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            thumb = candidates[0].get("url")

    post_url = f"https://www.instagram.com/reel/{code}/" if is_reel else f"https://www.instagram.com/p/{code}/"

    carousel_list = []
    if isinstance(node.get("carousel_media"), list):
        for cm in node["carousel_media"]:
            if isinstance(cm, dict):
                is_v = bool(cm.get("is_video") or cm.get("media_type") == 2)
                u = cm.get("video_url") if is_v else (cm.get("display_uri") or cm.get("display_url"))
                if u:
                    carousel_list.append({"url": u, "is_video": is_v})
    elif "edge_sidecar_to_children" in node:
        sidecar_edges = (node.get("edge_sidecar_to_children") or {}).get("edges") or []
        for ed in sidecar_edges:
            s_n = ed.get("node") if isinstance(ed, dict) else None
            if s_n and isinstance(s_n, dict):
                is_v = bool(s_n.get("is_video") or s_n.get("media_type") == 2)
                u = s_n.get("video_url") if is_v else (s_n.get("display_url") or s_n.get("display_uri"))
                if u:
                    carousel_list.append({"url": u, "is_video": is_v})

    return {
        "video_id": f"ig_{code}",
        "shortcode": code,
        "pk": pk,
        "title": clean_caption,
        "creator": display_name,
        "url": post_url,
        "thumbnail": thumb,
        "description": raw_caption or clean_caption,
        "is_live": False,
        "is_story": False,
        "is_reel": is_reel,
        "media_list": carousel_list,
        "timestamp": post_ts,
    }


_IG_TIMELINE_KEYS = (
    "polaris_ordered_timeline_connection",
    "polaris_clips_connection",
    "xdt_api__v1__feed__user_timeline_graphql_connection",
    "xdt_api__v1__clips__user__connection_v2",
)

_IG_REELS_KEYS = (
    "xdt_api__v1__clips__user__connection_v2",
    "polaris_clips_connection",
    "polaris_ordered_timeline_connection",
)


_IG_BACKOFF_STEPS = (300.0, 900.0, 1800.0)


class InstagramMixin:
    def _record_ig_429(self, username: str):
        step = getattr(self, "_ig_backoff_step", 0)
        base_delay = _IG_BACKOFF_STEPS[min(step, len(_IG_BACKOFF_STEPS) - 1)]
        jittered = base_delay * random.uniform(0.85, 1.15)
        now_m = time.monotonic()
        self._ig_last_429_at = now_m
        self._ig_backoff_until = max(getattr(self, "_ig_backoff_until", 0.0), now_m + jittered)
        self._ig_backoff_step = min(step + 1, len(_IG_BACKOFF_STEPS) - 1)
        if hasattr(self, "_record_lane_429"):
            try:
                self._record_lane_429("instagram")
            except Exception:
                pass
        self._log_ig_warning(username, f"rate-limit HTTP 429; jeda otomatis {int(jittered)}s")

    def _reset_ig_backoff(self):
        self._ig_backoff_until = 0.0
        self._ig_backoff_step = 0

    def _set_ig_diag(self, username: str, endpoint: str, status: str):
        diag_map = getattr(self, "_ig_last_diag", None)
        if diag_map is None:
            diag_map = {}
            self._ig_last_diag = diag_map
        diag_map.setdefault(username, {})[endpoint] = status

    def _format_ig_diag(self, username: str) -> str:
        diag = (getattr(self, "_ig_last_diag", None) or {}).get(username) or {}
        if not diag:
            return "tidak ada respons"
        return ", ".join(f"{k}={v}" for k, v in diag.items())

    def _log_ig_warning(self, username: str, reason: str):
        warn_map = getattr(self, "_ig_warn_last", None)
        if warn_map is None:
            warn_map = {}
            self._ig_warn_last = warn_map
        now_m = time.monotonic()
        key = (username, reason)
        if now_m - warn_map.get(key, 0.0) >= 1800.0:
            warn_map[key] = now_m
            log.warning(f"[SocialChecker] ⚠️ IG @{username}: {reason}")

    def _build_ig_session(self):
        from curl_cffi import requests as cffi_requests
        s = cffi_requests.Session(impersonate="chrome")
        proxy = _get_proxy_for_platform("instagram")
        if proxy:
            s.proxies = {"http": proxy, "https": proxy}
        session_id = os.getenv("IG_SESSION_ID") or self.config.get("instagram_session_id")
        if session_id:
            s.cookies.set("sessionid", session_id, domain=".instagram.com")
        return s

    def _sync_instagram_web_profile(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return None, [], None
        url = f"https://www.instagram.com/{clean_user}/"
        try:
            s = self._build_ig_session()
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept-Language": "en-US,en;q=0.9",
                }
                r = s.get(url, headers=headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                self._set_ig_diag(clean_user, "web", f"HTTP {r.status_code}")
                if r.status_code == 429:
                    self._record_ig_429(clean_user)
                else:
                    self._log_ig_warning(clean_user, f"web_profile HTTP {r.status_code}")
                return None, [], None
            if "accounts/login" in str(getattr(r, "url", "")).lower():
                self._set_ig_diag(clean_user, "web", "login redirect")
                self._log_ig_warning(clean_user, "web_profile login redirect")
                return None, [], None

            matches = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', r.text, re.DOTALL)
            user_info = None
            timeline_items = []
            latest_reel_media = 0

            for m in matches:
                if not user_info and "latest_reel_media" in m:
                    try:
                        d = json.loads(m)
                        def _find_user(obj):
                            nonlocal user_info, latest_reel_media
                            if isinstance(obj, dict):
                                if "latest_reel_media" in obj:
                                    user_info = obj
                                    latest_reel_media = int(obj.get("latest_reel_media") or 0)
                                    return
                                for v in obj.values():
                                    if user_info:
                                        break
                                    _find_user(v)
                            elif isinstance(obj, list):
                                for it in obj:
                                    if user_info:
                                        break
                                    _find_user(it)
                        _find_user(d)
                    except Exception:
                        pass

                if any(k in m for k in _IG_TIMELINE_KEYS):
                    try:
                        d = json.loads(m)
                        def _find_timeline(obj):
                            if isinstance(obj, dict):
                                for key in _IG_TIMELINE_KEYS:
                                    if key in obj:
                                        conn = obj.get(key) or {}
                                        edges = conn.get("edges") or []
                                        if edges:
                                            timeline_items.extend(edges)
                                for v in obj.values():
                                    _find_timeline(v)
                            elif isinstance(obj, list):
                                for it in obj:
                                    _find_timeline(it)
                        _find_timeline(d)
                    except Exception:
                        pass

            parsed_posts = []
            seen_ids = set()
            display_name = user_info.get("full_name") or user_info.get("username") or clean_user if user_info else clean_user
            avatar_url = user_info.get("profile_pic_url_hd") or user_info.get("profile_pic_url") if user_info else None

            for edge in timeline_items:
                parsed = _parse_ig_media_node(edge, clean_user, display_name)
                if parsed and parsed["video_id"] not in seen_ids:
                    seen_ids.add(parsed["video_id"])
                    parsed_posts.append(parsed)

            story_item = None
            if latest_reel_media and latest_reel_media > 0:
                story_item = {
                    "video_id": f"ig_story_{clean_user}_{latest_reel_media}",
                    "latest_reel_media": latest_reel_media,
                    "timestamp": int(latest_reel_media),
                    "title": f"Story Instagram Baru - @{clean_user}",
                    "creator": display_name,
                    "url": f"https://www.instagram.com/stories/{clean_user}/",
                    "thumbnail": avatar_url,
                    "description": f"Kreator @{clean_user} baru saja mengunggah Instagram Story baru!",
                    "is_live": False,
                    "is_story": True,
                    "is_reel": False,
                }

            self._set_ig_diag(clean_user, "web", f"200({len(parsed_posts)})")
            return user_info, parsed_posts, story_item
        except Exception as e:
            self._set_ig_diag(clean_user, "web", f"err:{type(e).__name__}")
            return None, [], None

    def _sync_instagram_mirror_profile(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        url = f"https://www.instagram.com/{clean_user}/"
        try:
            s = self._build_ig_session()
            try:
                headers = {
                    "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                }
                r = s.get(url, headers=headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                self._set_ig_diag(clean_user, "mirror", f"HTTP {r.status_code}")
                if r.status_code == 429:
                    self._record_ig_429(clean_user)
                else:
                    self._log_ig_warning(clean_user, f"mirror_profile HTTP {r.status_code}")
                return []
            matches = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', r.text, re.DOTALL)
            parsed_posts = []
            seen_ids = set()
            display_name = clean_user
            for m in matches:
                if "display_uri" in m and any(k in m for k in ("seo_canonical_url", "pk", "id", "code")):
                    try:
                        d = json.loads(m)
                        found_items = []
                        def _scan_posts(obj):
                            if isinstance(obj, dict):
                                if "display_uri" in obj and any(k in obj for k in ("pk", "id", "code")):
                                    found_items.append(obj)
                                for v in obj.values():
                                    _scan_posts(v)
                            elif isinstance(obj, list):
                                for it in obj:
                                    _scan_posts(it)
                        _scan_posts(d)
                        for item in found_items:
                            parsed = _parse_ig_media_node(item, clean_user, display_name)
                            if parsed and parsed["video_id"] not in seen_ids:
                                seen_ids.add(parsed["video_id"])
                                parsed_posts.append(parsed)
                        if parsed_posts:
                            break
                    except Exception:
                        pass
            self._set_ig_diag(clean_user, "mirror", f"200({len(parsed_posts)})")
            return parsed_posts
        except Exception as e:
            self._set_ig_diag(clean_user, "mirror", f"err:{type(e).__name__}")
            return []

    def _sync_instagram_api_profile(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={clean_user}"
        try:
            s = self._build_ig_session()
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "X-IG-App-ID": "936619743392459",
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "*/*",
                    "Referer": f"https://www.instagram.com/{clean_user}/",
                    "Accept-Language": "en-US,en;q=0.9",
                }
                r = s.get(url, headers=headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                self._set_ig_diag(clean_user, "api", f"HTTP {r.status_code}")
                if r.status_code == 429:
                    self._record_ig_429(clean_user)
                else:
                    self._log_ig_warning(clean_user, f"web_profile_info HTTP {r.status_code}")
                return []
            res_json = r.json()
            user_data = res_json.get("data", {}).get("user")
            if not user_data:
                self._set_ig_diag(clean_user, "api", "200(no_user)")
                return []

            display_name = user_data.get("full_name") or user_data.get("username") or clean_user
            edges = list((user_data.get("edge_owner_to_timeline_media") or {}).get("edges") or [])
            edges.extend((user_data.get("edge_felix_video_timeline") or {}).get("edges") or [])
            parsed_posts = []
            seen_ids = set()
            for edge in edges:
                parsed = _parse_ig_media_node(edge, clean_user, display_name)
                if parsed and parsed["video_id"] not in seen_ids:
                    seen_ids.add(parsed["video_id"])
                    parsed_posts.append(parsed)
            self._set_ig_diag(clean_user, "api", f"200({len(parsed_posts)})")
            return parsed_posts
        except Exception as e:
            self._set_ig_diag(clean_user, "api", f"err:{type(e).__name__}")
            return []

    def _sync_instagram_embed_profile(self, username: str, display_name: str = None):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        resolved_name = display_name or clean_user
        url = f"https://www.instagram.com/{clean_user}/embed/"
        try:
            s = self._build_ig_session()
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://www.instagram.com/",
                }
                r = s.get(url, headers=headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                self._set_ig_diag(clean_user, "embed", f"HTTP {r.status_code}")
                if r.status_code == 429:
                    self._record_ig_429(clean_user)
                else:
                    self._log_ig_warning(clean_user, f"embed_profile HTTP {r.status_code}")
                return []
            if "accounts/login" in str(getattr(r, "url", "")).lower():
                self._set_ig_diag(clean_user, "embed", "login redirect")
                self._log_ig_warning(clean_user, "embed_profile login redirect")
                return []

            scripts = re.findall(r"<script[^>]*>(.*?)</script>", r.text, re.DOTALL)
            media_entries = []
            decoder = json.JSONDecoder()

            def _collect_media(obj):
                if isinstance(obj, str) and "graphql_media" in obj:
                    try:
                        _collect_media(json.loads(obj))
                    except Exception:
                        pass
                elif isinstance(obj, dict):
                    if "graphql_media" in obj and isinstance(obj["graphql_media"], list):
                        media_entries.extend(obj["graphql_media"])
                    for v in obj.values():
                        _collect_media(v)
                elif isinstance(obj, list):
                    for it in obj:
                        _collect_media(it)

            for scr in scripts:
                if "graphql_media" not in scr:
                    continue
                idx = scr.find("s.handle(")
                if idx == -1:
                    continue
                try:
                    payload, _ = decoder.raw_decode(scr[idx + 9:])
                    _collect_media(payload)
                except Exception:
                    pass

            parsed_posts = []
            seen_ids = set()
            for entry in media_entries:
                sm = entry.get("shortcode_media") if isinstance(entry, dict) and isinstance(entry.get("shortcode_media"), dict) else entry
                owner_obj = sm.get("owner") if isinstance(sm, dict) and isinstance(sm.get("owner"), dict) else {}
                item_author = owner_obj.get("full_name") or owner_obj.get("username") or resolved_name
                parsed = _parse_ig_media_node(sm, clean_user, item_author)
                if parsed and parsed["video_id"] not in seen_ids:
                    seen_ids.add(parsed["video_id"])
                    parsed_posts.append(parsed)

            self._set_ig_diag(clean_user, "embed", f"200({len(parsed_posts)})")
            return parsed_posts
        except Exception as e:
            self._set_ig_diag(clean_user, "embed", f"err:{type(e).__name__}")
            return []

    def _sync_instagram_reels_tab(self, username: str, user_id: str = None, display_name: str = None):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        resolved_name = display_name or clean_user
        parsed_reels = []
        seen_ids = set()

        def _append_reel(raw_obj):
            parsed = _parse_ig_media_node(raw_obj, clean_user, resolved_name, force_reel=True)
            if parsed and parsed["video_id"] not in seen_ids:
                seen_ids.add(parsed["video_id"])
                parsed_reels.append(parsed)

        try:
            s = self._build_ig_session()
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": f"https://www.instagram.com/{clean_user}/",
                }
                r = s.get(f"https://www.instagram.com/{clean_user}/reels/", headers=headers, timeout=10)
                if r.status_code == 200 and "accounts/login" not in str(getattr(r, "url", "")).lower():
                    matches = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', r.text, re.DOTALL)
                    for m in matches:
                        if "clips_metadata" in m or any(k in m for k in _IG_REELS_KEYS):
                            try:
                                d = json.loads(m)
                                def _scan_reels(obj):
                                    if isinstance(obj, dict):
                                        for key in _IG_REELS_KEYS:
                                            if key in obj:
                                                for ed in (obj.get(key) or {}).get("edges") or []:
                                                    _append_reel(ed)
                                        if "clips_metadata" in obj and any(k in obj for k in ("code", "shortcode", "pk", "id")):
                                            _append_reel(obj)
                                        for v in obj.values():
                                            _scan_reels(v)
                                    elif isinstance(obj, list):
                                        for it in obj:
                                            _scan_reels(it)
                                _scan_reels(d)
                            except Exception:
                                pass
                elif r.status_code != 200:
                    self._set_ig_diag(clean_user, "reels", f"HTTP {r.status_code}")
                    if r.status_code == 429:
                        self._record_ig_429(clean_user)
                    else:
                        self._log_ig_warning(clean_user, f"reels_tab HTTP {r.status_code}")
                else:
                    self._set_ig_diag(clean_user, "reels", "login redirect")
                    self._log_ig_warning(clean_user, "reels_tab login redirect")

                if not parsed_reels and user_id:
                    api_headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "X-IG-App-ID": "936619743392459",
                        "X-Requested-With": "XMLHttpRequest",
                        "Accept": "*/*",
                        "Referer": f"https://www.instagram.com/{clean_user}/reels/",
                    }
                    r_clips = s.post(
                        "https://www.instagram.com/api/v1/clips/user/",
                        headers=api_headers,
                        data={"target_user_id": str(user_id), "page_size": "12", "include_feed_video": "true"},
                        timeout=10,
                    )
                    if r_clips.status_code == 429:
                        self._record_ig_429(clean_user)
                    elif r_clips.status_code == 200:
                        clips_json = r_clips.json()
                        for item in clips_json.get("items") or []:
                            _append_reel(item)
            finally:
                s.close()
        except Exception as e:
            self._set_ig_diag(clean_user, "reels", f"err:{type(e).__name__}")
            return parsed_reels

        if "reels" not in (getattr(self, "_ig_last_diag", {}).get(clean_user) or {}):
            self._set_ig_diag(clean_user, "reels", f"200({len(parsed_reels)})")
        return parsed_reels

    async def _fetch_instagram_content(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        if time.monotonic() < getattr(self, "_ig_backoff_until", 0.0):
            return []

        diag_map = getattr(self, "_ig_last_diag", None)
        if diag_map is None:
            diag_map = {}
            self._ig_last_diag = diag_map
        diag_map[clean_user] = {}

        call_start_m = time.monotonic()

        def _hit_429() -> bool:
            return getattr(self, "_ig_last_429_at", 0.0) >= call_start_m

        user_info, parsed_posts, story_item = await run_in_cog_pool(self, self._sync_instagram_web_profile, clean_user)
        story_results = []

        if story_item:
            story_ts = story_item.get("latest_reel_media", 0)
            last_ts = self.ig_story_states.get(clean_user, 0)
            if story_ts > last_ts:
                self.ig_story_states[clean_user] = story_ts
                story_results.append(story_item)
        else:
            self.ig_story_states[clean_user] = 0

        post_results = list(parsed_posts or [])
        if _hit_429():
            return story_results + post_results

        user_id = str(user_info.get("id") or user_info.get("pk") or "") if isinstance(user_info, dict) else None
        display_name = (user_info.get("full_name") or user_info.get("username")) if isinstance(user_info, dict) else None

        embed_fetched = False
        if not post_results:
            embed_posts = await run_in_cog_pool(self, self._sync_instagram_embed_profile, clean_user, display_name)
            embed_fetched = True
            if embed_posts:
                post_results.extend(embed_posts)
            if _hit_429():
                return story_results + post_results

        if not post_results:
            mirror_posts = await run_in_cog_pool(self, self._sync_instagram_mirror_profile, clean_user)
            if mirror_posts:
                post_results.extend(mirror_posts)
            if _hit_429():
                return story_results + post_results

        if not _hit_429():
            reels_posts = await run_in_cog_pool(self, self._sync_instagram_reels_tab, clean_user, user_id, display_name)
            if _hit_429():
                return story_results + post_results
            if not reels_posts and not embed_fetched:
                embed_posts = await run_in_cog_pool(self, self._sync_instagram_embed_profile, clean_user, display_name)
                if embed_posts:
                    reels_posts = [p for p in embed_posts if p.get("is_reel")] or embed_posts

            if reels_posts:
                by_id = {p["video_id"]: p for p in post_results}
                for rp in reels_posts:
                    existing = by_id.get(rp["video_id"])
                    if existing:
                        if rp.get("is_reel"):
                            existing["is_reel"] = True
                            existing["url"] = rp["url"]
                        if not existing.get("timestamp") and rp.get("timestamp"):
                            existing["timestamp"] = rp["timestamp"]
                        if not existing.get("thumbnail") and rp.get("thumbnail"):
                            existing["thumbnail"] = rp["thumbnail"]
                    else:
                        by_id[rp["video_id"]] = rp
                        post_results.append(rp)

        if (post_results or story_results) and not _hit_429():
            self._reset_ig_backoff()

        return story_results + post_results

    async def _enrich_instagram_media(self, content_data: dict) -> dict:
        sc = content_data.get("shortcode")
        url = content_data.get("url") or ""
        if not sc and url:
            m = re.search(r'instagram\.com\/(?:p|reel|reels|tv)\/([A-Za-z0-9_-]+)', url)
            if m:
                sc = m.group(1)
        if not sc:
            return {}

        def _fetch_instaloader():
            try:
                import instaloader
                L = instaloader.Instaloader(quiet=True)
                p = instaloader.Post.from_shortcode(L.context, sc)
                v_url = p.video_url if p.is_video else None
                m_list = []
                if p.typename == "GraphSidecar":
                    for s_node in p.get_sidecar_nodes():
                        m_list.append({
                            "url": s_node.video_url if s_node.is_video else s_node.display_url,
                            "is_video": s_node.is_video
                        })
                res = {
                    "video_url": v_url,
                    "media_list": m_list,
                    "is_reel": p.is_video or content_data.get("is_reel", False),
                    "thumbnail": p.url or content_data.get("thumbnail")
                }
                if getattr(p, "date_utc", None):
                    res["timestamp"] = int(p.date_utc.timestamp())
                return res
            except Exception as e:
                if "429" in str(e) or "TooMany" in type(e).__name__:
                    self._record_lane_429("instaloader")
                    self._record_ig_429(sc)
                return None

        fallback_ts = int(content_data.get("timestamp") or 0)
        from_queue = bool(content_data.get("_from_queue"))

        try:
            inst_open = await self._run_blocking(self._breaker_is_open, "instaloader")
            if from_queue or inst_open:
                raise RuntimeError("skip instaloader lane")
            enriched = await asyncio.wait_for(run_in_cog_pool(self, _fetch_instaloader), timeout=10.0)
            if enriched:
                if enriched.get("timestamp") and not fallback_ts:
                    fallback_ts = int(enriched["timestamp"])
                if enriched.get("video_url") or enriched.get("media_list"):
                    return enriched
        except Exception:
            pass

        def _fetch_curl_cffi():
            try:
                s = self._build_ig_session()
                found_ts = fallback_ts
                found_video_url = None
                found_thumb = content_data.get("thumbnail")
                found_creator = content_data.get("creator") or ""
                found_desc = content_data.get("description") or ""
                c_items = []
                decoder = json.JSONDecoder()
                skip_og_page = from_queue or self._breaker_is_open("og")
                skip_embed_page = self._breaker_is_open("embed_page")
                try:
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "Accept-Language": "en-US,en;q=0.9",
                    }
                    if not skip_og_page:
                        target_url = f"https://www.instagram.com/reel/{sc}/" if content_data.get("is_reel") else f"https://www.instagram.com/p/{sc}/"
                        r = s.get(target_url, headers=headers, timeout=8)
                        if r.status_code == 429:
                            self._record_lane_429("og")
                            self._record_ig_429(sc)
                            r = None
                        if r is not None and r.status_code == 200:
                            scripts = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', r.text, re.DOTALL)
                            for scr in scripts:
                                if any(k in scr for k in ["carousel_media", "edge_sidecar_to_children", "display_uri", "display_url", "taken_at", "video_versions", "video_url"]):
                                    try:
                                        d = json.loads(scr)
                                        def _scan(obj):
                                            nonlocal found_ts, found_video_url, found_thumb, found_creator, found_desc
                                            if isinstance(obj, dict):
                                                obj_code = obj.get("code") or obj.get("shortcode")
                                                same_item = (not obj_code or obj_code == sc)
                                                if same_item and not found_ts and any(k in obj for k in ("taken_at_timestamp", "taken_at", "pk", "id")):
                                                    _, ts_val = _extract_ig_pk_and_ts(obj)
                                                    if ts_val > 0:
                                                        found_ts = ts_val
                                                if same_item and not found_creator:
                                                    u_obj = obj.get("user") or obj.get("owner")
                                                    if isinstance(u_obj, dict) and u_obj.get("username"):
                                                        found_creator = str(u_obj["username"]).lstrip("@").strip().lower()
                                                if same_item and not found_thumb:
                                                    for tk in ("display_url", "display_uri", "thumbnail_src"):
                                                        if isinstance(obj.get(tk), str) and obj[tk].startswith("http"):
                                                            found_thumb = obj[tk]
                                                            break
                                                if same_item and not found_desc:
                                                    cap_obj = obj.get("caption")
                                                    if isinstance(cap_obj, dict) and isinstance(cap_obj.get("text"), str):
                                                        found_desc = cap_obj["text"].strip()
                                                if same_item and not found_video_url:
                                                    if isinstance(obj.get("video_url"), str) and obj["video_url"].startswith("http"):
                                                        found_video_url = obj["video_url"]
                                                    elif isinstance(obj.get("video_versions"), list):
                                                        for vv in obj["video_versions"]:
                                                            if isinstance(vv, dict) and isinstance(vv.get("url"), str) and vv["url"].startswith("http"):
                                                                found_video_url = vv["url"]
                                                                break
                                                if same_item and "carousel_media" in obj and isinstance(obj["carousel_media"], list):
                                                    for cm in obj["carousel_media"]:
                                                        c_items.append(cm)
                                                if same_item and "edge_sidecar_to_children" in obj:
                                                    edges = (obj.get("edge_sidecar_to_children") or {}).get("edges") or []
                                                    for ed in edges:
                                                        c_items.append(ed.get("node"))
                                                for v in obj.values():
                                                    _scan(v)
                                            elif isinstance(obj, list):
                                                for it in obj:
                                                    _scan(it)
                                        _scan(d)
                                    except Exception:
                                        pass

                    if not found_video_url and not c_items and not skip_embed_page:
                        embed_kind = "reel" if content_data.get("is_reel") else "p"
                        r_emb = s.get(
                            f"https://www.instagram.com/{embed_kind}/{sc}/embed/captioned/",
                            headers={**headers, "Referer": "https://www.instagram.com/"},
                            timeout=8,
                        )
                        if r_emb.status_code == 429:
                            self._record_lane_429("embed_page")
                            self._record_ig_429(sc)
                        if r_emb.status_code == 200:
                            emb_scripts = re.findall(r"<script[^>]*>(.*?)</script>", r_emb.text, re.DOTALL)
                            def _scan_emb(obj):
                                nonlocal found_ts, found_video_url, found_thumb, found_creator, found_desc
                                if isinstance(obj, str) and ("video_url" in obj or "carousel_media" in obj or "edge_sidecar_to_children" in obj or "shortcode_media" in obj):
                                    try:
                                        _scan_emb(json.loads(obj))
                                    except Exception:
                                        pass
                                elif isinstance(obj, dict):
                                    if not found_ts and any(k in obj for k in ("taken_at_timestamp", "taken_at")):
                                        _, ts_val = _extract_ig_pk_and_ts(obj)
                                        if ts_val > 0:
                                            found_ts = ts_val
                                    if not found_creator and isinstance(obj.get("owner"), dict) and obj["owner"].get("username"):
                                        found_creator = str(obj["owner"]["username"]).lstrip("@").strip().lower()
                                    if not found_thumb:
                                        for tk in ("display_url", "display_uri", "thumbnail_src"):
                                            if isinstance(obj.get(tk), str) and obj[tk].startswith("http"):
                                                found_thumb = obj[tk]
                                                break
                                    if not found_desc:
                                        edges_cap = ((obj.get("edge_media_to_caption") or {}).get("edges") or [])
                                        if edges_cap and isinstance(edges_cap[0], dict):
                                            cap_txt = ((edges_cap[0].get("node") or {}).get("text") or "").strip()
                                            if cap_txt:
                                                found_desc = cap_txt
                                    if not found_video_url and isinstance(obj.get("video_url"), str) and obj["video_url"].startswith("http"):
                                        found_video_url = obj["video_url"]
                                    if "edge_sidecar_to_children" in obj:
                                        edges = (obj.get("edge_sidecar_to_children") or {}).get("edges") or []
                                        for ed in edges:
                                            c_items.append(ed.get("node"))
                                    for v in obj.values():
                                        _scan_emb(v)
                                elif isinstance(obj, list):
                                    for it in obj:
                                        _scan_emb(it)
                            for scr in emb_scripts:
                                if "s.handle(" not in scr:
                                    continue
                                if not any(k in scr for k in ("video_url", "edge_sidecar_to_children", "shortcode_media")):
                                    continue
                                try:
                                    payload, _ = decoder.raw_decode(scr[scr.find("s.handle(") + 9:])
                                    _scan_emb(payload)
                                except Exception:
                                    pass
                finally:
                    s.close()

                m_list = []
                if c_items:
                    for item in c_items:
                        if not item or not isinstance(item, dict):
                            continue
                        is_v = bool(item.get("is_video") or item.get("media_type") == 2)
                        v_u = item.get("video_url")
                        d_u = item.get("display_uri") or item.get("display_url") or item.get("url")
                        u = v_u if (is_v and v_u) else d_u
                        if u and u not in [x.get("url") for x in m_list]:
                            m_list.append({"url": u, "is_video": is_v})

                if m_list or found_video_url or found_thumb or (found_ts > 0 and not content_data.get("timestamp")):
                    res = {
                        "video_url": found_video_url if not m_list else None,
                        "media_list": m_list,
                        "is_reel": bool(found_video_url or content_data.get("is_reel", False)),
                        "thumbnail": (m_list[0].get("url") if m_list else None) or found_thumb or content_data.get("thumbnail"),
                    }
                    if found_creator:
                        res["creator"] = found_creator
                    if found_desc:
                        res["description"] = found_desc
                    if found_ts > 0:
                        res["timestamp"] = found_ts
                    return res
                return None
            except Exception:
                return None

        og_and_embed_open = await self._run_blocking(
            lambda: self._breaker_is_open("og") and self._breaker_is_open("embed_page")
        )
        cffi_res = None if og_and_embed_open else await run_in_cog_pool(self, _fetch_curl_cffi)
        if cffi_res:
            if cffi_res.get("timestamp") and not fallback_ts:
                fallback_ts = int(cffi_res["timestamp"])
            if cffi_res.get("video_url") or cffi_res.get("media_list"):
                return cffi_res

        def _fetch_ytdlp():
            try:
                import yt_dlp
                ydl_opts = {
                    "quiet": True,
                    "skip_download": True,
                    "extract_flat": False,
                    "no_warnings": True,
                    "format": "b[ext=mp4][filesize<=10485760]/b[filesize<=10485760]/b[ext=mp4]/b",
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if not info:
                        return None
                    ts_val = int(info.get("timestamp") or fallback_ts or 0)
                    yt_creator = normalize_instagram_username(info.get("uploader_id") or info.get("channel") or info.get("uploader") or "")
                    yt_desc = (info.get("description") or "").strip()
                    yt_thumb = info.get("thumbnail")
                    entries = info.get("entries")
                    if entries:
                        m_list = []
                        for entry in entries:
                            if not yt_thumb and entry.get("thumbnail"):
                                yt_thumb = entry.get("thumbnail")
                            m_list.append({
                                "url": entry.get("url"),
                                "is_video": entry.get("ext") == "mp4" or entry.get("vcodec") != "none"
                            })
                        res = {
                            "media_list": m_list,
                            "video_url": None,
                            "thumbnail": yt_thumb or content_data.get("thumbnail"),
                        }
                        if yt_creator:
                            res["creator"] = yt_creator
                        if yt_desc:
                            res["description"] = yt_desc
                        if ts_val > 0:
                            res["timestamp"] = ts_val
                        return res
                    v_url = info.get("url") if (info.get("ext") == "mp4" or info.get("vcodec") != "none") else None
                    if not v_url:
                        formats = info.get("formats") or []
                        for fmt in reversed(formats):
                            if fmt.get("ext") == "mp4" and fmt.get("url") and fmt.get("vcodec") not in (None, "none") and fmt.get("acodec") not in (None, "none"):
                                v_url = fmt["url"]
                                break
                        if not v_url:
                            for fmt in reversed(formats):
                                if fmt.get("ext") == "mp4" and fmt.get("url") and (str(fmt.get("format_id")) in ("1", "2", "3") or fmt.get("vcodec") not in (None, "none")):
                                    v_url = fmt["url"]
                                    break
                    res = {
                        "video_url": v_url,
                        "media_list": [],
                        "thumbnail": yt_thumb or content_data.get("thumbnail"),
                    }
                    if yt_creator:
                        res["creator"] = yt_creator
                    if yt_desc:
                        res["description"] = yt_desc
                    if ts_val > 0:
                        res["timestamp"] = ts_val
                    return res
            except Exception as e:
                if "429" in str(e) or "Too Many Requests" in str(e):
                    self._record_lane_429("ytdlp")
                    self._record_ig_429(sc)
                return None

        ytdlp_open = await self._run_blocking(self._breaker_is_open, "ytdlp")
        if url and not ytdlp_open:
            ytdlp_res = await run_in_cog_pool(self, _fetch_ytdlp)
            if ytdlp_res and (ytdlp_res.get("video_url") or ytdlp_res.get("media_list") or ytdlp_res.get("thumbnail") or ytdlp_res.get("timestamp")):
                return ytdlp_res

        if cffi_res:
            return cffi_res

        if fallback_ts > 0 and not content_data.get("timestamp"):
            return {"timestamp": fallback_ts}

        return {}

    async def _try_fetch_story_media(self, username: str) -> tuple:
        session_id = os.getenv("IG_SESSION_ID") or self.config.get("instagram_session_id")
        if not session_id or not username:
            return None, False

        clean_user = normalize_instagram_username(username)

        def _fetch_story():
            try:
                import instaloader
                L = instaloader.Instaloader(quiet=True)
                L.context._session.cookies.set("sessionid", session_id, domain=".instagram.com")
                profile = instaloader.Profile.from_username(L.context, clean_user)
                for story in L.get_stories(userids=[profile.userid]):
                    for item in story.get_items():
                        return (item.video_url if item.is_video else item.url), item.is_video
                return None, False
            except Exception as e:
                if "429" in str(e) or "TooMany" in type(e).__name__:
                    self._record_lane_429("instaloader")
                    self._record_ig_429(clean_user)
                return None, False

        return await asyncio.to_thread(_fetch_story)

    @staticmethod
    def _normalize_ig_match_key(val: str) -> str:
        return str(val or "").strip().lstrip("@").lower()

    def is_ig_notifyme_cache_enabled(self) -> bool:
        return bool(self.config.get("ig_notifyme_use_cache", True))

    def find_matching_ig_targets(self, candidates: list[str]) -> list[dict]:
        """Cocokkan kandidat username/display_name dengan target Instagram aktif di SocialChecker."""
        cand_set = {self._normalize_ig_match_key(c) for c in (candidates or []) if self._normalize_ig_match_key(c)}
        if not cand_set:
            return []
        matched = []
        for t in self.config.get("targets", []):
            if t.get("platform") != "instagram" or not t.get("enabled", True):
                continue
            ident = self._normalize_ig_match_key(t.get("identifier"))
            disp = self._normalize_ig_match_key(t.get("display_name"))
            if (ident and ident in cand_set) or (disp and disp in cand_set):
                matched.append(t)
        return matched

    async def ingest_external_instagram_post(
        self,
        content_data: dict,
        candidate_names: Optional[list[str]] = None,
        use_cache: Optional[bool] = None,
    ) -> dict:
        """Proses link IG dari NotifyMe/cogs.notif ke target SocialChecker dengan 1x enrich media & fallback aman."""
        if self._is_social_blocked():
            return {"matched": False, "sent_channels": set(), "handled_channels": set(), "sent_count": 0, "use_cache": True}

        matched_targets = self.find_matching_ig_targets(candidate_names or [])
        if not matched_targets:
            return {"matched": False, "sent_channels": set(), "handled_channels": set(), "sent_count": 0, "use_cache": True}

        effective_use_cache = self.is_ig_notifyme_cache_enabled() if use_cache is None else bool(use_cache)
        vid = str(content_data.get("video_id") or "").strip()
        shortcode = str(content_data.get("shortcode") or "").strip()
        if effective_use_cache and ((vid and self._is_id_posted(vid)) or (shortcode and self._is_id_posted(shortcode))):
            handled = {t.get("target_channel_id") for t in matched_targets if t.get("target_channel_id")}
            return {
                "matched": True,
                "already_posted": True,
                "sent_channels": set(),
                "handled_channels": handled,
                "sent_count": 0,
                "use_cache": effective_use_cache,
            }

        base_payload = dict(content_data)
        base_payload.pop("_ig_enriched", None)
        base_payload.pop("_from_queue", None)
        is_live = bool(base_payload.get("is_live", False))
        is_story = bool(base_payload.get("is_story", False))

        if not is_live and not is_story and hasattr(self, "_enrich_instagram_media"):
            try:
                enriched = await asyncio.wait_for(self._enrich_instagram_media(dict(base_payload)), timeout=20.0)
                if isinstance(enriched, dict) and enriched:
                    for k, v in enriched.items():
                        if k == "media_list":
                            if isinstance(v, list) and v:
                                base_payload["media_list"] = v
                        elif v not in (None, "", 0):
                            if k == "creator" and base_payload.get("creator"):
                                continue
                            base_payload[k] = v
            except Exception as enrich_err:
                log.warning(f"[SocialChecker] Enrich IG on-demand fallback ke NotifyMe ({shortcode or vid}): {enrich_err}")

        is_reel = bool(base_payload.get("is_reel", False))
        sent_channels: set[int] = set()
        handled_channels: set[int] = set()
        sent_count = 0

        for t in matched_targets:
            ch_id = t.get("target_channel_id")
            if ch_id and effective_use_cache:
                handled_channels.add(ch_id)

            if is_story and not t.get("stories_enabled", True):
                continue
            if is_reel and not t.get("reels_enabled", True):
                continue
            if not is_story and not is_reel and not is_live and not t.get("feed_enabled", True):
                continue

            payload = dict(base_payload)
            payload["_ig_enriched"] = True
            payload["creator"] = t.get("identifier") or payload.get("creator") or t.get("display_name") or ""
            if await self._send_content_card(t, payload):
                if ch_id:
                    sent_channels.add(ch_id)
                sent_count += 1

        if effective_use_cache and (sent_count > 0 or handled_channels):
            if vid:
                self._mark_posted_id_mem(vid, sync_notif=False)
            if shortcode:
                self._mark_posted_id_mem(shortcode, sync_notif=False)
            await self._flush_cache_async()

        return {
            "matched": True,
            "already_posted": False,
            "sent_channels": sent_channels,
            "handled_channels": handled_channels,
            "sent_count": sent_count,
            "use_cache": effective_use_cache,
        }

    @commands.hybrid_group(name="ig", description="Manajemen pemantauan Instagram")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_group(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await self.ig_setup(ctx)

    @ig_group.command(name="setup", description="Dashboard All-in-One konfigurasi pemantauan Instagram")
    @app_commands.describe(target="Nama pengguna atau ID Instagram yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_setup(self, ctx: commands.Context, target: Optional[str] = None):
        found = None
        if target:
            clean = await async_resolve_instagram_username(target)
            for t in self.config.get("targets", []):
                if t.get("platform") == "instagram" and (t.get("identifier", "").lower() == clean.lower() or clean.lower() in t.get("display_name", "").lower() or t.get("id") == clean):
                    found = t
                    break
            if not found:
                return await ctx.send(f"Akun Instagram `@{target}` tidak ditemukan.", ephemeral=True)

        view = InstagramStudioView(self, ctx.guild, ctx.author, initial_target=found)
        await ctx.send(embed=view.build_embed(), view=view, ephemeral=True)

    @ig_group.command(name="studio", description="Buka panel All-in-One Studio Instagram")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_studio(self, ctx: commands.Context, target: Optional[str] = None):
        await self.ig_setup(ctx, target)

    @ig_group.command(name="add", description="Tambah akun Instagram untuk dipantau")
    @commands.is_owner()
    async def ig_add(self, ctx: commands.Context, username: str, target_channel: Optional[discord.TextChannel] = None):
        channel_to_use = target_channel or ctx.channel
        clean_user = await async_resolve_instagram_username(username)
        if not clean_user:
            return await ctx.send("Nama pengguna atau tautan akun Instagram tidak valid.", ephemeral=True)

        for t in self.config["targets"]:
            if t.get("platform") == "instagram" and t.get("identifier").lower() == clean_user.lower():
                t["target_channel_id"] = channel_to_use.id
                t["target_guild_id"] = ctx.guild.id if ctx.guild else None
                self._save_config()
                return await ctx.send(f"Akun Instagram **@{clean_user}** sudah terdaftar, target diperbarui ke {channel_to_use.mention}.", ephemeral=True)

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "instagram",
            "identifier": clean_user,
            "display_name": clean_user,
            "target_guild_id": ctx.guild.id if ctx.guild else None,
            "target_channel_id": channel_to_use.id,
            "content": "@everyone {ai_hype}",
            "custom_template": "@everyone {ai_hype}",
            "card_title": "[{judul}]({url})",
            "card_desc": "{deskripsi}",
            "button_label": None,
            "use_card": True,
            "enabled": True,
            "feed_enabled": True,
            "reels_enabled": True,
            "stories_enabled": True,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        self.config["targets"].append(new_target)
        self._save_config()

        current_items = await self._fetch_instagram_content(clean_user)
        for it in current_items:
            if it.get("creator") and new_target.get("display_name") == clean_user:
                new_target["display_name"] = it["creator"]
            if not it.get("is_story") and it["video_id"] not in self.cache["posted_ids"]:
                self.cache["posted_ids"].append(it["video_id"])
        self._save_config()
        self._save_cache()

        await ctx.send(f"Berhasil menambahkan Instagram **@{clean_user}** ke pemantauan di {channel_to_use.mention}.", ephemeral=True)

    @ig_group.command(name="remove", description="Hapus akun Instagram dari pemantauan")
    @commands.is_owner()
    async def ig_remove(self, ctx: commands.Context, username: str):
        clean_user = await async_resolve_instagram_username(username)
        before_count = len(self.config["targets"])
        self.config["targets"] = [
            t for t in self.config["targets"]
            if not (t.get("platform") == "instagram" and t.get("identifier").lower() == clean_user.lower())
        ]
        if len(self.config["targets"]) < before_count:
            self._save_config()
            return await ctx.send(f"Akun Instagram `@{clean_user}` berhasil dihapus dari pemantauan.", ephemeral=True)
        await ctx.send(f"Akun Instagram `@{clean_user}` tidak ditemukan.", ephemeral=True)

    @ig_group.command(name="config", description="Buka panel pengaturan All-in-One untuk akun Instagram")
    @app_commands.describe(target="Nama pengguna atau ID Instagram yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_config(self, ctx: commands.Context, target: Optional[str] = None):
        await self.ig_setup(ctx, target)

    @ig_group.command(name="clearcache", description="Bersihkan cache riwayat postingan/reels/story Instagram agar bot mendeteksi ulang")
    @app_commands.describe(target="Username Instagram yang ingin dibersihkan cachenya (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_clearcache(self, ctx: commands.Context, target: Optional[str] = None):
        await ctx.defer(ephemeral=True)
        count = await self._clear_target_cache("instagram", target)
        if target:
            await ctx.send(f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk Instagram `@{target}`! Postingan/Story berikutnya akan dianggap baru.", ephemeral=True)
        else:
            await ctx.send(f"🧹 Berhasil membersihkan seluruh cache Instagram (**{count}** konten)! Seluruh akun Instagram akan diperiksa ulang.", ephemeral=True)

    @ig_group.command(name="list", description="Daftar akun Instagram yang dipantau")
    @commands.is_owner()
    async def ig_list(self, ctx: commands.Context):
        ig_targets = [t for t in self.config["targets"] if t.get("platform") == "instagram"]
        if not ig_targets:
            return await ctx.send("Belum ada akun Instagram yang dipantau.", ephemeral=True)

        lines = ["**Daftar Pemantauan Instagram:**"]
        for idx, t in enumerate(ig_targets, 1):
            status = "AKTIF" if t.get("enabled", True) else "NONAKTIF"
            ch_mention = f"<#{t['target_channel_id']}>"
            lines.append(f"{idx}. **@{t['display_name']}** - {ch_mention} [{status}] Mode: `{t.get('message_mode', 'ai')}` Mention: `{t.get('mention_role')}`")
        await ctx.send("\n".join(lines), ephemeral=True)

    @ig_group.command(name="test", description="Kirim uji coba notifikasi untuk URL Instagram")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_test(self, ctx: commands.Context, url: str, channel: Optional[discord.TextChannel] = None):
        target_channel = channel or ctx.channel
        await ctx.defer(ephemeral=True)
        try:
            meta = await self._fetch_single_instagram_metadata(url)
            if not meta or not meta.get("video_id"):
                jeda = await self._run_blocking(lambda: max(self._breaker_remaining("og"), self._breaker_remaining("instaloader"), self._breaker_remaining("ytdlp")))
                sc_match = re.search(r"instagram\.com/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url)
                neg_key = f"ig:{sc_match.group(1) if sc_match else ''}"
                neg = await self._run_blocking(self._meta_negative_until, neg_key)
                if jeda > 0:
                    until = time.time() + jeda
                    return await ctx.send(f"⏸️ Instagram sedang jeda rate-limit sampai {self._jeda_until_text(until)}. Coba lagi setelah itu, tidak ditembak ulang sekarang.", ephemeral=True)
                if neg:
                    return await ctx.send(f"⏸️ Metadata postingan ini baru saja gagal diambil; silakan coba lagi setelah {self._jeda_until_text(neg)}.", ephemeral=True)
                return await ctx.send("❌ Gagal mengekstrak metadata Instagram. Pastikan URL valid dan postingan bersifat publik.", ephemeral=True)
            meta = dict(meta)
            meta["force_test"] = True

            existing_target = None
            clean_creator = normalize_instagram_username(meta.get("creator") or "")
            for t in self.config.get("targets", []):
                if t.get("platform") == "instagram" and t.get("identifier", "").lower() == clean_creator:
                    existing_target = t
                    break

            dummy_target = {
                "platform": "instagram",
                "identifier": clean_creator,
                "display_name": meta.get("creator") or clean_creator,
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
                title="📸 Preview Pengujian Notifikasi Instagram",
                description="Pengujian notifikasi berhasil diproses dengan detail konten di bawah ini:",
                color=0xE1306C
            )
            embed.add_field(name="👤 Kreator / Akun", value=f"**@{meta['creator']}**" if meta.get("creator") else "**(tidak diketahui)**", inline=True)
            embed.add_field(name="🆔 ID Konten", value=f"`{meta['video_id']}`", inline=True)
            embed.add_field(name="📢 Saluran Target", value=target_channel.mention, inline=True)
            caption_source = meta.get("description") or meta.get("title") or meta["url"]
            caption_preview = caption_source[:250] + ("..." if len(caption_source) > 250 else "")
            embed.add_field(name="📝 Caption / Judul", value=caption_preview, inline=False)
            embed.add_field(name="🔗 Tautan Konten", value=f"[Buka di Instagram]({meta['url']})", inline=False)
            status_text = f"✅ Notifikasi berhasil dikirim ke {target_channel.mention}." if card_sent else f"⚠️ Gagal mengirim notifikasi ke {target_channel.mention}."
            embed.add_field(name="⚡ Status Pengiriman", value=status_text, inline=False)
            if meta.get("thumbnail"):
                embed.set_thumbnail(url=meta["thumbnail"])
            embed.set_footer(text="Gunakan link postingan atau reels Instagram publik untuk preview format notifikasi.")
            await ctx.send(embed=embed, ephemeral=True)
        except Exception as e:
            await ctx.send(f"❌ Terjadi kesalahan saat menguji URL Instagram: {e}", ephemeral=True)

    @ig_group.command(name="check", description="Proses antrean Instagram dari fetcher sekarang")
    @commands.is_owner()
    async def ig_check(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        found_any = await self._process_social_queue("instagram")
        await ctx.send(f"Antrean Instagram diproses. Diterbitkan: {found_any} konten baru. Deteksi berjalan lewat fetcher GitHub tiap 5 menit, bukan polling Railway.", ephemeral=True)

    @ig_group.command(name="bridge_cache", description="Toggle pakai cache atau tanpa cache untuk jembatan link IG dari NotifyMe/notif")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def ig_bridge_cache(self, ctx: commands.Context):
        new_val = not self.is_ig_notifyme_cache_enabled()
        self.config["ig_notifyme_use_cache"] = new_val
        await self._save_config_async()
        status_msg = (
            "🟢 Mode Cache Jembatan IG **AKTIF (Pakai Cache)**: post dicek & dikunci ke `posted_ids` agar tidak terkirim ganda."
            if new_val
            else "🟡 Mode Cache Jembatan IG **NONAKTIF (Tanpa Cache / Mode Uji)**: link yang sama tetap bisa dites berulang kali di channel notif & media."
        )
        await ctx.send(status_msg, ephemeral=True)

    @commands.command(name="igbridgecache", aliases=["igcache", "toggleigcache"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def igbridgecache_cmd(self, ctx: commands.Context):
        return await self.ig_bridge_cache(ctx)

    @commands.command(name="igadd", aliases=["addig", "instagramadd", "tambahig"])
    @commands.is_owner()
    async def igadd_cmd(self, ctx: commands.Context, username: str, target_channel: Optional[discord.TextChannel] = None):
        return await self.ig_add(ctx, username, target_channel)

    @commands.command(name="igremove", aliases=["removeig", "instagramremove", "delig", "igdel", "hapusig"])
    @commands.is_owner()
    async def igremove_cmd(self, ctx: commands.Context, username: str):
        return await self.ig_remove(ctx, username)

    @commands.command(name="igconfig", aliases=["configig", "instagramconfig", "settingig"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def igconfig_cmd(self, ctx: commands.Context, target: Optional[str] = None):
        return await self.ig_config(ctx, target)
