import io
import math
import textwrap
import asyncio
import aiohttp
from PIL import Image, ImageDraw
from .threads_card import _load_font


def _draw_vector_thumbs_up(draw, x, y, size=16, fill=(170, 170, 170, 255)):
    draw.rectangle([(x, y + 5), (x + 4, y + size)], fill=fill)
    draw.polygon([(x + 4, y + 5), (x + 9, y), (x + 12, y), (x + 11, y + 5), (x + 16, y + 5), (x + 15, y + size), (x + 4, y + size)], fill=fill)


def _draw_vector_thumbs_down(draw, x, y, size=16, fill=(170, 170, 170, 255)):
    draw.rectangle([(x, y), (x + 4, y + size - 5)], fill=fill)
    draw.polygon([(x + 4, y + size - 5), (x + 9, y + size), (x + 12, y + size), (x + 11, y + size - 5), (x + 16, y + size - 5), (x + 15, y), (x + 4, y)], fill=fill)


def _draw_vector_comment(draw, x, y, size=16, fill=(170, 170, 170, 255)):
    draw.rounded_rectangle([(x, y + 1), (x + size, y + size - 4)], radius=3, fill=fill)
    draw.polygon([(x + 3, y + size - 4), (x + 3, y + size), (x + 7, y + size - 4)], fill=fill)


def _draw_vector_share(draw, x, y, size=16, fill=(170, 170, 170, 255)):
    draw.polygon([(x + 1, y + 1), (x + size, y + size // 2), (x + 1, y + size - 1), (x + 5, y + size // 2)], fill=fill)


def _render_yt_card_sync(
    channel_name: str,
    avatar_bytes: bytes,
    post_text: str,
    published_time: str = "Baru saja",
    media_bytes: bytes = None,
    likes_str: str = "0",
    comments_str: str = "0"
) -> io.BytesIO:
    W = 800
    card_padding = 24
    content_width = W - ((card_padding + 8) * 2)

    font_name = _load_font(True, 18)
    font_time = _load_font(False, 13)
    font_text = _load_font(False, 16)
    font_badge = _load_font(True, 11)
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

    header_height = 64
    footer_height = 46
    card_h = card_padding + header_height + text_block_height + media_height + footer_height + card_padding

    canvas = Image.new("RGBA", (W, card_h), (15, 15, 15, 255))
    draw = ImageDraw.Draw(canvas)

    draw.rounded_rectangle([(8, 8), (W - 8, card_h - 8)], radius=12, fill=(24, 24, 24, 255), outline=(42, 42, 42, 255), width=1)

    av_size = 48
    av_x = card_padding + 8
    av_y = card_padding + 8
    if avatar_bytes:
        try:
            av_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_size, av_size), Image.Resampling.LANCZOS)
            av_mask = Image.new("L", (av_size, av_size), 0)
            ImageDraw.Draw(av_mask).ellipse((0, 0, av_size, av_size), fill=255)
            canvas.paste(av_img, (av_x, av_y), av_mask)
            draw.ellipse([(av_x, av_y), (av_x + av_size, av_y + av_size)], outline=(60, 60, 60, 255), width=1)
        except Exception:
            draw.ellipse([(av_x, av_y), (av_x + av_size, av_y + av_size)], fill=(204, 0, 0, 255))
    else:
        draw.ellipse([(av_x, av_y), (av_x + av_size, av_y + av_size)], fill=(204, 0, 0, 255))

    name_x = av_x + av_size + 14
    draw.text((name_x, av_y + 2), channel_name, font=font_name, fill=(245, 245, 245, 255))
    draw.text((name_x, av_y + 26), f"{published_time} • Komunitas", font=font_time, fill=(160, 160, 160, 255))

    yt_badge_w = 145
    yt_badge_x = W - card_padding - yt_badge_w - 8
    draw.rounded_rectangle([(yt_badge_x, av_y + 4), (yt_badge_x + yt_badge_w, av_y + 30)], radius=13, fill=(204, 0, 0, 255))
    draw.text((yt_badge_x + 14, av_y + 8), "YOUTUBE POST", font=font_badge, fill=(255, 255, 255, 255))

    curr_y = av_y + av_size + 18
    for line in lines:
        if line:
            draw.text((av_x, curr_y), line, font=font_text, fill=(238, 238, 238, 255))
        curr_y += line_height

    if media_img:
        curr_y += 8
        m_mask = Image.new("L", media_img.size, 0)
        ImageDraw.Draw(m_mask).rounded_rectangle([(0, 0), media_img.size], radius=10, fill=255)
        canvas.paste(media_img, (av_x, curr_y), m_mask)
        draw.rounded_rectangle([(av_x, curr_y), (av_x + media_img.size[0], curr_y + media_img.size[1])], radius=10, outline=(50, 50, 50, 255), width=1)
        curr_y += media_img.size[1] + 14
    else:
        curr_y += 8

    draw.line([(av_x, curr_y), (W - card_padding - 8, curr_y)], fill=(45, 45, 45, 255), width=1)
    curr_y += 14

    _draw_vector_thumbs_up(draw, av_x + 6, curr_y)
    draw.text((av_x + 28, curr_y), str(likes_str), font=font_footer, fill=(170, 170, 170, 255))

    _draw_vector_thumbs_down(draw, av_x + 110, curr_y)

    _draw_vector_comment(draw, av_x + 160, curr_y)
    draw.text((av_x + 184, curr_y), str(comments_str), font=font_footer, fill=(170, 170, 170, 255))

    _draw_vector_share(draw, W - card_padding - 88, curr_y)
    draw.text((W - card_padding - 66, curr_y), "Bagikan", font=font_footer, fill=(170, 170, 170, 255))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    buf.seek(0)
    return buf


async def render_youtube_community_card(
    channel_name: str,
    avatar_url: str = None,
    post_text: str = "",
    published_time: str = "Baru saja",
    media_url: str = None,
    likes_str: str = "0",
    comments_str: str = "0"
) -> io.BytesIO:
    avatar_bytes = None
    media_bytes = None

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://www.youtube.com/",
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
        _render_yt_card_sync,
        channel_name,
        avatar_bytes,
        post_text,
        published_time,
        media_bytes,
        likes_str,
        comments_str
    )
