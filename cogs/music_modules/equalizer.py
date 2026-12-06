import json
import os
from typing import Optional

SETTINGS_FILE = "data/music_settings.json"

EQ_BANDS = (
    ("band_60", 60, "Sub-Bass (60 Hz)"),
    ("band_170", 170, "Bass (170 Hz)"),
    ("band_500", 500, "Low-Mid (500 Hz)"),
    ("band_2k", 2000, "Mid / Vokal (2 kHz)"),
    ("band_8k", 8000, "Treble / Air (8 kHz)"),
)

EQ_PRESETS = {
    "flat": {
        "label": "Studio Flat",
        "emoji": "🎧",
        "band_60": 0.0,
        "band_170": 0.0,
        "band_500": 0.0,
        "band_2k": 0.0,
        "band_8k": 0.0,
    },
    "pop": {
        "label": "Pop Balanced",
        "emoji": "🎵",
        "band_60": 2.5,
        "band_170": 1.5,
        "band_500": -1.5,
        "band_2k": 2.0,
        "band_8k": 3.0,
    },
    "club": {
        "label": "Club / EDM",
        "emoji": "🔊",
        "band_60": 6.0,
        "band_170": 4.0,
        "band_500": -2.5,
        "band_2k": 1.0,
        "band_8k": 3.5,
    },
    "rock": {
        "label": "Rock / Punch",
        "emoji": "🎸",
        "band_60": 4.0,
        "band_170": 2.5,
        "band_500": -2.0,
        "band_2k": 3.0,
        "band_8k": 4.0,
    },
    "acoustic": {
        "label": "Acoustic / Jazz",
        "emoji": "🎻",
        "band_60": 1.5,
        "band_170": 2.0,
        "band_500": -0.5,
        "band_2k": 2.0,
        "band_8k": 3.0,
    },
    "vocal": {
        "label": "Vocal Focus",
        "emoji": "🎤",
        "band_60": -4.0,
        "band_170": -1.5,
        "band_500": 1.0,
        "band_2k": 4.5,
        "band_8k": 2.0,
    },
    "warm": {
        "label": "Deep Warmth",
        "emoji": "💿",
        "band_60": 5.0,
        "band_170": 3.0,
        "band_500": -1.0,
        "band_2k": 0.5,
        "band_8k": 2.0,
    },
    "treble": {
        "label": "Hi-Fi Clarity",
        "emoji": "✨",
        "band_60": -1.0,
        "band_170": 0.0,
        "band_500": 0.0,
        "band_2k": 3.0,
        "band_8k": 5.5,
    },
}

FX_PRESETS = {
    "normal": {
        "label": "Normal",
        "emoji": "🎛️",
        "speed": 1.0,
        "reverb": 0.0,
        "filters": [],
    },
    "nightcore": {
        "label": "Nightcore",
        "emoji": "🌙",
        "speed": 1.20,
        "reverb": 0.0,
        "filters": [],
    },
    "slowed_reverb": {
        "label": "Slowed & Reverb",
        "emoji": "🌊",
        "speed": 0.86,
        "reverb": 45.0,
        "filters": [],
    },
    "daycore": {
        "label": "Daycore",
        "emoji": "🌌",
        "speed": 0.80,
        "reverb": 15.0,
        "filters": [],
    },
    "audio_8d": {
        "label": "8D Stereo",
        "emoji": "🌀",
        "speed": 1.0,
        "reverb": 20.0,
        "filters": ["aformat=channel_layouts=stereo,apulsator=hz=0.125"],
    },
    "lofi": {
        "label": "Lo-Fi Radio",
        "emoji": "📻",
        "speed": 0.97,
        "reverb": 15.0,
        "filters": ["highpass=f=180,lowpass=f=3600"],
    },
    "karaoke": {
        "label": "Karaoke",
        "emoji": "🎙️",
        "speed": 1.0,
        "reverb": 0.0,
        "filters": ["aformat=channel_layouts=stereo,stereotools=mlev=0.03"],
    },
}


