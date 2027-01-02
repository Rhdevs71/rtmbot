from typing import Optional
from .common import *
from .typography import clean_display_text

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_BADGE_CATALOG_PATH = os.path.join(_BASE_DIR, "assets", "badges", "catalog.json")
_BOT_LOGO_FALLBACK_PATH = os.path.join(_BASE_DIR, "assets", "logo", "rtm_logo_branded.jpg")
_ASSET_FONTS_DIR = os.path.join(_BASE_DIR, "assets", "fonts")

_CATALOG_CACHE = None
_CATALOG_MAP_CACHE = None
_BADGE_IMG_CACHE = {}

_BADGE_SHORT_LABELS = {
    "exp_100": "EXP 100",
    "exp_1k": "EXP 1K",
    "exp_5k": "EXP 5K",
    "exp_10k": "EXP 10K",
    "exp_25k": "EXP 25K",
    "exp_100k": "EXP 100K",
    "exp_500k": "EXP 500K",
    "exp_1m": "EXP 1M",
    "wealth_10k": "10K",
    "wealth_50k": "50K",
    "wealth_100k": "SULTAN",
    "wealth_250k": "SULTAN+",
    "wealth_1m": "RAJA RSWN",
    "voice_1h": "VOICE",
    "voice_10h": "VOICE 10H",
    "voice_100h": "VOICE 100H",
    "voice_500h": "VOICE 500H",
    "chat_100": "CHAT 100",
    "chat_1k": "CHAT 1K",
    "chat_5k": "CHAT 5K",
    "chat_25k": "CHAT 25K",
    "streak_7": "STREAK",
    "streak_30": "STREAK 30",
    "streak_100": "STREAK 100",
    "daily_30": "DAILY 30",
    "booster": "BOOSTER",
    "veteran_2022": "VETERAN",
    "veteran_2023": "VETERAN",
    "veteran_2024": "VETERAN",
    "night_owl": "NIGHTOWL",
    "royal": "ROYAL",
    "champion": "CHAMPION",
    "top1_weekly": "TOP 1 WK",
    "cyber_bot": "CYBERBOT",
    "phantom_skull": "PHANTOM",
    "royal_flame": "FLAME",
    "starlight_gem": "STAR GEM",
    "chill_peace": "CHILL",
    "mystery": "MYSTERY",
    "event_star": "EVENT",
    "quest_hunter": "QUEST",
    "locked": "LOCKED",
}

_SHOP_NAME_TO_BADGE_ID = {
    "cyber bot": "cyber_bot",
    "chill peace": "chill_peace",
    "phantom skull": "phantom_skull",
    "royal flame": "royal_flame",
    "starlight gem": "starlight_gem",
}

_LEGACY_EMOJI_TO_BADGE_ID = {
    "🤖": "cyber_bot",
    "✌️": "chill_peace",
    "💀": "phantom_skull",
    "🔥": "royal_flame",
    "💎": "starlight_gem",
    "🥉": "exp_5k",
    "🥈": "exp_10k",
    "🥇": "exp_25k",
    "⚡": "exp_1k",
    "👑": "royal",
    "🌟": "event_star",
    "🦊": "mystery",
    "🐉": "mystery",
}

_AUTO_PRIORITY_GROUPS = [
    ("booster", ["booster"]),
    ("top1", ["top1_weekly"]),
    ("exp", ["exp_1m", "exp_500k", "exp_100k", "exp_25k", "exp_10k", "exp_5k", "exp_1k", "exp_100"]),
    ("wealth", ["wealth_1m", "wealth_250k", "wealth_100k", "wealth_50k", "wealth_10k"]),
    ("voice", ["voice_500h", "voice_100h", "voice_10h", "voice_1h"]),
    ("chat", ["chat_25k", "chat_5k", "chat_1k", "chat_100"]),
    ("veteran", ["veteran_2022", "veteran_2023", "veteran_2024"]),
    ("streak", ["streak_100", "streak_30", "daily_30", "streak_7"]),
    ("special", ["royal", "champion", "night_owl"]),
    ("shop", ["starlight_gem", "royal_flame", "phantom_skull", "cyber_bot", "chill_peace", "mystery"]),
    ("event", ["quest_hunter", "event_star"]),
]


