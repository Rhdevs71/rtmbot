from .common import *
from .views import *


def extract_ig_username_from_og(og_title: str, og_desc: str) -> str:
    """Username asli dari og:title/og:description; kosong bila tidak ketemu (tanpa nama palsu)."""
    clean_title = html_lib.unescape(og_title or "")
    clean_desc = html_lib.unescape(og_desc or "")
    for text in (clean_title, clean_desc):
        m = re.search(r"\(@([A-Za-z0-9_.-]+)\)", text)
        if m:
            return m.group(1).lower()
    for text in (clean_desc, clean_title):
        m = re.search(r"-\s*([A-Za-z0-9_.-]+)\s+on\s+(?:Instagram|January|February|March|April|May|June|July|August|September|October|November|December)", text)
        if m:
            return m.group(1).lower()
        m = re.search(r"^([A-Za-z0-9_.-]+)\s+on Instagram", text)
        if m:
            return m.group(1).lower()
        m = re.search(r"@([A-Za-z0-9_.-]+)", text)
        if m and m.group(1).lower() not in ("instagram",):
            return m.group(1).lower()
    return ""


def clean_ig_caption(og_title: str, og_desc: str, username: str) -> str:
    desc = html_lib.unescape(og_desc or "").strip()
    # Format umum: "1,234 likes, 56 comments - user on January 1, 2026: \"caption\"."
    m = re.search(r':\s*"(.*)"\s*\.?\s*$', desc, re.DOTALL)
    if m and m.group(1).strip():
        return m.group(1).strip()
    if desc and "likes" not in desc[:40] and "comments" not in desc[:60]:
        return desc
    title = html_lib.unescape(og_title or "").strip()
    title = re.sub(r"\s*\(@[A-Za-z0-9_.-]+\)\s*[•·|-].*$", "", title).strip()
    if username and title.lower() in (username.lower(), f"@{username.lower()}"):
        return ""
    return title

