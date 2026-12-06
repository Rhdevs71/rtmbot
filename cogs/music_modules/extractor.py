import asyncio
import html as html_lib
import logging
import os
import re
import shutil
import socket
import urllib.parse
from dataclasses import dataclass, field
from typing import Optional

import aiohttp

log = logging.getLogger("MusicExtractor")

_YT_URL_RE = re.compile(
    r"(?:https?:\/\/)?(?:www\.|m\.|music\.)?(?:youtube\.com\/(?:watch\?(?:.*&)?v=|shorts\/|live\/)|youtu\.be\/)([A-Za-z0-9_-]{11})"
)
_YT_PLAYLIST_URL_RE = re.compile(
    r"(?:https?:\/\/)?(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)\/[^\s]*[?&]list=([A-Za-z0-9_-]+)"
)
_SPOTIFY_URL_RE = re.compile(
    r"https?:\/\/open\.spotify\.com\/(?:intl-[a-z-]+\/)?(track|album|playlist)\/([A-Za-z0-9]+)"
)
_SOUNDCLOUD_URL_RE = re.compile(r"https?:\/\/(?:www\.|m\.|on\.)?soundcloud\.com\/\S+")


def _extract_yt_playlist_id(text: str) -> Optional[str]:
    match = _YT_PLAYLIST_URL_RE.search(text or "")
    if not match:
        return None
    list_id = match.group(1)
    if list_id.upper().startswith("RD") and _YT_URL_RE.search(text or ""):
        return None
    if list_id.upper() in {"WL", "LL"}:
        return None
    return list_id


class _QuietYDLLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


_EMOJI_PATTERN = re.compile(
    "["
    "\U00010000-\U0010ffff"
    "\u2600-\u27bf"
    "\u2300-\u23ff"
    "\u2b50-\u2b55"
    "\u200d"
    "\ufe0f"
    "]+",
    flags=re.UNICODE,
)


def strip_emojis(text: str) -> str:
    if not text:
        return ""
    try:
        import emoji
        cleaned = emoji.replace_emoji(str(text), replace="")
    except Exception:
        cleaned = _EMOJI_PATTERN.sub("", str(text))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or str(text).strip()


@dataclass
class TrackInfo:
    title: str
    webpage_url: str
    stream_url: str
    source_name: str
    duration: int = 0
    uploader: str = ""
    thumbnail: Optional[str] = None
    requester: str = ""
    requester_id: Optional[int] = None
    user_agent: Optional[str] = None
    headers: dict = field(default_factory=dict)
    pending_query: Optional[str] = None

    def __post_init__(self):
        if self.title:
            self.title = strip_emojis(self.title)


