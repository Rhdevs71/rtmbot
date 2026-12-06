from .common import *
from .typography import *
from .member import draw_star, draw_sakura, draw_luxury_wax_seal


async def generate_booster_card(
    bot: discord.Client,
    guild: discord.Guild,
    member: discord.Member,
    boost_count: int = 1,
    tier: str = "Tier 1",
    custom_bg_url: str = None
) -> io.BytesIO:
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

    safe_name = clean_display_text(member.display_name if member else "Booster")
    safe_tag = clean_display_text(member.name if member else "booster")
    safe_guild_name = clean_display_text(guild.name if guild else "Server")

    server_owner = guild.owner if guild else None
    server_owner_name = clean_display_text(server_owner.display_name if server_owner else "Owner Server")
    server_owner_role = f"Owner & Pendiri {safe_guild_name[:18]}"

    bot_name = clean_display_text(bot.user.display_name if bot and bot.user else "Raka Asisten")
    bot_role = "Maskot & Asisten Server"

    now_year = str(datetime.utcnow().year)

    def _render() -> io.BytesIO:
        W, H = 1024, 631
        fonts = get_card_fonts()

        bg_top = (242, 245, 249)
        bg_bot = (227, 235, 245)
        panel_bg = (236, 242, 248, 255)
        avatar_box_bg = (239, 244, 250, 255)
        tag_box_bg = (230, 238, 246, 255)
        gold_dark = (194, 166, 73, 255)
        gold_light = (176, 194, 212, 255)
        text_dark = (27, 38, 59, 255)
        text_sub = (87, 111, 134, 255)
        badge_bg = (43, 67, 96, 255)
        seal_bg = (30, 45, 66, 255)
        quote_color = (80, 105, 125, 255)

        if custom_bg_bytes:
            try:
                raw_bg = Image.open(io.BytesIO(custom_bg_bytes)).convert("RGBA")
                bg_w, bg_h = raw_bg.size
                ratio = max(W / bg_w, H / bg_h)
                new_size = (int(bg_w * ratio), int(bg_h * ratio))
                raw_bg = raw_bg.resize(new_size, Image.Resampling.LANCZOS)
                crop_x = (new_size[0] - W) // 2
                crop_y = (new_size[1] - H) // 2
                card = raw_bg.crop((crop_x, crop_y, crop_x + W, crop_y + H))
                soft_tint = Image.new("RGBA", (W, H), (242, 245, 249, 220))
                card = Image.alpha_composite(card, soft_tint)
            except Exception:
                card = Image.new("RGBA", (W, H), (255, 255, 255, 255))
        else:
            card = Image.new("RGBA", (W, H), (255, 255, 255, 255))
            draw_bg = ImageDraw.Draw(card)
            for y in range(H):
                r = int(bg_top[0] + (bg_bot[0] - bg_top[0]) * (y / H))
                g = int(bg_top[1] + (bg_bot[1] - bg_top[1]) * (y / H))
                b = int(bg_top[2] + (bg_bot[2] - bg_top[2]) * (y / H))
                draw_bg.line([(0, y), (W, y)], fill=(r, g, b, 255))

        draw = ImageDraw.Draw(card)

        draw.rectangle([(20, 20), (W - 20, H - 22)], outline=gold_dark, width=4)
        draw.rectangle([(32, 32), (W - 32, H - 33)], outline=gold_light, width=1)

        bracket_len = 22
        dot_dist = 7
        draw.line([(42, 42), (42 + bracket_len, 42)], fill=gold_dark, width=2)
        draw.line([(42, 42), (42, 42 + bracket_len)], fill=gold_dark, width=2)
        draw.ellipse([(42 + dot_dist - 2, 42 + dot_dist - 2), (42 + dot_dist + 2, 42 + dot_dist + 2)], fill=gold_dark)

        draw.line([(W - 42, 42), (W - 42 - bracket_len, 42)], fill=gold_dark, width=2)
        draw.line([(W - 42, 42), (W - 42, 42 + bracket_len)], fill=gold_dark, width=2)
        draw.ellipse([(W - 42 - dot_dist - 2, 42 + dot_dist - 2), (W - 42 - dot_dist + 2, 42 + dot_dist + 2)], fill=gold_dark)

        draw.line([(42, H - 43), (42 + bracket_len, H - 43)], fill=gold_dark, width=2)
        draw.line([(42, H - 43), (42, H - 43 - bracket_len)], fill=gold_dark, width=2)
        draw.ellipse([(42 + dot_dist - 2, H - 43 - dot_dist - 2), (42 + dot_dist + 2, H - 43 - dot_dist + 2)], fill=gold_dark)

        draw.line([(W - 42, H - 43), (W - 42 - bracket_len, H - 43)], fill=gold_dark, width=2)
        draw.line([(W - 42, H - 43), (W - 42, H - 43 - bracket_len)], fill=gold_dark, width=2)
        draw.ellipse([(W - 42 - dot_dist - 2, H - 43 - dot_dist - 2), (W - 42 - dot_dist + 2, H - 43 - dot_dist + 2)], fill=gold_dark)

        title_text = f"KARTU APRESIASI BOOSTER • {safe_guild_name.upper()}"
        draw_text_with_fallback(draw, (58, 48), title_text, fonts["title"], fonts["title_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="left")
        draw.text((58, 86), "PENGHARGAAN DUKUNGAN NITRO SERVER", font=fonts["subtitle"], fill=text_sub)

        badge_tier = "SERVER BOOSTER"
        badge_w, badge_h = 200, 38
        badge_x, badge_y = W - 58 - badge_w, 54
        draw.rounded_rectangle([(badge_x, badge_y), (badge_x + badge_w, badge_y + badge_h)], radius=8, fill=badge_bg)
        bw = fonts["badge"].getbbox(badge_tier)
        b_w = bw[2] - bw[0]
        b_h = bw[3] - bw[1]
        draw.text((badge_x + (badge_w - b_w) // 2, badge_y + (badge_h - b_h) // 2 - 2), badge_tier, font=fonts["badge"], fill=(255, 255, 255, 255))

        draw.line([(58, 109), (W - 58, 109)], fill=gold_dark, width=1)

        frame_box = [(58, 138), (212, 345)]
        draw.rounded_rectangle(frame_box, radius=8, fill=avatar_box_bg, outline=gold_light, width=1)

        pic_cx, pic_cy, pic_r = 135, 222, 54
        if avatar_bytes:
            try:
                av_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((pic_r * 2, pic_r * 2), Image.Resampling.LANCZOS)
                av_mask = Image.new("L", (pic_r * 2, pic_r * 2), 0)
                ImageDraw.Draw(av_mask).ellipse((0, 0, pic_r * 2, pic_r * 2), fill=255)
                card.paste(av_img, (pic_cx - pic_r, pic_cy - pic_r), av_mask)
            except Exception:
                draw.ellipse([(pic_cx - pic_r, pic_cy - pic_r), (pic_cx + pic_r, pic_cy + pic_r)], fill=(120, 140, 170, 255))
        else:
            draw.ellipse([(pic_cx - pic_r, pic_cy - pic_r), (pic_cx + pic_r, pic_cy + pic_r)], fill=(120, 140, 170, 255))

        draw.ellipse([(pic_cx - pic_r - 2, pic_cy - pic_r - 2), (pic_cx + pic_r + 2, pic_cy + pic_r + 2)], outline=gold_dark, width=2)

        tag_box = [(75, 302), (195, 332)]
        draw.rounded_rectangle(tag_box, radius=6, fill=tag_box_bg, outline=gold_light, width=1)
        draw_text_with_fallback(draw, (135, 310), safe_name[:12], fonts["photo_label"], fonts["photo_label_cjk"], fonts["cmap_sans_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")

        user_header_text = f"{safe_name} (@{safe_tag})"
        draw_text_with_fallback(draw, (246, 146), user_header_text, fonts["name_header"], fonts["name_header_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="left")

        sub_thank = "TERIMA KASIH TELAH MEM-BOOST SERVER!"
        draw_text_with_fallback(draw, (246, 185), sub_thank, fonts["subtitle"], fonts["subtitle"], fonts["cmap_serif_bold"], fonts["cmap_serif_bold"], fill=text_sub, align="left")

        msg_box = [(246, 215), (780, 345)]
        draw.rounded_rectangle(msg_box, radius=8, fill=panel_bg, outline=gold_light, width=1)

        m1 = f"Makasih banyak {safe_name} udah nge-boost {safe_guild_name}!"
        m2 = "Dukungan kamu bikin tongkrongan ini makin ramai, seru, dan asik."
        m3 = "Selamat nongkrong dan have fun bareng teman-teman di sini!"
        draw_text_with_fallback(draw, (266, 232), m1, fonts["label"], fonts["label"], fonts["cmap_serif_bold"], fonts["cmap_serif_bold"], fill=text_dark, align="left")
        draw_text_with_fallback(draw, (266, 266), m2, fonts["quote"], fonts["quote_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=quote_color, align="left")
        draw_text_with_fallback(draw, (266, 298), m3, fonts["quote"], fonts["quote_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=quote_color, align="left")

        seal_cx, seal_cy = 887, 240
        teeth = 36
        outer_r = 64
        inner_r = 59
        scallop_pts = []
        for i in range(teeth * 2):
            angle = i * math.pi / teeth
            r_dist = outer_r if i % 2 == 0 else inner_r
            x_pt = seal_cx + r_dist * math.cos(angle)
            y_pt = seal_cy + r_dist * math.sin(angle)
            scallop_pts.append((x_pt, y_pt))

        darker_seal = (max(0, seal_bg[0] - 15), max(0, seal_bg[1] - 15), max(0, seal_bg[2] - 15), 255)
        draw.polygon(scallop_pts, fill=seal_bg, outline=darker_seal)
        draw.ellipse([(seal_cx - 60, seal_cy - 60), (seal_cx + 60, seal_cy + 60)], fill=seal_bg, outline=gold_dark, width=2)

        dot_r = 53
        for i in range(30):
            angle = i * 2 * math.pi / 30
            dx = seal_cx + dot_r * math.cos(angle)
            dy = seal_cy + dot_r * math.sin(angle)
            draw.ellipse([(dx - 1.5, dy - 1.5), (dx + 1.5, dy + 1.5)], fill=(255, 223, 128, 255))

        draw_sakura(draw, seal_cx, seal_cy - 28, r_petal=5, fill=(255, 190, 210, 255), outline=(200, 70, 90, 255))

        st_b = fonts["stamp_title"].getbbox("• BOOSTER •")
        w1 = st_b[2] - st_b[0]
        draw.text((seal_cx - w1 // 2, seal_cy - 12), "• BOOSTER •", font=fonts["stamp_title"], fill=(255, 245, 220, 255))

        sd_b = fonts["stamp_date"].getbbox("NITRO")
        w2 = sd_b[2] - sd_b[0]
        draw.text((seal_cx - w2 // 2, seal_cy + 5), "NITRO", font=fonts["stamp_date"], fill=(255, 255, 255, 255))

        sy_b = fonts["stamp_sub"].getbbox(now_year)
        w3 = sy_b[2] - sy_b[0]
        draw.text((seal_cx - w3 // 2, seal_cy + 25), now_year, font=fonts["stamp_sub"], fill=(255, 230, 230, 255))

        draw.line([(58, 415), (W - 58, 415)], fill=gold_light, width=1)

        quote_text = f"Apresiasi dan terima kasih tulus dari seluruh keluarga besar {safe_guild_name} atas dukunganmu."
        draw_text_with_fallback(draw, (W // 2, 445), quote_text, fonts["quote"], fonts["quote_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=quote_color, align="center")

        cx_left = 185
        draw_text_with_fallback(draw, (cx_left, 482), server_owner_name, fonts["sign_name"], fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")
        draw_text_with_fallback(draw, (cx_left, 510), server_owner_role, fonts["sign_role"], fonts["sign_role_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=text_sub, align="center")

        draw_star(draw, W // 2 - 36, 498, r_outer=13, r_inner=6)
        draw_sakura(draw, W // 2, 498, r_petal=7)
        draw_star(draw, W // 2 + 36, 498, r_outer=13, r_inner=6)

        cx_right = 835
        draw_text_with_fallback(draw, (cx_right, 482), bot_name, fonts["sign_name"], fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")
        draw_text_with_fallback(draw, (cx_right, 510), bot_role, fonts["sign_role"], fonts["sign_role_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=text_sub, align="center")

        auth_str = f"KARTU APRESIASI SERVER BOOSTER • {safe_guild_name.upper()}"
        a_bbox = fonts["auth_id"].getbbox(auth_str)
        aw = a_bbox[2] - a_bbox[0]
        draw.text(((W - aw) // 2, 572), auth_str, font=fonts["auth_id"], fill=text_sub)

        buf = io.BytesIO()
        card.save(buf, format="PNG")
        buf.seek(0)
        return buf

    return await asyncio.to_thread(_render)
