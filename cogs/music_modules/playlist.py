from __future__ import annotations

import json
import os
import random
import re
import time
from typing import Iterable, Optional

PLAYLISTS_FILE = os.path.join("data", "music_playlists.json")
MAX_PLAYLISTS_PER_USER = 15
MAX_TRACKS_PER_PLAYLIST = 100

RANDOM_MOOD_POOLS: dict[str, dict] = {
    "lofi": {
        "label": "☕ Lo-Fi & Santai",
        "queries": [
            "Nujabes Aruarian Dance",
            "Kudasai The Girl I Haven't Met",
            "Jinsang Affection lofi",
            "Potsu Just Friends lofi",
            "Idealism Controlla lofi",
            "Joji Slow Dancing in the Dark",
            "keshi beside you",
            "Lauv I Like Me Better",
            "Phum Viphurit Lover Boy",
            "Boy Pablo Everytime",
            "Cigarettes After Sex Apocalypse",
            "Men I Trust Show Me How",
            "Clairo Sofia",
            "Beabadoobee Coffee",
            "Rex Orange County Sunflower",
        ],
    },
    "pop_indo": {
        "label": "🇮🇩 Pop Indonesia",
        "queries": [
            "Tulus Hati-Hati di Jalan",
            "Tulus Monokrom",
            "Mahalini Sial",
            "Mahalini Melawan Restu",
            "Tiara Andini Janji Setia",
            "Lyodra Sang Dewi",
            "Nadin Amizah Bertaut",
            "Pamungkas To the Bone",
            "Hindia Evaluasi",
            "Sheila On 7 Dan",
            "Dewa 19 Kangen",
            "Raisa Kali Kedua",
            "Feby Putri Runtuh",
            "Juicy Luicy Lantas",
            "Sal Priadi Gala Bunga Matahari",
        ],
    },
    "upbeat": {
        "label": "⚡ Semangat & Upbeat",
        "queries": [
            "The Weeknd Blinding Lights",
            "Dua Lipa Levitating",
            "Bruno Mars Uptown Funk",
            "Daft Punk Get Lucky",
            "Harry Styles As It Was",
            "Maroon 5 Sugar",
            "OneRepublic Counting Stars",
            "Coldplay A Sky Full of Stars",
            "Imagine Dragons Believer",
            "Avicii Wake Me Up",
            "Calvin Harris Summer",
            "Justin Timberlake Can't Stop the Feeling",
            "Katy Perry Firework",
            "BTS Dynamite",
            "BLACKPINK As If It's Your Last",
        ],
    },
    "acoustic": {
        "label": "🎸 Akustik & Tenang",
        "queries": [
            "Ed Sheeran Photograph",
            "Ed Sheeran Perfect",
            "John Mayer Slow Dancing in a Burning Room",
            "Jason Mraz I'm Yours",
            "Passenger Let Her Go",
            "James Arthur Say You Won't Let Go",
            "Lewis Capaldi Someone You Loved",
            "Calum Scott You Are The Reason",
            "Adele Someone Like You",
            "Sam Smith Stay With Me",
            "Dean Lewis Be Alright",
            "Coldplay Yellow",
            "Vance Joy Riptide",
            "Daniel Caesar Best Part",
            "LANY Malibu Nights",
        ],
    },
    "anime": {
        "label": "🌸 Anime & J-Pop",
        "queries": [
            "YOASOBI Idol",
            "YOASOBI Yoru ni Kakeru",
            "Kenshi Yonezu Lemon",
            "Kenshi Yonezu KICK BACK",
            "LiSA Gurenge",
            "Aimer Zankyosanka",
            "RADWIMPS Sparkle",
            "RADWIMPS Nandemonaiya",
            "Official HIGE DANdism Pretender",
            "Fujii Kaze Shinunoga E-Wa",
            "Ado Usseewa",
            "Creepy Nuts Bling-Bang-Bang-Born",
            "Eve Kaikai Kitan",
            "King Gnu Hakujitsu",
            "Vaundy Odoriko",
        ],
    },
    "bebas": {
        "label": "🎲 Campuran Populer",
        "queries": [
            "Bruno Mars Die With A Smile",
            "Billie Eilish Birds of a Feather",
            "Tulus Manusia Kuat",
            "Coldplay Viva La Vida",
            "SZA Kill Bill",
            "Taylor Swift Cruel Summer",
            "Linkin Park Numb",
            "Oasis Don't Look Back In Anger",
            "Arctic Monkeys 505",
            "The Neighbourhood Sweater Weather",
            "Sheila On 7 Sephia",
            "Pamungkas One Only",
            "Post Malone Sunflower",
            "Yung Kai Blue",
            "Sabrina Carpenter Espresso",
        ],
    },
}

RANDOM_DJ_NAMES = [
    "DJ Swan",
    "DJ Melodi",
    "DJ Santuy",
    "DJ Harmoni",
    "DJ RTM",
    "DJ Senja",
    "DJ Alunan",
    "DJ Rhythm",
    "DJ Beats",
    "DJ Vibe",
    "DJ Eclipse",
    "DJ Serenade",
]