def _clean_search_title(raw_title: str) -> str:
    cleaned = re.sub(
        r"[\(\[]\s*(?:official\s*(?:music\s*)?video|lyric\s*video|lyrics|audio|hd|4k|mv|visualizer|explicit|live).*?[\)\]]",
        "",
        raw_title or "",
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|")
    return cleaned or (raw_title or "").strip()


def _extract_yt_video_id(text: str) -> Optional[str]:
    m = _YT_URL_RE.search(text or "")
    return m.group(1) if m else None


def _base_ydl_opts(player_clients: Optional[list] = None) -> dict:
    opts = {
        "format": "bestaudio[acodec=opus]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
        "noplaylist": True,
        "ignoreerrors": True,
        "socket_timeout": 10,
        "source_address": "0.0.0.0",
        "logger": _QuietYDLLogger(),
    }
    if shutil.which("node"):
        opts["js_runtimes"] = {"node": {}}
    if player_clients:
        opts["extractor_args"] = {"youtube": {"player_client": player_clients}}
    return opts


def _build_track_from_ydl_info(info: dict, source_name: str, fallback_url: str) -> Optional[TrackInfo]:
    if not info or not isinstance(info, dict):
        return None
    stream_url = info.get("url")
    if not stream_url and isinstance(info.get("requested_formats"), list) and info["requested_formats"]:
        stream_url = info["requested_formats"][-1].get("url")
    if not stream_url and isinstance(info.get("formats"), list):
        audio_formats = [
            f for f in info["formats"]
            if isinstance(f, dict) and f.get("url") and f.get("acodec") not in (None, "none")
        ]
        if audio_formats:
            only_audio = [f for f in audio_formats if f.get("vcodec") in (None, "none")]
            pool = only_audio or audio_formats
            pool.sort(key=lambda f: float(f.get("abr") or f.get("tbr") or 0), reverse=True)
            stream_url = pool[0].get("url")
    if not stream_url:
        return None

    headers = dict(info.get("http_headers") or {})
    ua = headers.get("User-Agent")
    return TrackInfo(
        title=str(info.get("title") or "Audio Stream"),
        webpage_url=str(info.get("webpage_url") or fallback_url),
        stream_url=str(stream_url),
        source_name=source_name,
        duration=int(info.get("duration") or 0),
        uploader=str(info.get("uploader") or info.get("channel") or ""),
        thumbnail=info.get("thumbnail"),
        user_agent=ua,
        headers=headers,
    )


def _sync_ytdlp_extract(target: str, source_name: str, player_clients: Optional[list] = None) -> Optional[TrackInfo]:
    try:
        import yt_dlp
        opts = _base_ydl_opts(player_clients)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False)
        if not info:
            return None
        if "entries" in info and isinstance(info["entries"], list):
            entries = [e for e in info["entries"] if isinstance(e, dict)]
            if not entries:
                return None
            if target.startswith("scsearch"):
                full_entries = [
                    e for e in entries
                    if int(e.get("duration") or 0) > 35 and "/preview/" not in str(e.get("url") or "")
                ]
                chosen = full_entries[0] if full_entries else entries[0]
            else:
                chosen = entries[0]
            return _build_track_from_ydl_info(chosen, source_name, target)
        return _build_track_from_ydl_info(info, source_name, target)
    except Exception as exc:
        log.debug("yt-dlp layer (%s) gagal untuk %s: %s", source_name, target, exc)
        return None


_PYTUBEFIX_CLIENT_UAS = {
    "ANDROID_VR": "Mozilla/5.0 (Linux; U; Android 10; en-US; Quest Build/QQ3A.200805.001) AppleWebKit/537.36 (KHTML, like Gecko) OculusBrowser/15.0.0.0.22.280145290 SamsungBrowser/4.0 Chrome/89.0.4389.90 Mobile VR Safari/537.36",
    "IOS": "com.google.ios.youtube/19.29.1 (iPhone16,2; U; CPU iOS 17_5_1 like Mac OS X; en_US)",
    "WEB": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
}


