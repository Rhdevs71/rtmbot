import time
import html as html_lib
from .common import *
from .common import _get_proxy_for_platform
from .views import *
from .renderers.threads_card import render_threads_card


class ThreadsMixin:
    def _normalize_threads_username(self, username_or_url: str) -> str:
        if not username_or_url:
            return ""
        clean = username_or_url.strip()
        m = re.search(r"threads\.(?:net|com)\/@([a-zA-Z0-9_.-]+)", clean, re.IGNORECASE)
        if m:
            return m.group(1).lstrip("@")
        if "://" in clean or "threads." in clean:
            parsed = urllib.parse.urlparse(clean if "://" in clean else f"https://{clean}")
            parts = [p.strip() for p in parsed.path.split("/") if p.strip()]
            for p in parts:
                if p.startswith("@"):
                    return p.lstrip("@")
            if any(p.lower() in {"share", "post", "t"} for p in parts):
                return ""
            reserved = {"share", "post", "t", "intent", "login", "signup", "about", "explore"}
            for p in parts:
                low = p.lower()
                if low not in reserved and not low.startswith("http") and not low.startswith("www"):
                    return p.lstrip("@")
            return ""
        raw = clean.lstrip("@").split("/")[0].split("?")[0].strip()
        if raw.lower() in {"https", "http", "threads", "com", "net", "share", "post"}:
            return ""
        return raw

    def _threads_headers(self, crawler: bool = True) -> dict:
        if crawler:
            return {
                "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://www.threads.net/",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Upgrade-Insecure-Requests": "1",
        }

    def _sync_threads_cffi_get(self, url: str, headers: dict, impersonate: str = "chrome"):
        try:
            from curl_cffi import requests as cffi_requests
            s = cffi_requests.Session(impersonate=impersonate)
            try:
                proxy = _get_proxy_for_platform("threads") or _get_proxy_for_platform("instagram")
                if proxy:
                    s.proxies = {"http": proxy, "https": proxy}
                r = s.get(url, headers=headers, timeout=9, allow_redirects=True)
                if r.status_code == 429:
                    self._record_lane_429("threads", immediate=True)
                    return "", url
                if r.status_code == 200:
                    self._record_lane_success("threads")
                    return r.text, str(r.url)
            finally:
                s.close()
        except Exception:
            pass
        return "", url

    async def _aiohttp_threads_get(self, url: str, headers: dict):
        try:
            kw = {"headers": headers, "timeout": aiohttp.ClientTimeout(total=9), "allow_redirects": True}
            proxy = _get_proxy_for_platform("threads") or _get_proxy_for_platform("instagram")
            if proxy:
                kw["proxy"] = proxy
            getter = getattr(self, "_get_shared_http_session", None)
            if getter:
                session = getter()
                async with session.get(url, **kw) as resp:
                    if resp.status == 429:
                        await self._run_blocking(self._record_lane_429, "threads", True)
                        return "", url
                    if resp.status == 200:
                        return await resp.text(), str(resp.url)
            else:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, **kw) as resp:
                        if resp.status == 429:
                            await self._run_blocking(self._record_lane_429, "threads", True)
                            return "", url
                        if resp.status == 200:
                            return await resp.text(), str(resp.url)
        except Exception:
            pass
        return "", url

    def _extract_meta_tag(self, html_text: str, prop: str) -> str:
        return extract_meta_content(html_text, prop)

    def _extract_threads_meta(self, html_text: str, page_url: str, fallback_user: str = "") -> tuple:
        username = self._normalize_threads_username(page_url) or fallback_user
        og_url = self._extract_meta_tag(html_text, "og:url")
        if og_url:
            og_user = self._normalize_threads_username(og_url)
            if og_user:
                username = og_user
        if not username:
            user_match = re.search(r'"username":"([a-zA-Z0-9_.-]+)"', html_text)
            if user_match:
                username = user_match.group(1)
        og_title = self._extract_meta_tag(html_text, "og:title")
        clean_name = og_title.split("(")[0].strip() if og_title else (f"@{username}" if username else "")
        if clean_name.endswith(" on Threads"):
            clean_name = clean_name[:-11].strip()
        return username, clean_name or (f"@{username}" if username else "")

    async def _resolve_threads_user(self, username_or_url: str):
        clean_input = (username_or_url or "").strip()
        username = self._normalize_threads_username(clean_input)
        if username and not any(seg in clean_input for seg in ("/post/", "/share/", "/t/")):
            return username, f"@{username}"
        if await self._run_blocking(self._breaker_is_open, "threads"):
            return (username, f"@{username}") if username else (None, None)

        candidate_urls = []
        if not username and ("threads." in clean_input or "://" in clean_input):
            base_url = clean_input if "://" in clean_input else f"https://{clean_input}"
            candidate_urls.append(base_url)
            if "threads.com" in base_url:
                candidate_urls.append(base_url.replace("threads.com", "threads.net"))
            elif "threads.net" in base_url:
                candidate_urls.append(base_url.replace("threads.net", "threads.com"))
        elif username:
            candidate_urls.extend([
                f"https://www.threads.net/@{username}",
                f"https://www.threads.com/@{username}",
            ])

        if not candidate_urls:
            return None, None

        for target_url in candidate_urls:
            for headers in (self._threads_headers(True), self._threads_headers(False)):
                html_text, final_url = await self._aiohttp_threads_get(target_url, headers)
                if html_text:
                    u, name = self._extract_threads_meta(html_text, final_url, username)
                    if u:
                        return u, name
                html_text, final_url = await asyncio.to_thread(
                    self._sync_threads_cffi_get, target_url, headers, "chrome"
                )
                if html_text:
                    u, name = self._extract_threads_meta(html_text, final_url, username)
                    if u:
                        return u, name

        if username:
            return username, f"@{username}"
        return None, None

    def _parse_threads_html_posts(self, html_text: str, default_user: str = "") -> list:
        if not html_text:
            return []
        matches = re.findall(r'<script type="application/json"[^>]*data-sjs[^>]*>(.*?)</script>', html_text, re.DOTALL)
        all_posts = []
        seen_ids = set()

        def _find_posts(obj):
            found = []
            if isinstance(obj, dict):
                if "post" in obj and isinstance(obj["post"], dict) and ("pk" in obj["post"] or "code" in obj["post"]):
                    found.append(obj["post"])
                for v in obj.values():
                    found.extend(_find_posts(v))
            elif isinstance(obj, list):
                for it in obj:
                    found.extend(_find_posts(it))
            return found

        for m in matches:
            if "thread_items" not in m and '"post"' not in m:
                continue
            try:
                data = json.loads(m)
                for p in _find_posts(data):
                    code = p.get("code")
                    if not code:
                        continue
                    item_id = f"threads_{code}"
                    if item_id in seen_ids:
                        continue
                    seen_ids.add(item_id)

                    cap = p.get("caption", {})
                    txt = cap.get("text", "") if isinstance(cap, dict) else str(cap or "")
                    taken_at = int(p.get("taken_at") or 0)
                    user_obj = p.get("user", {}) if isinstance(p.get("user"), dict) else {}
                    author = user_obj.get("username") or default_user or "threads_user"
                    avatar = user_obj.get("profile_pic_url")

                    media_list = []
                    carousel = p.get("carousel_media") or []
                    if isinstance(carousel, list) and carousel:
                        for cm in carousel:
                            if not isinstance(cm, dict):
                                continue
                            vids = cm.get("video_versions") or []
                            imgs = (cm.get("image_versions2") or {}).get("candidates") or []
                            thumb_u = imgs[0].get("url") if imgs else None
                            vid_u = vids[0].get("url") if vids else None
                            if thumb_u or vid_u:
                                media_list.append({
                                    "url": thumb_u or vid_u,
                                    "video_url": vid_u,
                                    "is_video": bool(vid_u)
                                })

                    imgs = (p.get("image_versions2") or {}).get("candidates") or []
                    vids = p.get("video_versions") or []
                    media_url = imgs[0].get("url") if imgs else (media_list[0].get("url") if media_list else None)
                    video_url = vids[0].get("url") if vids else None

                    likes = int(p.get("like_count") or 0)
                    text_app_info = p.get("text_post_app_info") or {}
                    replies = int(text_app_info.get("direct_reply_count") or p.get("reply_count") or 0)

                    target_user = default_user or author
                    all_posts.append({
                        "video_id": item_id,
                        "code": code,
                        "url": f"https://www.threads.net/@{author}/post/{code}",
                        "creator": author,
                        "username": target_user,
                        "avatar_url": avatar,
                        "description": txt,
                        "title": f"Threads Baru dari @{author}",
                        "timestamp": taken_at,
                        "thumbnail": media_url or avatar,
                        "media_url": media_url,
                        "media_list": media_list,
                        "video_url": video_url,
                        "likes_str": f"{likes:,}" if likes else "0",
                        "replies_str": f"{replies:,}" if replies else "0",
                        "platform": "threads",
                        "is_live": False,
                        "is_story": False
                    })
            except Exception:
                pass

        if default_user and all_posts:
            authored = [it for it in all_posts if str(it.get("creator", "")).lower() == default_user.lower()]
            if authored:
                all_posts = authored

        all_posts.sort(key=lambda x: x.get("timestamp") or 0, reverse=True)
        return all_posts

    def _extract_threads_og_post(self, html_text: str, page_url: str, default_user: str = "") -> Optional[dict]:
        if not html_text:
            return None
        desc = self._extract_meta_tag(html_text, "og:description") or self._extract_meta_tag(html_text, "description")
        if not desc:
            return None
        lower_desc = desc.lower()
        if "create an account or log in" in lower_desc or ("followers" in lower_desc and "threads" in lower_desc and "•" in desc):
            return None

        og_url = self._extract_meta_tag(html_text, "og:url") or page_url
        og_image = self._extract_meta_tag(html_text, "og:image")
        username, display_name = self._extract_threads_meta(html_text, og_url, default_user)
        if not username:
            return None

        code_m = re.search(r"/(?:post|t)/([A-Za-z0-9_-]+)", og_url)
        if code_m:
            code = code_m.group(1)
        else:
            import hashlib
            code = hashlib.md5(f"{username}:{desc[:120]}".encode("utf-8")).hexdigest()[:10]

        media_url = og_image if og_image and "threads" not in og_image.lower().split("/")[-1] else None
        return {
            "video_id": f"threads_{code}",
            "code": code,
            "url": og_url if "/post/" in og_url else f"https://www.threads.net/@{username}",
            "creator": display_name or username,
            "username": username,
            "avatar_url": og_image if not media_url else None,
            "description": desc,
            "title": f"Threads Baru dari @{username}",
            "timestamp": 0,
            "thumbnail": og_image,
            "media_url": media_url,
            "media_list": [],
            "likes_str": "0",
            "replies_str": "0",
            "platform": "threads",
            "is_live": False,
            "is_story": False,
        }

    async def _fetch_threads_with_strategy(self, candidate_urls: list, default_user: str = "", full_fallback: bool = True) -> tuple:
        if full_fallback:
            strategies = [
                ("cffi", "chrome", self._threads_headers(True)),
                ("cffi", "chrome", self._threads_headers(False)),
                ("cffi", "safari15_5", self._threads_headers(False)),
                ("aiohttp", None, self._threads_headers(True)),
                ("aiohttp", None, self._threads_headers(False)),
            ]
            urls_to_try = candidate_urls
        else:
            strategies = [
                ("cffi", "chrome", self._threads_headers(True)),
                ("cffi", "chrome", self._threads_headers(False)),
                ("aiohttp", None, self._threads_headers(True)),
            ]
            urls_to_try = candidate_urls
        best_html = ""
        best_url = candidate_urls[0] if candidate_urls else ""

        for mode, imp, headers in strategies:
            for target_url in urls_to_try:
                if self._breaker_is_open("threads"):
                    return [], best_html, best_url
                if mode == "cffi":
                    html_text, final_url = await run_in_cog_pool(
                        self, self._sync_threads_cffi_get, target_url, headers, imp
                    )
                else:
                    html_text, final_url = await self._aiohttp_threads_get(target_url, headers)

                if html_text and len(html_text) > len(best_html):
                    best_html = html_text
                    best_url = final_url

                posts = await run_in_cog_pool(self, self._parse_threads_html_posts, html_text, default_user)
                if posts:
                    return posts, html_text, final_url

        return [], best_html, best_url

    async def _fetch_single_threads_post(self, post_url: str) -> Optional[dict]:
        clean = (post_url or "").strip()
        if not clean:
            return None
        base_url = clean if "://" in clean else f"https://{clean}"
        code_m = re.search(r"/(?:post|share|t)/([A-Za-z0-9_-]+)", base_url)
        code = code_m.group(1) if code_m else ""
        cache_key = f"threads:{code}" if code else ""
        if cache_key:
            cached = await self._run_blocking(self._meta_cache_get, cache_key)
            if cached:
                return cached
            if await self._run_blocking(self._meta_negative_until, cache_key):
                return None
        if await self._run_blocking(self._breaker_is_open, "threads"):
            return None
        default_user = self._normalize_threads_username(base_url)
        html_text, final_url = await self._aiohttp_threads_get(base_url, self._threads_headers(True))
        post = None
        if html_text:
            posts = await run_in_cog_pool(self, self._parse_threads_html_posts, html_text, default_user)
            if posts:
                post = next((p for p in posts if p.get("code") == code), posts[0])
            else:
                post = await run_in_cog_pool(self, self._extract_threads_og_post, html_text, final_url, default_user)
        if post and cache_key:
            await self._run_blocking(self._meta_cache_put, cache_key, post)
        elif cache_key:
            await self._run_blocking(self._meta_negative_put, cache_key, 45)
        return post

    async def _fetch_threads_content(self, username: str) -> list:
        clean_user = self._normalize_threads_username(username)
        if not clean_user or await self._run_blocking(self._breaker_is_open, "threads"):
            return []
        # Satu request ringan per siklus; deteksi rutin oleh fetcher GitHub.
        url = f"https://www.threads.net/@{clean_user}"
        html_text, final_url = await run_in_cog_pool(
            self, self._sync_threads_cffi_get, url, self._threads_headers(True), "chrome")
        if not html_text:
            return []
        posts = await run_in_cog_pool(self, self._parse_threads_html_posts, html_text, clean_user)
        if posts:
            return posts
        og_post = await run_in_cog_pool(self, self._extract_threads_og_post, html_text, final_url, clean_user)
        return [og_post] if og_post else []

    @commands.hybrid_group(name="threads", aliases=["th"], description="Manajemen pemantauan Threads")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def threads_group(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await self.threads_setup(ctx)

    @threads_group.command(name="setup", description="Dashboard All-in-One konfigurasi pemantauan Threads")
    @app_commands.describe(target="Username Threads yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def threads_setup(self, ctx: commands.Context, target: Optional[str] = None):
        found = None
        if target:
            clean = self._normalize_threads_username(target).lower()
            for t in self.config.get("targets", []):
                if t.get("platform") == "threads" and (t.get("identifier", "").lower() == clean or clean in t.get("display_name", "").lower() or t.get("id") == clean):
                    found = t
                    break
            if not found:
                return await ctx.send(f"Akun Threads `{target}` tidak ditemukan.", ephemeral=True)

        view = ThreadsStudioView(self, ctx.guild, ctx.author, initial_target=found)
        await ctx.send(embed=view.build_embed(), view=view, ephemeral=True)

    @threads_group.command(name="studio", description="Buka panel All-in-One Studio Threads")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def threads_studio(self, ctx: commands.Context, target: Optional[str] = None):
        await self.threads_setup(ctx, target)

    @threads_group.command(name="add", description="Tambah akun Threads untuk dipantau")
    @app_commands.describe(username="Username Threads atau link profil", target_channel="Kanal Discord untuk notifikasi (opsional)")
    @commands.is_owner()
    async def threads_add(self, ctx: commands.Context, username: str, target_channel: Optional[discord.TextChannel] = None):
        channel_to_use = target_channel or ctx.channel
        username_clean, display_name = await self._resolve_threads_user(username)
        if not username_clean:
            return await ctx.send(f"Akun Threads `{username}` tidak valid atau tidak ditemukan.", ephemeral=True)

        for t in self.config.get("targets", []):
            if t.get("platform") == "threads" and t.get("identifier").lower() == username_clean.lower():
                t["target_channel_id"] = channel_to_use.id
                t["target_guild_id"] = ctx.guild.id if ctx.guild else None
                t["display_name"] = display_name or f"@{username_clean}"
                self._save_config()
                return await ctx.send(f"Akun Threads **@{username_clean}** sudah terdaftar, target diperbarui ke {channel_to_use.mention}.", ephemeral=True)

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "threads",
            "identifier": username_clean,
            "display_name": display_name or f"@{username_clean}",
            "target_guild_id": ctx.guild.id if ctx.guild else None,
            "target_channel_id": channel_to_use.id,
            "content": "@everyone {ai_hype}",
            "custom_template": "@everyone {ai_hype}",
            "card_title": "[{judul}]({url})",
            "card_desc": "{deskripsi}",
            "button_label": None,
            "use_card": True,
            "enabled": True,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }

        self.config.setdefault("targets", []).append(new_target)
        self._save_config()

        try:
            existing_posts = await self._fetch_threads_content(username_clean)
            for p in existing_posts:
                self._record_posted_id(p["video_id"], sync_notif=False)
        except Exception:
            pass

        await ctx.send(f"Berhasil menambahkan akun Threads **@{username_clean}** ke pemantauan di {channel_to_use.mention}.", ephemeral=True)

    @threads_group.command(name="remove", description="Hapus akun Threads dari pemantauan")
    @app_commands.describe(username="Username Threads yang ingin dihapus")
    @commands.is_owner()
    async def threads_remove(self, ctx: commands.Context, username: str):
        clean_user = self._normalize_threads_username(username).lower()
        targets = self.config.get("targets", [])
        before_count = len(targets)
        self.config["targets"] = [
            t for t in targets
            if not (t.get("platform") == "threads" and (t.get("identifier").lower() == clean_user or clean_user in t.get("display_name", "").lower()))
        ]
        if len(self.config["targets"]) < before_count:
            self._save_config()
            return await ctx.send(f"Akun Threads `@{clean_user}` berhasil dihapus dari pemantauan.", ephemeral=True)
        await ctx.send(f"Akun Threads `@{clean_user}` tidak ditemukan dalam pemantauan.", ephemeral=True)

    @threads_group.command(name="config", description="Buka panel konfigurasi untuk akun Threads")
    @app_commands.describe(target="Username Threads yang ingin diatur (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def threads_config(self, ctx: commands.Context, target: Optional[str] = None):
        await self.threads_setup(ctx, target)

    @threads_group.command(name="clearcache", description="Bersihkan cache riwayat postingan Threads")
    @app_commands.describe(target="Username Threads yang ingin dibersihkan cachenya (opsional)")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def threads_clearcache(self, ctx: commands.Context, target: Optional[str] = None):
        await ctx.defer(ephemeral=True)
        count = await self._clear_target_cache("threads", target)
        if target:
            await ctx.send(f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk Threads target `{target}`!", ephemeral=True)
        else:
            await ctx.send(f"🧹 Berhasil membersihkan seluruh cache Threads (**{count}** postingan)!", ephemeral=True)

    @threads_group.command(name="list", description="Daftar akun Threads yang dipantau")
    @commands.is_owner()
    async def threads_list(self, ctx: commands.Context):
        targets = [t for t in self.config.get("targets", []) if t.get("platform") == "threads"]
        if not targets:
            return await ctx.send("Belum ada akun Threads yang dipantau.", ephemeral=True)

        lines = ["**Daftar Pemantauan Threads:**"]
        for idx, t in enumerate(targets, 1):
            status = "AKTIF" if t.get("enabled", True) else "NONAKTIF"
            ch = f"<#{t.get('target_channel_id')}>"
            lines.append(f"{idx}. **@{t.get('identifier')}** - {ch} [{status}]")
        await ctx.send("\n".join(lines), ephemeral=True)

    @threads_group.command(name="test", description="Kirim uji coba notifikasi untuk postingan Threads")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def threads_test(self, ctx: commands.Context, url: str, channel: Optional[discord.TextChannel] = None):
        target_channel = channel or getattr(ctx, "channel", None)
        if hasattr(ctx, "defer"):
            await ctx.defer(ephemeral=True)
        elif hasattr(ctx, "response"):
            await ctx.response.defer(ephemeral=True)

        async def _respond(msg: str = None, embed: discord.Embed = None):
            if hasattr(ctx, "followup"):
                await ctx.followup.send(content=msg, embed=embed, ephemeral=True)
            elif hasattr(ctx, "send"):
                await ctx.send(content=msg, embed=embed, ephemeral=True)

        direct_post = None
        if any(seg in url for seg in ("/post/", "/share/", "/t/")):
            direct_post = await self._fetch_single_threads_post(url)

        username, display_name = await self._resolve_threads_user(url)
        if not username and direct_post:
            username = direct_post.get("username") or direct_post.get("creator")
            display_name = direct_post.get("creator") or username
        if not username:
            return await _respond(msg="❌ URL atau akun Threads tidak valid atau gagal ditemukan.")
        if not direct_post and any(seg in url for seg in ("/post/", "/share/", "/t/")) and await self._run_blocking(self._breaker_is_open, "threads"):
            rem = await self._run_blocking(self._breaker_remaining, "threads")
            until = time.time() + rem
            return await _respond(msg=f"⏸️ Threads sedang jeda rate-limit sampai {self._jeda_until_text(until)}. Coba lagi setelah itu.")

        if direct_post:
            test_item = dict(direct_post)
        else:
            posts = await self._fetch_threads_content(username)
            if not posts:
                test_item = {
                    "video_id": f"threads_test_{int(datetime.now(timezone.utc).timestamp())}",
                    "code": "test123",
                    "url": url if url.startswith("http") else f"https://www.threads.net/@{username}",
                    "creator": display_name or f"@{username}",
                    "username": username,
                    "avatar_url": None,
                    "description": "Ini adalah pengujian kartu notifikasi Threads dari RTM Bot.",
                    "title": f"Threads Baru dari @{username}",
                    "timestamp": int(datetime.now(timezone.utc).timestamp()),
                    "thumbnail": None,
                    "media_url": None,
                    "likes_str": "128",
                    "replies_str": "16",
                    "platform": "threads",
                    "is_live": False,
                    "is_story": False
                }
            else:
                chosen = None
                if "/post/" in url or "/share/" in url:
                    for p in posts:
                        if p.get("code") and p["code"] in url:
                            chosen = p
                            break
                test_item = dict(chosen or posts[0])

        test_item["force_test"] = True
        existing = next((t for t in self.config.get("targets", []) if t.get("platform") == "threads" and t.get("identifier").lower() == username.lower()), None)
        dummy_target = {
            "platform": "threads",
            "identifier": username,
            "display_name": existing.get("display_name", display_name or f"@{username}") if existing else (display_name or f"@{username}"),
            "target_channel_id": target_channel.id if target_channel else None,
            "content": existing.get("content", "@everyone {ai_hype}") if existing else "@everyone {ai_hype}",
            "custom_template": existing.get("custom_template") if existing else None,
            "card_title": existing.get("card_title") if existing else None,
            "card_desc": existing.get("card_desc") if existing else None,
            "button_label": existing.get("button_label") if existing else None,
            "use_card": existing.get("use_card", True) if existing else True,
        }

        sent = await self._send_content_card(dummy_target, test_item)
        embed = discord.Embed(
            title="🧵 Preview Pengujian Notifikasi Threads",
            description="Pengujian notifikasi berhasil diproses dengan detail konten di bawah ini:",
            color=0x111111
        )
        embed.add_field(name="👤 Akun", value=f"**@{username}**", inline=True)
        if target_channel:
            embed.add_field(name="📢 Kanal Target", value=target_channel.mention, inline=True)
        embed.add_field(name="⚡ Status Pengiriman", value="✅ Berhasil dikirim" if sent else "⚠️ Gagal mengirim", inline=False)
        await _respond(embed=embed)

    @threads_group.command(name="check", description="Proses antrean Threads dari fetcher sekarang")
    @commands.is_owner()
    async def threads_check(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        found_any = await self._process_social_queue("threads")
        await ctx.send(f"Antrean Threads diproses. Diterbitkan: {found_any} konten baru. Deteksi berjalan lewat fetcher GitHub tiap 5 menit, bukan polling Railway.", ephemeral=True)

    @commands.command(name="threadsadd", aliases=["addthreads", "thadd"])
    @commands.is_owner()
    async def cmd_threads_add(self, ctx: commands.Context, username: str, target_channel: Optional[discord.TextChannel] = None):
        await self.threads_add(ctx, username, target_channel)

    @commands.command(name="threadsremove", aliases=["rmthreads", "thremove"])
    @commands.is_owner()
    async def cmd_threads_remove(self, ctx: commands.Context, username: str):
        await self.threads_remove(ctx, username)

    @commands.command(name="threadsconfig", aliases=["thconfig", "thstudio"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def cmd_threads_config(self, ctx: commands.Context, target: Optional[str] = None):
        await self.threads_setup(ctx, target)