class SocialCheckerContentMixin:
    async def _generate_ai_hype(self, creator: str, title: str, platform: str, is_live: bool = False, is_story: bool = False, is_reel: bool = False, is_short: bool = False, is_community: bool = False, is_premiere: bool = False, image_bytes: Optional[bytes] = None, description: Optional[str] = None, is_members_only: bool = False) -> str:
        if not API_KEYS:
            return self._fallback_hype(creator, platform, is_live, is_story, is_reel, is_short, is_community, is_premiere, is_members_only)

        if platform == "tiktok":
            tipe_konten = "Live Streaming TikTok" if is_live else "Video TikTok"
        elif platform == "instagram":
            tipe_konten = "Story Instagram" if is_story else ("Reels Instagram" if is_reel else "Postingan Foto/Video Instagram")
        elif platform == "threads":
            tipe_konten = "Postingan Threads"
        elif is_community:
            tipe_konten = "Post Komunitas YouTube"
        else:
            if is_premiere:
                tipe_konten = "Premiere YouTube"
            elif is_live:
                tipe_konten = "Live Streaming YouTube (Khusus Membership)" if is_members_only else "Live Streaming YouTube"
            elif is_short:
                tipe_konten = "YouTube Shorts"
            else:
                tipe_konten = "Video Baru YouTube (Khusus Membership)" if is_members_only else "Video Baru YouTube"

        info_lines = []
        if creator:
            info_lines.append(f"- Channel/Kreator: {creator}")
        if title:
            info_lines.append(f"- Judul/Topik: {title}")
        if description and description != title:
            info_lines.append(f"- Teks Deskripsi/Caption: {description[:300]}")

        context_str = "\n".join(info_lines) if info_lines else "Belum ada detail khusus."

        bot_name = self.bot.user.display_name if self.bot.user else "asisten server"
        prompt = f"""Kamu adalah {bot_name}, bot Discord server ini.
Tugas kamu membuat 1 kalimat notifikasi/sapaan santai dan asik buat warga server tentang {tipe_konten} yang baru rilis/dimulai.

Informasi konten:
{context_str}

Panduan gaya & aturan mutlak:
1. Hubungkan sapaan kamu secara alami dengan isi kontennya di atas. Jika ada foto/meme/teks pada gambar yang dilampirkan, BACA dan cermati teks meme, tweet, suasana, atau objek utama pada gambar tersebut agar sapaan kamu sangat relevan dan nyambung dengan apa yang terlihat di gambar!
2. Gunakan bahasa obrolan Discord/tongkrongan Indonesia yang asik, santai, dan luwes.
3. Sesuaikan dengan situasinya:
   - Kalau postingan meme/relate/santai, sapa warga server dengan santai dan ajak bahas isi gambarnya.
   - Kalau postingan Threads atau Post Komunitas YouTube, ajak warga server membaca pengumuman atau nimbrung topik yang sedang dibahas kreator.
   - Kalau story Instagram, ingatkan warga server untuk intip story sebelum hilang dalam 24 jam.
   - Kalau YouTube Shorts, ajak warga server nonton video pendek seru ini.
   - Kalau live streaming, ajak warga server langsung merapat ke live chat.
   - Kalau premiere YouTube, ajak warga server untuk standby dan pantau jadwal tayangnya sebelum mulai.
4. Singkat, padat (cukup 1-2 kalimat). Jangan pakai hashtag dan jangan tulis URL link di dalam teks karena link sudah disediakan di tombol.
5. PENTING: DILARANG KERAS menyertakan kalimat pembuka/basa-basi apapun seperti "Siap!", "Berikut adalah...", "Ini dia pengumumannya:", "Tentu!", atau tanda kutip pembuka/penutup.
6. DILARANG KERAS menulis `@everyone`, `@here`, mention role, atau tag `@` apapun di dalam teks (mention diatur oleh template pengguna, bukan olehmu).
7. LANGSUNG tulis isi kalimat notifikasinya dari kata pertama tanpa kata pengantar atau judul sama sekali.

Tulis LANGSUNG teks pengumumannya sekarang:"""

        contents = []
        if image_bytes:
            contents.append({"mime_type": "image/jpeg", "data": image_bytes})
        contents.append(prompt)

        models_to_try = ['gemini-2.5-flash', 'gemini-3-flash-preview', 'gemini-2.5-flash-lite']

        for model_name in models_to_try:
            attempts = max(1, len(API_KEYS))
            for _ in range(attempts):
                try:
                    model = genai.GenerativeModel(model_name)
                    response = await asyncio.wait_for(model.generate_content_async(contents), timeout=30.0)
                    if response and response.text:
                        cleaned = clean_ai_hype_text(response.text)
                        if cleaned:
                            return cleaned
                except asyncio.TimeoutError:
                    return self._fallback_hype(creator, platform, is_live, is_story, is_reel, is_short, is_community)
                except Exception as exc:
                    if is_invalid_api_key_error(exc):
                        if rotate_api_key(mark_invalid=True):
                            continue
                        break
                    if isinstance(exc, google_exceptions.ResourceExhausted) or is_rate_limit_error(exc):
                        if rotate_api_key():
                            await asyncio.sleep(1)
                            continue
                        break
                    break

        return self._fallback_hype(creator, platform, is_live, is_story, is_reel, is_short, is_community, is_premiere, is_members_only)

    def _fallback_hype(self, creator: str, platform: str, is_live: bool, is_story: bool = False, is_reel: bool = False, is_short: bool = False, is_community: bool = False, is_premiere: bool = False, is_members_only: bool = False) -> str:
        if platform == "tiktok":
            if is_live:
                return f"**{creator}** sedang live streaming di TikTok sekarang! Yuk tonton keseruannya!"
            return f"Video TikTok terbaru dari **{creator}** sudah tayang!"
        elif platform == "instagram":
            if is_story:
                return f"**{creator}** baru saja membagikan Instagram Story baru! Yuk intip sebelum 24 jam!"
            if is_reel:
                return f"Reel terbaru dari **{creator}** sudah rilis di Instagram! Tonton sekarang yuk!"
            return f"Postingan terbaru dari **{creator}** sudah tayang di Instagram!"
        elif platform == "threads":
            return f"**{creator}** baru saja membuat postingan baru di Threads! Yuk cek dan ikut nimbrung!"
        if is_community:
            return f"**{creator}** baru saja mengunggah Post Komunitas baru di YouTube! Yuk cek infonya sekarang!"
        if is_premiere:
            return f"Premiere video baru dari **{creator}** sudah dijadwalkan! Yuk standby dan pantau jadwalnya!"
        if is_live:
            if is_members_only:
                return f"**{creator}** sedang live streaming **Khusus Membership** sekarang! Untuk member, yuk langsung merapat!"
            return f"**{creator}** sedang melangsungkan live streaming sekarang!"
        if is_short:
            return f"YouTube Shorts terbaru dari **{creator}** sudah tayang! Tonton keseruannya yuk!"
        return f"Video terbaru dari **{creator}** sudah rilis!"

    async def _generate_premiere_live_alert(self, creator: str, title: str, image_bytes: Optional[bytes] = None, description: Optional[str] = None) -> str:
        fallback_text = f"Live premiere dari **{creator}** sudah dimulai nih! Buruan merapat sekarang!"
        if not API_KEYS:
            return fallback_text

        info_lines = []
        if creator:
            info_lines.append(f"- Channel/Kreator: {creator}")
        if title:
            info_lines.append(f"- Judul Video Premiere: {title}")
        if description and description != title:
            info_lines.append(f"- Deskripsi: {description[:300]}")

        context_str = "\n".join(info_lines) if info_lines else "Belum ada detail khusus."
        bot_name = self.bot.user.display_name if self.bot.user else "asisten server"

        prompt = f"""Kamu adalah {bot_name}, bot Discord server ini.
Tugas kamu membuat 1 kalimat seruan/panggilan langsung buat warga server memberitahukan bahwa TAYANGAN LIVE PREMIERE YouTube ini SUDAH RESMI DIMULAI / SEDANG TAYANG SEKARANG!

Informasi konten:
{context_str}

Panduan gaya & aturan mutlak:
1. Jika ada gambar thumbnail yang dilampirkan, cermati isi gambar/suasana thumbnail agar kalimat ajakan kamu sangat relevan dan nyambung dengan apa yang terlihat.
2. Gunakan bahasa obrolan Discord/tongkrongan Indonesia yang asik, santai, dan energik.
3. Suruh warga server untuk langsung merapat atau join nonton sekarang juga mumpung premiere baru saja dimulai.
4. DILARANG KERAS menyertakan link URL apapun di dalam teks.
5. DILARANG KERAS menulis `@everyone`, `@here`, mention role, atau tag `@` apapun di dalam teks.
6. DILARANG KERAS menyertakan kata pembuka/basa-basi apapun seperti "Siap!", "Berikut adalah...", atau tanda kutip pembuka/penutup.
7. LANGSUNG tulis isi kalimat seruannya dari kata pertama (cukup 1-2 kalimat).

Tulis LANGSUNG kalimatnya sekarang:"""

        contents = []
        if image_bytes:
            contents.append({"mime_type": "image/jpeg", "data": image_bytes})
        contents.append(prompt)

        models_to_try = ['gemini-2.5-flash', 'gemini-3-flash-preview', 'gemini-2.5-flash-lite']

        for model_name in models_to_try:
            attempts = max(1, len(API_KEYS))
            for _ in range(attempts):
                try:
                    model = genai.GenerativeModel(model_name)
                    response = await asyncio.wait_for(model.generate_content_async(contents), timeout=60.0)
                    if response and response.text:
                        cleaned = clean_ai_hype_text(response.text)
                        if cleaned:
                            return cleaned
                except asyncio.TimeoutError:
                    return fallback_text
                except Exception as exc:
                    if is_invalid_api_key_error(exc):
                        if rotate_api_key(mark_invalid=True):
                            continue
                        break
                    if isinstance(exc, google_exceptions.ResourceExhausted) or is_rate_limit_error(exc):
                        if rotate_api_key():
                            await asyncio.sleep(1)
                            continue
                        break
                    break

        return fallback_text

    async def _fetch_single_tiktok_metadata(self, url: str) -> dict:
        meta = None
        canonical_url = url.strip()
        if "vt.tiktok.com" in canonical_url or "vm.tiktok.com" in canonical_url or "/t/" in canonical_url:
            try:
                dl_headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
                async with aiohttp.ClientSession(headers=dl_headers) as s:
                    async with s.get(canonical_url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=8)) as r:
                        canonical_url = str(r.url)
            except Exception:
                canonical_url = url

        class _SilentYDLLogger:
            def debug(self, msg):
                pass
            def info(self, msg):
                pass
            def warning(self, msg):
                pass
            def error(self, msg):
                pass

        ydl_opts = {
            "extract_flat": True,
            "quiet": True,
            "no_warnings": True,
            "socket_timeout": 10,
            "logger": _SilentYDLLogger(),
        }
        try:
            import yt_dlp
            from yt_dlp.networking.impersonate import ImpersonateTarget
            ydl_opts["impersonate"] = ImpersonateTarget.from_str("chrome")
        except Exception:
            pass

        try:
            import yt_dlp
            data = await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(canonical_url, download=False))
            if data and data.get("id"):
                meta = {
                    "video_id": str(data.get("id")),
                    "title": clean_hyperlink_title(data.get("title")) or "TikTok Video",
                    "creator": data.get("uploader") or data.get("creator") or "TikTok Creator",
                    "url": data.get("webpage_url") or canonical_url,
                    "thumbnail": data.get("thumbnail"),
                    "description": data.get("title") or "",
                    "is_live": False,
                }
        except Exception:
            pass

        if not meta or not meta.get("thumbnail"):
            try:
                clean_url = urllib.parse.quote(canonical_url, safe="")
                tikwm_headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Referer": "https://www.tiktok.com/"
                }
                async with aiohttp.ClientSession(headers=tikwm_headers) as session:
                    async with session.get(f"https://www.tikwm.com/api/?url={clean_url}", timeout=aiohttp.ClientTimeout(total=10)) as resp:
                        if resp.status == 200:
                            res_json = await resp.json()
                            if res_json.get("code") == 0 and res_json.get("data"):
                                d = res_json["data"]
                                meta = {
                                    "video_id": str(d.get("id") or (meta.get("video_id") if meta else "")),
                                    "title": d.get("title") or (meta.get("title") if meta else "TikTok Video"),
                                    "creator": d.get("author", {}).get("unique_id") or d.get("author", {}).get("nickname") or (meta.get("creator") if meta else "TikTok Creator"),
                                    "url": canonical_url,
                                    "thumbnail": d.get("cover") or d.get("origin_cover") or (meta.get("thumbnail") if meta else None),
                                    "description": d.get("title") or "",
                                    "is_live": False,
                                }
            except Exception:
                pass

        return meta

    async def _fetch_single_instagram_metadata(self, url: str) -> dict:
        canonical_url = url.strip()
        m_code = re.search(r'instagram\.com\/(?:p|reel|reels|tv)\/([A-Za-z0-9_-]+)', canonical_url)
        if not m_code:
            return None
        shortcode = m_code.group(1)
        cache_key = f"ig:{shortcode}"
        cached = await self._run_blocking(self._meta_cache_get, cache_key)
        if isinstance(cached, dict):
            has_media = bool(cached.get("video_url") or cached.get("media_list") or cached.get("thumbnail"))
            raw_creator = html_lib.unescape(str(cached.get("creator") or "")).strip()
            raw_desc = html_lib.unescape(str(cached.get("description") or "")).strip()
            raw_title = html_lib.unescape(str(cached.get("title") or "")).strip()
            if has_media:
                if raw_creator in ("Instagram Creator", "Creator"):
                    raw_creator = extract_ig_username_from_og("", raw_desc)
                cleaned_desc = clean_ig_caption(raw_title, raw_desc, raw_creator) if ("likes" in raw_desc[:40] or "&quot;" in raw_desc or "&#" in raw_desc) else raw_desc
                cached["creator"] = raw_creator
                cached["description"] = cleaned_desc
                cached["title"] = clean_hyperlink_title(cleaned_desc or raw_title) or cached.get("title", "")
                return cached
        if await self._run_blocking(self._meta_negative_until, cache_key):
            return None
        meta = None
        saw_429 = False
        instaloader_open = await self._run_blocking(self._breaker_is_open, "instaloader")
        if not instaloader_open:
            try:
                import instaloader
                def _get_instaloader_post(sc: str):
                    L = instaloader.Instaloader(quiet=True)
                    p = instaloader.Post.from_shortcode(L.context, sc)
                    return {
                        "video_id": f"ig_{sc}",
                        "shortcode": sc,
                        "title": clean_hyperlink_title(p.caption) or (f"Reels Baru @{p.owner_username}" if p.is_video else f"Postingan Baru @{p.owner_username}"),
                        "creator": p.owner_username,
                        "url": f"https://www.instagram.com/reel/{sc}/" if p.is_video else f"https://www.instagram.com/p/{sc}/",
                        "thumbnail": p.url,
                        "video_url": p.video_url if p.is_video else None,
                        "description": p.caption or "",
                        "timestamp": int(p.date_utc.timestamp()) if getattr(p, "date_utc", None) else 0,
                        "is_live": False,
                        "is_story": False,
                        "is_reel": p.is_video,
                    }
                meta = await asyncio.wait_for(self._run_blocking(_get_instaloader_post, shortcode), timeout=15.0)
                if meta:
                    await self._run_blocking(self._record_lane_success, "instaloader")
            except Exception as e:
                if "429" in str(e) or "TooMany" in type(e).__name__ or "too many" in str(e).lower():
                    saw_429 = True
                    await self._run_blocking(self._record_lane_429, "instaloader")
                    if hasattr(self, "_record_ig_429"):
                        self._record_ig_429(shortcode)
                meta = None

        og_open = await self._run_blocking(self._breaker_is_open, "og")
        if (not meta or not meta.get("thumbnail")) and not og_open:
            try:
                from curl_cffi import requests as cffi_requests
                def _get_html_meta(target_url: str):
                    sess = cffi_requests.Session(impersonate="chrome")
                    try:
                        r = sess.get(target_url, timeout=10)
                    finally:
                        sess.close()
                    if r.status_code == 429:
                        return {"_status": 429}
                    if r.status_code != 200:
                        return None
                    og_title = extract_meta_content(r.text, "og:title")
                    og_desc = extract_meta_content(r.text, "og:description", "description")
                    og_image = extract_meta_content(r.text, "og:image")
                    og_video = extract_meta_content(r.text, "og:video:secure_url", "og:video")
                    username = extract_ig_username_from_og(og_title, og_desc)
                    caption = clean_ig_caption(og_title, og_desc, username)
                    has_real_caption = bool(caption and caption.strip().lower() not in ("instagram", "login • instagram"))
                    if not (og_image or og_video or username or has_real_caption):
                        return None
                    is_reel = "/reel" in target_url or bool(og_video)
                    fallback_title = f"Reels Baru @{username}" if (is_reel and username) else ("Reels Baru" if is_reel else (f"Postingan Baru @{username}" if username else "Postingan Baru"))
                    return {
                        "video_id": f"ig_{shortcode}",
                        "shortcode": shortcode,
                        "title": clean_hyperlink_title(caption if has_real_caption else "") or fallback_title,
                        "creator": username,
                        "url": target_url,
                        "thumbnail": og_image or None,
                        "video_url": og_video or None,
                        "description": caption if has_real_caption else "",
                        "timestamp": 0,
                        "is_live": False,
                        "is_story": False,
                        "is_reel": is_reel,
                    }
                og_meta = await self._run_blocking(_get_html_meta, canonical_url)
                if isinstance(og_meta, dict) and og_meta.get("_status") == 429:
                    saw_429 = True
                    await self._run_blocking(self._record_lane_429, "og")
                    if hasattr(self, "_record_ig_429"):
                        self._record_ig_429(shortcode)
                elif og_meta:
                    await self._run_blocking(self._record_lane_success, "og")
                    meta = {**(meta or {}), **{k: v for k, v in og_meta.items() if v not in (None, "", 0)}}
            except Exception:
                pass

        # Fallback lapis berikutnya (embed_page / yt-dlp) bila instaloader & og gagal total
        if (not meta or not meta.get("video_id")) and hasattr(self, "_enrich_instagram_media"):
            try:
                is_reel_guess = "/reel" in canonical_url
                probe_seed = {
                    "video_id": f"ig_{shortcode}",
                    "shortcode": shortcode,
                    "url": canonical_url,
                    "is_reel": is_reel_guess,
                    "_from_queue": True,  # lewati ulang instaloader/og yg baru saja gagal
                }
                enriched = await self._enrich_instagram_media(probe_seed)
                if isinstance(enriched, dict) and (enriched.get("video_url") or enriched.get("media_list") or enriched.get("thumbnail")):
                    e_creator = html_lib.unescape(str(enriched.get("creator") or "")).strip()
                    e_desc = html_lib.unescape(str(enriched.get("description") or "")).strip()
                    e_is_reel = bool(enriched.get("is_reel") or is_reel_guess)
                    e_fallback_title = f"Reels Baru @{e_creator}" if (e_is_reel and e_creator) else ("Reels Baru" if e_is_reel else (f"Postingan Baru @{e_creator}" if e_creator else "Postingan Baru"))
                    meta = {
                        "video_id": f"ig_{shortcode}",
                        "shortcode": shortcode,
                        "title": clean_hyperlink_title(e_desc) or e_fallback_title,
                        "creator": e_creator,
                        "url": canonical_url,
                        "thumbnail": enriched.get("thumbnail"),
                        "video_url": enriched.get("video_url"),
                        "media_list": enriched.get("media_list") or [],
                        "description": e_desc,
                        "timestamp": int(enriched.get("timestamp") or 0),
                        "is_live": False,
                        "is_story": False,
                        "is_reel": e_is_reel,
                    }
            except Exception:
                pass

        if meta and meta.get("video_id"):
            await self._run_blocking(self._meta_cache_put, cache_key, meta)
            return meta
        neg_minutes = 45 if (saw_429 or instaloader_open or og_open) else 5
        await self._run_blocking(self._meta_negative_put, cache_key, neg_minutes)
        return None