def _sync_pytubefix_extract(url_or_query: str, is_search: bool = False) -> Optional[TrackInfo]:
    try:
        from pytubefix import YouTube, Search
    except Exception:
        return None

    video_objs = []
    if is_search:
        try:
            search_res = Search(url_or_query)
            if search_res.videos:
                video_objs = search_res.videos[:2]
        except Exception as exc:
            log.debug("pytubefix Search gagal untuk '%s': %s", url_or_query, exc)
            return None
    else:
        for client_name in ("ANDROID_VR", "IOS", "WEB"):
            try:
                yt = YouTube(url_or_query, client=client_name)
                audio_stream = yt.streams.filter(only_audio=True).order_by("abr").desc().first()
                if audio_stream and audio_stream.url:
                    ua = _PYTUBEFIX_CLIENT_UAS.get(client_name, _PYTUBEFIX_CLIENT_UAS["WEB"])
                    hdrs = {
                        "User-Agent": ua,
                        "Origin": "https://www.youtube.com",
                        "Referer": "https://www.youtube.com/",
                    }
                    return TrackInfo(
                        title=str(yt.title or "YouTube Audio"),
                        webpage_url=str(yt.watch_url or url_or_query),
                        stream_url=str(audio_stream.url),
                        source_name=f"pytubefix-{client_name}",
                        duration=int(yt.length or 0),
                        uploader=str(yt.author or ""),
                        thumbnail=yt.thumbnail_url,
                        user_agent=ua,
                        headers=hdrs,
                    )
            except Exception as exc:
                log.debug("pytubefix client %s gagal: %s", client_name, exc)
        return None

    for yt_item in video_objs:
        for client_name in ("ANDROID_VR", "IOS", "WEB"):
            try:
                yt = YouTube(yt_item.watch_url, client=client_name)
                audio_stream = yt.streams.filter(only_audio=True).order_by("abr").desc().first()
                if audio_stream and audio_stream.url:
                    ua = _PYTUBEFIX_CLIENT_UAS.get(client_name, _PYTUBEFIX_CLIENT_UAS["WEB"])
                    hdrs = {
                        "User-Agent": ua,
                        "Origin": "https://www.youtube.com",
                        "Referer": "https://www.youtube.com/",
                    }
                    return TrackInfo(
                        title=str(yt.title or "YouTube Audio"),
                        webpage_url=str(yt.watch_url),
                        stream_url=str(audio_stream.url),
                        source_name=f"pytubefix-{client_name}",
                        duration=int(yt.length or 0),
                        uploader=str(yt.author or ""),
                        thumbnail=yt.thumbnail_url,
                        user_agent=ua,
                        headers=hdrs,
                    )
            except Exception:
                continue
    return None


def _make_ssl_context():
    try:
        import certifi
        import ssl
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


def _make_aiohttp_session(timeout_sec: int = 8, headers: Optional[dict] = None) -> aiohttp.ClientSession:
    ssl_ctx = _make_ssl_context()
    connector = aiohttp.TCPConnector(ssl=ssl_ctx) if ssl_ctx is not None else aiohttp.TCPConnector()
    return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout_sec), headers=headers, connector=connector)


def _sync_http_get_text(url: str, headers: dict, timeout_sec: int = 8) -> tuple[int, str]:
    try:
        import requests
        r = requests.get(url, headers=headers, timeout=timeout_sec)
        return r.status_code, r.text
    except Exception:
        return 0, ""


def _fetch_spotify_paginated(sp, kind: str, item_id: str, max_tracks: int) -> list[str]:
    if kind == "track":
        tr = sp.track(item_id)
        artists = " ".join(a["name"] for a in (tr or {}).get("artists", []) if isinstance(a, dict) and a.get("name"))
        q = f"{(tr or {}).get('name', '')} {artists}".strip()
        return [q] if q else []

    out: list[str] = []
    offset = 0
    if kind == "playlist":
        while len(out) < max_tracks:
            batch_limit = min(100, max_tracks - len(out))
            res = sp.playlist_items(item_id, limit=batch_limit, offset=offset)
            items = (res or {}).get("items") or []
            if not items:
                break
            for entry in items:
                tr = (entry or {}).get("track") or {}
                if tr.get("name"):
                    artists = " ".join(a["name"] for a in tr.get("artists", []) if isinstance(a, dict) and a.get("name"))
                    out.append(f"{tr['name']} {artists}".strip())
            if not (res or {}).get("next"):
                break
            offset += len(items)
        return out

    if kind == "album":
        while len(out) < max_tracks:
            batch_limit = min(50, max_tracks - len(out))
            res = sp.album_tracks(item_id, limit=batch_limit, offset=offset)
            items = (res or {}).get("items") or []
            if not items:
                break
            for tr in items:
                if tr and tr.get("name"):
                    artists = " ".join(a["name"] for a in tr.get("artists", []) if isinstance(a, dict) and a.get("name"))
                    out.append(f"{tr['name']} {artists}".strip())
            if not (res or {}).get("next"):
                break
            offset += len(items)
        return out

    return []


