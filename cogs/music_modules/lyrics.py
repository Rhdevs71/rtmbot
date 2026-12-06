import asyncio
import os
import re
import urllib.parse
from typing import Optional

from .extractor import _clean_search_title, _make_aiohttp_session


def _normalize_lyrics_query(raw_title: str) -> str:
    cleaned = _clean_search_title(raw_title)
    cleaned = re.sub(r"\s*\|.*$", "", cleaned).strip()
    return cleaned or (raw_title or "").strip()


async def fetch_song_lyrics(song_query: str) -> tuple[Optional[str], Optional[str]]:
    clean_q = _normalize_lyrics_query(song_query)
    if not clean_q:
        return None, None

    api_url = f"https://lrclib.net/api/search?q={urllib.parse.quote(clean_q)}"
    try:
        async with _make_aiohttp_session(8, {"User-Agent": "RTM-Music-Player/1.0"}) as session:
            async with session.get(api_url) as resp:
                if resp.status == 200:
                    items = await resp.json()
                    if isinstance(items, list):
                        for item in items:
                            if not isinstance(item, dict):
                                continue
                            plain = str(item.get("plainLyrics") or "").strip()
                            if plain:
                                track_name = str(item.get("trackName") or clean_q).strip()
                                artist = str(item.get("artistName") or "").strip()
                                title = f"{track_name} — {artist}" if artist else track_name
                                return title, plain
    except Exception:
        pass

    genius_token = os.getenv("GENIUS_API_TOKEN") or os.getenv("GENIUS_ACCESS_TOKEN")
    if genius_token:
        def _sync_genius() -> tuple[Optional[str], Optional[str]]:
            try:
                from lyricsgenius import Genius
                client = Genius(genius_token, verbose=False, remove_section_headers=False)
                song = client.search_song(clean_q)
                if song and getattr(song, "lyrics", None):
                    return f"{song.title} — {song.artist}", song.lyrics
            except Exception:
                return None, None
            return None, None

        return await asyncio.to_thread(_sync_genius)

    return None, None
