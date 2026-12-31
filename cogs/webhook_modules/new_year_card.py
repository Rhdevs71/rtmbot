import asyncio
import copy
import io
import json
import os
import re
from datetime import datetime, timedelta
from typing import Optional
import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont
import pytz
from cogs.v2_layout import build_v2_card, edit_v2_message, send_v2_message
from cogs.card_generator_modules.typography import clean_display_text, resolve_guild_owner_name


WIB_TZ = pytz.timezone("Asia/Jakarta")

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(os.path.dirname(_MODULE_DIR))
NEWYEAR_BG_PATH = os.path.join(_ROOT_DIR, "assets", "newyear", "template_gold.jpg")
NEWYEAR_DATA_FILE = os.path.join(_ROOT_DIR, "data", "newyear_broadcast.json")

FONT_SCRIPT_PATH = os.path.join(_ROOT_DIR, "assets", "fonts", "GreatVibes-Regular.ttf")
FONT_SANS_BOLD_PATH = os.path.join(_ROOT_DIR, "assets", "fonts", "Poppins-SemiBold.ttf")
FONT_SANS_REG_PATH = os.path.join(_ROOT_DIR, "assets", "fonts", "Poppins-Regular.ttf")
FONT_SERIF_BOLD_PATH = os.path.join(_ROOT_DIR, "assets", "fonts", "georgiab.ttf")
FONT_FALLBACK_BOLD = os.path.join(_ROOT_DIR, "assets", "fonts", "arialbd.ttf")
FONT_FALLBACK_REG = os.path.join(_ROOT_DIR, "assets", "fonts", "arial.ttf")

DEFAULT_NEWYEAR_HEADLINE = "Selamat Tahun Baru"
DEFAULT_NEWYEAR_CARD_TEXT = (
    "Kami segenap keluarga besar $nameserver$ mengucapkan selamat tahun baru. "
    "Semoga 2027 membawa kesehatan, rezeki, dan cerita seru baru untuk kita semua."
)
DEFAULT_NEWYEAR_MSG_TEXT = (
    "🎉 **Selamat Tahun Baru 2027, Warga $nameserver$!**\n"
    "Kami segenap keluarga besar **$nameserver$** mengucapkan selamat menyambut tahun baru 2027. "
    "Semoga tahun ini membawa kesehatan, rezeki yang melimpah, dan semakin banyak cerita seru bersama!"
)
DEFAULT_SCHEDULED_WIB = "2027-01-01T00:00:00+07:00"


def _load_font(primary_path: str, fallback_path: str, size: int):
    for p in (primary_path, fallback_path):
        if p and os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def resolve_newyear_placeholders(template_text: str, server_name: str, owner_name: str) -> str:
    text = str(template_text or "")
    for token in ("$nameserver$", "{server}", "{server_name}", "$server$"):
        text = text.replace(token, server_name)
    for token in ("$owner$", "{owner}", "{owner_name}"):
        text = text.replace(token, owner_name)
    return text