async def resolve_spotify_queries(url: str, max_tracks: int = 150) -> tuple[list[str], Optional[str]]:
    clean_url = url.strip().split("?")[0]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    sp_match = _SPOTIFY_URL_RE.search(clean_url)

    cid = os.getenv("SPOTIPY_CLIENT_ID")
    csec = os.getenv("SPOTIPY_CLIENT_SECRET")
    if cid and csec and sp_match:
        def _sync_spotipy() -> list[str]:
            try:
                import spotipy
                from spotipy.oauth2 import SpotifyClientCredentials
                sp = spotipy.Spotify(auth_manager=SpotifyClientCredentials(client_id=cid, client_secret=csec))
                kind, item_id = sp_match.group(1), sp_match.group(2)
                return _fetch_spotify_paginated(sp, kind, item_id, max_tracks)
            except Exception as exc:
                log.debug("Spotipy paginated fallback gagal: %s", exc)
                return []

        sp_tracks = await asyncio.to_thread(_sync_spotipy)
        if sp_tracks:
            return sp_tracks[:max_tracks], None

    embed_url = f"https://open.spotify.com/embed/{sp_match.group(1)}/{sp_match.group(2)}" if sp_match else None
    oembed = f"https://open.spotify.com/oembed?url={urllib.parse.quote(clean_url, safe='')}"
    not_found_hit = False

    async with _make_aiohttp_session(10, headers) as session:
        if embed_url:
            try:
                async with session.get(embed_url) as emp_resp:
                    if emp_resp.status == 200:
                        emp_html = await emp_resp.text()
                        next_m = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', emp_html, re.DOTALL)
                        if next_m:
                            import json
                            data = json.loads(next_m.group(1))
                            page_props = data.get("props", {}).get("pageProps", {})
                            if page_props.get("status") == 404:
                                not_found_hit = True
                            entity = page_props.get("state", {}).get("data", {}).get("entity", {})
                            track_list = entity.get("trackList") or []
                            if track_list:
                                results = []
                                for item in track_list[:max_tracks]:
                                    if not isinstance(item, dict):
                                        continue
                                    t_title = str(item.get("title") or "").strip()
                                    t_sub = str(item.get("subtitle") or "").strip()
                                    q_str = f"{t_title} {t_sub}".strip()
                                    if q_str:
                                        results.append(q_str)
                                if results:
                                    return results, None
                            name = str(entity.get("name") or entity.get("title") or "").strip()
                            artists = [str(a.get("name") or "").strip() for a in (entity.get("artists") or []) if isinstance(a, dict)]
                            artists_str = " ".join(a for a in artists if a)
                            if name and artists_str:
                                return [f"{name} {artists_str}".strip()], None
                            if name:
                                return [name], None
                    elif emp_resp.status in (403, 404):
                        not_found_hit = True
            except Exception as exc:
                log.debug("Spotify embed parse gagal: %s", exc)

        if sp_match and sp_match.group(1) in ("playlist", "album"):
            try:
                bot_headers = {"User-Agent": "Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)"}
                async with session.get(clean_url, headers=bot_headers) as ssr_resp:
                    if ssr_resp.status == 200:
                        ssr_html = await ssr_resp.text()
                        song_urls = re.findall(
                            r'<meta[^>]+(?:name|property)=["\']music:song["\'][^>]+content=["\'](https://open\.spotify\.com/track/[A-Za-z0-9]+)["\']',
                            ssr_html,
                            re.IGNORECASE,
                        )
                        if song_urls:
                            ssr_queries: list[str] = []
                            for track_url in song_urls[: min(max_tracks, 40)]:
                                t_oembed = f"https://open.spotify.com/oembed?url={urllib.parse.quote(track_url, safe='')}"
                                try:
                                    async with session.get(t_oembed) as t_resp:
                                        if t_resp.status == 200:
                                            t_data = await t_resp.json()
                                            t_name = str(t_data.get("title") or "").strip()
                                            if t_name:
                                                ssr_queries.append(t_name)
                                except Exception:
                                    continue
                            if ssr_queries:
                                return ssr_queries, None
            except Exception as exc:
                log.debug("Spotify SSR fallback gagal: %s", exc)

        try:
            async with session.get(oembed) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    title = str(data.get("title") or "").strip()
                    if title:
                        return [title], None
                elif resp.status in (403, 404):
                    not_found_hit = True
        except Exception as exc:
            log.debug("Spotify oembed gagal: %s", exc)

        try:
            async with session.get(clean_url) as resp:
                if resp.status == 200:
                    page_html = await resp.text()
                    title_m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\'](.*?)["\']', page_html, re.IGNORECASE)
                    desc_m = re.search(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\'](.*?)["\']', page_html, re.IGNORECASE)
                    t_val = html_lib.unescape(title_m.group(1)).strip() if title_m else ""
                    if t_val:
                        if desc_m:
                            d_val = html_lib.unescape(desc_m.group(1))
                            artist = d_val.split("·")[0].strip()
                            if artist and artist.lower() not in t_val.lower():
                                return [f"{t_val} {artist}"], None
                        return [t_val], None
        except Exception as exc:
            log.debug("Spotify OG fallback gagal: %s", exc)

    st, body = await asyncio.to_thread(_sync_http_get_text, oembed, headers, 8)
    if st == 200 and body:
        try:
            import json
            data = json.loads(body)
            title = str(data.get("title") or "").strip()
            if title:
                return [title], None
        except Exception:
            pass
    elif st in (403, 404):
        not_found_hit = True

    if not_found_hit:
        return [], "Playlist atau tautan Spotify tersebut bersifat privat, tidak tersedia, atau telah dihapus."
    return [], "Gagal membaca judul lagu dari tautan Spotify tersebut."


