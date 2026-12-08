from .common import *
from .common import _CMAP_CACHE


def normalize_fancy_text(text: str) -> str:
    if not text:
        return ""
    mapped = "".join(FANCY_MAP.get(ch, ch) for ch in str(text))
    return unicodedata.normalize("NFKC", mapped)

def is_safe_printable_char(ch: str) -> bool:
    """Filter karakter untuk mencegah box kosong (□) sembari mendukung huruf internasional."""
    code = ord(ch)
    if code in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0xFEFF, 0x00AD):
        return False
    if 0xFE00 <= code <= 0xFE0F or 0xE0000 <= code <= 0xE007F:
        return False
    if 32 <= code <= 591:
        return True
    if 0x0400 <= code <= 0x04FF:
        return True
    if 0x0600 <= code <= 0x06FF:
        return True
    if 0x2000 <= code <= 0x206F:
        return True
    if 0x2600 <= code <= 0x27BF:
        return True
    if 0x2B00 <= code <= 0x2BFF:
        return True
    if 0x3000 <= code <= 0x303F:
        return True
    if 0x3040 <= code <= 0x30FF:
        return True
    if 0x4E00 <= code <= 0x9FFF:
        return True
    if 0xAC00 <= code <= 0xD7AF:
        return True
    if 0xFF01 <= code <= 0xFFEE:
        return True
    return False

def clean_display_text(text: str, fallback: str = "MEMBER") -> str:
    """Bersihkan teks dari unicode tak kasat mata, plane 14 selectors, dan kontrol."""
    if not text:
        return fallback
    normalized = normalize_fancy_text(text)
    cleaned = "".join(ch for ch in normalized if is_safe_printable_char(ch)).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else fallback


async def resolve_guild_owner_name(bot: discord.Client, guild: discord.Guild = None) -> str:
    """Ambil nama owner server dari cache atau REST API Discord sebagai fallback."""
    if not guild:
        return "Owner Server"

    owner = getattr(guild, "owner", None)
    owner_id = getattr(guild, "owner_id", None)

    if owner is None and owner_id:
        owner = guild.get_member(owner_id)
        if owner is None:
            try:
                owner = await guild.fetch_member(owner_id)
            except Exception:
                owner = None
        if owner is None and bot is not None:
            owner = bot.get_user(owner_id)
            if owner is None:
                try:
                    owner = await bot.fetch_user(owner_id)
                except Exception:
                    owner = None

    if owner is not None:
        for attr in ("display_name", "global_name", "name"):
            raw_name = getattr(owner, attr, None)
            cleaned = clean_display_text(raw_name, fallback="") if raw_name else ""
            if cleaned:
                return cleaned

    return "Owner Server"

def get_font_cmap(font_path: str) -> set:
    if not font_path or not os.path.isfile(font_path):
        return set()
    if font_path in _CMAP_CACHE:
        return _CMAP_CACHE[font_path]
    try:
        with open(font_path, "rb") as f:
            data = f.read()
        offset = struct.unpack(">I", data[12:16])[0] if data[:4] == b"ttcf" else 0
        num_tables = struct.unpack(">H", data[offset+4:offset+6])[0]
        cmap_offset = None
        for i in range(num_tables):
            entry = offset + 12 + i * 16
            if data[entry:entry+4] == b"cmap":
                cmap_offset = struct.unpack(">I", data[entry+8:entry+12])[0]
                break
        if not cmap_offset:
            _CMAP_CACHE[font_path] = set()
            return set()
        num_subtables = struct.unpack(">H", data[cmap_offset+2:cmap_offset+4])[0]
        chars = set()
        for i in range(num_subtables):
            sub_off = cmap_offset + struct.unpack(">I", data[cmap_offset+8+i*8:cmap_offset+12+i*8])[0]
            fmt = struct.unpack(">H", data[sub_off:sub_off+2])[0]
            if fmt == 4:
                seg_count = struct.unpack(">H", data[sub_off+6:sub_off+8])[0] // 2
                end_codes = struct.unpack(f">{seg_count}H", data[sub_off+14:sub_off+14+seg_count*2])
                start_codes = struct.unpack(f">{seg_count}H", data[sub_off+16+seg_count*2:sub_off+16+seg_count*4])
                for start, end in zip(start_codes, end_codes):
                    if start == 0xFFFF:
                        break
                    chars.update(range(start, end + 1))
            elif fmt == 12:
                n_groups = struct.unpack(">I", data[sub_off+12:sub_off+16])[0]
                for g in range(n_groups):
                    start_c, end_c, _ = struct.unpack(">III", data[sub_off+16+g*12:sub_off+28+g*12])
                    chars.update(range(start_c, end_c + 1))
        _CMAP_CACHE[font_path] = chars
        return chars
    except Exception:
        _CMAP_CACHE[font_path] = set()
        return set()

