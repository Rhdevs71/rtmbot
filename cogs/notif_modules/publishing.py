import html as html_lib
import time
from .common import *
from .common import _extract_instagram_info, _extract_instagram_timestamp, _extract_tiktok_info, _extract_tiktok_timestamp, _extract_youtube_info, _get_youtube_video_id, is_same_wib_day
from .views import *

_LEGACY_IG_TITLES = {"[Instagram Post]({url})", "Instagram Post", ""}
_LEGACY_IG_DESCS = {"Ada postingan atau Reels baru di Instagram!\n\n{url}", "Ada postingan atau Reels baru di Instagram!", ""}


def _strip_outer_markdown_bold(text: str) -> str:
    s = html_lib.unescape(str(text or "")).strip()
    while len(s) >= 4 and s.startswith("**") and s.endswith("**") and "**" not in s[2:-2]:
        s = s[2:-2].strip()
    if len(s) >= 4 and s.startswith("**") and s.endswith("**") and s.count("**") == 2:
        s = s[2:-2].strip()
    return s


def _is_instagram_reel_context(link_for_send: str, source_text: str = "", raw_title: str = "", raw_desc: str = "") -> bool:
    low_url = (link_for_send or "").lower()
    if any(tok in low_url for tok in ("/reel/", "/reels/", "/tv/")):
        return True
    combined = f"{source_text or ''} {raw_title or ''} {raw_desc or ''}".lower()
    if re.search(r"\b(new reel|posted a reel|shared a reel|reel baru)\b", combined):
        return True
    return False


def _normalize_instagram_notif_meta(
    link_type: str,
    link_for_send: str,
    raw_title: Optional[str],
    raw_desc: Optional[str],
    raw_channel: Optional[str],
    source_text: str = "",
) -> tuple[str, str, str, bool]:
    """Rapikan judul kartu, caption, dan status Reel/Post untuk notifikasi Instagram."""
    is_reel = (link_type == "instagram") and _is_instagram_reel_context(link_for_send, source_text, raw_title or "", raw_desc or "")
    creator = html_lib.unescape(str(raw_channel or "")).strip()
    if creator in ("Instagram Creator", "Creator", "Instagram"):
        creator = ""

    clean_t = _strip_outer_markdown_bold(raw_title or "")
    clean_d = _strip_outer_markdown_bold(raw_desc or "")

    caption = clean_d
    if not caption or caption in _LEGACY_IG_DESCS:
        if clean_t and clean_t.lower() not in ("instagram post", "instagram reel", "instagram live"):
            caption = clean_t
        else:
            caption = ""

    if creator:
        is_handle = creator.startswith("@") or "." in creator or "_" in creator or creator == creator.lower()
        creator_disp = creator if (creator.startswith("@") or " " in creator or not is_handle) else f"@{creator}"
    else:
        creator_disp = ""

    if link_type == "instagram_live":
        card_headline = f"Live Streaming {creator_disp}".strip() if creator_disp else "Instagram Live"
    elif is_reel:
        card_headline = f"Reels Baru {creator_disp}".strip() if creator_disp else "Reels Instagram"
    else:
        card_headline = f"Postingan Baru {creator_disp}".strip() if creator_disp else "Postingan Instagram"

    return card_headline, caption, creator, is_reel


def _collect_ig_creator_candidates(message, link_for_send: str, ig_creator: str = "") -> list[str]:
    """Kumpulkan kandidat username/nama kreator IG dari pesan NotifyMe tanpa request eksternal."""
    candidates: list[str] = []
    seen: set[str] = set()
    reserved = {"p", "reel", "reels", "tv", "stories", "explore", "accounts", "about", "direct", "s"}

    def _add(val: Optional[str]):
        s = html_lib.unescape(str(val or "")).strip().lstrip("@")
        if s and s.lower() not in seen and s.lower() not in reserved:
            seen.add(s.lower())
            candidates.append(s)

    _add(ig_creator)
    texts = [link_for_send or "", getattr(message, "content", "") or ""]
    for emb in getattr(message, "embeds", None) or []:
        author = getattr(emb, "author", None)
        if author:
            _add(getattr(author, "name", None))
            a_url = getattr(author, "url", None)
            if a_url:
                texts.append(a_url)
        for attr in ("url", "title", "description"):
            val = getattr(emb, attr, None)
            if val:
                texts.append(val)
        footer = getattr(emb, "footer", None)
        if footer and getattr(footer, "text", None):
            texts.append(footer.text)

    for txt in texts:
        for m in re.finditer(r"instagram\.com/([A-Za-z0-9_.]{2,30})(?:/|\b)", str(txt), re.IGNORECASE):
            _add(m.group(1))
    return candidates


