import os
import io
import math
import textwrap
import asyncio
import aiohttp
from PIL import Image, ImageDraw, ImageFont


def _load_font(bold: bool, size: int):
    font_name = "arialbd.ttf" if bold else "arial.ttf"
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    candidates = [
        os.path.join(base_dir, "assets", "fonts", font_name),
        os.path.join("assets", "fonts", font_name),
        font_name,
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _draw_vector_heart(draw, x, y, size=15, fill=(160, 160, 160, 255)):
    r = size // 4
    draw.ellipse([(x, y), (x + size // 2, y + size // 2)], fill=fill)
    draw.ellipse([(x + size // 2, y), (x + size, y + size // 2)], fill=fill)
    draw.polygon([(x, y + r), (x + size, y + r), (x + size // 2, y + size)], fill=fill)


def _draw_vector_reply(draw, x, y, size=15, fill=(160, 160, 160, 255)):
    draw.rounded_rectangle([(x, y), (x + size, y + size - 3)], radius=3, fill=fill)
    draw.polygon([(x + 2, y + size - 3), (x + 2, y + size), (x + 6, y + size - 3)], fill=fill)


def _draw_vector_repost(draw, x, y, size=15, fill=(160, 160, 160, 255)):
    draw.line([(x + 2, y + 3), (x + size - 2, y + 3)], fill=fill, width=2)
    draw.polygon([(x + size - 5, y), (x + size, y + 3), (x + size - 5, y + 6)], fill=fill)
    draw.line([(x + 2, y + size - 3), (x + size - 2, y + size - 3)], fill=fill, width=2)
    draw.polygon([(x + 5, y + size - 6), (x, y + size - 3), (x + 5, y + size)], fill=fill)


def _draw_vector_send(draw, x, y, size=15, fill=(160, 160, 160, 255)):
    draw.polygon([(x, y), (x + size, y + size // 2), (x, y + size), (x + 3, y + size // 2)], fill=fill)


def _render_threads_card_sync(
    username: str,
    avatar_bytes: bytes,
    post_text: str,
    time_str: str = "1j",
    media_bytes: bytes = None,
    likes_str: str = "0",
    replies_str: str = "0"
) -> io.BytesIO:
    W = 800
    padding = 24
    content_width = W - ((padding + 8) * 2)

    font_user = _load_font(True, 17)
    font_time = _load_font(False, 14)
    font_text = _load_font(False, 16)
    font_logo = _load_font(True, 24)
    font_footer = _load_font(False, 14)

    lines = []
    for paragraph in (post_text or "").split("\n"):
        if not paragraph.strip():
            lines.append("")
        else:
            wrapped = textwrap.wrap(paragraph, width=72)
            lines.extend(wrapped)

    if not lines:
        lines = ["(Tidak ada teks tambahan)"]

    line_height = 24
    text_block_height = len(lines) * line_height

    media_img = None
    media_height = 0
    if media_bytes:
        try:
            orig_media = Image.open(io.BytesIO(media_bytes)).convert("RGBA")
            mw, mh = orig_media.size
            if mw > 0 and mh > 0:
                scale = content_width / mw
                new_h = int(mh * scale)
                if new_h > 460:
                    new_h = 460
                media_img = orig_media.resize((content_width, new_h), Image.Resampling.LANCZOS)
                media_height = new_h + 16
        except Exception:
            pass

    header_height = 56
    footer_height = 44
    card_h = padding + header_height + text_block_height + media_height + footer_height + padding

    canvas = Image.new("RGBA", (W, card_h), (12, 12, 12, 255))
    draw = ImageDraw.Draw(canvas)

    draw.rounded_rectangle([(8, 8), (W - 8, card_h - 8)], radius=14, fill=(18, 18, 18, 255), outline=(38, 38, 38, 255), width=1)

    av_size = 46
    av_x = padding + 8
    av_y = padding + 8
    if avatar_bytes:
        try:
            av_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_size, av_size), Image.Resampling.LANCZOS)
            av_mask = Image.new("L", (av_size, av_size), 0)
            ImageDraw.Draw(av_mask).ellipse((0, 0, av_size, av_size), fill=255)
            canvas.paste(av_img, (av_x, av_y), av_mask)
            draw.ellipse([(av_x, av_y), (av_x + av_size, av_y + av_size)], outline=(55, 55, 55, 255), width=1)
        except Exception:
            draw.ellipse([(av_x, av_y), (av_x + av_size, av_y + av_size)], fill=(70, 70, 70, 255))
    else:
        draw.ellipse([(av_x, av_y), (av_x + av_size, av_y + av_size)], fill=(70, 70, 70, 255))

    user_x = av_x + av_size + 14
    clean_user = username if username.startswith("@") else f"@{username}"
    draw.text((user_x, av_y + 4), clean_user, font=font_user, fill=(245, 245, 245, 255))
    draw.text((user_x, av_y + 26), f"{time_str} • Threads", font=font_time, fill=(125, 125, 125, 255))

    draw.text((W - padding - 36, av_y + 6), "@", font=font_logo, fill=(215, 215, 215, 255))

    curr_y = av_y + av_size + 16
    for line in lines:
        if line:
            draw.text((av_x, curr_y), line, font=font_text, fill=(238, 238, 238, 255))
        curr_y += line_height

    if media_img:
        curr_y += 8
        m_mask = Image.new("L", media_img.size, 0)
        ImageDraw.Draw(m_mask).rounded_rectangle([(0, 0), media_img.size], radius=10, fill=255)
        canvas.paste(media_img, (av_x, curr_y), m_mask)
        draw.rounded_rectangle([(av_x, curr_y), (av_x + media_img.size[0], curr_y + media_img.size[1])], radius=10, outline=(45, 45, 45, 255), width=1)
        curr_y += media_img.size[1] + 14
    else:
        curr_y += 8

    draw.line([(av_x, curr_y), (W - padding - 8, curr_y)], fill=(34, 34, 34, 255), width=1)
    curr_y += 14

    _draw_vector_heart(draw, av_x + 6, curr_y)
    draw.text((av_x + 28, curr_y), str(likes_str), font=font_footer, fill=(160, 160, 160, 255))

    _draw_vector_reply(draw, av_x + 90, curr_y)
    draw.text((av_x + 112, curr_y), str(replies_str), font=font_footer, fill=(160, 160, 160, 255))

    _draw_vector_repost(draw, av_x + 175, curr_y)
    draw.text((av_x + 198, curr_y), "Repost", font=font_footer, fill=(160, 160, 160, 255))

    _draw_vector_send(draw, W - padding - 86, curr_y)
    draw.text((W - padding - 64, curr_y), "Share", font=font_footer, fill=(160, 160, 160, 255))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    buf.seek(0)
    return buf


async def render_threads_card(
    username: str,
    avatar_url: str = None,
    post_text: str = "",
    time_str: str = "1j",
    media_url: str = None,
    likes_str: str = "0",
    replies_str: str = "0"
) -> io.BytesIO:
    avatar_bytes = None
    media_bytes = None

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://www.threads.net/",
    }
    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        if avatar_url:
            try:
                async with session.get(avatar_url) as resp:
                    if resp.status == 200:
                        avatar_bytes = await resp.read()
            except Exception:
                pass

        if media_url:
            try:
                async with session.get(media_url) as resp:
                    if resp.status == 200:
                        media_bytes = await resp.read()
            except Exception:
                pass

    return await asyncio.to_thread(
        _render_threads_card_sync,
        username,
        avatar_bytes,
        post_text,
        time_str,
        media_bytes,
        likes_str,
        replies_str
    )