def pick_random_dj_name() -> str:
    return f"🎧 {random.choice(RANDOM_DJ_NAMES)}"


_NOISE_RE = re.compile(
    r"[\(\[](?:official\s*(?:music\s*)?video|official\s*audio|lyric\s*video|lyrics?|mv|hd|4k|live|visualizer|audio)[\)\]]",
    re.IGNORECASE,
)


def normalize_playlist_name(raw_name: Optional[str]) -> str:
    cleaned = re.sub(r"\s+", " ", (raw_name or "").strip())
    if not cleaned:
        return "Favorit"
    return cleaned[:40]


def clean_song_title(title: str) -> str:
    cleaned = _NOISE_RE.sub("", title or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–|")
    return cleaned or (title or "").strip()


def pick_mood_queries(mood_key: str, count: int = 10) -> tuple[str, list[str]]:
    key = (mood_key or "bebas").lower()
    if key not in RANDOM_MOOD_POOLS:
        key = "bebas"
    pool = RANDOM_MOOD_POOLS[key]
    items = list(pool["queries"])
    random.shuffle(items)
    picked = items[: max(1, min(count, len(items)))]
    return str(pool["label"]), picked


def build_auto_dj_query(last_track, recent_titles: Optional[Iterable[str]] = None) -> str:
    recent_lower = {clean_song_title(str(t)).lower() for t in (recent_titles or []) if t}
    uploader = str(getattr(last_track, "uploader", "") or "").strip()
    uploader = re.sub(r"\s*-\s*Topic$", "", uploader, flags=re.IGNORECASE).strip()
    base_title = clean_song_title(str(getattr(last_track, "title", "") or ""))

    if uploader and uploader.lower() not in {"youtube", "various artists", "auto-dj", ""}:
        candidate_variants = [
            f"{uploader} lagu populer",
            f"{uploader} top hits audio",
            f"{uploader} best tracks",
        ]
        random.shuffle(candidate_variants)
        for cand in candidate_variants:
            cand_norm = clean_song_title(cand).lower()
            if cand_norm not in recent_lower and not any(r in cand_norm for r in recent_lower if len(r) >= 4):
                return cand

    all_pool: list[str] = []
    for mood in RANDOM_MOOD_POOLS.values():
        all_pool.extend(mood["queries"])
    random.shuffle(all_pool)
    for q in all_pool:
        q_norm = clean_song_title(q).lower()
        if q_norm not in recent_lower and not any(q_norm in r or r in q_norm for r in recent_lower if len(r) >= 4):
            return q

    return f"{base_title} acoustic cover" if base_title else random.choice(RANDOM_MOOD_POOLS["bebas"]["queries"])


def serialize_track(track) -> dict:
    if isinstance(track, dict):
        title = str(track.get("title") or "").strip()
        webpage_url = str(track.get("webpage_url") or "").strip()
        query = str(track.get("query") or track.get("pending_query") or title).strip()
        uploader = str(track.get("uploader") or "").strip()
        duration = int(track.get("duration") or 0)
        added_at = int(track.get("added_at") or time.time())
    else:
        title = str(getattr(track, "title", "") or "").strip()
        webpage_url = str(getattr(track, "webpage_url", "") or "").strip()
        query = str(getattr(track, "pending_query", None) or clean_song_title(title) or title).strip()
        uploader = str(getattr(track, "uploader", "") or "").strip()
        duration = int(getattr(track, "duration", 0) or 0)
        added_at = int(time.time())
    return {
        "title": title[:180] or "Lagu Tanpa Judul",
        "webpage_url": webpage_url[:300],
        "query": query[:200] or title[:180],
        "uploader": uploader[:100],
        "duration": max(0, duration),
        "added_at": added_at,
    }


class PlaylistStore:
    def __init__(self, bot):
        self.bot = bot
        self.cache: dict[str, dict[str, dict]] = {}
        self._load_local()

    def _mongo_col(self):
        client = getattr(self.bot, "mongo_client", None)
        if client is None:
            return None
        try:
            return client["reSwan"]["music_playlists"]
        except Exception:
            return None

    def _load_local(self) -> None:
        if os.path.exists(PLAYLISTS_FILE):
            try:
                with open(PLAYLISTS_FILE, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    self.cache = data
            except Exception:
                self.cache = {}

    def _save_local(self) -> None:
        try:
            os.makedirs(os.path.dirname(PLAYLISTS_FILE), exist_ok=True)
            with open(PLAYLISTS_FILE, "w", encoding="utf-8") as handle:
                json.dump(self.cache, handle, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _ensure_user(self, user_id: int) -> dict[str, dict]:
        uid = str(user_id)
        if uid not in self.cache:
            col = self._mongo_col()
            loaded = None
            if col is not None:
                try:
                    doc = col.find_one({"_id": uid})
                    if doc and isinstance(doc.get("playlists"), dict):
                        loaded = doc["playlists"]
                except Exception:
                    pass
            self.cache[uid] = loaded if isinstance(loaded, dict) else {}
        if not isinstance(self.cache[uid], dict):
            self.cache[uid] = {}
        return self.cache[uid]

    def _persist_user(self, user_id: int) -> None:
        uid = str(user_id)
        user_data = self._ensure_user(user_id)
        self._save_local()
        col = self._mongo_col()
        if col is not None:
            try:
                col.replace_one({"_id": uid}, {"_id": uid, "playlists": user_data}, upsert=True)
            except Exception:
                pass

    def add_track(self, user_id: int, playlist_name: Optional[str], track) -> tuple[bool, str]:
        display_name = normalize_playlist_name(playlist_name)
        key = display_name.lower()
        user_data = self._ensure_user(user_id)

        if key not in user_data:
            if len(user_data) >= MAX_PLAYLISTS_PER_USER:
                return False, f"Maksimal {MAX_PLAYLISTS_PER_USER} playlist pribadi per pengguna. Hapus salah satu dulu jika ingin membuat baru."
            user_data[key] = {"name": display_name, "tracks": []}

        entry = user_data[key]
        tracks: list = entry.setdefault("tracks", [])
        if len(tracks) >= MAX_TRACKS_PER_PLAYLIST:
            return False, f"Playlist **{entry['name']}** sudah penuh (maksimal {MAX_TRACKS_PER_PLAYLIST} lagu)."

        item = serialize_track(track)
        norm_title = clean_song_title(item["title"]).lower()
        norm_url = item["webpage_url"].strip().lower()
        for existing in tracks:
            ex_title = clean_song_title(str(existing.get("title") or "")).lower()
            ex_url = str(existing.get("webpage_url") or "").strip().lower()
            if (norm_url and ex_url and norm_url == ex_url) or (norm_title and ex_title and norm_title == ex_title):
                return False, f"**{item['title']}** sudah tersimpan di playlist **{entry['name']}**."

        tracks.append(item)
        self._persist_user(user_id)
        return True, entry["name"]

    def get_playlist(self, user_id: int, playlist_name: Optional[str]) -> Optional[dict]:
        user_data = self._ensure_user(user_id)
        key = normalize_playlist_name(playlist_name).lower()
        entry = user_data.get(key)
        if not isinstance(entry, dict):
            return None
        return {
            "key": key,
            "name": str(entry.get("name") or normalize_playlist_name(playlist_name)),
            "tracks": list(entry.get("tracks") or []),
        }

    def list_playlists(self, user_id: int) -> list[dict]:
        user_data = self._ensure_user(user_id)
        result = []
        for key, entry in user_data.items():
            if not isinstance(entry, dict):
                continue
            tracks = list(entry.get("tracks") or [])
            result.append({
                "key": key,
                "name": str(entry.get("name") or key),
                "count": len(tracks),
                "tracks": tracks,
            })
        result.sort(key=lambda p: (0 if p["key"] == "favorit" else 1, p["name"].lower()))
        return result

    def remove_track(self, user_id: int, playlist_name: Optional[str], index_1based: int) -> tuple[bool, str]:
        user_data = self._ensure_user(user_id)
        display_name = normalize_playlist_name(playlist_name)
        key = display_name.lower()
        entry = user_data.get(key)
        if not isinstance(entry, dict):
            return False, f"Playlist **{display_name}** tidak ditemukan."
        tracks: list = entry.get("tracks") or []
        if index_1based < 1 or index_1based > len(tracks):
            return False, f"Nomor urut harus antara `1` sampai `{len(tracks)}`."
        removed = tracks.pop(index_1based - 1)
        if not tracks and key != "favorit":
            user_data.pop(key, None)
        self._persist_user(user_id)
        return True, f"**{removed.get('title', 'Lagu')}** dihapus dari playlist **{entry.get('name', display_name)}**."

    def delete_playlist(self, user_id: int, playlist_name: Optional[str]) -> tuple[bool, str]:
        user_data = self._ensure_user(user_id)
        display_name = normalize_playlist_name(playlist_name)
        key = display_name.lower()
        if key not in user_data:
            return False, f"Playlist **{display_name}** tidak ditemukan."
        actual_name = str(user_data[key].get("name") or display_name)
        user_data.pop(key, None)
        self._persist_user(user_id)
        return True, f"Playlist **{actual_name}** berhasil dihapus."

    def sample_tracks(self, user_id: int, playlist_name: Optional[str] = None, count: int = 10) -> tuple[Optional[str], list[dict]]:
        if playlist_name:
            pl = self.get_playlist(user_id, playlist_name)
            if not pl or not pl["tracks"]:
                return None, []
            pool = list(pl["tracks"])
            random.shuffle(pool)
            return pl["name"], pool[: max(1, min(count, len(pool)))]

        all_playlists = self.list_playlists(user_id)
        combined: list[dict] = []
        seen_titles: set[str] = set()
        for pl in all_playlists:
            for tr in pl["tracks"]:
                t_norm = clean_song_title(str(tr.get("title") or "")).lower()
                if t_norm and t_norm not in seen_titles:
                    seen_titles.add(t_norm)
                    combined.append(tr)
        if not combined:
            return None, []
        random.shuffle(combined)
        return "Koleksi Tersimpan", combined[: max(1, min(count, len(combined)))]