def _sync_ytdlp_flat_playlist(playlist_url: str, max_tracks: int = 150) -> list[dict]:
    try:
        import yt_dlp
    except ImportError:
        return []

    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": False,
        "extract_flat": "in_playlist",
        "playlistend": max_tracks,
        "ignoreerrors": True,
        "skip_download": True,
        "socket_timeout": 12,
        "logger": _QuietYDLLogger(),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)
    except Exception as exc:
        log.debug("yt-dlp flat playlist gagal: %s", exc)
        return []

    entries = (info or {}).get("entries") or []
    results: list[dict] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title") or "").strip()
        if not title or title.lower() in {"[private video]", "[deleted video]"}:
            continue
        vid = str(entry.get("id") or "").strip()
        raw_url = str(entry.get("url") or entry.get("webpage_url") or "").strip()
        if len(vid) == 11:
            webpage_url = f"https://www.youtube.com/watch?v={vid}"
        elif raw_url.startswith(("http://", "https://")):
            webpage_url = raw_url
        elif raw_url and len(raw_url) == 11:
            webpage_url = f"https://www.youtube.com/watch?v={raw_url}"
        else:
            continue
        results.append({
            "title": title,
            "webpage_url": webpage_url,
            "duration": int(entry.get("duration") or 0),
            "uploader": str(entry.get("uploader") or entry.get("channel") or "").strip(),
        })
        if len(results) >= max_tracks:
            break
    return results


def _parse_yt_initial_data_playlist(html_text: str, max_tracks: int = 150) -> list[dict]:
    import json

    match = re.search(r"var\s+ytInitialData\s*=\s*(\{.*?\});\s*</script>", html_text, re.DOTALL)
    if not match:
        match = re.search(r"ytInitialData\s*=\s*(\{.*?\});", html_text, re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(1))
    except Exception:
        return []

    items: list[dict] = []

    def _walk(node):
        if len(items) >= max_tracks:
            return
        if isinstance(node, dict):
            renderer = node.get("playlistVideoRenderer")
            if isinstance(renderer, dict):
                vid = str(renderer.get("videoId") or "").strip()
                title_obj = renderer.get("title") or {}
                title = str(title_obj.get("simpleText") or "").strip()
                if not title and isinstance(title_obj.get("runs"), list) and title_obj["runs"]:
                    title = str(title_obj["runs"][0].get("text") or "").strip()
                if vid and title and title.lower() not in {"[private video]", "[deleted video]"}:
                    dur_sec = 0
                    try:
                        dur_sec = int(renderer.get("lengthSeconds") or 0)
                    except Exception:
                        dur_sec = 0
                    uploader = ""
                    byline = (renderer.get("shortBylineText") or {}).get("runs")
                    if isinstance(byline, list) and byline:
                        uploader = str(byline[0].get("text") or "").strip()
                    items.append({
                        "title": title,
                        "webpage_url": f"https://www.youtube.com/watch?v={vid}",
                        "duration": dur_sec,
                        "uploader": uploader,
                    })
                return
            for val in node.values():
                _walk(val)
        elif isinstance(node, list):
            for val in node:
                _walk(val)

    _walk(data)
    return items[:max_tracks]


