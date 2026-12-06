from .common import *
from .common import _get_proxy_for_platform, _ig_pk_to_shortcode
from .views import *


class InstagramMixin:
    def _sync_instagram_web_profile(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return None, [], None
        url = f"https://www.instagram.com/{clean_user}/"
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("instagram")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                session_id = os.getenv("IG_SESSION_ID") or self.config.get("instagram_session_id")
                if session_id:
                    s.cookies.set("sessionid", session_id, domain=".instagram.com")
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept-Language": "en-US,en;q=0.9",
                }
                r = s.get(url, headers=headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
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

                if not timeline_items and "polaris_ordered_timeline_connection" in m:
                    try:
                        d = json.loads(m)
                        def _find_timeline(obj):
                            nonlocal timeline_items
                            if isinstance(obj, dict):
                                if "polaris_ordered_timeline_connection" in obj:
                                    conn = obj.get("polaris_ordered_timeline_connection") or {}
                                    edges = conn.get("edges") or []
                                    timeline_items = edges
                                    return
                                for v in obj.values():
                                    if timeline_items:
                                        break
                                    _find_timeline(v)
                            elif isinstance(obj, list):
                                for it in obj:
                                    if timeline_items:
                                        break
                                    _find_timeline(it)
                        _find_timeline(d)
                    except Exception:
                        pass

                if user_info and timeline_items:
                    break

            parsed_posts = []
            display_name = user_info.get("full_name") or user_info.get("username") or clean_user if user_info else clean_user
            avatar_url = user_info.get("profile_pic_url_hd") or user_info.get("profile_pic_url") if user_info else None

            for edge in timeline_items:
                node = edge.get("node") if isinstance(edge, dict) else None
                if not node or not isinstance(node, dict):
                    continue
                code = node.get("code") or node.get("shortcode")
                if not code:
                    continue
                pk = str(node.get("pk") or code)
                prod_type = node.get("product_type") or ""
                is_reel = (prod_type == "clips" or node.get("media_type") == 2)
                caption_obj = node.get("caption") or {}
                raw_caption = caption_obj.get("text", "") if isinstance(caption_obj, dict) else str(caption_obj or "")
                clean_caption = clean_hyperlink_title(raw_caption) or (f"Instagram Reel by @{clean_user}" if is_reel else f"Instagram Post by @{clean_user}")
                thumb = node.get("display_uri") or node.get("display_url")
                post_url = f"https://www.instagram.com/reel/{code}/" if is_reel else f"https://www.instagram.com/p/{code}/"

                carousel_list = []
                if "carousel_media" in node and isinstance(node["carousel_media"], list):
                    for cm in node["carousel_media"]:
                        if isinstance(cm, dict):
                            is_v = bool(cm.get("is_video") or cm.get("media_type") == 2)
                            u = cm.get("video_url") if is_v else (cm.get("display_uri") or cm.get("display_url"))
                            if u:
                                carousel_list.append({"url": u, "is_video": is_v})
                elif "edge_sidecar_to_children" in node:
                    edges = (node.get("edge_sidecar_to_children") or {}).get("edges") or []
                    for ed in edges:
                        s_n = ed.get("node") if isinstance(ed, dict) else None
                        if s_n and isinstance(s_n, dict):
                            is_v = bool(s_n.get("is_video") or s_n.get("media_type") == 2)
                            u = s_n.get("video_url") if is_v else (s_n.get("display_url") or s_n.get("display_uri"))
                            if u:
                                carousel_list.append({"url": u, "is_video": is_v})

                post_ts = int(node.get("taken_at_timestamp") or node.get("taken_at") or 0)
                if not post_ts and pk.isdigit():
                    try:
                        post_ts = int(((int(pk) >> 23) + 1314220021721) / 1000)
                    except Exception:
                        post_ts = 0

                parsed_posts.append({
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
                })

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

            return user_info, parsed_posts, story_item
        except Exception:
            return None, [], None

    def _sync_instagram_mirror_profile(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        url = f"https://www.instagram.com/{clean_user}/"
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("instagram")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                session_id = os.getenv("IG_SESSION_ID") or self.config.get("instagram_session_id")
                if session_id:
                    s.cookies.set("sessionid", session_id, domain=".instagram.com")
                headers = {
                    "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                }
                r = s.get(url, headers=headers, timeout=10)
            finally:
                s.close()
            if r.status_code != 200:
                return []
            matches = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', r.text, re.DOTALL)
            parsed_posts = []
            display_name = clean_user
            for m in matches:
                if "display_uri" in m and ("seo_canonical_url" in m or "pk" in m or "id" in m):
                    try:
                        d = json.loads(m)
                        found_items = []
                        def _scan_posts(obj):
                            if isinstance(obj, dict):
                                if "display_uri" in obj and ("pk" in obj or "id" in obj):
                                    found_items.append(obj)
                                for v in obj.values():
                                    _scan_posts(v)
                            elif isinstance(obj, list):
                                for it in obj:
                                    _scan_posts(it)
                        _scan_posts(d)
                        for item in found_items:
                            pk = str(item.get("pk") or item.get("id") or "").replace("POLARIS_", "")
                            if not pk or not pk.isdigit():
                                continue
                            code = _ig_pk_to_shortcode(pk)
                            if not code:
                                continue
                            prod_type = str(item.get("product_type") or "")
                            is_reel = (prod_type == "clips" or item.get("media_type") == 2)
                            caption_obj = item.get("caption") or {}
                            raw_caption = caption_obj.get("text", "") if isinstance(caption_obj, dict) else str(caption_obj or "")
                            clean_caption = clean_hyperlink_title(raw_caption) or (f"Instagram Reel by @{clean_user}" if is_reel else f"Instagram Post by @{clean_user}")
                            thumb = item.get("display_uri")
                            post_url = f"https://www.instagram.com/reel/{code}/" if is_reel else f"https://www.instagram.com/p/{code}/"
                            item_id = f"ig_{code}"
                            if item_id in [p["video_id"] for p in parsed_posts]:
                                continue

                            post_ts = int(item.get("taken_at_timestamp") or item.get("taken_at") or 0)
                            if not post_ts and pk.isdigit():
                                try:
                                    post_ts = int(((int(pk) >> 23) + 1314220021721) / 1000)
                                except Exception:
                                    post_ts = 0

                            parsed_posts.append({
                                "video_id": item_id,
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
                                "media_list": [],
                                "timestamp": post_ts,
                            })
                        if parsed_posts:
                            break
                    except Exception:
                        pass
            return parsed_posts
        except Exception:
            return []

    def _sync_instagram_api_profile(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []
        url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={clean_user}"
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate="chrome")
            try:
                proxy = _get_proxy_for_platform("instagram")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                session_id = os.getenv("IG_SESSION_ID") or self.config.get("instagram_session_id")
                if session_id:
                    s.cookies.set("sessionid", session_id, domain=".instagram.com")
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
                return []
            res_json = r.json()
            user_data = res_json.get("data", {}).get("user")
            if not user_data:
                return []

            display_name = user_data.get("full_name") or user_data.get("username") or clean_user
            edges = user_data.get("edge_owner_to_timeline_media", {}).get("edges", [])
            parsed_posts = []
            for edge in edges:
                node = edge.get("node") if isinstance(edge, dict) else None
                if not node or not isinstance(node, dict):
                    continue
                code = node.get("shortcode")
                if not code:
                    continue
                pk = str(node.get("id") or code)
                is_video = bool(node.get("is_video"))
                is_reel = is_video or node.get("__typename") == "GraphVideo"
                cap_edges = node.get("edge_media_to_caption", {}).get("edges", [])
                raw_caption = ""
                if cap_edges and isinstance(cap_edges[0], dict):
                    raw_caption = cap_edges[0].get("node", {}).get("text", "")
                clean_caption = clean_hyperlink_title(raw_caption) or (f"Instagram Reel by @{clean_user}" if is_reel else f"Instagram Post by @{clean_user}")
                thumb = node.get("display_url")
                post_url = f"https://www.instagram.com/reel/{code}/" if is_reel else f"https://www.instagram.com/p/{code}/"
                post_ts = int(node.get("taken_at_timestamp") or 0)

                carousel_list = []
                sidecar_edges = node.get("edge_sidecar_to_children", {}).get("edges", [])
                for ed in sidecar_edges:
                    s_n = ed.get("node") if isinstance(ed, dict) else None
                    if s_n and isinstance(s_n, dict):
                        is_v = bool(s_n.get("is_video"))
                        u = s_n.get("video_url") if is_v else s_n.get("display_url")
                        if u:
                            carousel_list.append({"url": u, "is_video": is_v})

                parsed_posts.append({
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
                })
            return parsed_posts
        except Exception:
            return []

    async def _fetch_instagram_content(self, username: str):
        clean_user = normalize_instagram_username(username)
        if not clean_user:
            return []

        user_info, parsed_posts, story_item = await asyncio.to_thread(self._sync_instagram_web_profile, clean_user)
        results = []

        if story_item:
            story_ts = story_item.get("latest_reel_media", 0)
            last_ts = self.ig_story_states.get(clean_user, 0)
            if story_ts > last_ts:
                self.ig_story_states[clean_user] = story_ts
                results.append(story_item)
        else:
            self.ig_story_states[clean_user] = 0

        if parsed_posts:
            results.extend(parsed_posts)

        if not results:
            api_posts = await asyncio.to_thread(self._sync_instagram_api_profile, clean_user)
            if api_posts:
                results.extend(api_posts)

        if not results:
            mirror_posts = await asyncio.to_thread(self._sync_instagram_mirror_profile, clean_user)
            if mirror_posts:
                results.extend(mirror_posts)

        return results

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
                return {
                    "video_url": v_url,
                    "media_list": m_list,
                    "is_reel": p.is_video or content_data.get("is_reel", False),
                    "thumbnail": p.url or content_data.get("thumbnail")
                }
            except Exception:
                return None

        try:
            enriched = await asyncio.wait_for(asyncio.to_thread(_fetch_instaloader), timeout=10.0)
            if enriched and (enriched.get("video_url") or enriched.get("media_list")):
                return enriched
        except Exception:
            pass

        def _fetch_curl_cffi():
            try:
                from curl_cffi import requests as cffi_requests
                s = cffi_requests.Session(impersonate="chrome")
                try:
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "Accept-Language": "en-US,en;q=0.9",
                    }
                    target_url = f"https://www.instagram.com/p/{sc}/"
                    r = s.get(target_url, headers=headers, timeout=8)
                finally:
                    s.close()
                if r.status_code != 200:
                    return None
                scripts = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', r.text, re.DOTALL)
                c_items = []
                for scr in scripts:
                    if any(k in scr for k in ["carousel_media", "edge_sidecar_to_children", "display_uri", "display_url"]):
                        try:
                            d = json.loads(scr)
                            def _scan(obj):
                                if isinstance(obj, dict):
                                    if "carousel_media" in obj and isinstance(obj["carousel_media"], list):
                                        for cm in obj["carousel_media"]:
                                            c_items.append(cm)
                                    if "edge_sidecar_to_children" in obj:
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
                if c_items:
                    m_list = []
                    for item in c_items:
                        if not item or not isinstance(item, dict):
                            continue
                        is_v = bool(item.get("is_video") or item.get("media_type") == 2)
                        v_u = item.get("video_url")
                        d_u = item.get("display_uri") or item.get("display_url") or item.get("url")
                        u = v_u if (is_v and v_u) else d_u
                        if u and u not in [x.get("url") for x in m_list]:
                            m_list.append({"url": u, "is_video": is_v})
                    if m_list:
                        return {
                            "video_url": None,
                            "media_list": m_list,
                            "is_reel": content_data.get("is_reel", False),
                            "thumbnail": m_list[0].get("url") or content_data.get("thumbnail")
                        }
                return None
            except Exception:
                return None

        cffi_res = await asyncio.to_thread(_fetch_curl_cffi)
        if cffi_res and (cffi_res.get("media_list") and len(cffi_res.get("media_list")) > 0):
            return cffi_res

        def _fetch_ytdlp():
            try:
                import yt_dlp
                ydl_opts = {
                    "quiet": True,
                    "skip_download": True,
                    "extract_flat": False,
                    "no_warnings": True
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if not info:
                        return None
                    entries = info.get("entries")
                    if entries:
                        m_list = []
                        for entry in entries:
                            m_list.append({
                                "url": entry.get("url"),
                                "is_video": entry.get("ext") == "mp4" or entry.get("vcodec") != "none"
                            })
                        return {"media_list": m_list, "video_url": None}
                    v_url = info.get("url") if (info.get("ext") == "mp4" or info.get("vcodec") != "none") else None
                    return {"video_url": v_url, "media_list": []}
            except Exception:
                return None

        if url:
            ytdlp_res = await asyncio.to_thread(_fetch_ytdlp)
            if ytdlp_res:
                return ytdlp_res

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
            except Exception:
                return None, False

        return await asyncio.to_thread(_fetch_story)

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
                return await ctx.send("❌ Gagal mengekstrak metadata Instagram. Pastikan URL valid dan postingan bersifat publik.", ephemeral=True)

            existing_target = None
            clean_creator = normalize_instagram_username(meta["creator"]) or meta["creator"].lower().lstrip("@")
            for t in self.config.get("targets", []):
                if t.get("platform") == "instagram" and t.get("identifier", "").lower() == clean_creator:
                    existing_target = t
                    break

            dummy_target = {
                "platform": "instagram",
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
                title="📸 Preview Pengujian Notifikasi Instagram",
                description="Pengujian notifikasi berhasil diproses dengan detail konten di bawah ini:",
                color=0xE1306C
            )
            embed.add_field(name="👤 Kreator / Akun", value=f"**@{meta['creator']}**", inline=True)
            embed.add_field(name="🆔 ID Konten", value=f"`{meta['video_id']}`", inline=True)
            embed.add_field(name="📢 Saluran Target", value=target_channel.mention, inline=True)
            caption_preview = meta['title'][:250] + ("..." if len(meta['title']) > 250 else "")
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

    @ig_group.command(name="check", description="Paksa cek pembaruan Instagram sekarang")
    @commands.is_owner()
    async def ig_check(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        targets = [t for t in self.config["targets"] if t.get("platform") == "instagram" and t.get("enabled", True)]
        found_any = 0
        for t in targets:
            items = await self._fetch_instagram_content(t["identifier"])
            for it in items:
                vid = it["video_id"]
                if self._is_id_posted(vid):
                    continue
                is_story = it.get("is_story", False)
                is_reel = it.get("is_reel", False)
                if is_story and not t.get("stories_enabled", True):
                    self._record_posted_id(vid)
                    continue
                if is_reel and not t.get("reels_enabled", True):
                    self._record_posted_id(vid)
                    continue
                if not is_story and not is_reel and not t.get("feed_enabled", True):
                    self._record_posted_id(vid)
                    continue
                if await self._send_content_card(t, it):
                    self._record_posted_id(vid)
                    found_any += 1
        await ctx.send(f"Pengecekan selesai. Ditemukan dan dikirim: {found_any} konten Instagram baru.", ephemeral=True)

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
