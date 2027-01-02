from .common import *
from .typography import *
from .serial import get_or_create_member_serial_id
from .badges import (
    compute_member_badge_entries,
    draw_badge_strip,
    draw_circular_bot_stamp,
    resolve_bot_logo_bytes,
)


def draw_star(draw, cx, cy, r_outer=15, r_inner=7, fill=(245, 195, 60, 255), outline=(180, 135, 30, 255)):
    points = []
    for i in range(10):
        r = r_outer if i % 2 == 0 else r_inner
        angle = i * math.pi / 5 - math.pi / 2
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        points.append((x, y))
    draw.polygon(points, fill=fill, outline=outline)

def draw_sakura(draw, cx, cy, r_petal=9, fill=(255, 170, 195, 255), outline=(215, 95, 130, 255)):
    for i in range(5):
        angle = i * 2 * math.pi / 5 - math.pi / 2
        px = cx + 8 * math.cos(angle)
        py = cy + 8 * math.sin(angle)
        draw.ellipse([(px - r_petal, py - r_petal), (px + r_petal, py + r_petal)], fill=fill, outline=outline)
    draw.ellipse([(cx - 5, cy - 5), (cx + 5, cy + 5)], fill=(255, 235, 120, 255))

def draw_luxury_wax_seal(draw, cx, cy, radius=78, stamp_title="• RESMI •", stamp_date="19 JUL", stamp_year="THN 2024", fonts=None):
    """Render stempel lilin mewah bergaya kekaisaran dengan 36 gerigi bintang & cincin manik emas."""
    teeth = 36
    outer_r = radius
    inner_r = radius - 5
    scallop_pts = []
    for i in range(teeth * 2):
        angle = i * math.pi / teeth
        r = outer_r if i % 2 == 0 else inner_r
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        scallop_pts.append((x, y))

    draw.polygon(scallop_pts, fill=(140, 25, 25, 255), outline=(90, 15, 15, 255))
    draw.ellipse([(cx - radius + 4, cy - radius + 4), (cx + radius - 4, cy + radius - 4)],
                 fill=(185, 38, 38, 255), outline=(218, 165, 32, 255), width=2)

    dot_r = radius - 11
    for i in range(30):
        angle = i * 2 * math.pi / 30
        dx = cx + dot_r * math.cos(angle)
        dy = cy + dot_r * math.sin(angle)
        draw.ellipse([(dx - 1.5, dy - 1.5), (dx + 1.5, dy + 1.5)], fill=(255, 223, 128, 255))

    draw.ellipse([(cx - radius + 16, cy - radius + 16), (cx + radius - 16, cy + radius - 16)],
                 outline=(218, 165, 32, 200), width=1)

    draw_sakura(draw, cx, cy - 35, r_petal=5, fill=(255, 190, 210, 255), outline=(200, 70, 90, 255))

    b1 = fonts["stamp_title"].getbbox(stamp_title)
    w1 = b1[2] - b1[0]
    draw.text((cx - w1 // 2, cy - 18), stamp_title, font=fonts["stamp_title"], fill=(255, 245, 220, 255))

    b2 = fonts["stamp_date"].getbbox(stamp_date)
    w2 = b2[2] - b2[0]
    draw.text((cx - w2 // 2, cy + 2), stamp_date, font=fonts["stamp_date"], fill=(255, 255, 255, 255))

    b3 = fonts["stamp_sub"].getbbox(stamp_year)
    w3 = b3[2] - b3[0]
    draw.text((cx - w3 // 2, cy + 25), stamp_year, font=fonts["stamp_sub"], fill=(255, 230, 230, 255))

async def generate_official_member_card(
    bot: discord.Client,
    target: discord.Member,
    guild: discord.Guild,
    exp: int = 0,
    level: int = 0,
    balance: int = 0,
    rank_pos: int = None,
    custom_title: str = None,
    badges_data: list = None,
) -> io.BytesIO:
    """
    Menghasilkan file gambar Kartu Resmi Anggota (Sertifikat Eksklusif 1024x631 PNG)
    yang digunakan untuk command /rank dan banner pesan sambutan (welcome).
    """
    if rank_pos is None and guild and target:
        try:
            rank_pos = get_or_create_member_serial_id(guild, target)
        except Exception:
            pass

    avatar_bytes = None
    try:
        avatar_bytes = await target.display_avatar.replace(size=256, format="png").read()
    except Exception:
        pass

    bot_logo_bytes = await resolve_bot_logo_bytes(bot)
    display_badges = list(badges_data[:6]) if badges_data is not None else compute_member_badge_entries(
        guild=guild,
        member_or_user=target,
        exp=exp,
        level=level,
        balance=balance,
        max_badges=6,
    )

    safe_user_name = clean_display_text(target.display_name)
    safe_guild_name = clean_display_text(guild.name)

    user_roles = [r for r in target.roles if r.name != "@everyone"]
    highest_role_name = clean_display_text(user_roles[-1].name.upper() if user_roles else "ANGGOTA RESMI")

    server_owner_name = await resolve_guild_owner_name(bot, guild)
    server_owner_role = f"Owner & Pendiri {safe_guild_name[:18]}"

    try:
        app_info = await bot.application_info()
        bot_owner = app_info.owner
        bot_owner_name = clean_display_text(bot_owner.display_name if bot_owner else "DRH71")
    except Exception:
        bot_owner_name = "DRH71"

    bot_display_name = clean_display_text(bot.user.display_name if bot.user else "Bot")
    bot_owner_role = f"Pengembang & Owner Bot {bot_display_name}"

    months_id = ["JAN", "FEB", "MAR", "APR", "MEI", "JUN", "JUL", "AGU", "SEP", "OKT", "NOV", "DES"]
    months_full_id = [
        "JANUARI", "FEBRUARI", "MARET", "APRIL", "MEI", "JUNI",
        "JULI", "AGUSTUS", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DESEMBER"
    ]
    if target.joined_at:
        j_dt = target.joined_at
        j_day = f"{j_dt.day:02d}"
        j_month_num = j_dt.month
        j_month_short = months_id[j_month_num - 1]
        j_month_full = months_full_id[j_month_num - 1]
        j_year = str(j_dt.year)
    else:
        now_dt = datetime.utcnow()
        j_day = f"{now_dt.day:02d}"
        j_month_short = months_id[now_dt.month - 1]
        j_month_full = months_full_id[now_dt.month - 1]
        j_year = str(now_dt.year)

    official_date_str = f"{int(j_day)} {j_month_full} {j_year}"
    stamp_date_str = f"{int(j_day)} {j_month_short}"
    stamp_year_str = f"THN {j_year}"
    sub_header_str = f"SERTIFIKAT RESMI KEANGGOTAAN • SEJAK {j_year}"

    def _render() -> io.BytesIO:
        W, H = 1024, 631
        card = Image.new("RGBA", (W, H), (255, 251, 242, 255))
        draw = ImageDraw.Draw(card)
        fonts = get_card_fonts()

        gold_dark = (212, 175, 55, 255)
        gold_light = (217, 189, 138, 255)
        text_dark = (44, 34, 30, 255)
        text_gold = (140, 115, 85, 255)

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

        title_text = clean_display_text(custom_title) if custom_title else f"KARTU RESMI ANGGOTA • {safe_guild_name.upper()}"
        draw_text_with_fallback(draw, (58, 48), title_text, fonts["title"], fonts["title_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="left")
        draw.text((58, 86), sub_header_str, font=fonts["subtitle"], fill=text_gold)

        if rank_pos is not None:
            badge_tier = f"RANK: #{rank_pos} • CLASS-A" if rank_pos > 3 else "RANK: S-CLASS MASTER"
        else:
            badge_tier = "ANGGOTA RESMI VERIFIED"

        badge_w, badge_h = 220, 38
        badge_x, badge_y = W - 58 - badge_w, 54
        draw.rounded_rectangle([(badge_x, badge_y), (badge_x + badge_w, badge_y + badge_h)], radius=8, fill=(192, 57, 43, 255))
        bw = fonts["badge"].getbbox(badge_tier)
        b_w = bw[2] - bw[0]
        b_h = bw[3] - bw[1]
        draw.text((badge_x + (badge_w - b_w) // 2, badge_y + (badge_h - b_h) // 2 - 2), badge_tier, font=fonts["badge"], fill=(255, 255, 255, 255))

        draw.line([(58, 109), (W - 58, 109)], fill=gold_dark, width=1)

        frame_box = [(58, 138), (212, 345)]
        draw.rounded_rectangle(frame_box, radius=8, fill=(255, 246, 233, 255), outline=gold_light, width=1)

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
        draw.rounded_rectangle(tag_box, radius=6, fill=(248, 237, 218, 255), outline=gold_light, width=1)
        short_u = safe_user_name[:12]
        draw_text_with_fallback(draw, (135, 310), short_u, fonts["photo_label"], fonts["photo_label_cjk"], fonts["cmap_sans_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")

        user_header_text = f"{safe_user_name} • {highest_role_name}"
        if len(user_header_text) > 36:
            user_header_text = user_header_text[:33] + "..."
        draw_text_with_fallback(draw, (246, 154), user_header_text, fonts["name_header"], fonts["name_header_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="left")

        user_suffix = str(target.id)[-5:]
        guild_suffix = str(guild.id)[-4:] if guild else "0000"
        license_number = f"{user_suffix}-{guild_suffix}"
        field_y = 205
        fields = [
            ("NOMOR LISENSI", license_number),
            ("TANGGAL RESMI", official_date_str),
            ("STATUS", "AKTIF & TERVERIFIKASI RESMI"),
            ("TOTAL EXP", f"{exp:,} EXP (Level {level})"),
            ("SALDO KAS", f"{balance:,} RSWN"),
        ]
        for label, val in fields:
            draw.text((246, field_y), label, font=fonts["label"], fill=text_gold)
            draw.text((435, field_y), val, font=fonts["value"], fill=text_dark)
            field_y += 33

        seal_cx, seal_cy = 887, 240
        draw_circular_bot_stamp(
            canvas=card,
            cx=seal_cx,
            cy=seal_cy,
            radius=68,
            logo_bytes=bot_logo_bytes,
            ring_outer_color=gold_dark,
            ring_inner_color=(26, 26, 30, 255),
        )

        draw.line([(58, 408), (W - 58, 408)], fill=gold_light, width=1)

        quote_text = f"Lisensi resmi ini diterbitkan secara sah atas keaktifan dan keanggotaan terverifikasi di server {safe_guild_name}."
        draw_text_with_fallback(draw, (W // 2, 424), quote_text, fonts["quote"], fonts["quote_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=(122, 103, 80, 255), align="center")

        cx_left = 168
        draw_text_with_fallback(draw, (cx_left, 488), server_owner_name, fonts["sign_name"], fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")
        draw_text_with_fallback(draw, (cx_left, 518), server_owner_role, fonts["sign_role"], fonts["sign_role_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=text_gold, align="center")

        bh_txt = "BADGES"
        bh_b = fonts["stamp_sub"].getbbox(bh_txt)
        bh_w = bh_b[2] - bh_b[0]
        draw.text((W // 2 - bh_w // 2, 456), bh_txt, font=fonts["stamp_sub"], fill=text_gold)

        if display_badges:
            draw_badge_strip(
                canvas=card,
                center_x=W // 2,
                top_y=476,
                badge_entries=display_badges,
                icon_size=44,
                gap=14,
                label_color=(122, 103, 80, 255),
                label_size=10,
            )
        else:
            draw_star(draw, W // 2 - 36, 504, r_outer=13, r_inner=6)
            draw_sakura(draw, W // 2, 504, r_petal=7)
            draw_star(draw, W // 2 + 36, 504, r_outer=13, r_inner=6)

        cx_right = 842
        draw_text_with_fallback(draw, (cx_right, 488), bot_owner_name, fonts["sign_name"], fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")
        draw_text_with_fallback(draw, (cx_right, 518), bot_owner_role, fonts["sign_role"], fonts["sign_role_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=text_gold, align="center")

        auth_str = f"ID OTENTIKASI RESMI: RTM-{target.id}-VERIFIED"
        a_bbox = fonts["auth_id"].getbbox(auth_str)
        aw = a_bbox[2] - a_bbox[0]
        draw.text(((W - aw) // 2, 572), auth_str, font=fonts["auth_id"], fill=(160, 145, 125, 255))

        buf = io.BytesIO()
        card.convert("RGB").save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf

    return await asyncio.to_thread(_render)


async def generate_torn_farewell_card(
    bot: discord.Client,
    target: discord.Member,
    guild: discord.Guild,
    exp: int = 0,
    level: int = 0,
    balance: int = 0,
    rank_pos: int = None,
    custom_title: str = None,
    badges_data: list = None,
) -> io.BytesIO:
    """
    Menghasilkan file gambar Kartu Pelepasan Anggota (Torn / Revoked Certificate 1024x631 PNG)
    yang mereplikasi sertifikat resmi anggota dengan efek robekan fisik bergerigi dan stempel dicabut (REVOKED).
    """
    if rank_pos is None and guild and target:
        try:
            rank_pos = get_or_create_member_serial_id(guild, target)
        except Exception:
            pass

    avatar_bytes = None
    try:
        avatar_bytes = await target.display_avatar.replace(size=256, format="png").read()
    except Exception:
        pass

    bot_logo_bytes = await resolve_bot_logo_bytes(bot)
    display_badges = list(badges_data[:6]) if badges_data is not None else compute_member_badge_entries(
        guild=guild,
        member_or_user=target,
        exp=exp,
        level=level,
        balance=balance,
        max_badges=6,
    )

    safe_user_name = clean_display_text(target.display_name)
    safe_guild_name = clean_display_text(guild.name if guild else "SERVER")

    user_roles = [r for r in getattr(target, "roles", []) if r.name != "@everyone"]
    highest_role_name = clean_display_text(user_roles[-1].name.upper() if user_roles else "BEKAS ANGGOTA")

    server_owner_name = await resolve_guild_owner_name(bot, guild)
    server_owner_role = f"Owner & Pendiri {safe_guild_name[:18]}"

    try:
        app_info = await bot.application_info()
        bot_owner = app_info.owner
        bot_owner_name = clean_display_text(bot_owner.display_name if bot_owner else "DRH71")
    except Exception:
        bot_owner_name = "DRH71"

    bot_display_name = clean_display_text(bot.user.display_name if bot.user else "Bot")
    bot_owner_role = f"Pengembang & Owner Bot {bot_display_name}"

    months_id = ["JAN", "FEB", "MAR", "APR", "MEI", "JUN", "JUL", "AGU", "SEP", "OKT", "NOV", "DES"]
    months_full_id = [
        "JANUARI", "FEBRUARI", "MARET", "APRIL", "MEI", "JUNI",
        "JULI", "AGUSTUS", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DESEMBER"
    ]

    now_dt = datetime.now()
    if getattr(target, "joined_at", None):
        j_dt = target.joined_at
        j_day = f"{j_dt.day:02d}"
        j_month_num = j_dt.month
        j_month_short = months_id[j_month_num - 1]
        j_month_full = months_full_id[j_month_num - 1]
        j_year = str(j_dt.year)
        try:
            now_for_calc = now_dt.replace(tzinfo=j_dt.tzinfo) if j_dt.tzinfo else now_dt
            diff_days = max(1, (now_for_calc - j_dt).days)
            duration_str = f"{diff_days:,} HARI BERSAMA"
        except Exception:
            duration_str = "SELESAI"
    else:
        j_day = f"{now_dt.day:02d}"
        j_month_short = months_id[now_dt.month - 1]
        j_month_full = months_full_id[now_dt.month - 1]
        j_year = str(now_dt.year)
        duration_str = "SELESAI"

    official_join_str = f"{int(j_day)} {j_month_full} {j_year}"
    leave_day = f"{now_dt.day:02d}"
    leave_month = months_full_id[now_dt.month - 1]
    leave_year = str(now_dt.year)
    official_leave_str = f"{int(leave_day)} {leave_month} {leave_year}"

    stamp_date_str = f"{int(leave_day)} {months_id[now_dt.month - 1]}"
    stamp_year_str = f"THN {leave_year}"
    sub_header_str = f"STATUS KEANGGOTAAN: LISENSI DICABUT • {leave_year}"

    def _render() -> io.BytesIO:
        W, H = 1024, 631
        cert = Image.new("RGBA", (W, H), (250, 246, 238, 255))
        draw = ImageDraw.Draw(cert)
        fonts = get_card_fonts()

        gold_dark = (160, 125, 45, 255)
        gold_light = (200, 170, 110, 255)
        text_dark = (44, 34, 30, 255)
        text_gold = (130, 105, 75, 255)
        crimson = (192, 57, 43, 255)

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

        title_text = clean_display_text(custom_title) if custom_title else f"KARTU RESMI ANGGOTA • {safe_guild_name.upper()}"
        draw_text_with_fallback(draw, (58, 48), title_text, fonts["title"], fonts["title_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="left")
        draw.text((58, 86), sub_header_str, font=fonts["subtitle"], fill=crimson)

        badge_tier = "STATUS: TELAH KELUAR"
        badge_w, badge_h = 220, 38
        badge_x, badge_y = W - 58 - badge_w, 54
        draw.rounded_rectangle([(badge_x, badge_y), (badge_x + badge_w, badge_y + badge_h)], radius=8, fill=crimson)
        bw = fonts["badge"].getbbox(badge_tier)
        b_w = bw[2] - bw[0]
        b_h = bw[3] - bw[1]
        draw.text((badge_x + (badge_w - b_w) // 2, badge_y + (badge_h - b_h) // 2 - 2), badge_tier, font=fonts["badge"], fill=(255, 255, 255, 255))

        draw.line([(58, 109), (W - 58, 109)], fill=gold_dark, width=1)

        frame_box = [(58, 138), (212, 345)]
        draw.rounded_rectangle(frame_box, radius=8, fill=(245, 236, 225, 255), outline=crimson, width=2)

        pic_cx, pic_cy, pic_r = 135, 222, 54
        if avatar_bytes:
            try:
                av_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((pic_r * 2, pic_r * 2), Image.Resampling.LANCZOS)
                gray_av = av_img.convert("L").convert("RGBA")
                av_img = Image.blend(av_img, gray_av, 0.4)
                av_mask = Image.new("L", (pic_r * 2, pic_r * 2), 0)
                ImageDraw.Draw(av_mask).ellipse((0, 0, pic_r * 2, pic_r * 2), fill=255)
                cert.paste(av_img, (pic_cx - pic_r, pic_cy - pic_r), av_mask)
            except Exception:
                draw.ellipse([(pic_cx - pic_r, pic_cy - pic_r), (pic_cx + pic_r, pic_cy + pic_r)], fill=(150, 150, 150, 255))
        else:
            draw.ellipse([(pic_cx - pic_r, pic_cy - pic_r), (pic_cx + pic_r, pic_cy + pic_r)], fill=(150, 150, 150, 255))

        draw.ellipse([(pic_cx - pic_r - 2, pic_cy - pic_r - 2), (pic_cx + pic_r + 2, pic_cy + pic_r + 2)], outline=crimson, width=2)

        tag_box = [(75, 302), (195, 332)]
        draw.rounded_rectangle(tag_box, radius=6, fill=(235, 220, 210, 255), outline=crimson, width=1)
        short_u = safe_user_name[:12]
        draw_text_with_fallback(draw, (135, 310), short_u, fonts["photo_label"], fonts["photo_label_cjk"], fonts["cmap_sans_bold"], fonts["cmap_cjk_bold"], fill=crimson, align="center")

        user_header_text = f"{safe_user_name} • BEKAS {highest_role_name}"
        if len(user_header_text) > 36:
            user_header_text = user_header_text[:33] + "..."
        draw_text_with_fallback(draw, (246, 154), user_header_text, fonts["name_header"], fonts["name_header_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="left")

        user_suffix = str(target.id)[-5:]
        guild_suffix = str(guild.id)[-4:] if guild else "0000"
        license_number = f"{user_suffix}-{guild_suffix}"
        field_y = 205
        fields = [
            ("NOMOR LISENSI :", license_number),
            ("TANGGAL RESMI :", official_join_str),
            ("TANGGAL KELUAR:", official_leave_str),
            ("DURASI WAKTU  :", duration_str),
            ("STATUS        :", "NON-AKTIF (TELAH HENGKANG)"),
        ]
        for label, val in fields:
            draw.text((246, field_y), label, font=fonts["label"], fill=text_gold)
            val_fill = crimson if "NON-AKTIF" in val else text_dark
            draw.text((435, field_y), val, font=fonts["value"], fill=val_fill)
            field_y += 33

        seal_cx, seal_cy = 887, 240
        draw_circular_bot_stamp(
            canvas=cert,
            cx=seal_cx,
            cy=seal_cy,
            radius=68,
            logo_bytes=bot_logo_bytes,
            ring_outer_color=crimson,
            ring_inner_color=(38, 28, 28, 255),
            grayscale=True,
        )

        draw.line([(58, 408), (W - 58, 408)], fill=gold_light, width=1)

        quote_text = f"Keanggotaan resmi pada server {safe_guild_name} telah berakhir. Hak akses dan lisensi dinyatakan dicabut."
        draw_text_with_fallback(draw, (W // 2, 424), quote_text, fonts["quote"], fonts["quote_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=crimson, align="center")

        cx_left = 168
        draw_text_with_fallback(draw, (cx_left, 488), server_owner_name, fonts["sign_name"], fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")
        draw_text_with_fallback(draw, (cx_left, 518), server_owner_role, fonts["sign_role"], fonts["sign_role_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=text_gold, align="center")

        bh_txt = "BADGES"
        bh_b = fonts["stamp_sub"].getbbox(bh_txt)
        bh_w = bh_b[2] - bh_b[0]
        draw.text((W // 2 - bh_w // 2, 456), bh_txt, font=fonts["stamp_sub"], fill=crimson)

        if display_badges:
            draw_badge_strip(
                canvas=cert,
                center_x=W // 2,
                top_y=476,
                badge_entries=display_badges,
                icon_size=44,
                gap=14,
                label_color=(140, 70, 65, 255),
                label_size=10,
            )
        else:
            draw_star(draw, W // 2 - 36, 504, r_outer=13, r_inner=6, fill=(200, 80, 80, 255), outline=crimson)
            draw_sakura(draw, W // 2, 504, r_petal=7, fill=(230, 160, 160, 255), outline=crimson)
            draw_star(draw, W // 2 + 36, 504, r_outer=13, r_inner=6, fill=(200, 80, 80, 255), outline=crimson)

        cx_right = 842
        draw_text_with_fallback(draw, (cx_right, 488), bot_owner_name, fonts["sign_name"], fonts["sign_name_cjk"], fonts["cmap_serif_bold"], fonts["cmap_cjk_bold"], fill=text_dark, align="center")
        draw_text_with_fallback(draw, (cx_right, 518), bot_owner_role, fonts["sign_role"], fonts["sign_role_cjk"], fonts["cmap_serif_reg"], fonts["cmap_cjk_reg"], fill=text_gold, align="center")

        auth_str = f"ID OTENTIKASI: RTM-{target.id}-REVOKED"
        a_bbox = fonts["auth_id"].getbbox(auth_str)
        aw = a_bbox[2] - a_bbox[0]
        draw.text(((W - aw) // 2, 572), auth_str, font=fonts["auth_id"], fill=crimson)

        stamp_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        s_draw = ImageDraw.Draw(stamp_layer)
        stamp_box = [(W // 2 - 250, 250), (W // 2 + 250, 350)]
        s_draw.rectangle(stamp_box, outline=(210, 40, 40, 180), width=5)
        s_draw.rectangle([(stamp_box[0][0] + 6, stamp_box[0][1] + 6), (stamp_box[1][0] - 6, stamp_box[1][1] - 6)], outline=(210, 40, 40, 130), width=2)
        stamp_text = "DICABUT / REVOKED"
        st_bbox = fonts["title"].getbbox(stamp_text)
        st_w = st_bbox[2] - st_bbox[0]
        s_draw.text((W // 2 - st_w // 2, 274), stamp_text, font=fonts["title"], fill=(210, 40, 40, 180))
        sub_stamp = "• LISENSI ANGGOTA KELUAR •"
        sb_bbox = fonts["subtitle"].getbbox(sub_stamp)
        sb_w = sb_bbox[2] - sb_bbox[0]
        s_draw.text((W // 2 - sb_w // 2, 318), sub_stamp, font=fonts["subtitle"], fill=(190, 30, 30, 160))

        stamp_layer = stamp_layer.rotate(13, resample=Image.Resampling.BICUBIC, center=(W // 2, 300))
        cert = Image.alpha_composite(cert, stamp_layer)

        final_canvas = Image.new("RGBA", (W, H), (18, 20, 24, 255))
        rnd = random.Random(target.id)
        x_start = rnd.randint(600, 640)
        x_end = rnd.randint(630, 670)

        tear_points = []
        num_steps = 100
        for i in range(num_steps + 1):
            t = i / num_steps
            y = int(t * H)
            base_x = x_start + (x_end - x_start) * t
            noise = math.sin(t * 14) * 8 + math.cos(t * 31) * 5 + rnd.uniform(-4, 4)
            tear_points.append((int(base_x + noise), y))

        mask_left = Image.new("L", (W, H), 0)
        draw_ml = ImageDraw.Draw(mask_left)
        draw_ml.polygon([(0, 0)] + tear_points + [(0, H)], fill=255)

        mask_right = Image.new("L", (W, H), 0)
        draw_mr = ImageDraw.Draw(mask_right)
        draw_mr.polygon([(W, 0)] + tear_points + [(W, H)], fill=255)

        left_piece = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        left_piece.paste(cert, (0, 0), mask_left)

        right_piece = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        right_piece.paste(cert, (0, 0), mask_right)

        fiber_draw = ImageDraw.Draw(left_piece)
        for i in range(len(tear_points) - 1):
            fiber_draw.line([tear_points[i], tear_points[i + 1]], fill=(255, 255, 255, 200), width=3)

        right_rotated = right_piece.rotate(-2.0, resample=Image.Resampling.BICUBIC, center=(x_start, H // 2), translate=(26, 16))

        shadow_mask = right_rotated.split()[3].filter(ImageFilter.GaussianBlur(10))
        shadow = Image.new("RGBA", (W, H), (0, 0, 0, 160))
        final_canvas.paste(shadow, (8, 8), shadow_mask)

        final_canvas.paste(left_piece, (0, 0), left_piece)
        final_canvas.paste(right_rotated, (0, 0), right_rotated)

        buf = io.BytesIO()
        final_canvas.save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf

    return await asyncio.to_thread(_render)

