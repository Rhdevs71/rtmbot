from .common import *
from .engine import LicensingEngine
from .views import *


async def build_license_reject_card(bot: commands.Bot, user: discord.abc.User, guild: Optional[discord.Guild], engine: LicensingEngine) -> Tuple[Dict[str, Any], discord.ui.View]:
    is_owner_user = is_bot_owner(bot, user)

    plans_text = ""
    for plan in engine.pricing_plans:
        if not plan.get("is_active", True):
            continue
        base_price = int(plan.get("price_idr", 0))
        discount = int(plan.get("discount_percent", 0))
        name = plan.get("name", "Paket")
        desc = plan.get("description", "")

        if discount > 0:
            final_price = int(base_price * (1 - (discount / 100)))
            price_display = f"**{format_rupiah(final_price)}** ~({format_rupiah(base_price)})~ • Diskon {discount}%"
        else:
            price_display = f"**{format_rupiah(base_price)}**"

        plans_text += f"• **{name}** — {price_display}\n  *{desc}*\n\n"

    if not plans_text.strip():
        plans_text = "• Hubungi Developer untuk paket langganan dan promo diskon terkini.\n\n"

    guild_id_str = str(guild.id) if guild else "Direct Message"
    guild_name_str = guild.name if guild else "Pesan Langsung"

    user_status_label = "👑 **Bot Creator / Global Owner (Akses Tak Terbatas)**" if is_owner_user else "⚪ **Pengguna Reguler**"
    if not is_owner_user:
        u_lic_active, u_info = await engine.check_user_premium(user.id)
        if u_lic_active and u_info:
            exp_u = u_info.get("expires_at") or "Lifetime"
            bound_g = u_info.get("bound_guild_name") or "Belum Ditentukan"
            user_status_label = f"💎 **User VIP (Aktif s/d: `{exp_u}`)**\n  *Server Terdaftar:* **{bound_g}**"

    if guild:
        is_g_lic, g_info = await engine.check_guild_licensed(guild.id)
        if is_g_lic and g_info:
            exp_g = g_info.get("expires_at") or "Permanen (Lifetime)"
            tier_name = "Lisensi Server VIP" if g_info.get("tier") in ["premium", "vip", "user_vip_slot"] else "Lisensi Server"
            server_status_label = f"✅ **Server Berlisensi Premium** (`{tier_name}` — Exp: `{exp_g}`)"
        else:
            server_status_label = "❌ **Belum Memiliki Lisensi Aktif (Server Reguler)**"
    else:
        server_status_label = "Pesan Langsung (DM)"

    fields = [
        {
            "name": "👤 Status Anda Saat Ini",
            "value": f"{user_status_label}\n• Status Server: {server_status_label}"
        },
        {
            "name": "🆔 ID Konfirmasi Anda",
            "value": f"```text\nUser ID   : {user.id}\nServer ID : {guild_id_str}\n```"
        },
        {
            "name": "📦 Pilihan Paket & Promo Aktif",
            "value": plans_text.strip()
        },
        {
            "name": "📝 Panduan Pembayaran & Aktivasi",
            "value": (
                "1. Pilih salah satu tombol saluran pembayaran di bawah.\n"
                "2. Salin **User ID** dan **Server ID** di atas, lalu tempelkan pada catatan donasi/transfer.\n"
                "3. Klik tombol **💬 Konfirmasi Pembayaran / Buka Tiket** di bawah untuk verifikasi instan oleh Owner.\n"
                "*(Pemilik User VIP dapat mendaftarkan 1 server Discord pilihannya secara mandiri melalui tombol di bawah)*."
            )
        }
    ]

    donations = engine.get_donation_buttons()
    buttons_for_card = []
    for btn in donations[:3]:
        url = btn.get("url", "")
        lbl = btn.get("label", "Donasi")
        if url:
            buttons_for_card.append({
                "label": lbl,
                "style": 5,
                "url": url
            })

    buttons_for_card.extend([
        {"label": "Konfirmasi Pembayaran", "style": 3, "custom_id": "lic_pub_open_ticket", "emoji": "📩"},
        {"label": "Daftarkan Server Ini", "style": 1, "custom_id": "lic_pub_claim_slot", "emoji": "🏢"},
        {"label": "Cek Status Lisensi", "style": 2, "custom_id": "lic_pub_refresh_status", "emoji": "🔄"}
    ])

    card = build_v2_card(
        title=f"💎 {get_bot_display_name(bot)} Premium",
        description=(
            f"Halo {user.mention}! Fitur ini memerlukan lisensi aktif pada server **{guild_name_str}**.\n"
            "Dapatkan akses automasi, leveling, temporary voice, anti-spam cerdas, dan asisten AI tanpa batas."
        ),
        fields=fields,
        color=0xE67E22,
        buttons=buttons_for_card,
        footer=f"{get_bot_display_name(bot)} • Lisensi resmi"
    )

    view = PublicLicenseActionView(bot, engine, target_user_id=user.id, target_guild_id=guild.id if guild else None)
    return card, view
