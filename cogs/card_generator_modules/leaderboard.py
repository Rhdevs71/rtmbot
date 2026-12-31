from .common import *
from .typography import *


def get_leaderboard_fonts():
    """Load font tipografi modern untuk banner visual leaderboard."""
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    search_dirs = [
        os.path.join(base_dir, "assets", "fonts"),
        os.path.join(base_dir, "data", "fonts"),
        r"C:\Windows\Fonts",
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/liberation",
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

    f_bold = find_font(["msyhbd.ttc", "segoeuib.ttf", "arialbd.ttf", "NotoSansCJK-Bold.ttc", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"])
    f_reg = find_font(["msyh.ttc", "segoeui.ttf", "arial.ttf", "NotoSansCJK-Regular.ttc", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"])

    def load_font(path, size):
        try:
            if path and os.path.exists(path):
                return ImageFont.truetype(path, size)
        except Exception:
            pass
        return ImageFont.load_default()

    return {
        "title": load_font(f_bold, 24),
        "subtitle": load_font(f_reg, 13),
        "badge": load_font(f_bold, 11),
        "podium_num": load_font(f_bold, 44),
        "podium_rank": load_font(f_bold, 10),
        "podium_name": load_font(f_bold, 15),
        "podium_score": load_font(f_bold, 14),
        "podium_sub": load_font(f_reg, 11),
        "table_hdr": load_font(f_bold, 13),
        "row_rank": load_font(f_bold, 12),
        "row_name": load_font(f_bold, 13),
        "row_score": load_font(f_bold, 13),
        "row_sub": load_font(f_reg, 10),
        "name_1": load_font(f_bold, 17),
        "name_23": load_font(f_bold, 15),
        "score_1": load_font(f_bold, 15),
        "score_23": load_font(f_bold, 13),
        "sub": load_font(f_reg, 12),
        "footer": load_font(f_reg, 11),
    }

def draw_crown(draw, cx, cy, w=38, h=22, fill=(245, 158, 11, 255)):
    hw = w // 2
    pts = [
        (cx - hw, cy + h // 2),
        (cx - hw, cy - h // 4),
        (cx - hw // 2, cy + h // 4),
        (cx, cy - h // 2),
        (cx + hw // 2, cy + h // 4),
        (cx + hw, cy - h // 4),
        (cx + hw, cy + h // 2)
    ]
    draw.polygon(pts, fill=fill)
    for p in [(cx - hw, cy - h // 4), (cx, cy - h // 2), (cx + hw, cy - h // 4)]:
        draw.ellipse([(p[0] - 2, p[1] - 2), (p[0] + 2, p[1] + 2)], fill=(255, 240, 150, 255))

def draw_fallback_avatar(card, cx, cy, radius, initial, bg_color, fonts):
    diam = radius * 2
    av = Image.new("RGBA", (diam, diam), (0, 0, 0, 0))
    d = ImageDraw.Draw(av)
    d.ellipse([(0, 0), (diam - 1, diam - 1)], fill=bg_color)
    f = fonts["name_23"]
    bb = f.getbbox(initial)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    d.text(((diam - tw) // 2, (diam - th) // 2 - 2), initial, font=f, fill=(255, 255, 255, 255))
    mask = Image.new("L", (diam, diam), 0)
    ImageDraw.Draw(mask).ellipse([(0, 0), (diam - 1, diam - 1)], fill=255)
    card.paste(av, (cx - radius, cy - radius), mask)

async def generate_top3_podium_card(
    guild: discord.Guild,
    top_users_data: list,
    title_tag: str = "TOP 3 LEADERBOARD",
    subtitle_text: str = None,
    bot_name: str = None,
    footer_system: str = "Sistem Leveling & Aktivitas Server"
) -> io.BytesIO:
    """
    Menghasilkan gambar visual leaderboard HD 3 Besar (1000x580 PNG)
    dengan 3-tier podium emas, perak, dan perunggu simetris tanpa tabel kosong.
    """
    safe_guild_name = clean_display_text(guild.name if guild else "SERVER DISCORD", fallback="SERVER DISCORD")
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M WIB")

    async def _get_avatar(m, sz):
        if not m or not getattr(m, "display_avatar", None):
            return None
        try:
            return await asyncio.wait_for(m.display_avatar.replace(size=sz, format="png").read(), timeout=4.0)
        except Exception:
            return None

    avatar_tasks = []
    for idx, item in enumerate(top_users_data[:3]):
        m_obj = item.get("member") or item.get("user")
        if not m_obj and guild and item.get("name"):
            target_name = item.get("name", "").strip().lower()
            if target_name:
                for gm in guild.members:
                    if gm.display_name.lower() == target_name or gm.name.lower() == target_name:
                        m_obj = gm
                        break
        avatar_tasks.append(_get_avatar(m_obj, 128))

    avatars = await asyncio.gather(*avatar_tasks, return_exceptions=True)

    enriched_users = []
    for idx, item in enumerate(top_users_data[:3]):
        av_bytes = avatars[idx] if idx < len(avatars) and isinstance(avatars[idx], (bytes, bytearray)) else None
        m_obj = item.get("member") or item.get("user")
        fallback_name = getattr(m_obj, "display_name", f"Member {idx + 1}")
        enriched_users.append({
            "name": item.get("name", fallback_name),
            "score_str": item.get("score_str", "+0 EXP"),
            "sub_str": item.get("sub_str", "Lvl 0"),
            "rank": item.get("rank", idx + 1),
            "avatar_bytes": av_bytes
        })

    def _render() -> io.BytesIO:
        W, H = 1000, 580
        card = Image.new("RGBA", (W, H), (11, 15, 25, 255))
        draw = ImageDraw.Draw(card)
        fonts = get_leaderboard_fonts()

        for y in range(H):
            r = int(11 + (y / H) * (28 - 11))
            g = int(15 + (y / H) * (38 - 15))
            b = int(25 + (y / H) * (56 - 25))
            draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

        draw.rounded_rectangle([(16, 16), (W - 16, H - 16)], radius=16, outline=(51, 65, 85, 200), width=1)
        draw.rounded_rectangle([(20, 20), (W - 20, H - 20)], radius=14, outline=(255, 255, 255, 14), width=1)

        tag_display = clean_display_text(title_tag, fallback="TOP 3").upper()
        tb = fonts["badge"].getbbox(tag_display)
        tb_w = tb[2] - tb[0]
        draw.rounded_rectangle([(42, 32), (42 + tb_w + 18, 32 + 24)], radius=6, fill=(30, 58, 138, 220), outline=(59, 130, 246, 255), width=1)
        draw.text((51, 37), tag_display, font=fonts["badge"], fill=(191, 219, 254, 255))

        draw.text((42, 62), safe_guild_name, font=fonts["title"], fill=(255, 255, 255, 255))
        sub_desc = subtitle_text or "Top 3 Anggota Teratas Berdasarkan Aktivitas dan Perolehan Server"
        draw.text((42, 96), clean_display_text(sub_desc, fallback=sub_desc), font=fonts["subtitle"], fill=(148, 163, 184, 255))
        draw.line([(42, 122), (W - 42, 122)], fill=(51, 65, 85, 160), width=1)

        podium_cfg = [
            {
                "rank": 2, "idx": 1, "cx": 230, "r": 42,
                "ped_box": [(140, 420), (320, 505)], "ped_top": [(140, 420), (320, 425)],
                "hi_color": (203, 213, 225, 255), "num_color": (203, 213, 225, 110),
                "score_color": (226, 232, 240, 255), "pill_text": "2ND PLACE",
                "name_font": fonts["name_23"], "score_font": fonts["score_23"],
                "av_y": 275, "name_y": 332, "score_y": 358, "sub_y": 382
            },
            {
                "rank": 1, "idx": 0, "cx": 500, "r": 50,
                "ped_box": [(395, 370), (605, 505)], "ped_top": [(395, 370), (605, 376)],
                "hi_color": (234, 179, 8, 255), "num_color": (234, 179, 8, 130),
                "score_color": (250, 204, 21, 255), "pill_text": "1ST PLACE",
                "name_font": fonts["name_1"], "score_font": fonts["score_1"],
                "av_y": 218, "name_y": 282, "score_y": 308, "sub_y": 332
            },
            {
                "rank": 3, "idx": 2, "cx": 770, "r": 42,
                "ped_box": [(680, 445), (860, 505)], "ped_top": [(680, 445), (860, 450)],
                "hi_color": (249, 115, 22, 255), "num_color": (249, 115, 22, 110),
                "score_color": (253, 186, 116, 255), "pill_text": "3RD PLACE",
                "name_font": fonts["name_23"], "score_font": fonts["score_23"],
                "av_y": 300, "name_y": 358, "score_y": 384, "sub_y": 408
            }
        ]

        for cfg in podium_cfg:
            draw.rounded_rectangle(cfg["ped_box"], radius=10, fill=(30, 41, 59, 230), outline=(51, 65, 85, 200), width=1)
            draw.rounded_rectangle(cfg["ped_top"], radius=3, fill=cfg["hi_color"])

            num_str = str(cfg["rank"])
            nb = fonts["podium_num"].getbbox(num_str)
            nw = nb[2] - nb[0]
            num_y = (cfg["ped_box"][0][1] + cfg["ped_box"][1][1]) // 2 - 12
            draw.text((cfg["cx"] - nw // 2, num_y), num_str, font=fonts["podium_num"], fill=cfg["num_color"])

            pt = cfg["pill_text"]
            pb = fonts["podium_rank"].getbbox(pt)
            pw = pb[2] - pb[0]
            pill_y = cfg["ped_box"][0][1] + 10
            draw.rounded_rectangle([(cfg["cx"] - pw // 2 - 8, pill_y), (cfg["cx"] + pw // 2 + 8, pill_y + 18)], radius=5, fill=(15, 23, 42, 220), outline=cfg["hi_color"], width=1)
            draw.text((cfg["cx"] - pw // 2, pill_y + 3), pt, font=fonts["podium_rank"], fill=cfg["hi_color"])

            cx = cfg["cx"]
            ay = cfg["av_y"]
            r = cfg["r"]

            if cfg["idx"] < len(enriched_users):
                u = enriched_users[cfg["idx"]]
                av_b = u.get("avatar_bytes")
                if av_b:
                    try:
                        av_img = Image.open(io.BytesIO(av_b)).convert("RGBA").resize((r * 2, r * 2), Image.Resampling.LANCZOS)
                        mask = Image.new("L", (r * 2, r * 2), 0)
                        ImageDraw.Draw(mask).ellipse([(0, 0), (r * 2 - 1, r * 2 - 1)], fill=255)
                        card.paste(av_img, (cx - r, ay - r), mask)
                    except Exception:
                        init_char = u["name"][0].upper() if u["name"] else "?"
                        draw_fallback_avatar(card, cx, ay, r, init_char, (51, 65, 85, 255), fonts)
                else:
                    init_char = u["name"][0].upper() if u["name"] else "?"
                    draw_fallback_avatar(card, cx, ay, r, init_char, (51, 65, 85, 255), fonts)

                draw.ellipse([(cx - r - 2, ay - r - 2), (cx + r + 2, ay + r + 2)], outline=cfg["hi_color"], width=3)

                if cfg["rank"] == 1:
                    draw_crown(draw, cx, ay - r - 16, w=38, h=22)

                uname = clean_display_text(u["name"], fallback=f"Juara {cfg['rank']}")
                if len(uname) > 15:
                    uname = uname[:13] + ".."
                ub = cfg["name_font"].getbbox(uname)
                uw = ub[2] - ub[0]
                draw.text((cx - uw // 2, cfg["name_y"]), uname, font=cfg["name_font"], fill=(255, 255, 255, 255))

                sc = clean_display_text(u["score_str"], fallback="+0")
                sb = cfg["score_font"].getbbox(sc)
                sw = sb[2] - sb[0]
                draw.text((cx - sw // 2, cfg["score_y"]), sc, font=cfg["score_font"], fill=cfg["score_color"])

                sub = clean_display_text(u["sub_str"], fallback="-")
                sub_b = fonts["sub"].getbbox(sub)
                sub_w = sub_b[2] - sub_b[0]
                draw.text((cx - sub_w // 2, cfg["sub_y"]), sub, font=fonts["sub"], fill=(148, 163, 184, 255))
            else:
                draw_fallback_avatar(card, cx, ay, r, "-", (30, 41, 59, 255), fonts)
                draw.ellipse([(cx - r - 2, ay - r - 2), (cx + r + 2, ay + r + 2)], outline=(51, 65, 85, 200), width=1)
                dash = "-"
                db = fonts["sub"].getbbox(dash)
                draw.text((cx - (db[2] - db[0]) // 2, ay - 8), dash, font=fonts["sub"], fill=(100, 116, 139, 255))
                empty_lbl = "Belum Terisi"
                eb = fonts["sub"].getbbox(empty_lbl)
                ew = eb[2] - eb[0]
                draw.text((cx - ew // 2, cfg["name_y"]), empty_lbl, font=fonts["sub"], fill=(100, 116, 139, 255))

        draw.line([(42, 532), (W - 42, 532)], fill=(51, 65, 85, 160), width=1)
        resolved_bot_name = bot_name or (guild.me.display_name if guild and getattr(guild, "me", None) else "ハキムラーマン")
        footer_bot_str = f"{clean_display_text(resolved_bot_name, fallback='ハキムラーマン')} • {footer_system}"
        draw.text((42, 545), footer_bot_str, font=fonts["footer"], fill=(100, 116, 139, 255))
        ts_text = f"Diperbarui: {now_str}"
        tb = fonts["footer"].getbbox(ts_text)
        tw = tb[2] - tb[0]
        draw.text((W - 42 - tw, 545), ts_text, font=fonts["footer"], fill=(100, 116, 139, 255))

        buf = io.BytesIO()
        card.save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf

    return await asyncio.to_thread(_render)

async def generate_weekly_leaderboard_card(
    guild: discord.Guild,
    top_users_data: list,
    title_tag: str = "WEEKLY LEADERBOARD",
    subtitle_text: str = None,
    bot_name: str = None,
    footer_system: str = "Sistem Leveling & Aktivitas Server"
) -> io.BytesIO:
    safe_guild_name = clean_display_text(guild.name if guild else "SERVER DISCORD", fallback="SERVER DISCORD")
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M WIB")

    async def _get_avatar(m, sz):
        if not m or not getattr(m, "display_avatar", None):
            return None
        try:
            return await asyncio.wait_for(m.display_avatar.replace(size=sz, format="png").read(), timeout=4.0)
        except Exception:
            return None

    avatar_tasks = []
    for idx, item in enumerate(top_users_data[:10]):
        sz = 128 if idx < 3 else 64
        m_obj = item.get("member") or item.get("user")
        if not m_obj and guild and item.get("name"):
            target_name = item.get("name", "").strip().lower()
            if target_name:
                for gm in guild.members:
                    if gm.display_name.lower() == target_name or gm.name.lower() == target_name:
                        m_obj = gm
                        break
        avatar_tasks.append(_get_avatar(m_obj, sz))

    avatars = await asyncio.gather(*avatar_tasks, return_exceptions=True)

    enriched_users = []
    for idx, item in enumerate(top_users_data[:10]):
        av_bytes = avatars[idx] if idx < len(avatars) and isinstance(avatars[idx], (bytes, bytearray)) else None
        m_obj = item.get("member") or item.get("user")
        fallback_name = getattr(m_obj, "display_name", f"Member {idx + 1}")
        enriched_users.append({
            "name": item.get("name", fallback_name),
            "score_str": item.get("score_str", "+0 EXP"),
            "sub_str": item.get("sub_str", "Voice: 0m"),
            "rank": item.get("rank", idx + 1),
            "avatar_bytes": av_bytes
        })

    def _render() -> io.BytesIO:
        W, H = 1200, 675
        card = Image.new("RGBA", (W, H), (11, 15, 25, 255))
        draw = ImageDraw.Draw(card)
        fonts = get_leaderboard_fonts()

        for y in range(H):
            r = int(11 + (y / H) * (30 - 11))
            g = int(15 + (y / H) * (41 - 15))
            b = int(25 + (y / H) * (59 - 25))
            draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

        draw.rounded_rectangle([(18, 18), (W - 18, H - 18)], radius=16, outline=(51, 65, 85, 200), width=1)
        draw.rounded_rectangle([(22, 22), (W - 22, H - 22)], radius=14, outline=(255, 255, 255, 15), width=1)

        tag_display = clean_display_text(title_tag, fallback="LEADERBOARD").upper()
        tb = fonts["badge"].getbbox(tag_display)
        tb_w = tb[2] - tb[0]
        draw.rounded_rectangle([(45, 36), (45 + tb_w + 18, 36 + 24)], radius=6, fill=(30, 58, 138, 200), outline=(59, 130, 246, 255), width=1)
        draw.text((54, 41), tag_display, font=fonts["badge"], fill=(191, 219, 254, 255))

        draw.text((45, 66), safe_guild_name, font=fonts["title"], fill=(255, 255, 255, 255))
        sub_desc = subtitle_text or "Top 10 Perolehan EXP & Aktivitas Mingguan Server • Reset Otomatis Setiap Senin 00:00 UTC"
        draw.text((45, 100), clean_display_text(sub_desc, fallback=sub_desc), font=fonts["subtitle"], fill=(148, 163, 184, 255))
        draw.line([(45, 126), (W - 45, 126)], fill=(51, 65, 85, 160), width=1)

        podium_cfg = [
            {
                "rank": 2, "idx": 1, "cx": 135, "r": 38,
                "ped_box": [(70, 435), (200, 585)], "ped_top": [(70, 435), (200, 441)],
                "ped_color": (30, 41, 59, 230), "hi_color": (203, 213, 225, 255),
                "ring_color": (203, 213, 225, 255), "num_color": (203, 213, 225, 120),
                "score_color": (226, 232, 240, 255), "pill_text": "2ND PLACE",
                "av_y": 315, "name_y": 365, "score_y": 388, "sub_y": 409
            },
            {
                "rank": 1, "idx": 0, "cx": 315, "r": 46,
                "ped_box": [(235, 385), (395, 585)], "ped_top": [(235, 385), (395, 391)],
                "ped_color": (30, 41, 59, 230), "hi_color": (234, 179, 8, 255),
                "ring_color": (234, 179, 8, 255), "num_color": (234, 179, 8, 140),
                "score_color": (250, 204, 21, 255), "pill_text": "1ST PLACE",
                "av_y": 245, "name_y": 305, "score_y": 330, "sub_y": 353
            },
            {
                "rank": 3, "idx": 2, "cx": 495, "r": 38,
                "ped_box": [(430, 470), (560, 585)], "ped_top": [(430, 470), (560, 476)],
                "ped_color": (30, 41, 59, 230), "hi_color": (249, 115, 22, 255),
                "ring_color": (249, 115, 22, 255), "num_color": (249, 115, 22, 120),
                "score_color": (253, 186, 116, 255), "pill_text": "3RD PLACE",
                "av_y": 355, "name_y": 405, "score_y": 428, "sub_y": 449
            }
        ]

        for cfg in podium_cfg:
            draw.rounded_rectangle(cfg["ped_box"], radius=10, fill=cfg["ped_color"], outline=(51, 65, 85, 200), width=1)
            draw.rounded_rectangle(cfg["ped_top"], radius=3, fill=cfg["hi_color"])

            num_str = str(cfg["rank"])
            nb = fonts["podium_num"].getbbox(num_str)
            nw = nb[2] - nb[0]
            num_y = (cfg["ped_box"][0][1] + cfg["ped_box"][1][1]) // 2 - 10
            draw.text((cfg["cx"] - nw // 2, num_y), num_str, font=fonts["podium_num"], fill=cfg["num_color"])

            pt = cfg["pill_text"]
            pb = fonts["podium_rank"].getbbox(pt)
            pw = pb[2] - pb[0]
            draw.rounded_rectangle([(cfg["cx"] - pw // 2 - 8, cfg["ped_box"][0][1] + 10), (cfg["cx"] + pw // 2 + 8, cfg["ped_box"][0][1] + 28)], radius=5, fill=(15, 23, 42, 200), outline=cfg["hi_color"], width=1)
            draw.text((cfg["cx"] - pw // 2, cfg["ped_box"][0][1] + 13), pt, font=fonts["podium_rank"], fill=cfg["hi_color"])

            cx = cfg["cx"]
            ay = cfg["av_y"]
            r = cfg["r"]

            if cfg["idx"] < len(enriched_users):
                u = enriched_users[cfg["idx"]]
                av_b = u.get("avatar_bytes")
                if av_b:
                    try:
                        av_img = Image.open(io.BytesIO(av_b)).convert("RGBA").resize((r * 2, r * 2), Image.Resampling.LANCZOS)
                        mask = Image.new("L", (r * 2, r * 2), 0)
                        ImageDraw.Draw(mask).ellipse([(0, 0), (r * 2 - 1, r * 2 - 1)], fill=255)
                        card.paste(av_img, (cx - r, ay - r), mask)
                    except Exception:
                        init_char = u["name"][0].upper() if u["name"] else "?"
                        draw_fallback_avatar(card, cx, ay, r, init_char, (51, 65, 85, 255), fonts)
                else:
                    init_char = u["name"][0].upper() if u["name"] else "?"
                    draw_fallback_avatar(card, cx, ay, r, init_char, (51, 65, 85, 255), fonts)

                draw.ellipse([(cx - r - 2, ay - r - 2), (cx + r + 2, ay + r + 2)], outline=cfg["ring_color"], width=3)

                if cfg["rank"] == 1:
                    draw_crown(draw, cx, ay - r - 16, w=34, h=20)

                uname = clean_display_text(u["name"], fallback=f"Rank {cfg['rank']}")
                if len(uname) > 14:
                    uname = uname[:12] + ".."
                ub = fonts["podium_name"].getbbox(uname)
                uw = ub[2] - ub[0]
                draw.text((cx - uw // 2, cfg["name_y"]), uname, font=fonts["podium_name"], fill=(255, 255, 255, 255))

                sc = clean_display_text(u["score_str"], fallback="+0")
                sb = fonts["podium_score"].getbbox(sc)
                sw = sb[2] - sb[0]
                draw.text((cx - sw // 2, cfg["score_y"]), sc, font=fonts["podium_score"], fill=cfg["score_color"])

                sub = clean_display_text(u["sub_str"], fallback="-")
                sub_b = fonts["podium_sub"].getbbox(sub)
                sub_w = sub_b[2] - sub_b[0]
                draw.text((cx - sub_w // 2, cfg["sub_y"]), sub, font=fonts["podium_sub"], fill=(148, 163, 184, 255))
            else:
                draw_fallback_avatar(card, cx, ay, r, "-", (30, 41, 59, 255), fonts)
                draw.ellipse([(cx - r - 2, ay - r - 2), (cx + r + 2, ay + r + 2)], outline=(51, 65, 85, 200), width=1)
                empty_lbl = "Belum Terisi"
                eb = fonts["podium_sub"].getbbox(empty_lbl)
                ew = eb[2] - eb[0]
                draw.text((cx - ew // 2, cfg["name_y"]), empty_lbl, font=fonts["podium_sub"], fill=(100, 116, 139, 255))

        draw.text((615, 142), "PERINGKAT #4 - #10", font=fonts["table_hdr"], fill=(255, 255, 255, 255))
        draw.text((1060, 144), "PEROLEHAN EXP", font=fonts["podium_rank"], fill=(148, 163, 184, 255))

        start_y = 172
        row_h = 49
        gap = 9
        for i in range(3, 10):
            row_idx = i - 3
            ry = start_y + row_idx * (row_h + gap)
            draw.rounded_rectangle([(615, ry), (1155, ry + row_h)], radius=8, fill=(24, 33, 47, 180), outline=(51, 65, 85, 140), width=1)

            rank_str = f"#{i + 1}"
            rb = fonts["row_rank"].getbbox(rank_str)
            rw = rb[2] - rb[0]
            draw.rounded_rectangle([(627, ry + 10), (665, ry + 38)], radius=6, fill=(15, 23, 42, 220), outline=(51, 65, 85, 180), width=1)
            draw.text((646 - rw // 2, ry + 16), rank_str, font=fonts["row_rank"], fill=(203, 213, 225, 255))

            if i < len(enriched_users):
                u = enriched_users[i]
                av_b = u.get("avatar_bytes")
                if av_b:
                    try:
                        av_img = Image.open(io.BytesIO(av_b)).convert("RGBA").resize((32, 32), Image.Resampling.LANCZOS)
                        mask = Image.new("L", (32, 32), 0)
                        ImageDraw.Draw(mask).ellipse([(0, 0), (31, 31)], fill=255)
                        card.paste(av_img, (680, ry + 8), mask)
                    except Exception:
                        init_char = u["name"][0].upper() if u["name"] else "?"
                        draw_fallback_avatar(card, 696, ry + 24, 16, init_char, (71, 85, 105, 255), fonts)
                else:
                    init_char = u["name"][0].upper() if u["name"] else "?"
                    draw_fallback_avatar(card, 696, ry + 24, 16, init_char, (71, 85, 105, 255), fonts)

                draw.ellipse([(680, ry + 8), (712, ry + 40)], outline=(100, 116, 139, 200), width=1)

                uname = clean_display_text(u["name"], fallback=f"Rank {i + 1}")
                if len(uname) > 18:
                    uname = uname[:16] + ".."
                draw.text((724, ry + 16), uname, font=fonts["row_name"], fill=(255, 255, 255, 255))

                sc = clean_display_text(u["score_str"], fallback="+0")
                sb = fonts["row_score"].getbbox(sc)
                sw = sb[2] - sb[0]
                draw.text((1140 - sw, ry + 9), sc, font=fonts["row_score"], fill=(56, 189, 248, 255))

                sub = clean_display_text(u["sub_str"], fallback="-")
                sub_b = fonts["row_sub"].getbbox(sub)
                sub_w = sub_b[2] - sub_b[0]
                draw.text((1140 - sub_w, ry + 28), sub, font=fonts["row_sub"], fill=(148, 163, 184, 255))
            else:
                draw.text((724, ry + 16), "-", font=fonts["row_sub"], fill=(100, 116, 139, 255))

        draw.line([(45, 622), (W - 45, 622)], fill=(51, 65, 85, 160), width=1)
        resolved_bot_name = bot_name or (guild.me.display_name if guild and getattr(guild, "me", None) else "ハキムラーマン")
        footer_bot_str = f"{clean_display_text(resolved_bot_name, fallback='ハキムラーマン')} • {footer_system}"
        draw.text((45, 636), footer_bot_str, font=fonts["footer"], fill=(100, 116, 139, 255))
        ts_text = f"Diperbarui: {now_str}"
        tb = fonts["footer"].getbbox(ts_text)
        tw = tb[2] - tb[0]
        draw.text((W - 45 - tw, 636), ts_text, font=fonts["footer"], fill=(100, 116, 139, 255))

        buf = io.BytesIO()
        card.save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf

    return await asyncio.to_thread(_render)