def get_badge_catalog() -> list:
    global _CATALOG_CACHE, _CATALOG_MAP_CACHE
    if _CATALOG_CACHE is None:
        try:
            with open(_BADGE_CATALOG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            _CATALOG_CACHE = data if isinstance(data, list) else []
        except Exception:
            _CATALOG_CACHE = []
        _CATALOG_MAP_CACHE = {str(item.get("id")): item for item in _CATALOG_CACHE if item.get("id")}
    return _CATALOG_CACHE


def get_badge_map() -> dict:
    if _CATALOG_MAP_CACHE is None:
        get_badge_catalog()
    return _CATALOG_MAP_CACHE or {}


def get_badge_short_label(badge_id: str) -> str:
    bid = str(badge_id or "").strip()
    if bid in _BADGE_SHORT_LABELS:
        return _BADGE_SHORT_LABELS[bid]
    entry = get_badge_map().get(bid, {})
    return clean_display_text(entry.get("name") or bid, fallback="BADGE").upper()[:10]


def badge_id_from_shop_item(item: dict) -> Optional[str]:
    if not isinstance(item, dict):
        return None
    explicit = str(item.get("badge_id") or "").strip()
    if explicit and explicit in get_badge_map():
        return explicit
    name_key = str(item.get("name") or "").strip().lower()
    if name_key in _SHOP_NAME_TO_BADGE_ID:
        return _SHOP_NAME_TO_BADGE_ID[name_key]
    emoji_val = str(item.get("emoji") or "").strip()
    if emoji_val in _LEGACY_EMOJI_TO_BADGE_ID:
        return _LEGACY_EMOJI_TO_BADGE_ID[emoji_val]
    return None


def evaluate_user_badges(
    member_or_user,
    guild: Optional[discord.Guild],
    user_data: dict,
    balance: int = 0,
    weekly_top1_id: Optional[str] = None,
    top3_ids: Optional[set] = None,
) -> list:
    if not isinstance(user_data, dict):
        return []

    catalog_map = get_badge_map()
    unlocked = list(user_data.get("unlocked_badges") or [])
    unlocked_set = {str(b) for b in unlocked if str(b) in catalog_map and str(b) != "locked"}

    def _unlock(bid: str):
        if bid in catalog_map and bid != "locked" and bid not in unlocked_set:
            unlocked_set.add(bid)
            unlocked.append(bid)

    exp_val = int(user_data.get("exp", 0) or 0)
    level_val = int(user_data.get("level", 0) or 0)
    voice_sec = int(user_data.get("voice_time", 0) or 0)
    msg_cnt = int(user_data.get("msg_count", 0) or 0)
    peak_bal = max(int(user_data.get("peak_balance", 0) or 0), int(balance or 0))
    user_data["peak_balance"] = peak_bal
    best_streak = max(int(user_data.get("best_streak", 0) or 0), int(user_data.get("daily_streak", 0) or 0))
    daily_cnt = int(user_data.get("daily_count", 0) or 0)

    for entry in get_badge_catalog():
        bid = str(entry.get("id") or "")
        cat = str(entry.get("category") or "")
        thr = entry.get("threshold")
        if thr is None:
            continue
        thr_val = int(thr)
        if cat == "exp" and exp_val >= thr_val:
            _unlock(bid)
        elif cat == "wealth" and peak_bal >= thr_val:
            _unlock(bid)
        elif cat == "voice" and voice_sec >= thr_val:
            _unlock(bid)
        elif cat == "chat" and msg_cnt >= thr_val:
            _unlock(bid)
        elif cat == "streak":
            if bid == "daily_30" and daily_cnt >= thr_val:
                _unlock(bid)
            elif bid.startswith("streak_") and best_streak >= thr_val:
                _unlock(bid)

    if getattr(member_or_user, "premium_since", None) is not None or user_data.get("is_booster"):
        user_data["is_booster"] = True
        _unlock("booster")

    joined_at = getattr(member_or_user, "joined_at", None)
    if joined_at is not None:
        j_year = joined_at.year
        if j_year <= 2022:
            _unlock("veteran_2022")
        elif j_year == 2023:
            _unlock("veteran_2023")
        elif j_year == 2024:
            _unlock("veteran_2024")

    owned_titles = {str(t).upper() for t in (user_data.get("owned_titles") or [])}
    active_title = str(user_data.get("custom_title") or "").upper()
    if user_data.get("night_owl_active") or "NIGHT OWL" in owned_titles or active_title == "NIGHT OWL":
        _unlock("night_owl")

    is_admin_role = False
    if guild and member_or_user:
        if getattr(guild, "owner_id", None) == getattr(member_or_user, "id", None):
            is_admin_role = True
        else:
            perms = getattr(member_or_user, "guild_permissions", None)
            if perms and getattr(perms, "administrator", False):
                is_admin_role = True
    if level_val >= 25 or "SULTAN SERVER" in owned_titles or active_title == "SULTAN SERVER" or is_admin_role:
        _unlock("royal")

    uid_str = str(getattr(member_or_user, "id", "") or "")
    if int(user_data.get("giveaway_wins", 0) or 0) >= 1 or (top3_ids and uid_str in top3_ids):
        _unlock("champion")
    if weekly_top1_id and uid_str == str(weekly_top1_id):
        _unlock("top1_weekly")
    if int(user_data.get("quests_completed", 0) or 0) >= 1:
        _unlock("quest_hunter")
    if int(user_data.get("giveaway_entries", 0) or 0) >= 1 or int(user_data.get("giveaway_wins", 0) or 0) >= 1:
        _unlock("event_star")

    for legacy_b in (user_data.get("badges") or []):
        sb = str(legacy_b or "").strip()
        if sb in catalog_map and sb != "locked":
            _unlock(sb)
        elif sb in _LEGACY_EMOJI_TO_BADGE_ID:
            _unlock(_LEGACY_EMOJI_TO_BADGE_ID[sb])

    user_data["unlocked_badges"] = unlocked
    return unlocked


def select_display_badges(
    user_data: dict,
    max_badges: int = 6,
    prioritize_ids: Optional[list] = None,
) -> list:
    if not isinstance(user_data, dict):
        return []

    catalog_map = get_badge_map()
    unlocked = [str(b) for b in (user_data.get("unlocked_badges") or []) if str(b) in catalog_map and str(b) != "locked"]
    unlocked_set = set(unlocked)

    chosen_ids = []
    for pid in (prioritize_ids or []):
        spid = str(pid)
        if spid in catalog_map and spid != "locked" and (spid in unlocked_set or spid == "booster"):
            if spid not in chosen_ids:
                chosen_ids.append(spid)

    equipped = [str(b) for b in (user_data.get("equipped_badges") or []) if str(b) in unlocked_set]
    if equipped:
        for bid in equipped:
            if bid not in chosen_ids:
                chosen_ids.append(bid)
            if len(chosen_ids) >= max_badges:
                break
        return [catalog_map[bid] for bid in chosen_ids[:max_badges] if bid in catalog_map]

    for _, tier_ids in _AUTO_PRIORITY_GROUPS:
        if len(chosen_ids) >= max_badges:
            break
        for bid in tier_ids:
            if bid in unlocked_set and bid not in chosen_ids:
                chosen_ids.append(bid)
                break

    for bid in unlocked:
        if len(chosen_ids) >= max_badges:
            break
        if bid not in chosen_ids:
            chosen_ids.append(bid)

    return [catalog_map[bid] for bid in chosen_ids[:max_badges] if bid in catalog_map]


def compute_member_badge_entries(
    guild: Optional[discord.Guild],
    member_or_user,
    exp: int = 0,
    level: int = 0,
    balance: int = 0,
    max_badges: int = 6,
    prioritize_ids: Optional[list] = None,
) -> list:
    lvl_path = os.path.join(_BASE_DIR, "data", "level_data.json")
    bank_path = os.path.join(_BASE_DIR, "data", "bank_data.json")
    user_data = {"exp": int(exp or 0), "level": int(level or 0), "badges": []}
    resolved_balance = int(balance or 0)
    weekly_top1_id = None
    top3_ids = set()

    try:
        if guild and os.path.isfile(lvl_path):
            with open(lvl_path, "r", encoding="utf-8") as f:
                all_lvl = json.load(f)
            g_data = all_lvl.get(str(guild.id), {}) if isinstance(all_lvl, dict) else {}
            if isinstance(g_data, dict):
                raw_u = g_data.get(str(getattr(member_or_user, "id", "")))
                if isinstance(raw_u, dict):
                    user_data = dict(raw_u)
                    if exp:
                        user_data["exp"] = max(int(user_data.get("exp", 0) or 0), int(exp))
                    if level:
                        user_data["level"] = max(int(user_data.get("level", 0) or 0), int(level))
                sorted_exp = sorted(
                    ((uid, d) for uid, d in g_data.items() if isinstance(d, dict)),
                    key=lambda x: x[1].get("exp", 0),
                    reverse=True,
                )
                top3_ids = {uid for uid, _ in sorted_exp[:3]}
                sorted_wk = sorted(
                    ((uid, d) for uid, d in g_data.items() if isinstance(d, dict) and d.get("weekly_exp", 0) > 0),
                    key=lambda x: x[1].get("weekly_exp", 0),
                    reverse=True,
                )
                if sorted_wk:
                    weekly_top1_id = sorted_wk[0][0]
    except Exception:
        pass

    try:
        if member_or_user and os.path.isfile(bank_path):
            with open(bank_path, "r", encoding="utf-8") as f:
                all_bank = json.load(f)
            b_user = all_bank.get(str(getattr(member_or_user, "id", "")), {}) if isinstance(all_bank, dict) else {}
            if isinstance(b_user, dict):
                resolved_balance = max(resolved_balance, int(b_user.get("balance", 0) or 0))
    except Exception:
        pass

    evaluate_user_badges(
        member_or_user=member_or_user,
        guild=guild,
        user_data=user_data,
        balance=resolved_balance,
        weekly_top1_id=weekly_top1_id,
        top3_ids=top3_ids,
    )
    return select_display_badges(user_data, max_badges=max_badges, prioritize_ids=prioritize_ids)


async def resolve_bot_logo_bytes(bot: Optional[discord.Client]) -> Optional[bytes]:
    if bot and getattr(bot, "user", None) and getattr(bot.user, "display_avatar", None):
        try:
            av = bot.user.display_avatar
            if hasattr(av, "replace"):
                return await av.replace(size=256, format="png").read()
            return await av.with_format("png").with_size(256).read()
        except Exception:
            pass
    if os.path.isfile(_BOT_LOGO_FALLBACK_PATH):
        try:
            with open(_BOT_LOGO_FALLBACK_PATH, "rb") as f:
                return f.read()
        except Exception:
            pass
    return None


def _load_badge_rgba(file_rel_or_abs: str, size: int) -> Optional[Image.Image]:
    if not file_rel_or_abs:
        return None
    full_path = file_rel_or_abs if os.path.isabs(file_rel_or_abs) else os.path.join(_BASE_DIR, file_rel_or_abs)
    if not os.path.isfile(full_path):
        return None
    cache_key = (full_path, int(size))
    if cache_key in _BADGE_IMG_CACHE:
        return _BADGE_IMG_CACHE[cache_key]
    try:
        im = Image.open(full_path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        _BADGE_IMG_CACHE[cache_key] = im
        return im
    except Exception:
        return None


def _load_sans_font(size: int, bold: bool = False):
    fn = "arialbd.ttf" if bold else "arial.ttf"
    p = os.path.join(_ASSET_FONTS_DIR, fn)
    try:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    except Exception:
        pass
    return ImageFont.load_default()


def draw_circular_bot_stamp(
    canvas: Image.Image,
    cx: int,
    cy: int,
    radius: int,
    logo_bytes: Optional[bytes],
    ring_outer_color: tuple = (212, 175, 55, 255),
    ring_inner_color: tuple = (40, 32, 28, 255),
    grayscale: bool = False,
):
    d = radius * 2
    draw = ImageDraw.Draw(canvas)
    draw.ellipse([(cx - radius - 4, cy - radius - 4), (cx + radius + 4, cy + radius + 4)], fill=ring_inner_color, outline=ring_outer_color, width=3)

    if logo_bytes:
        try:
            logo_im = Image.open(io.BytesIO(logo_bytes)).convert("RGBA").resize((d, d), Image.Resampling.LANCZOS)
            if grayscale:
                gray = logo_im.convert("L").convert("RGBA")
                logo_im = Image.blend(logo_im, gray, 0.55)
            mask = Image.new("L", (d, d), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, d, d), fill=255)
            canvas.paste(logo_im, (cx - radius, cy - radius), mask)
            draw.ellipse([(cx - radius, cy - radius), (cx + radius, cy + radius)], outline=ring_outer_color, width=2)
            return
        except Exception:
            pass

    draw.ellipse([(cx - radius, cy - radius), (cx + radius, cy + radius)], fill=ring_inner_color, outline=ring_outer_color, width=2)


def draw_badge_strip(
    canvas: Image.Image,
    center_x: int,
    top_y: int,
    badge_entries: list,
    icon_size: int = 44,
    gap: int = 12,
    label_color: tuple = (120, 102, 82, 255),
    label_size: int = 10,
):
    entries = list(badge_entries or [])[:6]
    if not entries:
        return
    draw = ImageDraw.Draw(canvas)
    lbl_font = _load_sans_font(label_size, bold=True)
    n = len(entries)
    total_w = n * icon_size + max(0, n - 1) * gap
    start_x = int(center_x - total_w / 2)

    for idx, entry in enumerate(entries):
        bid = str(entry.get("id") or "")
        bx = start_x + idx * (icon_size + gap)
        icon_im = _load_badge_rgba(entry.get("file", ""), icon_size)
        if icon_im is not None:
            mask = Image.new("L", (icon_size, icon_size), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, icon_size - 1, icon_size - 1), fill=255)
            canvas.paste(icon_im, (bx, top_y), mask)
        else:
            draw.ellipse([(bx, top_y), (bx + icon_size, top_y + icon_size)], fill=(70, 75, 90, 255))

        lbl = get_badge_short_label(bid)
        bbox = lbl_font.getbbox(lbl)
        lw = bbox[2] - bbox[0]
        draw.text((bx + (icon_size - lw) // 2, top_y + icon_size + 5), lbl, font=lbl_font, fill=label_color)