async def resolve_youtube_playlist_items(playlist_id: str, max_tracks: int = 150) -> list[dict]:
    canonical_pl = f"https://www.youtube.com/playlist?list={playlist_id}"
    items = await asyncio.to_thread(_sync_ytdlp_flat_playlist, canonical_pl, max_tracks)
    if items:
        return items

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        async with _make_aiohttp_session(10, headers) as session:
            async with session.get(canonical_pl) as resp:
                if resp.status == 200:
                    html_text = await resp.text()
                    parsed = _parse_yt_initial_data_playlist(html_text, max_tracks=max_tracks)
                    if parsed:
                        return parsed
    except Exception as exc:
        log.debug("YouTube playlist HTML fallback gagal: %s", exc)
    return []


async def resolve_spotify_query(url: str) -> Optional[str]:
    queries, _ = await resolve_spotify_queries(url, max_tracks=1)
    return queries[0] if queries else None


def _parse_yt_oembed_json(data: dict) -> Optional[str]:
    raw_title = str(data.get("title") or "").strip()
    author = str(data.get("author_name") or "").strip()
    cleaned = _clean_search_title(raw_title)
    if cleaned and author and author.lower() not in cleaned.lower():
        return f"{cleaned} {author}"
    return cleaned or author or None


async def fetch_youtube_oembed_title(url: str) -> Optional[str]:
    vid = _extract_yt_video_id(url)
    target = f"https://www.youtube.com/watch?v={vid}" if vid else url
    oembed_url = f"https://www.youtube.com/oembed?url={urllib.parse.quote(target, safe='')}&format=json"
    try:
        async with _make_aiohttp_session(6) as session:
            async with session.get(oembed_url) as resp:
                if resp.status == 200:
                    parsed = _parse_yt_oembed_json(await resp.json())
                    if parsed:
                        return parsed
    except Exception:
        pass
    st, body = await asyncio.to_thread(_sync_http_get_text, oembed_url, {}, 6)
    if st == 200 and body:
        try:
            import json
            return _parse_yt_oembed_json(json.loads(body))
        except Exception:
            pass
    return None


async def _is_stream_playable(track: Optional[TrackInfo]) -> bool:
    if not track or not track.stream_url:
        return False
    req_headers = {}
    if track.headers:
        for k, v in track.headers.items():
            if k and v:
                req_headers[str(k)] = str(v)
    ua = track.user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    req_headers["User-Agent"] = ua
    is_hls = ".m3u8" in track.stream_url.lower()
    probe_headers = dict(req_headers)
    if not is_hls:
        probe_headers["Range"] = "bytes=0-2047"
    ssl_ctx = _make_ssl_context()
    connector = aiohttp.TCPConnector(
        family=socket.AF_INET,
        **({"ssl": ssl_ctx} if ssl_ctx is not None else {}),
    )
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=6),
            headers=probe_headers,
            connector=connector,
        ) as session:
            async with session.get(track.stream_url, allow_redirects=True) as resp:
                if resp.status not in (200, 206):
                    log.warning("Stream probe gagal status=%d untuk %s (%s)", resp.status, track.source_name, track.title)
                    return False
                if not is_hls:
                    chunk = await resp.content.read(256)
                    return len(chunk) > 0
                body = (await resp.text(errors="ignore"))[:65536]
                segment_url = None
                for raw_line in body.splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#"):
                        continue
                    segment_url = urllib.parse.urljoin(str(resp.url), line)
                    break
                if not segment_url:
                    return False
                seg_headers = dict(req_headers)
                if ".m3u8" not in segment_url.lower():
                    seg_headers["Range"] = "bytes=0-2047"
                async with session.get(segment_url, headers=seg_headers, allow_redirects=True) as seg_resp:
                    if seg_resp.status not in (200, 206):
                        return False
                    seg_chunk = await seg_resp.content.read(256)
                    return len(seg_chunk) > 0
    except Exception as exc:
        log.debug("Stream probe gagal untuk %s (%s): %s", track.source_name, track.title, exc)
        return False