def clamp_float(value: float, low: float, high: float, default: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num != num:
        return default
    return max(low, min(high, num))


def default_guild_audio_config() -> dict:
    return {
        "eq_preset": "flat",
        "band_60": 0.0,
        "band_170": 0.0,
        "band_500": 0.0,
        "band_2k": 0.0,
        "band_8k": 0.0,
        "fx_preset": "normal",
        "fx_speed": 1.0,
        "fx_reverb": 0.0,
        "volume": 0.7,
        "loop_mode": "off",
        "auto_dj": False,
    }


def apply_eq_preset(cfg: dict, preset_key: str) -> dict:
    key = preset_key if preset_key in EQ_PRESETS else "flat"
    preset = EQ_PRESETS[key]
    cfg["eq_preset"] = key
    for band_key, _, _ in EQ_BANDS:
        cfg[band_key] = float(preset[band_key])
    return cfg


def apply_fx_preset(cfg: dict, fx_key: str) -> dict:
    key = fx_key if fx_key in FX_PRESETS else "normal"
    preset = FX_PRESETS[key]
    cfg["fx_preset"] = key
    cfg["fx_speed"] = float(preset["speed"])
    cfg["fx_reverb"] = float(preset["reverb"])
    return cfg


def build_audio_filter(cfg: dict) -> str:
    filters = []
    for band_key, freq, _ in EQ_BANDS:
        gain = clamp_float(cfg.get(band_key, 0.0), -12.0, 12.0, 0.0)
        if abs(gain) >= 0.2:
            width = 1.0 if freq >= 8000 else 1.2
            filters.append(f"equalizer=f={freq}:t=q:w={width:.1f}:g={gain:.1f}")

    fx_key = cfg.get("fx_preset", "normal")
    if fx_key in FX_PRESETS:
        filters.extend(FX_PRESETS[fx_key].get("filters") or [])

    reverb = clamp_float(cfg.get("fx_reverb", 0.0), 0.0, 100.0, 0.0)
    if reverb >= 5.0:
        decay = 0.18 + (reverb / 100.0) * 0.42
        filters.append(f"aecho=0.8:0.88:55:{decay:.2f}")

    speed = clamp_float(cfg.get("fx_speed", 1.0), 0.75, 1.50, 1.0)
    if abs(speed - 1.0) >= 0.01:
        filters.append(f"aresample=48000,asetrate=48000*{speed:.2f},aresample=48000")

    return ",".join(filters)


def format_eq_summary(cfg: dict) -> str:
    key = cfg.get("eq_preset", "flat")
    if key == "custom":
        vals = "/".join(
            f"{clamp_float(cfg.get(bk, 0.0), -12.0, 12.0, 0.0):+.0f}"
            for bk, _, _ in EQ_BANDS
        )
        return f"⚙️ Custom ({vals} dB)"
    preset = EQ_PRESETS.get(key, EQ_PRESETS["flat"])
    return f"{preset['emoji']} {preset['label']}"


def format_fx_summary(cfg: dict) -> str:
    key = cfg.get("fx_preset", "normal")
    if key == "custom":
        speed = clamp_float(cfg.get("fx_speed", 1.0), 0.75, 1.50, 1.0)
        reverb = clamp_float(cfg.get("fx_reverb", 0.0), 0.0, 100.0, 0.0)
        return f"⚙️ Custom Efek ({speed:.2f}x | Gema {reverb:.0f}%)"
    preset = FX_PRESETS.get(key, FX_PRESETS["normal"])
    return f"{preset['emoji']} {preset['label']}"


class MusicSettingsStore:
    def __init__(self, bot):
        self.bot = bot
        self.cache: dict[str, dict] = {}
        self._load_local()

    def _mongo_col(self):
        client = getattr(self.bot, "mongo_client", None)
        if client is None:
            return None
        try:
            return client["reSwan"]["music_settings"]
        except Exception:
            return None

    def _load_local(self) -> None:
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    self.cache = data
            except Exception:
                self.cache = {}

    def _save_local(self) -> None:
        try:
            os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as handle:
                json.dump(self.cache, handle, indent=2)
        except Exception:
            pass

    def get(self, guild_id: int) -> dict:
        key = str(guild_id)
        if key not in self.cache:
            col = self._mongo_col()
            loaded: Optional[dict] = None
            if col is not None:
                try:
                    doc = col.find_one({"_id": key})
                    if doc and isinstance(doc.get("data"), dict):
                        loaded = doc["data"]
                except Exception:
                    pass
            base = default_guild_audio_config()
            if isinstance(loaded, dict):
                base.update(loaded)
            self.cache[key] = base
        else:
            base = default_guild_audio_config()
            base.update(self.cache[key])
            self.cache[key] = base
        return self.cache[key]

    def save(self, guild_id: int) -> None:
        key = str(guild_id)
        cfg = self.get(guild_id)
        self._save_local()
        col = self._mongo_col()
        if col is not None:
            try:
                col.replace_one({"_id": key}, {"_id": key, "data": cfg}, upsert=True)
            except Exception:
                pass
