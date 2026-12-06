"""Render gambar kartu Tarot untuk pesan Discord."""

import io
import os

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSET_DIR = os.path.join(BASE_DIR, "assets", "tarot")
FONT_BOLD = os.path.join(BASE_DIR, "assets", "fonts", "georgiab.ttf")
FONT_REGULAR = os.path.join(BASE_DIR, "assets", "fonts", "georgia.ttf")
CARD_SIZE = (300, 520)

_cache = {}


def _placeholder(card_name, reversed_flag):
    image = Image.new("RGB", CARD_SIZE, (24, 18, 38))
    draw = ImageDraw.Draw(image)
    draw.rectangle([(8, 8), (CARD_SIZE[0] - 8, CARD_SIZE[1] - 8)], outline=(196, 160, 90), width=3)
    draw.rectangle([(18, 18), (CARD_SIZE[0] - 18, CARD_SIZE[1] - 18)], outline=(120, 96, 60), width=1)
    try:
        title_font = ImageFont.truetype(FONT_BOLD, 24)
        small_font = ImageFont.truetype(FONT_REGULAR, 14)
    except Exception:
        title_font = ImageFont.load_default()
        small_font = ImageFont.load_default()
    label = str(card_name or "Tarot").upper()
    position = 120
    words = label.split()
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        width = draw.textlength(candidate, font=title_font)
        if width > CARD_SIZE[0] - 60 and line:
            draw.text((CARD_SIZE[0] // 2, position), line, font=title_font, fill=(230, 210, 160), anchor="mm")
            position += 32
            line = word
        else:
            line = candidate
    if line:
        draw.text((CARD_SIZE[0] // 2, position), line, font=title_font, fill=(230, 210, 160), anchor="mm")
    caption = "TERBALIK" if reversed_flag else "TAROT"
    draw.text((CARD_SIZE[0] // 2, CARD_SIZE[1] - 40), caption, font=small_font, fill=(150, 130, 90), anchor="mm")
    return image


def get_card_bytes(card_id, card_name, reversed_flag=False):
    key = (str(card_id), bool(reversed_flag))
    if key in _cache:
        return _cache[key]
    path = os.path.join(ASSET_DIR, str(card_id) + ".webp")
    if os.path.exists(path):
        try:
            image = Image.open(path).convert("RGB")
        except Exception:
            image = _placeholder(card_name, reversed_flag)
    else:
        image = _placeholder(card_name, reversed_flag)
    if reversed_flag:
        image = image.rotate(180)
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=88, method=4)
    data = buffer.getvalue()
    if len(_cache) > 160:
        _cache.clear()
    _cache[key] = data
    return data