def _match_cache_id(target_id: str, id_list: list) -> bool:
    if not target_id or not id_list:
        return False
    if target_id in id_list:
        return True
    clean = target_id
    prefixes = ("yt_", "tk_", "ig_", "story_", "ig_live_")
    matched_pfx = None
    for pfx in ("ig_live_", "story_", "yt_", "tk_", "ig_"):
        if target_id.startswith(pfx):
            clean = target_id[len(pfx):]
            matched_pfx = pfx
            break
    if clean in id_list:
        return True
    if matched_pfx in ("ig_", "ig_live_", "story_"):
        check_prefixes = ("ig_", "ig_live_", "story_")
    elif matched_pfx == "yt_":
        check_prefixes = ("yt_",)
    elif matched_pfx == "tk_":
        check_prefixes = ("tk_",)
    else:
        check_prefixes = prefixes
    for pfx in check_prefixes:
        if f"{pfx}{clean}" in id_list:
            return True
    return False


class RadarPublishingMixin:
    async def _generate_jarkasih_hype(self, link_type, channel_name=None, video_title=None, video_desc=None, is_members_only=False, is_ig_reel=False):
        tipe_konten_map = {
            "live": "Live Streaming YouTube (Khusus Membership)" if is_members_only else "Live Streaming YouTube",
            "upload": "Video Baru YouTube (Khusus Membership)" if is_members_only else "Video Baru YouTube",
            "premier": "Premiere YouTube",
            "shorts": "YouTube Shorts",
            "tiktok": "Video TikTok",
            "tiktok_live": "Live Streaming TikTok",
            "instagram": "Reel Instagram" if is_ig_reel else "Postingan Foto/Carousel Instagram",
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
1. Hubungkan sapaan kamu secara alami dengan judul atau topik kontennya di atas. Jangan buat pujian kosong yang tidak nyambung dengan isi kontennya.
2. Gunakan bahasa obrolan Discord/tongkrongan Indonesia yang asik, santai, dan luwes.
3. Sesuaikan dengan situasinya:
   - Kalau Postingan Foto/Carousel Instagram (BUKAN Reel/video), ajak warga server melihat foto/postingan terbaru tersebut; DILARANG menyebutnya sebagai "Reel" atau mengajak "nonton video".
   - Kalau Reel Instagram, Video YouTube, atau TikTok, ajak warga server menonton.
   - Kalau live streaming, ajak warga server langsung merapat ke live chat.
   - Kalau premiere, ajak warga server untuk standby dan pantau jadwal tayangnya sebelum mulai.
   - Kalau YouTube Shorts, ajak warga server nonton video pendek seru ini.
4. Singkat, padat (cukup 1-2 kalimat). Jangan pakai hashtag dan jangan tulis URL link di dalam teks karena link sudah disediakan di tombol.
5. PENTING: DILARANG KERAS menyertakan kalimat pembuka/basa-basi apapun seperti "Siap!", "Berikut adalah...", "Ini dia pengumumannya:", "Tentu!", atau tanda kutip pembuka/penutup.
6. LANGSUNG tulis isi kalimat notifikasinya dari kata pertama tanpa kata pengantar atau judul sama sekali.

Tulis LANGSUNG teks pengumumannya sekarang:"""

        if link_type == "instagram":
            if channel_name:
                fallback_text = (
                    f"**{channel_name}** baru aja rilis Reel Instagram terbaru! Yuk tonton sekarang!"
                    if is_ig_reel
                    else f"**{channel_name}** baru aja unggah postingan Instagram terbaru! Yuk langsung cek sekarang!"
                )
            else:
                fallback_text = (
                    "Ada Reel Instagram terbaru nih! Yuk tonton sekarang!"
                    if is_ig_reel
                    else "Ada postingan Instagram terbaru nih! Yuk langsung cek sekarang!"
                )
        elif link_type == "instagram_live":
            fallback_text = f"**{channel_name}** sedang live streaming di Instagram sekarang! Yuk merapat!" if channel_name else "Ada Live Streaming Instagram baru nih! Yuk langsung merapat!"
        elif channel_name and video_title:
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

    def _get_processing_ids(self) -> set:
        if not hasattr(self, "_processing_ids") or self._processing_ids is None:
            self._processing_ids = set()
        return self._processing_ids

    def _get_pending_live_watches(self) -> dict:
        if not hasattr(self, "_pending_live_watches") or self._pending_live_watches is None:
            self._pending_live_watches = {}
        return self._pending_live_watches

    async def _reply_skip_reason(self, message, reply_text: str, log_reason: str):
        ch_id = getattr(getattr(message, "channel", None), "id", None)
        is_bot = getattr(getattr(message, "author", None), "bot", False)
        print(f"[Notif] {log_reason} (ch={ch_id}, bot={is_bot})")
        try:
            await message.reply(reply_text)
        except Exception as err:
            print(f"[Notif] Gagal membalas pesan di ch={ch_id}: {err}")

    def _is_live_uid_announced(self, unique_id: str) -> bool:
        if not unique_id or not str(unique_id).startswith("yt_"):
            return False
        announced = self.config.get("live_announced_yt_ids", [])
        return _match_cache_id(unique_id, announced)

    def _can_escalate_to_live(self, message, url: str, unique_id: str) -> bool:
        if not unique_id or not str(unique_id).startswith("yt_"):
            return False
        if self._is_live_uid_announced(unique_id):
            return False
        return self._has_explicit_live_marker(message, url)

    def _should_bypass_ig_cache(self, unique_id: Optional[str]) -> bool:
        if not unique_id or not str(unique_id).startswith(("ig_", "ig_live_")):
            return False
        social_cog = self.bot.get_cog("SocialChecker")
        if social_cog and hasattr(social_cog, "is_ig_notifyme_cache_enabled"):
            return not social_cog.is_ig_notifyme_cache_enabled()
        return False

    def _is_uid_cached(self, unique_id: str) -> bool:
        if not unique_id:
            return False
        recent_ids = self.config.get("recent_video_ids", [])
        if _match_cache_id(unique_id, recent_ids):
            return True
        if str(unique_id).startswith(("ig_", "ig_live_")):
            return False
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
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return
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
                print(f"[Notif] Skip duplikat concurrent {pre_uid} (ch={message.channel.id})")
                return
            if not self._should_bypass_ig_cache(pre_uid) and self._is_uid_cached(pre_uid) and not self._can_escalate_to_live(message, pre_url, pre_uid):
                await self._reply_skip_reason(
                    message,
                    "⚠️ Tautan ini sudah pernah dikirim sebelumnya dan ada dalam cache. Tidak akan dikirim ulang untuk menghindari duplikasi.",
                    f"Skip cached {pre_uid}",
                )
                return
            processing_ids.add(pre_uid)
            reserved_ids.append(pre_uid)

        try:
            await self._process_notif_message(message, paths_to_send, pre_url, pre_uid, processing_ids, reserved_ids)
        finally:
            for rid in reserved_ids:
                processing_ids.discard(rid)

    def _extract_source_embed_meta(self, message) -> tuple:
        source_embed = message.embeds[0] if getattr(message, "embeds", None) else None
        youtube_title = None
        youtube_description = None
        youtube_thumbnail = None
        youtube_channel = None
        if source_embed:
            if source_embed.title:
                youtube_title = source_embed.title
            if source_embed.description:
                youtube_description = source_embed.description
            elif getattr(source_embed, "fields", None):
                field_parts = [f.value for f in source_embed.fields if getattr(f, "value", None)]
                if field_parts:
                    youtube_description = "\n".join(field_parts)
            if source_embed.image and source_embed.image.url:
                youtube_thumbnail = source_embed.image.url
            elif source_embed.thumbnail and source_embed.thumbnail.url:
                youtube_thumbnail = source_embed.thumbnail.url
            if source_embed.author and source_embed.author.name:
                youtube_channel = source_embed.author.name
        return youtube_title, youtube_description, youtube_thumbnail, youtube_channel

    async def _process_notif_message(self, message, paths_to_send, pre_url, pre_uid, processing_ids, reserved_ids):
        explicit_live = self._has_explicit_live_marker(message, pre_url)
        link_type, link_for_send = await self._get_link_from_url(message)
        if not link_type:
            print(f"[Notif] Abaikan URL non-target (ch={message.channel.id}): {pre_url}")
            return

        unique_id = self._get_unique_video_id(link_for_send)

        if unique_id and unique_id != pre_uid:
            if unique_id in processing_ids:
                print(f"[Notif] Skip duplikat concurrent {unique_id} (ch={message.channel.id})")
                return
            if not self._should_bypass_ig_cache(unique_id) and self._is_uid_cached(unique_id) and not self._can_escalate_to_live(message, link_for_send, unique_id):
                await self._reply_skip_reason(
                    message,
                    "⚠️ Tautan ini sudah pernah dikirim sebelumnya dan ada dalam cache. Tidak akan dikirim ulang untuk menghindari duplikasi.",
                    f"Skip cached {unique_id}",
                )
                return
            processing_ids.add(unique_id)
            reserved_ids.append(unique_id)

        if unique_id and not self._should_bypass_ig_cache(unique_id) and self._is_uid_cached(unique_id):
            if link_type != "live" or not self._can_escalate_to_live(message, link_for_send, unique_id):
                await self._reply_skip_reason(
                    message,
                    "⚠️ Tautan ini sudah pernah dikirim sebelumnya dan ada dalam cache. Tidak akan dikirim ulang untuk menghindari duplikasi.",
                    f"Skip cached non-live {unique_id}",
                )
                return
            vid_esc = _get_youtube_video_id(link_for_send)
            if vid_esc:
                yt_esc_status = await self._fetch_youtube_publish_status(vid_esc, force_refresh=True)
                if yt_esc_status.get("has_live_ended"):
                    await self._reply_skip_reason(
                        message,
                        "⚠️ Siaran live untuk tautan ini sudah berakhir dan ada dalam cache.",
                        f"Skip ended live escalation {unique_id}",
                    )
                    return

        pending_watches = self._get_pending_live_watches()

        if link_type == "scheduled_live":
            if await self._should_skip_outdated_content(message, link_type, link_for_send, unique_id):
                return
            vid = _get_youtube_video_id(link_for_send)
            if unique_id and vid and unique_id not in pending_watches:
                emb_t, emb_d, emb_th, emb_c = self._extract_source_embed_meta(message)
                pending_watches[unique_id] = {
                    "vid": vid,
                    "unique_id": unique_id,
                    "link_for_send": link_for_send,
                    "paths_to_send": list(paths_to_send),
                    "expires_at": time.monotonic() + 3600.0,
                    "fallback_title": emb_t,
                    "fallback_desc": emb_d,
                    "fallback_thumb": emb_th,
                    "fallback_channel": emb_c,
                    "source_text": getattr(message, "content", "") or "",
                }
                print(f"[Notif] Memantau jadwal live {vid} maksimal 1 jam (tidak masuk cache dulu).")
            return

        if not (link_type == "live" and explicit_live):
            if await self._should_skip_outdated_content(message, link_type, link_for_send, unique_id):
                return

        if unique_id and unique_id in pending_watches:
            pending_watches.pop(unique_id, None)

        youtube_title, youtube_description, youtube_thumbnail, youtube_channel = self._extract_source_embed_meta(message)

        if link_type in ["live", "upload", "premier", "shorts"]:
            if not youtube_title or not youtube_thumbnail:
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
                ig_t, ig_d, ig_th, ig_u, ig_c = await asyncio.to_thread(_extract_instagram_info, link_for_send)
                if not youtube_title and ig_t:
                    youtube_title = ig_t
                if not youtube_description and ig_d:
                    youtube_description = ig_d
                if not youtube_thumbnail and ig_th:
                    youtube_thumbnail = ig_th
                if not youtube_channel and ig_c:
                    youtube_channel = ig_c

        yt_vid = _get_youtube_video_id(link_for_send) if link_type in ["live", "upload", "premier", "shorts"] else None
        yt_probe = getattr(self, "_yt_probe_cache", {}).get(yt_vid) if yt_vid else None
        is_members_hint = bool(yt_probe.get("is_members_only")) if isinstance(yt_probe, dict) else False
        source_text = getattr(message, "content", "") or ""
        bypass_ig_cache = self._should_bypass_ig_cache(unique_id)

        remaining_paths = list(paths_to_send)
        social_sent_count = 0
        bridge_already_posted = False
        if link_type in ["instagram", "instagram_live"]:
            social_cog = self.bot.get_cog("SocialChecker")
            if social_cog and hasattr(social_cog, "ingest_external_instagram_post"):
                ig_head, ig_cap, ig_cr, ig_reel = _normalize_instagram_notif_meta(
                    link_type, link_for_send, youtube_title, youtube_description, youtube_channel, source_text
                )
                candidates = _collect_ig_creator_candidates(message, link_for_send, ig_cr)
                sc_match = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", link_for_send, re.IGNORECASE)
                shortcode = sc_match.group(1) if sc_match else ""
                ig_payload = {
                    "video_id": unique_id or (f"ig_{shortcode}" if shortcode else link_for_send),
                    "shortcode": shortcode,
                    "url": link_for_send,
                    "title": ig_head,
                    "description": ig_cap or ig_head,
                    "thumbnail": youtube_thumbnail,
                    "creator": ig_cr,
                    "is_reel": ig_reel,
                    "is_live": (link_type == "instagram_live"),
                    "is_story": False,
                }
                try:
                    bridge_res = await social_cog.ingest_external_instagram_post(
                        ig_payload,
                        candidate_names=candidates,
                        use_cache=not bypass_ig_cache,
                    )
                    if bridge_res.get("matched"):
                        bridge_already_posted = bool(bridge_res.get("already_posted"))
                        social_sent_count = int(bridge_res.get("sent_count") or 0)
                        handled_chs = set(bridge_res.get("handled_channels") or set())
                        if handled_chs:
                            remaining_paths = [p for p in paths_to_send if p.get("target_id") not in handled_chs]
                except Exception as bridge_err:
                    print(f"[Notif] Gagal meneruskan IG ke SocialChecker: {bridge_err}")

        sent_any = False
        if remaining_paths:
            sent_any = await self._dispatch_notif_to_paths(
                paths_to_send=remaining_paths,
                link_type=link_type,
                link_for_send=link_for_send,
                unique_id=unique_id,
                youtube_title=youtube_title,
                youtube_description=youtube_description,
                youtube_thumbnail=youtube_thumbnail,
                youtube_channel=youtube_channel,
                source_text=source_text,
                is_members_only_hint=is_members_hint,
            )

        if unique_id and not bypass_ig_cache and (sent_any or social_sent_count > 0 or (bridge_already_posted and not remaining_paths)):
            await self._commit_uid_to_caches(unique_id, link_type=link_type)

    async def _dispatch_notif_to_paths(
        self,
        paths_to_send: list,
        link_type: str,
        link_for_send: str,
        unique_id: Optional[str],
        youtube_title: Optional[str],
        youtube_description: Optional[str],
        youtube_thumbnail: Optional[str],
        youtube_channel: Optional[str],
        source_text: str = "",
        is_members_only_hint: bool = False,
    ) -> bool:
        video_url = link_for_send
        clean_title = youtube_title if youtube_title else None
        if youtube_title:
            date_patterns = [
                r'\d{4}-\d{2}-\d{2}',
                r'\d{2}:\d{2}',
                r'\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4}'
            ]
            for pattern in date_patterns:
                clean_title = re.sub(pattern, '', clean_title).strip()

        desc_lower = f"{youtube_description or ''} {source_text}".lower()
        is_members_only = is_members_only_hint or (
            "membership" in desc_lower
            or "members-only" in desc_lower
            or "members only" in desc_lower
            or "/join" in desc_lower
        )

        is_ig_reel = False
        ig_card_headline = None
        ig_caption = youtube_description or ""
        ig_creator = youtube_channel or ""
        if link_type in ["instagram", "instagram_live"]:
            ig_card_headline, ig_caption, ig_creator, is_ig_reel = _normalize_instagram_notif_meta(
                link_type, link_for_send, youtube_title, youtube_description, youtube_channel, source_text
            )
            ai_hype_text = await self._generate_jarkasih_hype(
                link_type,
                channel_name=ig_creator or youtube_channel,
                video_title=ig_card_headline,
                video_desc=ig_caption or clean_title,
                is_members_only=False,
                is_ig_reel=is_ig_reel,
            )
        else:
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
            if not config_msg:
                print(f"[Notif] Skip path target={target_channel_id}: config_msg kosong untuk {link_type}")
                continue

            try:
                target_channel = self.bot.get_channel(target_channel_id)
                if not target_channel:
                    try:
                        target_channel = await self.bot.fetch_channel(target_channel_id)
                    except Exception as fetch_err:
                        print(f"[Notif] Gagal fetch target_channel={target_channel_id}: {fetch_err}")
                        target_channel = None
                if not target_channel:
                    print(f"[Notif] Skip path: target_channel={target_channel_id} tidak ditemukan/akses ditolak")
                    continue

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
                    tipe_str = ig_card_headline or ("Instagram Live" if link_type == "instagram_live" else ("Reels Instagram" if is_ig_reel else "Postingan Instagram"))
                    clean_title = re.sub(r'[\[\]]', '', tipe_str)
                    try:
                        clean_title = emoji.replace_emoji(clean_title, replace='')
                    except Exception:
                        pass
                    clean_title = " ".join(clean_title.split()) or tipe_str

                    if not final_content:
                        final_content = "{ai_hype}"
                    if "{ai_hype}" in final_content:
                        final_content = final_content.replace("{ai_hype}", ai_hype_text)

                    if final_content:
                        final_content = final_content.replace("{judul}", clean_title)
                        if self._is_valid_url(link_for_send):
                            final_content = final_content.replace("{url}", link_for_send)

                    fallback_channel = ig_creator if ig_creator else "Akun Instagram"
                    is_legacy_title = (final_embed_title or "").strip() in _LEGACY_IG_TITLES
                    if final_embed_title and not is_legacy_title:
                        final_embed_title = final_embed_title.replace("{judul}", clean_title).replace("$judul", clean_title)
                        final_embed_title = final_embed_title.replace("{channel}", fallback_channel).replace("$channel", fallback_channel)
                        final_embed_title = final_embed_title.replace("{url}", video_url if self._is_valid_url(video_url) else "").replace("$url", video_url if self._is_valid_url(video_url) else "")
                        final_embed_title = final_embed_title.replace("{ai_hype}", ai_hype_text).replace("$ai_hype", ai_hype_text)
                    else:
                        final_embed_title = f"[{clean_title}]({link_for_send})" if self._is_valid_url(link_for_send) else clean_title

                    fallback_desc = ig_caption or ""
                    desc_sub = fallback_desc[:1900] + ('...' if len(fallback_desc) > 1900 else '')
                    is_legacy_desc = (final_embed_description or "").strip() in _LEGACY_IG_DESCS
                    if final_embed_description and not is_legacy_desc:
                        final_embed_description = final_embed_description.replace("{deskripsi}", desc_sub).replace("$deskripsi", desc_sub)
                        final_embed_description = final_embed_description.replace("{judul}", clean_title).replace("$judul", clean_title)
                        final_embed_description = final_embed_description.replace("{channel}", fallback_channel).replace("$channel", fallback_channel)
                        final_embed_description = final_embed_description.replace("{url}", video_url if self._is_valid_url(video_url) else "").replace("$url", video_url if self._is_valid_url(video_url) else "")
                    else:
                        final_embed_description = desc_sub or (f"Postingan terbaru dari **{ig_creator}**." if ig_creator else link_for_send)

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
                    elif link_type == "instagram_live":
                        default_btn_label = "Tonton IG Live"
                    elif "instagram" in link_type:
                        default_btn_label = "Tonton Reel di Instagram" if is_ig_reel else "Lihat di Instagram"
                    else:
                        default_btn_label = "Tonton Shorts" if link_type == "shorts" else ("Tonton di YouTube" if link_type in ["live", "upload", "premier"] else "Tonton Konten")
                    cfg_btn = config_msg.get('button_label')
                    if "instagram" in link_type and link_type != "instagram_live" and cfg_btn in (None, "", "Buka Instagram", "Lihat di Instagram"):
                        actual_button_label = default_btn_label
                    else:
                        actual_button_label = cfg_btn or default_btn_label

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
                            from cogs.social_checker_modules.publisher import _read_aiohttp_limited, _validate_or_convert_preview_image
                            async with aiohttp.ClientSession(timeout=timeout, headers=dl_headers) as session:
                                async with session.get(youtube_thumbnail) as img_resp:
                                    if img_resp.status == 200:
                                        raw_b = await _read_aiohttp_limited(img_resp, 8 * 1024 * 1024)
                                        img_bytes = _validate_or_convert_preview_image(raw_b) if raw_b else None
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
                            await self._log_notification_dispatch(target_channel, link_type, clean_title or youtube_title or link_for_send, link_for_send, unique_id)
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
                        await self._log_notification_dispatch(target_channel, link_type, clean_title or youtube_title or link_for_send, link_for_send, unique_id)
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
                    await self._log_notification_dispatch(target_channel, link_type, clean_title or youtube_title or link_for_send, link_for_send, unique_id)
                    sent_any = True

            except Exception as e:
                import traceback
                print(f"[NOTIF ERROR] {e}")
                traceback.print_exc()

        return sent_any

    @tasks.loop(seconds=30)
    async def live_watch_task(self):
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        if hasattr(self.bot, "leader_manager") and self.bot.leader_manager and not self.bot.leader_manager.is_leader:
            return
        pending = self._get_pending_live_watches()
        if not pending:
            return

        now_m = time.monotonic()
        processing_ids = self._get_processing_ids()

        for uid, entry in list(pending.items()):
            vid = entry.get("vid")
            if self._is_uid_cached(uid):
                pending.pop(uid, None)
                print(f"[Notif] Hentikan pantauan jadwal live {vid}: sudah diproses/masuk cache.")
                continue
            if now_m >= entry.get("expires_at", 0):
                pending.pop(uid, None)
                print(f"[Notif] Timeout 1 jam jadwal live {vid}: belum mulai live, batal diproses & tidak masuk cache.")
                continue
            if uid in processing_ids:
                continue

            yt_status = await self._fetch_youtube_publish_status(vid, force_refresh=True)
            if not yt_status.get("fetched"):
                continue
            if yt_status.get("has_live_ended"):
                pending.pop(uid, None)
                print(f"[Notif] Jadwal live {vid} berakhir sebelum live terdeteksi, dibatalkan tanpa cache.")
                continue
            if not yt_status.get("is_live_active"):
                continue

            processing_ids.add(uid)
            try:
                if self._is_uid_cached(uid) and self._is_live_uid_announced(uid):
                    pending.pop(uid, None)
                    continue
                pending.pop(uid, None)
                yt_t, yt_d, yt_th, yt_u, yt_c = await asyncio.to_thread(_extract_youtube_info, entry["link_for_send"])
                sent_any = await self._dispatch_notif_to_paths(
                    paths_to_send=entry.get("paths_to_send") or [],
                    link_type="live",
                    link_for_send=entry["link_for_send"],
                    unique_id=uid,
                    youtube_title=yt_t or entry.get("fallback_title"),
                    youtube_description=yt_d or entry.get("fallback_desc"),
                    youtube_thumbnail=yt_th or entry.get("fallback_thumb"),
                    youtube_channel=yt_c or entry.get("fallback_channel"),
                    source_text=entry.get("source_text", ""),
                    is_members_only_hint=bool(yt_status.get("is_members_only")),
                )
                if sent_any:
                    await self._commit_uid_to_caches(uid, link_type="live")
                    print(f"[Notif] Jadwal live {vid} mulai LIVE dalam <1 jam, notif dikirim & dikunci ke cache.")
            finally:
                processing_ids.discard(uid)

    @live_watch_task.before_loop
    async def before_live_watch_task(self):
        await self.bot.wait_until_ready()

    async def _commit_uid_to_caches(self, unique_id: str, link_type: Optional[str] = None):
        if "recent_video_ids" not in self.config:
            self.config["recent_video_ids"] = []
        config_dirty = False
        if not _match_cache_id(unique_id, self.config["recent_video_ids"]):
            self.config["recent_video_ids"].append(unique_id)
            if len(self.config["recent_video_ids"]) > 999:
                self.config["recent_video_ids"].pop(0)
            config_dirty = True
        if link_type == "live" and str(unique_id).startswith("yt_"):
            announced = self.config.setdefault("live_announced_yt_ids", [])
            if not _match_cache_id(unique_id, announced):
                announced.append(unique_id)
                if len(announced) > 500:
                    announced.pop(0)
                config_dirty = True
        if config_dirty:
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
                    social_cog._mark_posted_id_mem(clean_id, sync_notif=False)
                    await social_cog._flush_cache_async()
                elif hasattr(social_cog, "_record_posted_id"):
                    await asyncio.to_thread(social_cog._record_posted_id, clean_id, True, False)
            except Exception:
                pass

    async def _should_skip_outdated_content(self, message, link_type: str, link_for_send: str, unique_id: Optional[str]) -> bool:
        if link_type in ("instagram", "instagram_live") and self._should_bypass_ig_cache(unique_id):
            return False
        pub_ts = 0
        skip_reason = "Konten ini"
        if link_type in ["live", "upload", "premier", "shorts", "scheduled_live"]:
            vid = _get_youtube_video_id(link_for_send)
            if vid:
                yt_status = await self._fetch_youtube_publish_status(vid)
                if yt_status.get("is_live_active"):
                    return False
                pub_ts = yt_status.get("timestamp", 0)
        elif link_type == "tiktok":
            pub_ts = await asyncio.to_thread(_extract_tiktok_timestamp, link_for_send)
            skip_reason = "Video TikTok ini"
        elif link_type == "instagram":
            pub_ts = await asyncio.to_thread(_extract_instagram_timestamp, link_for_send)
            skip_reason = "Postingan Instagram ini"

        reset_at = self.config.get("cache_reset_at") or 0
        try:
            reset_at = float(reset_at)
        except (TypeError, ValueError):
            reset_at = 0.0
        social_cog = self.bot.get_cog("SocialChecker")
        if social_cog and hasattr(social_cog, "cache"):
            sc_reset = social_cog.cache.get("cache_reset_at") or 0
            if isinstance(sc_reset, (int, float)) and float(sc_reset) > reset_at:
                reset_at = float(sc_reset)

        bypass_ids = getattr(self, "_manual_reset_bypass_ids", set())
        is_manual_bypass = bool(unique_id and unique_id in bypass_ids)
        before_reset_cutoff = bool(
            not is_manual_bypass
            and reset_at > 0
            and pub_ts > 0
            and float(pub_ts) < (reset_at - 1800)
        )

        if pub_ts > 0 and (not is_same_wib_day(pub_ts) or before_reset_cutoff):
            if unique_id:
                await self._commit_uid_to_caches(unique_id)
            reason_msg = (
                f"⏭️ {skip_reason} dirilis lebih dari 30 menit sebelum reset cache, dilewati agar tidak terjadi spam konten lama."
                if before_reset_cutoff
                else f"⏭️ {skip_reason} dirilis bukan pada tanggal hari ini (WIB), dilewati agar tidak terjadi repost setelah reset cache."
            )
            await self._reply_skip_reason(
                message,
                reason_msg,
                f"Skip outdated {unique_id} (pub_ts={pub_ts}, before_reset_cutoff={before_reset_cutoff})",
            )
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