def parse_wib_datetime_input(raw: str, now_wib: Optional[datetime] = None) -> Optional[datetime]:
    txt = str(raw or "").strip()
    if not txt:
        return None
    ref = now_wib.astimezone(WIB_TZ) if now_wib else datetime.now(WIB_TZ)
    txt_clean = re.sub(r"\s*wib\s*$", "", txt, flags=re.IGNORECASE).strip()

    for fmt in ("%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            dt = datetime.strptime(txt_clean, fmt)
            return WIB_TZ.localize(dt)
        except ValueError:
            pass

    m_hm = re.fullmatch(r"(\d{1,2})[:.](\d{2})", txt_clean)
    if m_hm:
        hh, mm = int(m_hm.group(1)), int(m_hm.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            cand = ref.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if cand <= ref:
                cand = cand + timedelta(days=1)
            return cand

    try:
        parsed = datetime.fromisoformat(txt_clean)
        if parsed.tzinfo is None:
            return WIB_TZ.localize(parsed)
        return parsed.astimezone(WIB_TZ)
    except Exception:
        return None


def _draw_tracked_text(draw: ImageDraw.ImageDraw, pos: tuple, text: str, font, fill, tracking: int = 4):
    x, y = pos
    cur_x = float(x)
    for ch in text:
        draw.text((cur_x, y), ch, font=font, fill=fill)
        try:
            adv = font.getlength(ch)
        except Exception:
            bb = draw.textbbox((0, 0), ch, font=font)
            adv = bb[2] - bb[0]
        cur_x += adv + (0 if ch == " " else tracking)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list:
    paragraphs = str(text or "").splitlines() or [""]
    lines = []
    for para in paragraphs:
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            bb = draw.textbbox((0, 0), cand, font=font)
            if (bb[2] - bb[0]) <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def _extract_initials(name: str, max_chars: int = 2) -> str:
    clean = re.sub(r"[^A-Za-z0-9\s]", " ", str(name or "")).strip()
    parts = [p for p in clean.split() if p]
    if not parts:
        return "S"
    if max_chars == 1:
        return parts[0][0].upper()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return parts[0][:2].upper()


def _draw_double_ring_avatar(
    base: Image.Image,
    center_x: int,
    center_y: int,
    diameter: int,
    avatar_bytes: Optional[bytes],
    fallback_initials: str,
):
    scale = 2
    hi_size = diameter * scale + 28
    ring_layer = Image.new("RGBA", (hi_size, hi_size), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring_layer)
    cx = hi_size // 2
    cy = hi_size // 2
    r_inner = (diameter * scale) // 2

    rd.ellipse(
        (cx - r_inner - 7, cy - r_inner - 7, cx + r_inner + 7, cy + r_inner + 7),
        outline=(212, 182, 114, 150),
        width=2,
    )
    rd.ellipse(
        (cx - r_inner - 2, cy - r_inner - 2, cx + r_inner + 2, cy + r_inner + 2),
        outline=(235, 206, 138, 235),
        width=3,
    )

    loaded_av = None
    if avatar_bytes:
        try:
            loaded_av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
        except Exception:
            loaded_av = None

    inner_px = r_inner * 2
    if loaded_av is not None:
        loaded_av = loaded_av.resize((inner_px, inner_px), Image.Resampling.LANCZOS)
        mask = Image.new("L", (inner_px, inner_px), 0)
        md = ImageDraw.Draw(mask)
        md.ellipse((0, 0, inner_px - 1, inner_px - 1), fill=255)
        ring_layer.paste(loaded_av, (cx - r_inner, cy - r_inner), mask)
    else:
        rd.ellipse(
            (cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner),
            fill=(16, 26, 46, 255),
        )
        f_init = _load_font(FONT_SERIF_BOLD_PATH, FONT_FALLBACK_BOLD, max(24, int(inner_px * 0.44)))
        bb = rd.textbbox((0, 0), fallback_initials, font=f_init)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        rd.text(
            (cx - tw / 2 - bb[0], cy - th / 2 - bb[1]),
            fallback_initials,
            font=f_init,
            fill=(238, 213, 149, 255),
        )

    final_d = hi_size // scale
    badge = ring_layer.resize((final_d, final_d), Image.Resampling.LANCZOS)
    base.alpha_composite(badge, (center_x - final_d // 2, center_y - final_d // 2))


def render_new_year_card_sync(
    server_name: str,
    greeting_text: str,
    headline: str = DEFAULT_NEWYEAR_HEADLINE,
    server_icon_bytes: Optional[bytes] = None,
    owner_name: Optional[str] = None,
    owner_icon_bytes: Optional[bytes] = None,
    owner_role_label: str = "OWNER SERVER",
    show_owner: bool = True,
) -> bytes:
    if os.path.isfile(NEWYEAR_BG_PATH):
        canvas = Image.open(NEWYEAR_BG_PATH).convert("RGBA")
    else:
        canvas = Image.new("RGBA", (1344, 756), (11, 20, 35, 255))

    w, h = canvas.size
    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    fade_end = int(w * 0.66)
    for x in range(fade_end):
        t = x / max(1, fade_end)
        alpha = int(155 * ((1.0 - t) ** 1.35))
        if alpha > 0:
            sd.line([(x, 0), (x, h)], fill=(7, 14, 27, alpha))
    canvas.alpha_composite(scrim)

    pad_x = int(w * 0.068)
    srv_d = int(h * 0.125)
    srv_cx = pad_x + srv_d // 2
    srv_cy = int(h * 0.145)
    _draw_double_ring_avatar(
        canvas,
        srv_cx,
        srv_cy,
        srv_d,
        server_icon_bytes,
        _extract_initials(server_name, max_chars=1),
    )

    draw = ImageDraw.Draw(canvas)
    hdr_x = pad_x + srv_d + int(w * 0.022)
    max_hdr_w = int(w * 0.56) - hdr_x

    srv_font_size = max(24, int(h * 0.044))
    f_srv = _load_font(FONT_SANS_BOLD_PATH, FONT_FALLBACK_BOLD, srv_font_size)
    while srv_font_size > 18:
        bb = draw.textbbox((0, 0), server_name, font=f_srv)
        if (bb[2] - bb[0]) <= max_hdr_w:
            break
        srv_font_size -= 2
        f_srv = _load_font(FONT_SANS_BOLD_PATH, FONT_FALLBACK_BOLD, srv_font_size)

    f_sub = _load_font(FONT_SANS_REG_PATH, FONT_FALLBACK_REG, max(12, int(h * 0.019)))
    draw.text((hdr_x, srv_cy - int(h * 0.040)), server_name, font=f_srv, fill=(255, 255, 255, 255))
    _draw_tracked_text(
        draw,
        (hdr_x, srv_cy + int(h * 0.014)),
        "SERVER DISCORD",
        font=f_sub,
        fill=(212, 182, 114, 240),
        tracking=4,
    )

    head_size = max(56, int(h * 0.132))
    f_script = _load_font(FONT_SCRIPT_PATH, FONT_SERIF_BOLD_PATH, head_size)
    max_head_w = int(w * 0.58)
    while head_size > 40:
        bb = draw.textbbox((0, 0), headline, font=f_script)
        if (bb[2] - bb[0]) <= max_head_w:
            break
        head_size -= 4
        f_script = _load_font(FONT_SCRIPT_PATH, FONT_SERIF_BOLD_PATH, head_size)

    head_y = int(h * 0.275)
    draw.text((pad_x, head_y), headline, font=f_script, fill=(238, 213, 149, 255))

    div_y = int(h * 0.485)
    div_end_x = pad_x + int(w * 0.098)
    draw.line([(pad_x, div_y), (div_end_x, div_y)], fill=(212, 182, 114, 235), width=2)
    dm_x = div_end_x + 14
    dm_r = 4
    draw.polygon(
        [(dm_x, div_y - dm_r), (dm_x + dm_r, div_y), (dm_x, div_y + dm_r), (dm_x - dm_r, div_y)],
        fill=(238, 213, 149, 255),
    )

    msg_font_size = max(18, int(h * 0.031))
    f_body = _load_font(FONT_SANS_REG_PATH, FONT_FALLBACK_REG, msg_font_size)
    max_body_w = int(w * 0.49)
    lines = _wrap_text(draw, greeting_text, f_body, max_body_w)
    if len(lines) > 4:
        msg_font_size = max(15, int(h * 0.026))
        f_body = _load_font(FONT_SANS_REG_PATH, FONT_FALLBACK_REG, msg_font_size)
        lines = _wrap_text(draw, greeting_text, f_body, max_body_w)

    body_y = int(h * 0.540)
    line_step = int(msg_font_size * 1.48)
    for idx, ln in enumerate(lines[:5]):
        draw.text((pad_x, body_y + idx * line_step), ln, font=f_body, fill=(228, 234, 244, 255))

    if show_owner and owner_name:
        own_d = int(h * 0.088)
        own_cx = pad_x + own_d // 2
        own_cy = int(h * 0.878)
        _draw_double_ring_avatar(
            canvas,
            own_cx,
            own_cy,
            own_d,
            owner_icon_bytes,
            _extract_initials(owner_name, max_chars=2),
        )
        draw = ImageDraw.Draw(canvas)
        ox = pad_x + own_d + int(w * 0.018)
        f_own = _load_font(FONT_SANS_BOLD_PATH, FONT_FALLBACK_BOLD, max(16, int(h * 0.029)))
        f_olbl = _load_font(FONT_SANS_REG_PATH, FONT_FALLBACK_REG, max(11, int(h * 0.0165)))
        draw.text((ox, own_cy - int(h * 0.029)), owner_name, font=f_own, fill=(255, 255, 255, 255))
        _draw_tracked_text(
            draw,
            (ox, own_cy + int(h * 0.009)),
            owner_role_label.upper(),
            font=f_olbl,
            fill=(212, 182, 114, 240),
            tracking=4,
        )

    out_buf = io.BytesIO()
    canvas.convert("RGB").save(out_buf, format="JPEG", quality=92, optimize=True, progressive=True)
    out_buf.seek(0)
    return out_buf.getvalue()


async def _fetch_image_bytes(url: Optional[str]) -> Optional[bytes]:
    if not url:
        return None
    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(str(url)) as resp:
                if resp.status == 200:
                    raw = await resp.read()
                    if raw and len(raw) <= 6 * 1024 * 1024:
                        return raw
    except Exception:
        pass
    return None


def _is_channel_public_for_everyone(channel: discord.abc.GuildChannel, guild: discord.Guild) -> bool:
    try:
        ow = channel.overwrites_for(guild.default_role)
        if ow.view_channel is False:
            return False
        perms = channel.permissions_for(guild.default_role)
        return bool(perms.view_channel)
    except Exception:
        return True


def _bot_can_send_media(channel: discord.abc.GuildChannel, guild: discord.Guild) -> bool:
    try:
        me = getattr(guild, "me", None)
        if not me:
            return True
        perms = channel.permissions_for(me)
        return bool(perms.view_channel and perms.send_messages and perms.attach_files)
    except Exception:
        return False


def find_safe_public_channel(guild: discord.Guild) -> Optional[discord.TextChannel]:
    if not guild:
        return None
    candidates = [
        ch for ch in getattr(guild, "text_channels", [])
        if _bot_can_send_media(ch, guild) and _is_channel_public_for_everyone(ch, guild)
    ]
    if not candidates:
        return None

    priority_keywords = ("pengumuman", "announcement", "announce", "info", "news", "lobby", "general", "chat", "utama")
    for kw in priority_keywords:
        for ch in candidates:
            if kw in ch.name.lower():
                return ch

    sys_ch = getattr(guild, "system_channel", None)
    if sys_ch in candidates:
        return sys_ch

    return candidates[0]


async def resolve_bot_owner_for_newyear(bot) -> tuple[str, Optional[bytes]]:
    candidate_ids = []
    owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID")
    if owner_env and str(owner_env).isdigit():
        candidate_ids.append(int(owner_env))
    if getattr(bot, "owner_id", None):
        candidate_ids.append(int(bot.owner_id))
    for oid in (getattr(bot, "owner_ids", None) or ()):
        candidate_ids.append(int(oid))
    if not candidate_ids and hasattr(bot, "application_info"):
        try:
            info = await bot.application_info()
            if getattr(info, "owner", None):
                candidate_ids.append(int(info.owner.id))
        except Exception:
            pass
    candidate_ids.append(1000737066822410311)

    for oid in candidate_ids:
        user = bot.get_user(oid)
        if not user and hasattr(bot, "fetch_user"):
            try:
                user = await bot.fetch_user(oid)
            except Exception:
                user = None
        if user:
            name = clean_display_text(getattr(user, "display_name", None) or getattr(user, "name", None), fallback="Owner Bot")
            av_url = str(user.display_avatar.with_format("png").with_size(256).url) if getattr(user, "display_avatar", None) else None
            av_bytes = await _fetch_image_bytes(av_url)
            return name, av_bytes
    return "Owner Bot", None


async def resolve_guild_owner_for_newyear(bot, guild: Optional[discord.Guild]) -> tuple[str, Optional[bytes]]:
    if not guild:
        return "Owner Server", None
    owner = getattr(guild, "owner", None)
    owner_id = getattr(guild, "owner_id", None)
    if owner is None and owner_id:
        owner = guild.get_member(owner_id)
        if owner is None and hasattr(guild, "fetch_member"):
            try:
                owner = await guild.fetch_member(owner_id)
            except Exception:
                owner = None
        if owner is None and bot is not None:
            owner = bot.get_user(owner_id)
            if owner is None and hasattr(bot, "fetch_user"):
                try:
                    owner = await bot.fetch_user(owner_id)
                except Exception:
                    owner = None
    if owner is not None:
        raw_name = getattr(owner, "display_name", None) or getattr(owner, "global_name", None) or getattr(owner, "name", None)
        name = clean_display_text(raw_name, fallback="Owner Server")
        av_url = str(owner.display_avatar.with_format("png").with_size(256).url) if getattr(owner, "display_avatar", None) else None
        av_bytes = await _fetch_image_bytes(av_url)
        return name, av_bytes
    fallback_name = await resolve_guild_owner_name(bot, guild)
    return fallback_name, None


class NewYearBroadcastStore:
    def __init__(self, bot):
        self.bot = bot
        self._col = None
        self._ensure_mongo()

    def _ensure_mongo(self):
        if self._col is not None:
            return
        client = getattr(self.bot, "mongo_client", None)
        if not client:
            mongo_uri = os.getenv("MONGO_URI") or os.getenv("MONGODB_URI")
            if mongo_uri:
                try:
                    import pymongo
                    client = pymongo.MongoClient(mongo_uri)
                except Exception:
                    client = None
        if client is not None:
            try:
                self._col = client["reSwan"]["newyear_broadcast"]
            except Exception:
                pass

    @staticmethod
    def default_config() -> dict:
        return {
            "enabled": False,
            "scheduled_wib": DEFAULT_SCHEDULED_WIB,
            "headline": DEFAULT_NEWYEAR_HEADLINE,
            "card_text": DEFAULT_NEWYEAR_CARD_TEXT,
            "message_text": DEFAULT_NEWYEAR_MSG_TEXT,
            "owner_mode": "server",
            "ping_everyone": False,
            "channel_map": {},
            "skipped_guilds": [],
            "sent_guilds": [],
        }

    def load_config(self) -> dict:
        default_cfg = self.default_config()
        self._ensure_mongo()
        if self._col is not None:
            try:
                doc = self._col.find_one({"_id": "newyear_config"})
                if isinstance(doc, dict) and isinstance(doc.get("data"), dict):
                    merged = {**default_cfg, **doc["data"]}
                    return merged
            except Exception:
                pass
        if os.path.isfile(NEWYEAR_DATA_FILE):
            try:
                with open(NEWYEAR_DATA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return {**default_cfg, **data}
            except Exception:
                pass
        return default_cfg

    def save_config(self, cfg: dict):
        snapshot = copy.deepcopy(cfg)
        try:
            os.makedirs(os.path.dirname(NEWYEAR_DATA_FILE), exist_ok=True)
            with open(NEWYEAR_DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=4)
        except Exception:
            pass
        self._ensure_mongo()
        if self._col is not None:
            try:
                self._col.replace_one(
                    {"_id": "newyear_config"},
                    {"_id": "newyear_config", "data": snapshot},
                    upsert=True,
                )
            except Exception:
                pass

    def mark_guild_sent(self, cfg: dict, guild_id: int):
        gid_str = str(guild_id)
        sent = cfg.setdefault("sent_guilds", [])
        if gid_str not in sent:
            sent.append(gid_str)
        self._ensure_mongo()
        if self._col is not None:
            try:
                self._col.update_one(
                    {"_id": "newyear_config"},
                    {"$addToSet": {"data.sent_guilds": gid_str}},
                    upsert=True,
                )
            except Exception:
                pass
        try:
            os.makedirs(os.path.dirname(NEWYEAR_DATA_FILE), exist_ok=True)
            with open(NEWYEAR_DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=4)
        except Exception:
            pass


async def render_guild_newyear_png(bot, guild: discord.Guild, cfg: dict) -> tuple[bytes, str, str]:
    srv_name = clean_display_text(getattr(guild, "name", None), fallback="Server Discord")
    srv_icon_url = str(guild.icon.with_format("png").with_size(256).url) if getattr(guild, "icon", None) else None

    owner_mode = str(cfg.get("owner_mode") or "server").lower()
    if owner_mode == "bot":
        owner_task = resolve_bot_owner_for_newyear(bot)
        owner_label = "OWNER BOT"
        show_owner = True
    elif owner_mode == "off":
        async def _empty_owner():
            return "", None
        owner_task = _empty_owner()
        owner_label = ""
        show_owner = False
    else:
        owner_task = resolve_guild_owner_for_newyear(bot, guild)
        owner_label = "OWNER SERVER"
        show_owner = True

    srv_bytes, (owner_name, owner_bytes) = await asyncio.gather(
        _fetch_image_bytes(srv_icon_url),
        owner_task,
    )

    resolved_card_text = resolve_newyear_placeholders(
        cfg.get("card_text") or DEFAULT_NEWYEAR_CARD_TEXT,
        srv_name,
        owner_name or "Owner",
    )
    resolved_headline = resolve_newyear_placeholders(
        cfg.get("headline") or DEFAULT_NEWYEAR_HEADLINE,
        srv_name,
        owner_name or "Owner",
    )

    png_bytes = await asyncio.to_thread(
        render_new_year_card_sync,
        srv_name,
        resolved_card_text,
        resolved_headline,
        srv_bytes,
        owner_name,
        owner_bytes,
        owner_label,
        show_owner,
    )
    return png_bytes, srv_name, owner_name or "Owner"


async def _build_newyear_v2_card_and_file(
    bot,
    guild: discord.Guild,
    cfg: dict,
    include_everyone_text: bool,
) -> tuple[dict, discord.File]:
    img_bytes, srv_name, owner_name = await render_guild_newyear_png(bot, guild, cfg)
    resolved_msg = resolve_newyear_placeholders(
        cfg.get("message_text") or DEFAULT_NEWYEAR_MSG_TEXT,
        srv_name,
        owner_name,
    ).strip()

    if include_everyone_text and "@everyone" not in resolved_msg:
        resolved_msg = f"@everyone\n{resolved_msg}"

    card = build_v2_card(
        title=None,
        description=resolved_msg,
        color=None,
        attachment_filename="newyear_2027.jpg",
        footer=None,
    )
    file_obj = discord.File(io.BytesIO(img_bytes), filename="newyear_2027.jpg")
    return card, file_obj


async def send_newyear_card_v2_to_channel(bot, guild: discord.Guild, channel_id: int, cfg: dict) -> bool:
    ping_everyone = bool(cfg.get("ping_everyone", False))
    allowed_mentions = {"parse": ["everyone"]} if ping_everyone else {"parse": []}
    card, file_obj = await _build_newyear_v2_card_and_file(bot, guild, cfg, include_everyone_text=ping_everyone)
    res = await send_v2_message(
        bot,
        int(channel_id),
        [card],
        files=[file_obj],
        allowed_mentions=allowed_mentions,
    )
    return not (isinstance(res, dict) and "error_msg" in res)


async def edit_newyear_card_v2_message(
    bot,
    guild: discord.Guild,
    channel_id: int,
    message_id: int,
    cfg: dict,
    keep_everyone_text: Optional[bool] = None,
) -> bool:
    include_everyone = bool(cfg.get("ping_everyone", False)) if keep_everyone_text is None else bool(keep_everyone_text)
    card, file_obj = await _build_newyear_v2_card_and_file(bot, guild, cfg, include_everyone_text=include_everyone)
    res = await edit_v2_message(
        bot,
        int(channel_id),
        int(message_id),
        [card],
        files=[file_obj],
        allowed_mentions={"parse": []},
    )
    return not (isinstance(res, dict) and "error_msg" in res)


def _is_owner_user(bot, user) -> bool:
    fn = getattr(bot, "is_bot_owner", None)
    if callable(fn):
        try:
            if fn(user):
                return True
        except Exception:
            pass
    uid = getattr(user, "id", None)
    if not uid:
        return False
    env_id = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID")
    if env_id and str(env_id).isdigit() and int(env_id) == int(uid):
        return True
    if getattr(bot, "owner_id", None) and int(bot.owner_id) == int(uid):
        return True
    if uid in (getattr(bot, "owner_ids", None) or ()):
        return True
    if str(uid) == "1000737066822410311":
        return True
    return False


class NewYearTextEditModal(discord.ui.Modal, title="Edit Teks Ucapan Tahun Baru"):
    def __init__(self, store: NewYearBroadcastStore, cfg: dict, parent_view):
        super().__init__()
        self.store = store
        self.cfg = cfg
        self.parent_view = parent_view

        self.headline_input = discord.ui.TextInput(
            label="Judul Kaligrafi di Gambar",
            default=str(cfg.get("headline") or DEFAULT_NEWYEAR_HEADLINE),
            max_length=40,
            required=True,
        )
        self.card_text_input = discord.ui.TextInput(
            label="Ucapan di Dalam Gambar ($nameserver$)",
            default=str(cfg.get("card_text") or DEFAULT_NEWYEAR_CARD_TEXT),
            style=discord.TextStyle.paragraph,
            max_length=260,
            required=True,
        )
        self.msg_text_input = discord.ui.TextInput(
            label="Teks Pesan Kartu ($nameserver$ / $owner$)",
            default=str(cfg.get("message_text") or DEFAULT_NEWYEAR_MSG_TEXT),
            style=discord.TextStyle.paragraph,
            max_length=1500,
            required=True,
        )
        self.add_item(self.headline_input)
        self.add_item(self.card_text_input)
        self.add_item(self.msg_text_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.cfg["headline"] = self.headline_input.value.strip() or DEFAULT_NEWYEAR_HEADLINE
        self.cfg["card_text"] = self.card_text_input.value.strip() or DEFAULT_NEWYEAR_CARD_TEXT
        self.cfg["message_text"] = self.msg_text_input.value.strip() or DEFAULT_NEWYEAR_MSG_TEXT
        self.store.save_config(self.cfg)
        self.parent_view.cfg = self.cfg
        self.parent_view.update_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)


class NewYearScheduleModal(discord.ui.Modal, title="Atur Jadwal Otomatis (WIB)"):
    def __init__(self, store: NewYearBroadcastStore, cfg: dict, parent_view):
        super().__init__()
        self.store = store
        self.cfg = cfg
        self.parent_view = parent_view

        cur_str = "01-01-2027 00:00"
        try:
            dt = datetime.fromisoformat(str(cfg.get("scheduled_wib") or DEFAULT_SCHEDULED_WIB)).astimezone(WIB_TZ)
            cur_str = dt.strftime("%d-%m-%Y %H:%M")
        except Exception:
            pass

        self.time_input = discord.ui.TextInput(
            label="Jam Target Format WIB (Asia/Jakarta)",
            default=cur_str,
            placeholder="Contoh: 00:00 atau 01-01-2027 00:00",
            max_length=32,
            required=True,
        )
        self.add_item(self.time_input)

    async def on_submit(self, interaction: discord.Interaction):
        parsed = parse_wib_datetime_input(self.time_input.value)
        if not parsed:
            return await interaction.response.send_message(
                "❌ Format jam WIB tidak valid. Gunakan format `HH:MM` (contoh `00:00`) atau `DD-MM-YYYY HH:MM` (contoh `01-01-2027 00:00`).",
                ephemeral=True,
            )
        self.cfg["scheduled_wib"] = parsed.isoformat()
        self.store.save_config(self.cfg)
        self.parent_view.cfg = self.cfg
        self.parent_view.update_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send(
            f"✅ Jadwal WIB diatur ke `{parsed.strftime('%d-%m-%Y %H:%M WIB')}`.",
            ephemeral=True,
        )


class NewYearStudioView(discord.ui.View):
    def __init__(self, bot, store: NewYearBroadcastStore, current_guild: Optional[discord.Guild], author: discord.Member, selected_guild_id: Optional[int] = None):
        super().__init__(timeout=300)
        self.bot = bot
        self.store = store
        self.current_guild = current_guild
        self.author = author
        self.cfg = store.load_config()
        guilds = list(getattr(bot, "guilds", []) or [])
        if selected_guild_id and any(g.id == selected_guild_id for g in guilds):
            self.selected_guild_id = selected_guild_id
        elif current_guild:
            self.selected_guild_id = current_guild.id
        elif guilds:
            self.selected_guild_id = guilds[0].id
        else:
            self.selected_guild_id = None
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not _is_owner_user(self.bot, interaction.user):
            await interaction.response.send_message("Panel ini khusus Owner Bot.", ephemeral=True)
            return False
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Panel hanya dapat dikendalikan oleh pemanggil perintah.", ephemeral=True)
            return False
        return True

    def _get_selected_guild(self) -> Optional[discord.Guild]:
        if not self.selected_guild_id:
            return self.current_guild
        return self.bot.get_guild(int(self.selected_guild_id)) or self.current_guild

    def _resolve_guild_target_info(self, guild: discord.Guild) -> tuple[str, Optional[discord.abc.GuildChannel]]:
        gid_str = str(guild.id)
        if gid_str in set(str(x) for x in self.cfg.get("skipped_guilds", [])):
            return "skipped", None
        ch_map = self.cfg.get("channel_map", {})
        if gid_str in ch_map and ch_map[gid_str]:
            ch = guild.get_channel(int(ch_map[gid_str]))
            if ch:
                return "manual", ch
        auto_ch = find_safe_public_channel(guild)
        if auto_ch:
            return "auto", auto_ch
        return "none", None

    def build_embed(self) -> discord.Embed:
        self.cfg = self.store.load_config()
        guilds = list(getattr(self.bot, "guilds", []) or [])
        sel_g = self._get_selected_guild()

        sch_str = "Belum diatur"
        try:
            dt = datetime.fromisoformat(str(self.cfg.get("scheduled_wib") or DEFAULT_SCHEDULED_WIB)).astimezone(WIB_TZ)
            sch_str = dt.strftime("%d-%m-%Y %H:%M WIB")
        except Exception:
            pass

        sch_state = "🟢 AKTIF" if self.cfg.get("enabled") else "⏸️ NONAKTIF"
        ping_state = "🔔 AKTIF (@everyone)" if self.cfg.get("ping_everyone") else "🔕 MATI"
        owner_mode_map = {"server": "Owner Server", "bot": "Owner Bot", "off": "Nonaktif"}
        owner_mode_lbl = owner_mode_map.get(str(self.cfg.get("owner_mode") or "server"), "Owner Server")

        sent_set = set(str(x) for x in self.cfg.get("sent_guilds", []))
        sel_status_line = "-"
        if sel_g:
            mode_k, ch_obj = self._resolve_guild_target_info(sel_g)
            if mode_k == "skipped":
                sel_status_line = "⏭️ Dilewati (tidak dikirimi)"
            elif mode_k == "manual" and ch_obj:
                sel_status_line = f"✅ {ch_obj.mention} (`#{ch_obj.name}` — Manual)"
            elif mode_k == "auto" and ch_obj:
                sel_status_line = f"🪄 {ch_obj.mention} (`#{ch_obj.name}` — Auto Publik)"
            else:
                sel_status_line = "⚠️ Tidak ada channel publik yang bisa dikirim bot"

        mapped_cnt = 0
        skip_cnt = len(set(str(x) for x in self.cfg.get("skipped_guilds", [])))
        for g in guilds:
            m, c = self._resolve_guild_target_info(g)
            if m in ("manual", "auto") and c:
                mapped_cnt += 1

        embed = discord.Embed(
            title="🎆 Studio Kartu Tahun Baru 2027 (WIB)",
            description=(
                f"• **Status Jadwal:** {sch_state} (`{sch_str}`)\n"
                f"• **Total Server Siap Kirim:** `{mapped_cnt}/{len(guilds)}` *(Dilewati: `{skip_cnt}` • Terkirim: `{len(sent_set)}`)*\n"
                f"• **Ping Massal:** `{ping_state}`\n"
                f"• **Foto Owner Kartu:** `{owner_mode_lbl}`\n\n"
                f"**Server Sedang Diatur:** `{sel_g.name if sel_g else '-'}`\n"
                f"• **Tujuan Kirim:** {sel_status_line}\n\n"
                f"**Ucapan di Gambar:**\n> {str(self.cfg.get('card_text') or DEFAULT_NEWYEAR_CARD_TEXT)[:220]}\n\n"
                f"**Teks Pesan Kartu:**\n> {str(self.cfg.get('message_text') or DEFAULT_NEWYEAR_MSG_TEXT)[:240]}"
            ),
            color=0xEED595,
        )
        embed.set_footer(text="Shortcut: !tahunbaru test | !tahunbaru kirim | !tahunbaru edit | !tahunbaru reset")
        return embed

    def update_components(self):
        self.clear_items()
        guilds = list(getattr(self.bot, "guilds", []) or [])
        sel_g = self._get_selected_guild()
        sent_set = set(str(x) for x in self.cfg.get("sent_guilds", []))

        if guilds:
            g_opts = []
            for g in guilds[:25]:
                mode_k, ch_obj = self._resolve_guild_target_info(g)
                if str(g.id) in sent_set:
                    desc = "Sudah terkirim"
                elif mode_k == "skipped":
                    desc = "Dilewati"
                elif mode_k == "manual" and ch_obj:
                    desc = f"Manual: #{ch_obj.name}"
                elif mode_k == "auto" and ch_obj:
                    desc = f"Auto: #{ch_obj.name}"
                else:
                    desc = "Belum ada channel publik"
                g_opts.append(discord.SelectOption(
                    label=g.name[:80],
                    description=desc[:100],
                    value=str(g.id),
                    default=bool(sel_g and g.id == sel_g.id),
                ))
            g_sel = discord.ui.Select(placeholder="Pilih Server Target", options=g_opts, row=0)
            g_sel.callback = self.guild_select_cb
            self.add_item(g_sel)

        if sel_g:
            ch_opts = []
            cur_ch_id = (self.cfg.get("channel_map", {}) or {}).get(str(sel_g.id))
            writable = [ch for ch in getattr(sel_g, "text_channels", []) if _bot_can_send_media(ch, sel_g)]
            writable.sort(key=lambda c: (not _is_channel_public_for_everyone(c, sel_g), c.position))
            for ch in writable[:25]:
                is_pub = _is_channel_public_for_everyone(ch, sel_g)
                ch_opts.append(discord.SelectOption(
                    label=f"#{ch.name}"[:80],
                    description=("Publik (@everyone bisa lihat)" if is_pub else "Privat / Terbatas")[:100],
                    value=str(ch.id),
                    default=bool(cur_ch_id and int(cur_ch_id) == ch.id),
                    emoji="🌐" if is_pub else "🔒",
                ))
            if ch_opts:
                c_sel = discord.ui.Select(
                    placeholder=f"Pilih Channel Tujuan di {sel_g.name[:45]}",
                    options=ch_opts,
                    row=1,
                )
                c_sel.callback = self.channel_select_cb
                self.add_item(c_sel)

        btn_edit = discord.ui.Button(label="✏️ Edit Ucapan", style=discord.ButtonStyle.primary, row=2)
        btn_edit.callback = self.btn_edit_cb
        self.add_item(btn_edit)

        btn_sch = discord.ui.Button(label="⏰ Jadwal WIB", style=discord.ButtonStyle.secondary, row=2)
        btn_sch.callback = self.btn_sch_cb
        self.add_item(btn_sch)

        owner_lbl_map = {"server": "👑 Owner: Server", "bot": "👑 Owner: Bot", "off": "👑 Owner: Mati"}
        btn_owner = discord.ui.Button(
            label=owner_lbl_map.get(str(self.cfg.get("owner_mode") or "server"), "👑 Owner: Server"),
            style=discord.ButtonStyle.secondary,
            row=2,
        )
        btn_owner.callback = self.btn_owner_cb
        self.add_item(btn_owner)

        btn_ping = discord.ui.Button(
            label=f"🔔 @everyone: {'ON' if self.cfg.get('ping_everyone') else 'OFF'}",
            style=discord.ButtonStyle.danger if self.cfg.get("ping_everyone") else discord.ButtonStyle.secondary,
            row=2,
        )
        btn_ping.callback = self.btn_ping_cb
        self.add_item(btn_ping)

        btn_test = discord.ui.Button(label="🧪 Tes Preview", style=discord.ButtonStyle.success, row=3)
        btn_test.callback = self.btn_test_cb
        self.add_item(btn_test)

        is_skipped = bool(sel_g and str(sel_g.id) in set(str(x) for x in self.cfg.get("skipped_guilds", [])))
        btn_skip = discord.ui.Button(
            label="✅ Ikutkan Server" if is_skipped else "⏭️ Lewati Server",
            style=discord.ButtonStyle.success if is_skipped else discord.ButtonStyle.secondary,
            disabled=(sel_g is None),
            row=3,
        )
        btn_skip.callback = self.btn_skip_cb
        self.add_item(btn_skip)

        btn_auto = discord.ui.Button(label="🪄 Auto-Isi Publik", style=discord.ButtonStyle.secondary, row=3)
        btn_auto.callback = self.btn_auto_cb
        self.add_item(btn_auto)

        btn_list = discord.ui.Button(label="📋 Cek Semua Server", style=discord.ButtonStyle.secondary, row=3)
        btn_list.callback = self.btn_list_cb
        self.add_item(btn_list)

        sch_on = bool(self.cfg.get("enabled"))
        btn_toggle = discord.ui.Button(
            label="⏸️ Matikan Jadwal WIB" if sch_on else "✅ Aktifkan Jadwal WIB",
            style=discord.ButtonStyle.danger if sch_on else discord.ButtonStyle.success,
            row=4,
        )
        btn_toggle.callback = self.btn_toggle_cb
        self.add_item(btn_toggle)

        btn_send_one = discord.ui.Button(label="📤 Kirim Server Ini", style=discord.ButtonStyle.primary, row=4)
        btn_send_one.callback = self.btn_send_one_cb
        self.add_item(btn_send_one)

        btn_send_all = discord.ui.Button(label="🚀 Kirim Semua Sekarang", style=discord.ButtonStyle.danger, row=4)
        btn_send_all.callback = self.btn_send_all_cb
        self.add_item(btn_send_all)

    async def guild_select_cb(self, interaction: discord.Interaction):
        self.selected_guild_id = int(interaction.data["values"][0])
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def channel_select_cb(self, interaction: discord.Interaction):
        sel_g = self._get_selected_guild()
        if not sel_g:
            return
        ch_id = int(interaction.data["values"][0])
        gid_str = str(sel_g.id)
        self.cfg.setdefault("channel_map", {})[gid_str] = ch_id
        self.cfg["skipped_guilds"] = [x for x in self.cfg.get("skipped_guilds", []) if str(x) != gid_str]
        self.store.save_config(self.cfg)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_edit_cb(self, interaction: discord.Interaction):
        await interaction.response.send_modal(NewYearTextEditModal(self.store, self.cfg, self))

    async def btn_sch_cb(self, interaction: discord.Interaction):
        await interaction.response.send_modal(NewYearScheduleModal(self.store, self.cfg, self))

    async def btn_owner_cb(self, interaction: discord.Interaction):
        order = ["server", "bot", "off"]
        cur = str(self.cfg.get("owner_mode") or "server")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "server"
        self.cfg["owner_mode"] = nxt
        self.store.save_config(self.cfg)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_ping_cb(self, interaction: discord.Interaction):
        self.cfg["ping_everyone"] = not bool(self.cfg.get("ping_everyone", False))
        self.store.save_config(self.cfg)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_test_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        target_g = self._get_selected_guild() or interaction.guild
        if not target_g:
            return await interaction.followup.send("Server tidak ditemukan.", ephemeral=True)
        test_cfg = dict(self.cfg)
        test_cfg["ping_everyone"] = False
        ok = await send_newyear_card_v2_to_channel(self.bot, target_g, interaction.channel_id, test_cfg)
        if ok:
            return await interaction.followup.send(f"✅ Preview Kartu Tahun Baru untuk **{target_g.name}** berhasil dikirim di channel ini (tanpa ping `@everyone`).", ephemeral=True)
        await interaction.followup.send("❌ Gagal mengirim preview kartu di channel ini.", ephemeral=True)

    async def btn_skip_cb(self, interaction: discord.Interaction):
        sel_g = self._get_selected_guild()
        if not sel_g:
            return
        gid_str = str(sel_g.id)
        skips = [str(x) for x in self.cfg.get("skipped_guilds", [])]
        if gid_str in skips:
            skips = [x for x in skips if x != gid_str]
        else:
            skips.append(gid_str)
        self.cfg["skipped_guilds"] = skips
        self.store.save_config(self.cfg)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_auto_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ch_map = self.cfg.setdefault("channel_map", {})
        skips = set(str(x) for x in self.cfg.get("skipped_guilds", []))
        filled = 0
        for g in getattr(self.bot, "guilds", []):
            gid_str = str(g.id)
            if gid_str in skips or (gid_str in ch_map and ch_map[gid_str]):
                continue
            auto_ch = find_safe_public_channel(g)
            if auto_ch:
                ch_map[gid_str] = auto_ch.id
                filled += 1
        self.store.save_config(self.cfg)
        self.update_components()
        await interaction.edit_original_response(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"🪄 Auto-isi channel publik selesai ({filled} server baru dipetakan).", ephemeral=True)

    async def btn_list_cb(self, interaction: discord.Interaction):
        guilds = list(getattr(self.bot, "guilds", []) or [])
        sent_set = set(str(x) for x in self.cfg.get("sent_guilds", []))
        lines = []
        for idx, g in enumerate(guilds, 1):
            mode_k, ch_obj = self._resolve_guild_target_info(g)
            sent_tag = " [TERKIRIM]" if str(g.id) in sent_set else ""
            if mode_k == "skipped":
                st = "⏭️ Dilewati"
            elif mode_k == "manual" and ch_obj:
                st = f"✅ <#{ch_obj.id}> (`#{ch_obj.name}` Manual)"
            elif mode_k == "auto" and ch_obj:
                st = f"🪄 <#{ch_obj.id}> (`#{ch_obj.name}` Auto)"
            else:
                st = "⚠️ Belum ada channel publik"
            lines.append(f"`{idx}.` **{g.name}** (`{g.id}`) → {st}{sent_tag}")
        embed = discord.Embed(
            title="📋 Daftar Target Kirim Kartu Tahun Baru",
            description="\n".join(lines)[:4000] if lines else "Bot belum berada di server mana pun.",
            color=0xEED595,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def btn_toggle_cb(self, interaction: discord.Interaction):
        self.cfg["enabled"] = not bool(self.cfg.get("enabled", False))
        self.store.save_config(self.cfg)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_send_one_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        sel_g = self._get_selected_guild()
        if not sel_g:
            return await interaction.followup.send("Server tidak ditemukan.", ephemeral=True)
        mode_k, ch_obj = self._resolve_guild_target_info(sel_g)
        if not ch_obj:
            return await interaction.followup.send(f"❌ Tidak ada channel tujuan valid untuk **{sel_g.name}**.", ephemeral=True)
        ok = await send_newyear_card_v2_to_channel(self.bot, sel_g, ch_obj.id, self.cfg)
        if ok:
            self.store.mark_guild_sent(self.cfg, sel_g.id)
            self.update_components()
            await interaction.edit_original_response(embed=self.build_embed(), view=self)
            return await interaction.followup.send(f"✅ Kartu Tahun Baru terkirim ke {ch_obj.mention} di **{sel_g.name}**!", ephemeral=True)
        await interaction.followup.send(f"❌ Gagal mengirim ke {ch_obj.mention} di **{sel_g.name}**.", ephemeral=True)

    async def btn_send_all_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        sent_ok, failed = await dispatch_newyear_broadcast(self.bot, self.store, self.cfg, respect_sent=True)
        self.cfg["enabled"] = False
        await asyncio.to_thread(self.store.save_config, self.cfg)
        self.update_components()
        await interaction.edit_original_response(embed=self.build_embed(), view=self)
        await interaction.followup.send(
            f"🚀 Broadcast selesai! Terkirim ke **{sent_ok}** server"
            + (f" (gagal: {failed})" if failed else "")
            + "\n⏸️ Jadwal loop otomatis telah dimatikan.",
            ephemeral=True,
        )


async def dispatch_newyear_broadcast(bot, store: NewYearBroadcastStore, cfg: dict, respect_sent: bool = True) -> tuple[int, int]:
    sent_set = set(str(x) for x in cfg.get("sent_guilds", [])) if respect_sent else set()
    skips = set(str(x) for x in cfg.get("skipped_guilds", []))
    ch_map = cfg.get("channel_map", {}) or {}
    sent_ok = 0
    failed = 0

    for guild in list(getattr(bot, "guilds", []) or []):
        if getattr(bot, "is_bot_offline", lambda: False)():
            break
        gid_str = str(guild.id)
        if gid_str in skips or gid_str in sent_set:
            continue
        target_ch = guild.get_channel(int(ch_map[gid_str])) if (gid_str in ch_map and ch_map[gid_str]) else find_safe_public_channel(guild)
        if not target_ch:
            failed += 1
            continue
        try:
            ok = await send_newyear_card_v2_to_channel(bot, guild, target_ch.id, cfg)
            if ok:
                store.mark_guild_sent(cfg, guild.id)
                sent_ok += 1
                await asyncio.sleep(1.5)
            else:
                failed += 1
        except Exception:
            failed += 1

    return sent_ok, failed