def draw_text_with_fallback(draw, xy, text, primary_font, fallback_font, primary_cmap, fallback_cmap, fill, align="left"):
    if not text:
        return 0.0
    valid_chars = []
    total_w = 0.0
    for ch in str(text):
        c = ord(ch)
        if c in primary_cmap:
            f = primary_font
        elif c in fallback_cmap:
            f = fallback_font
        elif ch in (" ", "\t"):
            f = primary_font
        else:
            continue
        ch_w = f.getlength(ch)
        valid_chars.append((ch, f, ch_w))
        total_w += ch_w

    x, y = xy
    if align == "center":
        cur_x = float(x) - total_w / 2.0
    elif align == "right":
        cur_x = float(x) - total_w
    else:
        cur_x = float(x)

    cur_y = float(y)
    for ch, f, ch_w in valid_chars:
        draw.text((cur_x, cur_y), ch, font=f, fill=fill)
        cur_x += ch_w

    return total_w

def get_card_fonts():
    """Load font tipografi elegan lintas platform (Windows & Linux Railway)."""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    asset_fonts = os.path.join(base_dir, "assets", "fonts")

    search_dirs = [
        asset_fonts,
        os.path.join(base_dir, "data", "fonts"),
        r"C:\Windows\Fonts",
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/liberation",
        "/usr/share/fonts/opentype/noto",
        "/usr/share/fonts/truetype/noto",
        "/usr/share/fonts",
        "/usr/local/share/fonts"
    ]

    def find_font(filenames):
        for fn in filenames:
            for d in search_dirs:
                if not os.path.exists(d):
                    continue
                p = os.path.join(d, fn)
                if os.path.isfile(p):
                    return p
        return None

    f_serif_bold = find_font(["georgiab.ttf", "timesbd.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"])
    f_serif_reg = find_font(["georgia.ttf", "times.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"])
    f_sans_bold = find_font(["arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"])
    f_sans_reg = find_font(["arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    f_cjk_bold = find_font(["msyhbd.ttc", "NotoSansCJK-Bold.ttc", "NotoSansCJKsc-Bold.otf", "segoeuib.ttf", "malgunbd.ttf", "DejaVuSans-Bold.ttf"])
    f_cjk_reg = find_font(["msyh.ttc", "NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf", "segoeui.ttf", "malgun.ttf", "DejaVuSans.ttf"])

    cmap_serif_bold = get_font_cmap(f_serif_bold)
    cmap_serif_reg = get_font_cmap(f_serif_reg)
    cmap_sans_bold = get_font_cmap(f_sans_bold)
    cmap_sans_reg = get_font_cmap(f_sans_reg)
    cmap_cjk_bold = get_font_cmap(f_cjk_bold)
    cmap_cjk_reg = get_font_cmap(f_cjk_reg)

    def load_font(path, size):
        try:
            if path and os.path.exists(path):
                return ImageFont.truetype(path, size)
        except Exception:
            pass
        return ImageFont.load_default()

    return {
        "title": load_font(f_serif_bold, 28),
        "title_cjk": load_font(f_cjk_bold, 28),
        "subtitle": load_font(f_serif_bold, 15),
        "name_header": load_font(f_serif_bold, 28),
        "name_header_cjk": load_font(f_cjk_bold, 28),
        "badge": load_font(f_sans_bold, 17),
        "label": load_font(f_serif_bold, 16),
        "value": load_font(f_serif_bold, 17),
        "photo_label": load_font(f_sans_bold, 14),
        "photo_label_cjk": load_font(f_cjk_bold, 14),
        "quote": load_font(f_serif_reg, 16),
        "quote_cjk": load_font(f_cjk_reg, 16),
        "sign_name": load_font(f_serif_bold, 24),
        "sign_name_cjk": load_font(f_cjk_bold, 24),
        "sign_role": load_font(f_serif_reg, 15),
        "sign_role_cjk": load_font(f_cjk_reg, 15),
        "stamp_title": load_font(f_sans_bold, 13),
        "stamp_date": load_font(f_sans_bold, 16),
        "stamp_sub": load_font(f_sans_bold, 12),
        "auth_id": load_font(f_sans_reg, 12),
        "cmap_serif_bold": cmap_serif_bold,
        "cmap_serif_reg": cmap_serif_reg,
        "cmap_sans_bold": cmap_sans_bold,
        "cmap_sans_reg": cmap_sans_reg,
        "cmap_cjk_bold": cmap_cjk_bold,
        "cmap_cjk_reg": cmap_cjk_reg,
    }
