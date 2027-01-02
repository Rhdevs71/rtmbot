from .common import *
from .typography import *
from .badges import (
    compute_member_badge_entries,
    draw_badge_strip,
    draw_circular_bot_stamp,
    resolve_bot_logo_bytes,
)

_ASSET_FONTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "fonts")


def _load_booster_font(filename: str, size: int):
    p = os.path.join(_ASSET_FONTS_DIR, filename)
    try:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    except Exception:
        pass
    return ImageFont.load_default()


def _wrap_centered_lines(draw, text: str, font, max_w: int) -> list:
    words = (text or "").split()
    lines = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        bbox = draw.textbbox((0, 0), cand, font=font)
        if (bbox[2] - bbox[0]) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _draw_tracked_centered(draw, center_x: int, y: int, text: str, font, fill: tuple, tracking: int = 3):
    chars = list(str(text or ""))
    if not chars:
        return
    widths = []
    for ch in chars:
        b = font.getbbox(ch)
        widths.append(max(2, b[2] - b[0]))
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)
    cur_x = center_x - total_w // 2
    for ch, cw in zip(chars, widths):
        draw.text((cur_x, y), ch, font=font, fill=fill)
        cur_x += cw + tracking


async def generate_booster_card(
    bot: discord.Client,
    guild: discord.Guild,
    member: discord.Member,
    boost_count: int = 1,
    tier: str = "Tier 1",
    custom_bg_url: str = None,
    badges_data: list = None,
) -> io.BytesIO:
    """Menghasilkan Kartu Apresiasi Server Booster bertema dark midnight purple-gold portrait 800x1020."""
    avatar_bytes = None
    if member:
        try:
            avatar_bytes = await member.display_avatar.replace(size=256, format="png").read()
        except Exception:
            pass

    custom_bg_bytes = None
    if custom_bg_url and str(custom_bg_url).startswith("http"):
        try:
            timeout = aiohttp.ClientTimeout(total=5)
            async with aiohttp.ClientSession(timeout=timeout) as sess:
                async with sess.get(custom_bg_url) as r:
                    if r.status == 200:
                        custom_bg_bytes = await r.read()
        except Exception:
            pass

    bot_logo_bytes = await resolve_bot_logo_bytes(bot)
    display_badges = list(badges_data[:6]) if badges_data is not None else compute_member_badge_entries(
        guild=guild,
        member_or_user=member,
        max_badges=6,
        prioritize_ids=["booster"],
    )

    safe_name = clean_display_text(member.display_name if member else "Booster")
    safe_tag = clean_display_text(member.name if member else "booster")
    safe_guild_name = clean_display_text(guild.name if guild else "Server")

    server_owner_name = await resolve_guild_owner_name(bot, guild)
    server_owner_role = f"Owner {safe_guild_name[:22]}"

    bot_name = clean_display_text(bot.user.display_name if bot and bot.user else "Raka Asisten")
    bot_role = "Maskot & Asisten Server"

    def _render() -> io.BytesIO:
        W, H = 800, 1020
        fonts = get_card_fonts()

        f_srv_title = _load_booster_font("arialbd.ttf", 21)
        f_srv_sub = _load_booster_font("arial.ttf", 14)
        f_pill = _load_booster_font("arialbd.ttf", 14)
        f_hero_name = _load_booster_font("georgiab.ttf", 46)
        f_tag = _load_booster_font("arial.ttf", 18)
        f_thanks = _load_booster_font("arialbd.ttf", 13)
        f_headline = _load_booster_font("arialbd.ttf", 23)
        f_body = _load_booster_font("arial.ttf", 18)
        f_badge_hdr = _load_booster_font("arialbd.ttf", 13)
        f_foot_name = _load_booster_font("georgiab.ttf", 21)
        f_foot_role = _load_booster_font("arial.ttf", 13)

        c_bg_top = (17, 13, 34)
        c_bg_mid = (30, 19, 52)
        c_bg_bot = (14, 11, 27)
        c_gold = (212, 175, 55, 215)
        c_gold_soft = (232, 200, 130, 255)
        c_pink = (242, 112, 178, 255)
        c_pink_soft = (242, 112, 178, 115)
        c_white = (255, 255, 255, 255)
        c_muted = (170, 164, 194, 255)
        c_body = (195, 190, 216, 255)

        if custom_bg_bytes:
            try:
                raw_bg = Image.open(io.BytesIO(custom_bg_bytes)).convert("RGBA")
                bw, bh = raw_bg.size
                ratio = max(W / bw, H / bh)
                new_sz = (int(bw * ratio), int(bh * ratio))
                raw_bg = raw_bg.resize(new_sz, Image.Resampling.LANCZOS)
                cx = (new_sz[0] - W) // 2
                cy = (new_sz[1] - H) // 2
                card = raw_bg.crop((cx, cy, cx + W, cy + H))
                dark_veil = Image.new("RGBA", (W, H), (19, 13, 36, 215))
                card = Image.alpha_composite(card, dark_veil)
            except Exception:
                card = None
        else:
            card = None

        if card is None:
            card = Image.new("RGBA", (W, H), c_bg_top + (255,))
            bg_draw = ImageDraw.Draw(card)
            half_h = int(H * 0.48)
            for y in range(H):
                if y <= half_h:
                    t = y / max(1, half_h)
                    base = c_bg_top
                    nxt = c_bg_mid
                else:
                    t = (y - half_h) / max(1, H - half_h)
                    base = c_bg_mid
                    nxt = c_bg_bot
                r = int(base[0] + (nxt[0] - base[0]) * t)
                g = int(base[1] + (nxt[1] - base[1]) * t)
                b = int(base[2] + (nxt[2] - base[2]) * t)
                bg_draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

            glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            g_draw = ImageDraw.Draw(glow)
            g_draw.ellipse([(W // 2 - 220, 60), (W // 2 + 220, 480)], fill=(120, 45, 135, 58))
            glow = glow.filter(ImageFilter.GaussianBlur(55))
            card = Image.alpha_composite(card, glow)

        draw = ImageDraw.Draw(card)

        draw.rounded_rectangle([(14, 14), (W - 14, H - 14)], radius=24, outline=c_gold, width=2)
        draw.rounded_rectangle([(24, 24), (W - 24, H - 24)], radius=18, outline=(120, 108, 150, 75), width=1)

        srv_header = safe_guild_name.upper()[:24]
        draw.text((46, 46), srv_header, font=f_srv_title, fill=c_gold_soft)
        draw.text((46, 76), "Kartu Apresiasi Booster", font=f_srv_sub, fill=c_muted)

        pill_w, pill_h = 190, 38
        pill_x, pill_y = W - 46 - pill_w, 48
        draw.rounded_rectangle([(pill_x, pill_y), (pill_x + pill_w, pill_y + pill_h)], radius=19, fill=c_pink)
        p_txt = "SERVER BOOSTER"
        pb = f_pill.getbbox(p_txt)
        pw = pb[2] - pb[0]
        ph = pb[3] - pb[1]
        draw.text((pill_x + (pill_w - pw) // 2, pill_y + (pill_h - ph) // 2 - 2), p_txt, font=f_pill, fill=(28, 14, 38, 255))

        draw.line([(46, 114), (W - 46, 114)], fill=(120, 108, 150, 95), width=1)

        av_cx, av_cy, av_r = W // 2, 252, 92
        draw.ellipse([(av_cx - av_r - 12, av_cy - av_r - 12), (av_cx + av_r + 12, av_cy + av_r + 12)], outline=c_pink_soft, width=2)
        if avatar_bytes:
            try:
                av_im = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_r * 2, av_r * 2), Image.Resampling.LANCZOS)
                av_mask = Image.new("L", (av_r * 2, av_r * 2), 0)
                ImageDraw.Draw(av_mask).ellipse((0, 0, av_r * 2, av_r * 2), fill=255)
                card.paste(av_im, (av_cx - av_r, av_cy - av_r), av_mask)
            except Exception:
                draw.ellipse([(av_cx - av_r, av_cy - av_r), (av_cx + av_r, av_cy + av_r)], fill=(65, 50, 95, 255))
        else:
            draw.ellipse([(av_cx - av_r, av_cy - av_r), (av_cx + av_r, av_cy + av_r)], fill=(65, 50, 95, 255))
        draw.ellipse([(av_cx - av_r - 3, av_cy - av_r - 3), (av_cx + av_r + 3, av_cy + av_r + 3)], outline=c_pink, width=4)

        draw_text_with_fallback(draw, (W // 2, 382), safe_name[:22], f_hero_name, fonts["name_header_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=c_white, align="center")

        tag_txt = f"@{safe_tag}"
        tb = f_tag.getbbox(tag_txt)
        tw = tb[2] - tb[0]
        draw.text((W // 2 - tw // 2, 438), tag_txt, font=f_tag, fill=c_muted)

        _draw_tracked_centered(draw, W // 2, 482, "TERIMA KASIH TELAH MEM-BOOST SERVER", f_thanks, c_gold_soft, tracking=3)

        head_txt = f"Makasih banyak udah nge-boost {safe_guild_name}!"
        if len(head_txt) > 46:
            head_txt = head_txt[:43] + "..."
        hb = f_headline.getbbox(head_txt)
        hw = hb[2] - hb[0]
        draw.text((W // 2 - hw // 2, 534), head_txt, font=f_headline, fill=c_white)

        body_msg = (
            "Dukungan kamu bikin tongkrongan ini makin ramai, "
            "seru, dan asik. Selamat nongkrong bareng teman-teman di sini!"
        )
        b_lines = _wrap_centered_lines(draw, body_msg, f_body, 600)
        by = 578
        for ln in b_lines[:3]:
            lb = f_body.getbbox(ln)
            lw = lb[2] - lb[0]
            draw.text((W // 2 - lw // 2, by), ln, font=f_body, fill=c_body)
            by += 31

        panel_box = [(46, 706), (W - 46, 868)]
        panel_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        p_draw = ImageDraw.Draw(panel_layer)
        p_draw.rounded_rectangle(panel_box, radius=16, fill=(28, 22, 50, 210), outline=(120, 110, 155, 110), width=1)
        card = Image.alpha_composite(card, panel_layer)
        draw = ImageDraw.Draw(card)

        _draw_tracked_centered(draw, W // 2, 722, "BADGES", f_badge_hdr, c_muted, tracking=4)

        if display_badges:
            draw_badge_strip(
                canvas=card,
                center_x=W // 2,
                top_y=754,
                badge_entries=display_badges,
                icon_size=54,
                gap=24,
                label_color=c_body,
                label_size=11,
            )

        foot_y = 920
        draw_text_with_fallback(draw, (46, foot_y), server_owner_name[:18], f_foot_name, fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=c_white, align="left")
        draw_text_with_fallback(draw, (46, foot_y + 28), server_owner_role, f_foot_role, fonts["sign_role_cjk"], fonts["cmap_sans_reg"], fonts["cmap_cjk_reg"], fill=c_muted, align="left")

        draw_circular_bot_stamp(
            canvas=card,
            cx=W // 2,
            cy=foot_y + 22,
            radius=30,
            logo_bytes=bot_logo_bytes,
            ring_outer_color=c_gold,
            ring_inner_color=(24, 18, 42, 255),
        )

        draw_text_with_fallback(draw, (W - 46, foot_y), bot_name[:18], f_foot_name, fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=c_white, align="right")
        draw_text_with_fallback(draw, (W - 46, foot_y + 28), bot_role, f_foot_role, fonts["sign_role_cjk"], fonts["cmap_sans_reg"], fonts["cmap_cjk_reg"], fill=c_muted, align="right")

        buf = io.BytesIO()
        card.convert("RGB").save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf

    return await asyncio.to_thread(_render)