async def _run_verified_layers(layers: list) -> tuple[Optional[TrackInfo], list[str]]:
    for label, fn, args in layers:
        track = await asyncio.to_thread(fn, *args)
        if track and await _is_stream_playable(track):
            log.info("Resolver layer '%s' berhasil untuk '%s'.", label, track.title)
            return track, []
        log.warning("Resolver layer '%s' gagal atau stream tidak merespons.", label)
    return None, ["Lagu tersebut tidak ditemukan atau sedang tidak tersedia untuk diputar."]


async def _search_audio_layers(search_query: str) -> tuple[Optional[TrackInfo], list[str]]:
    clean_q = _clean_search_title(search_query)
    layers = [
        ("yt-dlp-ytsearch", _sync_ytdlp_extract, (f"ytsearch1:{clean_q}", "YouTube", None)),
        ("yt-dlp-android_vr", _sync_ytdlp_extract, (f"ytsearch1:{clean_q}", "YouTube-VR", ["android_vr", "ios"])),
        ("SoundCloud", _sync_ytdlp_extract, (f"scsearch5:{clean_q}", "SoundCloud", None)),
        ("pytubefix-search", _sync_pytubefix_extract, (clean_q, True)),
    ]
    return await _run_verified_layers(layers)


async def resolve_audio_track(
    query_or_url: str,
    requester: str = "",
    requester_id: Optional[int] = None,
) -> tuple[Optional[TrackInfo], list[str]]:
    raw = (query_or_url or "").strip()
    if not raw:
        return None, ["Masukkan judul lagu atau tautan terlebih dahulu."]

    if _SPOTIFY_URL_RE.search(raw):
        queries, sp_err = await resolve_spotify_queries(raw, max_tracks=1)
        if not queries:
            return None, [sp_err or "Tautan Spotify tidak dapat dibaca."]
        track, sub_errs = await _search_audio_layers(queries[0])
        if track:
            track.requester = requester
            track.requester_id = requester_id
            return track, []
        return None, sub_errs

    if _SOUNDCLOUD_URL_RE.match(raw):
        track, sub_errs = await _run_verified_layers([
            ("SoundCloud-Direct", _sync_ytdlp_extract, (raw, "SoundCloud-Direct", None)),
        ])
        if track:
            track.requester = requester
            track.requester_id = requester_id
            return track, []
        return None, sub_errs

    yt_vid = _extract_yt_video_id(raw)
    if yt_vid:
        canonical_yt = f"https://www.youtube.com/watch?v={yt_vid}"
        yt_layers = [
            ("yt-dlp-youtube", _sync_ytdlp_extract, (canonical_yt, "YouTube", None)),
            ("yt-dlp-tv", _sync_ytdlp_extract, (canonical_yt, "YouTube-TV", ["tv_embedded"])),
            ("yt-dlp-android_vr", _sync_ytdlp_extract, (canonical_yt, "YouTube-VR", ["android_vr", "ios"])),
            ("pytubefix-url", _sync_pytubefix_extract, (canonical_yt, False)),
        ]
        track, _ = await _run_verified_layers(yt_layers)
        if track:
            track.requester = requester
            track.requester_id = requester_id
            return track, []

        oembed_q = await fetch_youtube_oembed_title(canonical_yt)
        if oembed_q:
            sc_track, sc_errs = await _run_verified_layers([
                ("YouTube-oEmbed→SoundCloud", _sync_ytdlp_extract, (f"scsearch5:{oembed_q}", "YouTube-oEmbed→SoundCloud", None)),
            ])
            if sc_track:
                sc_track.requester = requester
                sc_track.requester_id = requester_id
                return sc_track, []
            return None, sc_errs
        log.warning("YouTube oEmbed gagal membaca judul untuk %s", canonical_yt)
        return None, ["Tautan video tersebut tidak dapat diputar saat ini."]

    if raw.startswith(("http://", "https://")):
        track, sub_errs = await _run_verified_layers([
            ("Direct-URL", _sync_ytdlp_extract, (raw, "Direct-URL", None)),
        ])
        if track:
            track.requester = requester
            track.requester_id = requester_id
            return track, []
        return None, sub_errs

    track, sub_errs = await _search_audio_layers(raw)
    if track:
        track.requester = requester
        track.requester_id = requester_id
        return track, []
    return None, sub_errs


async def resolve_play_input(
    query_or_url: str,
    requester: str = "",
    max_playlist: int = 150,
    requester_id: Optional[int] = None,
) -> tuple[list[TrackInfo], list[str]]:
    raw = (query_or_url or "").strip()
    if not raw:
        return [], ["Masukkan judul lagu atau tautan terlebih dahulu."]
    if _SPOTIFY_URL_RE.search(raw):
        queries, sp_err = await resolve_spotify_queries(raw, max_tracks=max_playlist)
        if not queries:
            return [], [sp_err or "Tautan Spotify tidak dapat dibaca."]
        first_track, errors = await _search_audio_layers(queries[0])
        if not first_track:
            return [], errors
        first_track.requester = requester
        first_track.requester_id = requester_id
        playlist_tracks = [first_track]
        for q in queries[1:]:
            playlist_tracks.append(
                TrackInfo(
                    title=q,
                    webpage_url=raw,
                    stream_url="",
                    source_name="Spotify-Queue",
                    requester=requester,
                    requester_id=requester_id,
                    pending_query=q,
                )
            )
        return playlist_tracks, []

    yt_pl_id = _extract_yt_playlist_id(raw)
    if yt_pl_id:
        items = await resolve_youtube_playlist_items(yt_pl_id, max_tracks=max_playlist)
        if items:
            first_track = None
            first_idx = 0
            last_errs: list[str] = []
            for idx, item in enumerate(items[:3]):
                cand_track, errs = await resolve_audio_track(
                    item["webpage_url"], requester=requester, requester_id=requester_id
                )
                if not cand_track and item.get("title"):
                    cand_track, errs = await _search_audio_layers(item["title"])
                if cand_track:
                    cand_track.requester = requester
                    cand_track.requester_id = requester_id
                    first_track = cand_track
                    first_idx = idx
                    break
                last_errs = errs
            if first_track:
                playlist_tracks = [first_track]
                for item in items[first_idx + 1 :]:
                    playlist_tracks.append(
                        TrackInfo(
                            title=item["title"],
                            webpage_url=item["webpage_url"],
                            stream_url="",
                            source_name="YouTube-Playlist",
                            duration=int(item.get("duration") or 0),
                            uploader=str(item.get("uploader") or ""),
                            requester=requester,
                            requester_id=requester_id,
                            pending_query=item["webpage_url"] or item["title"],
                        )
                    )
                return playlist_tracks, []
            return [], last_errs or ["Gagal memutar lagu dari playlist YouTube tersebut."]
        if not _extract_yt_video_id(raw):
            return [], ["Playlist YouTube tersebut kosong, bersifat privat, atau tidak dapat dibaca."]

    track, errors = await resolve_audio_track(raw, requester=requester, requester_id=requester_id)
    return ([track] if track else []), errors
