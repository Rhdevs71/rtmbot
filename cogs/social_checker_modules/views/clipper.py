from ..common import *
from cogs.v2_layout import build_v2_card, edit_v2_message, send_v2_message, update_v2_interaction


DEFAULT_CLIPPER_INTRO = (
    "Punya akun TikTok untuk konten klip atau highlight server?\n"
    "Ajukan akun TikTok kamu di sini agar video barumu dipantau otomatis oleh bot."
)

DEFAULT_CLIPPER_SYARAT = (
    "• Akun TikTok bersifat publik dan aktif mengunggah konten klip yang relevan dengan server.\n"
    "• Tidak mengandung konten spam, SARA, atau melanggar aturan server.\n"
    "• Pengajuan akan masuk tahap verifikasi kelayakan sebelum pemantauan dan role diaktifkan."
)

DEFAULT_CLIPPER_STATIC_TEXT = "🎬 Konten TikTok terbaru dari **{creator}**!"


def strip_mass_mentions(text: Optional[str]) -> str:
    if not text:
        return ""
    cleaned = str(text)
    cleaned = re.sub(r"@(?:everyone|here)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<@&\d+>", "", cleaned)
    cleaned = cleaned.replace("{mention_role}", "").replace("{role}", "")
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


def _is_clipper_owner(cog, user) -> bool:
    if not user:
        return False
    bot = getattr(cog, "bot", None)
    is_bot_owner_fn = getattr(bot, "is_bot_owner", None)
    if callable(is_bot_owner_fn):
        try:
            if is_bot_owner_fn(user):
                return True
        except Exception:
            pass
    uid = getattr(user, "id", None)
    if not uid:
        return False
    owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID")
    if owner_env and str(owner_env).isdigit() and int(owner_env) == int(uid):
        return True
    owner_id = getattr(bot, "owner_id", None)
    if owner_id and int(owner_id) == int(uid):
        return True
    owner_ids = getattr(bot, "owner_ids", None) or ()
    if uid in owner_ids:
        return True
    if str(uid) == "1000737066822410311":
        return True
    return False


def _is_clipper_moderator(cog, member) -> bool:
    if _is_clipper_owner(cog, member):
        return True
    perms = getattr(member, "guild_permissions", None)
    if perms and (getattr(perms, "administrator", False) or getattr(perms, "manage_guild", False)):
        return True
    return False


def get_clipper_guild_config(cog, guild_id: int) -> dict:
    guilds_cfg = cog.config.setdefault("clipper_guilds", {})
    key = str(guild_id)
    entry = guilds_cfg.get(key)
    if not isinstance(entry, dict):
        entry = {}
        guilds_cfg[key] = entry
    defaults = {
        "role_id": None,
        "notif_channel_id": None,
        "review_channel_id": None,
        "panel_channel_id": None,
        "panel_message_id": None,
        "sticky_bottom": True,
        "panel_intro": DEFAULT_CLIPPER_INTRO,
        "syarat_info": DEFAULT_CLIPPER_SYARAT,
        "use_card": True,
        "use_ai_hype": True,
        "content": "{ai_hype}",
        "card_title": "[{judul}]({url})",
        "card_desc": "{deskripsi}",
        "button_label": None,
    }
    for k, v in defaults.items():
        if k not in entry:
            entry[k] = v
    return entry


def _build_safe_clipper_role_permissions(guild: discord.Guild) -> discord.Permissions:
    base_perms = discord.Permissions(
        read_messages=True,
        send_messages=True,
        embed_links=True,
        attach_files=True,
        read_message_history=True,
        add_reactions=True,
        use_external_emojis=True,
        create_public_threads=False,
        create_private_threads=False,
        send_messages_in_threads=False,
        manage_threads=False,
        manage_channels=False,
        manage_messages=False,
        mention_everyone=False,
        administrator=False,
    )
    return base_perms


def build_clipper_panel_v2_card(guild: Optional[discord.Guild], cfg: dict) -> dict:
    role_id = cfg.get("role_id")
    role_obj = guild.get_role(int(role_id)) if (guild and role_id) else None
    role_text = role_obj.mention if role_obj else (f"<@&{role_id}>" if role_id else "Role Clipper")

    notif_id = cfg.get("notif_channel_id")
    if notif_id:
        notif_text = f"channel <#{notif_id}>"
    else:
        notif_text = "channel yang ditentukan oleh Moderator"

    intro = str(cfg.get("panel_intro") or DEFAULT_CLIPPER_INTRO).strip()
    fields = [
        {
            "name": "Benefit & Channel Tujuan",
            "value": (
                f"• Otomatis mendapatkan {role_text} setelah lolos verifikasi\n"
                f"• Video TikTok baru akan otomatis dikirim ke {notif_text}"
            ),
        },
        {
            "name": "Alur Pengajuan",
            "value": (
                "1. Klik tombol **Ajukan Pemantauan TikTok** di bawah & isi link profil TikTok\n"
                "2. Masuk tahap verifikasi & tinjauan kelayakan akun\n"
                "3. Jika lolos verifikasi, role & pemantauan otomatis aktif"
            ),
        },
    ]
    buttons = [
        {
            "label": "📝 Ajukan Pemantauan TikTok",
            "style": 3,
            "custom_id": "clipper_panel:request",
        },
        {
            "label": "📋 Syarat & Info",
            "style": 2,
            "custom_id": "clipper_panel:info",
        },
        {
            "label": "👥 Cek Akun Auto-Post",
            "style": 2,
            "custom_id": "clipper_panel:accounts",
        },
    ]
    return build_v2_card(
        title="🎬 Request Pemantauan TikTok Clipper",
        description=intro,
        fields=fields,
        color=0xFE2C55,
        buttons=buttons,
        footer="Pengajuan akan diverifikasi terlebih dahulu sebelum aktif",
    )


def build_monitored_tiktok_channel_embed(cog, guild: discord.Guild, notif_ch_id: Optional[int]) -> discord.Embed:
    if not notif_ch_id:
        return discord.Embed(
            title="👥 Daftar Akun TikTok Auto-Post",
            description="Channel tujuan notifikasi belum ditentukan oleh Moderator.",
            color=0xFE2C55,
        )

    matched = []
    seen_idents = set()
    for t in cog.config.get("targets", []):
        if str(t.get("platform", "")).lower() != "tiktok":
            continue
        if int(t.get("target_channel_id") or 0) != int(notif_ch_id):
            continue
        ident = str(t.get("identifier") or "").strip().lstrip("@")
        if not ident:
            continue
        low_ident = ident.lower()
        if low_ident in seen_idents:
            continue
        seen_idents.add(low_ident)
        matched.append(t)

    matched.sort(key=lambda item: (not bool(item.get("enabled", True)), str(item.get("identifier") or "").lower()))

    if not matched:
        return discord.Embed(
            title="👥 Daftar Akun TikTok Auto-Post",
            description=f"Belum ada akun TikTok yang terdaftar dalam pemantauan auto-post di <#{int(notif_ch_id)}>.",
            color=0xFE2C55,
        )

    approved_owner_map = {}
    for r in cog.config.get("clipper_requests", []):
        if r.get("status") != "approved":
            continue
        if guild and int(r.get("guild_id") or 0) != int(guild.id):
            continue
        uname = str(r.get("tiktok_username") or "").strip().lstrip("@").lower()
        if uname and r.get("user_id"):
            approved_owner_map[uname] = int(r["user_id"])

    lines = []
    cur_len = 0
    shown_count = 0
    for idx, t in enumerate(matched, 1):
        ident = str(t.get("identifier") or "").strip().lstrip("@")
        d_name = str(t.get("display_name") or ident).strip()
        status_lbl = "Aktif" if t.get("enabled", True) else "Dijeda"
        url = f"https://www.tiktok.com/@{ident}"
        discord_uid = t.get("owner_discord_id") or t.get("clipper_user_id") or approved_owner_map.get(ident.lower())
        name_part = f" — {d_name}" if d_name.lower() != ident.lower() else ""
        owner_part = f" • 👤 <@{int(discord_uid)}>" if discord_uid else ""
        row = f"`{idx}.` [@{ident}]({url}){name_part}{owner_part} `[{status_lbl}]`"
        if cur_len + len(row) + 1 > 3400:
            break
        lines.append(row)
        cur_len += len(row) + 1
        shown_count += 1

    active_total = sum(1 for t in matched if t.get("enabled", True))
    extra_note = f"\n\n*...dan {len(matched) - shown_count} akun lainnya.*" if shown_count < len(matched) else ""
    embed = discord.Embed(
        title="👥 Daftar Akun TikTok Auto-Post",
        description=(
            f"Berikut daftar username TikTok yang dipantau & otomatis dikirim ke <#{int(notif_ch_id)}> "
            f"(**{active_total} aktif** dari **{len(matched)} akun**):\n\n"
            + "\n".join(lines)
            + extra_note
        ),
        color=0xFE2C55,
    )
    embed.set_footer(text=f"Server: {guild.name if guild else '-'} • Klik nama Discord untuk membuka profil")
    return embed


def build_clipper_review_v2_card(req_data: dict, guild: Optional[discord.Guild], cfg: dict, status: Optional[str] = None) -> dict:
    st = status or req_data.get("status") or "pending"
    req_id = req_data.get("id", "unknown")
    guild_name = guild.name if guild else req_data.get("guild_name") or f"Server {req_data.get('guild_id')}"

    role_id = cfg.get("role_id")
    role_str = f"<@&{role_id}>" if role_id else "Belum dibuat/diatur"
    notif_id = cfg.get("notif_channel_id")
    notif_str = f"<#{notif_id}>" if notif_id else "Menunggu ditentukan Moderator"
    style_str = f"{'Kartu' if cfg.get('use_card', True) else 'Teks Biasa'} • AI Hype {'AKTIF' if cfg.get('use_ai_hype', True) else 'MATI'}"

    if st == "approved":
        title = f"✅ Disetujui: TikTok Clipper (#{req_id})"
        color = 0x57F287
        status_note = f"Disetujui pada {req_data.get('reviewed_at', '-')}"
    elif st == "rejected":
        title = f"❌ Ditolak: TikTok Clipper (#{req_id})"
        color = 0xED4245
        rej_reason = req_data.get("reject_reason") or "Belum memenuhi kriteria kelayakan saat ini"
        status_note = f"Ditolak: {rej_reason}"
    else:
        title = f"📥 Persetujuan Pemantauan TikTok Clipper (#{req_id})"
        color = 0xFEE75C
        status_note = None

    fields = [
        {
            "name": "Pemohon",
            "value": f"<@{req_data.get('user_id')}> (`{req_data.get('user_display')}` • ID: `{req_data.get('user_id')}`)",
        },
        {
            "name": "Server Asal",
            "value": guild_name,
        },
        {
            "name": "Profil TikTok (Klik untuk Cek Kelayakan)",
            "value": req_data.get("tiktok_url") or f"https://www.tiktok.com/@{req_data.get('tiktok_username')}",
        },
        {
            "name": "Catatan Pemohon",
            "value": req_data.get("reason") or "-",
        },
        {
            "name": "Setelan Server Saat Ini",
            "value": (
                f"• Role Clipper   : {role_str}\n"
                f"• Channel Notif  : {notif_str}\n"
                f"• Style Kirim    : {style_str}\n"
                f"• Mention / Ping : Nonaktif (Tanpa ping massal & role)"
            ),
        },
    ]
    if status_note:
        fields.append({"name": "Status Keputusan", "value": status_note})

    is_done = st in ("approved", "rejected")
    buttons = [
        {
            "label": "✅ Setujui & Aktifkan",
            "style": 3,
            "custom_id": f"clipper_review:approve:{req_id}",
            "disabled": is_done,
        },
        {
            "label": "❌ Tolak Pengajuan",
            "style": 4,
            "custom_id": f"clipper_review:reject:{req_id}",
            "disabled": is_done,
        },
    ]
    return build_v2_card(
        title=title,
        fields=fields,
        color=color,
        buttons=buttons,
        footer="Keputusan hanya dapat dilakukan oleh Owner Bot",
    )


async def _delete_previous_clipper_panel(cog, guild: Optional[discord.Guild], cfg: dict):
    old_ch_id = cfg.get("panel_channel_id")
    old_msg_id = cfg.get("panel_message_id")
    if not old_ch_id or not old_msg_id:
        return
    try:
        old_ch = guild.get_channel(int(old_ch_id)) if guild else cog.bot.get_channel(int(old_ch_id))
        if not old_ch:
            old_ch = await cog.bot.fetch_channel(int(old_ch_id))
        if old_ch:
            old_msg = await old_ch.fetch_message(int(old_msg_id))
            await old_msg.delete()
    except Exception:
        pass


async def deploy_clipper_panel_to_channel(cog, guild: discord.Guild, target_channel) -> tuple:
    cfg = get_clipper_guild_config(cog, guild.id)
    posting_set = getattr(cog, "_clipper_panel_posting", None)
    if posting_set is None:
        posting_set = set()
        cog._clipper_panel_posting = posting_set

    posting_set.add(int(target_channel.id))
    try:
        await _delete_previous_clipper_panel(cog, guild, cfg)
        card = build_clipper_panel_v2_card(guild, cfg)
        res = await send_v2_message(cog.bot, target_channel.id, [card], allowed_mentions={"parse": []})
        if isinstance(res, dict) and "error_msg" in res:
            return False, str(res["error_msg"])
        cfg["panel_channel_id"] = int(target_channel.id)
        if isinstance(res, dict) and res.get("id"):
            cfg["panel_message_id"] = int(res["id"])
        cog._save_config()
        return True, None
    finally:
        posting_set.discard(int(target_channel.id))


async def reposition_clipper_panel_bottom(cog, guild: Optional[discord.Guild], channel):
    if not guild or not channel:
        return False
    if getattr(cog.bot, "is_bot_offline", lambda: False)():
        return False
    lm = getattr(cog.bot, "leader_manager", None)
    if lm is not None and not getattr(lm, "is_leader", True):
        return False
    if hasattr(cog, "_is_social_blocked") and cog._is_social_blocked():
        return False

    locks = getattr(cog, "_clipper_sticky_locks", None)
    if locks is None:
        locks = {}
        cog._clipper_sticky_locks = locks
    lock = locks.setdefault(str(guild.id), asyncio.Lock())
    if lock.locked():
        return False

    async with lock:
        cfg = get_clipper_guild_config(cog, guild.id)
        if not cfg.get("sticky_bottom", True):
            return False
        panel_ch_id = cfg.get("panel_channel_id")
        panel_msg_id = cfg.get("panel_message_id")
        if not panel_ch_id or int(panel_ch_id) != int(channel.id):
            return False

        last_msg_id = getattr(channel, "last_message_id", None)
        if panel_msg_id and last_msg_id and int(last_msg_id) == int(panel_msg_id):
            return False

        ok, _ = await deploy_clipper_panel_to_channel(cog, guild, channel)
        return ok


def schedule_clipper_panel_reposition(cog, guild: Optional[discord.Guild], channel, delay: float = 2.5):
    if not guild or not channel:
        return
    if getattr(cog.bot, "is_bot_offline", lambda: False)():
        return
    lm = getattr(cog.bot, "leader_manager", None)
    if lm is not None and not getattr(lm, "is_leader", True):
        return
    cfg = get_clipper_guild_config(cog, guild.id)
    if not cfg.get("sticky_bottom", True):
        return
    panel_ch_id = cfg.get("panel_channel_id")
    if not panel_ch_id or int(panel_ch_id) != int(channel.id):
        return

    tasks_map = getattr(cog, "_clipper_sticky_tasks", None)
    if tasks_map is None:
        tasks_map = {}
        cog._clipper_sticky_tasks = tasks_map

    gid_str = str(guild.id)
    prev_task = tasks_map.get(gid_str)
    if prev_task and not prev_task.done():
        prev_task.cancel()

    async def _debounced():
        try:
            await asyncio.sleep(delay)
            await reposition_clipper_panel_bottom(cog, guild, channel)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    tasks_map[gid_str] = asyncio.create_task(_debounced())


async def refresh_clipper_panel_message(cog, guild: Optional[discord.Guild]):
    if not guild:
        return False
    cfg = get_clipper_guild_config(cog, guild.id)
    ch_id = cfg.get("panel_channel_id")
    msg_id = cfg.get("panel_message_id")
    if not ch_id or not msg_id:
        return False
    card = build_clipper_panel_v2_card(guild, cfg)
    res = await edit_v2_message(
        cog.bot,
        int(ch_id),
        int(msg_id),
        [card],
    )
    return not (isinstance(res, dict) and "error_msg" in res)


async def refresh_all_clipper_panels(cog) -> int:
    updated = 0
    for gid_str in list((cog.config.get("clipper_guilds") or {}).keys()):
        try:
            gid = int(gid_str)
        except Exception:
            continue
        guild = cog.bot.get_guild(gid)
        if not guild:
            continue
        if await refresh_clipper_panel_message(cog, guild):
            updated += 1
        await asyncio.sleep(0.3)
    return updated


async def sync_clipper_guild_targets(cog, guild_id: int, sync_channel: bool = True, sync_style: bool = True):
    cfg = get_clipper_guild_config(cog, guild_id)
    notif_ch = cfg.get("notif_channel_id")
    changed = False

    raw_tmpl = strip_mass_mentions(cfg.get("content") or "{ai_hype}")
    if cfg.get("use_ai_hype", True):
        if "{ai_hype}" not in raw_tmpl and "{aihype}" not in raw_tmpl:
            raw_tmpl = f"{{ai_hype}} {raw_tmpl}".strip() if raw_tmpl != DEFAULT_CLIPPER_STATIC_TEXT else "{ai_hype}"
    else:
        if raw_tmpl in ("{ai_hype}", "{aihype}", ""):
            raw_tmpl = DEFAULT_CLIPPER_STATIC_TEXT
        else:
            raw_tmpl = raw_tmpl.replace("{ai_hype}", "").replace("{aihype}", "").strip() or DEFAULT_CLIPPER_STATIC_TEXT

    for t in cog.config.get("targets", []):
        if not t.get("is_clipper"):
            continue
        if int(t.get("target_guild_id") or 0) != int(guild_id):
            continue
        if t.get("live_enabled", True):
            t["live_enabled"] = False
            changed = True
        if sync_channel and notif_ch:
            t["target_channel_id"] = int(notif_ch)
            if t.get("pending_channel"):
                t.pop("pending_channel", None)
                t["enabled"] = True
            changed = True
        if sync_style:
            t["use_card"] = bool(cfg.get("use_card", True))
            t["content"] = raw_tmpl
            t["custom_template"] = raw_tmpl
            t["card_title"] = cfg.get("card_title") or "[{judul}]({url})"
            t["card_desc"] = cfg.get("card_desc") or "{deskripsi}"
            t["button_label"] = cfg.get("button_label")
            t["mention_role"] = "none"
            changed = True

    if changed:
        cog._save_config()
    return changed


async def resolve_bot_owner_user(cog) -> Optional[discord.User]:
    bot = cog.bot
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
            app_info = await bot.application_info()
            if getattr(app_info, "owner", None):
                candidate_ids.append(int(app_info.owner.id))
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
            return user
    return None


class GlobalTargetsOverviewView(discord.ui.View):
    def __init__(self, cog, author: discord.Member, platform_filter: str = "all", page: int = 0):
        super().__init__(timeout=300)
        self.cog = cog
        self.author = author
        self.platform_filter = platform_filter
        self.page = page
        self.per_page = 10
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not _is_clipper_owner(self.cog, interaction.user):
            await interaction.response.send_message("Overview Global hanya dapat diakses oleh Owner Bot.", ephemeral=True)
            return False
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Menu ini hanya dapat diakses oleh pemanggil.", ephemeral=True)
            return False
        return True

    def _get_filtered_targets(self) -> list:
        all_targets = self.cog.config.get("targets", [])
        if self.platform_filter == "all":
            return list(all_targets)
        return [t for t in all_targets if str(t.get("platform", "")).lower() == self.platform_filter]

    def build_embed(self) -> discord.Embed:
        all_targets = self.cog.config.get("targets", [])
        counts = {
            "youtube": {"total": 0, "active": 0},
            "threads": {"total": 0, "active": 0},
            "instagram": {"total": 0, "active": 0},
            "tiktok": {"total": 0, "active": 0},
        }
        guild_ids = set()
        clipper_count = 0
        for t in all_targets:
            plat = str(t.get("platform", "")).lower()
            if plat in counts:
                counts[plat]["total"] += 1
                if t.get("enabled", True):
                    counts[plat]["active"] += 1
            if t.get("target_guild_id"):
                guild_ids.add(int(t["target_guild_id"]))
            if t.get("is_clipper"):
                clipper_count += 1

        total_all = len(all_targets)
        active_all = sum(1 for t in all_targets if t.get("enabled", True))
        pending_reqs = sum(1 for r in self.cog.config.get("clipper_requests", []) if r.get("status") == "pending")

        filtered = self._get_filtered_targets()
        max_page = max(0, (len(filtered) - 1) // self.per_page)
        self.page = max(0, min(self.page, max_page))
        start = self.page * self.per_page
        chunk = filtered[start:start + self.per_page]

        lines = []
        for idx, t in enumerate(chunk, start + 1):
            plat = str(t.get("platform", "unknown")).upper()
            ident = t.get("display_name") or t.get("identifier") or "-"
            gid = t.get("target_guild_id")
            g_obj = self.cog.bot.get_guild(int(gid)) if gid else None
            g_name = g_obj.name if g_obj else (f"Guild {gid}" if gid else "Global")
            ch_id = t.get("target_channel_id")
            ch_str = f"<#{ch_id}>" if ch_id else "*Pending Channel*"
            if t.get("pending_channel"):
                st_tag = "WAIT CH"
            elif t.get("enabled", True):
                st_tag = "AKTIF"
            else:
                st_tag = "JEDA"
            clip_tag = " [CLIPPER]" if t.get("is_clipper") else ""
            lines.append(f"`{idx}.` **[{plat}]** `{ident}`{clip_tag} • {g_name} ({ch_str}) `[{st_tag}]`")

        if not lines:
            lines.append("*Belum ada target pada filter ini.*")

        header_summary = (
            f"**Rekap Global ({len(guild_ids)} Server • {active_all}/{total_all} Target Aktif):**\n"
            f"• 🔴 **YouTube**: **{counts['youtube']['active']}/{counts['youtube']['total']}**\n"
            f"• 🧵 **Threads**: **{counts['threads']['active']}/{counts['threads']['total']}**\n"
            f"• 🟣 **Instagram**: **{counts['instagram']['active']}/{counts['instagram']['total']}**\n"
            f"• ⚫ **TikTok**: **{counts['tiktok']['active']}/{counts['tiktok']['total']}** *(Clipper: {clipper_count})*\n"
            f"• 📥 **Antrean Request Clipper Pending**: **{pending_reqs}**\n\n"
            f"**Daftar Target ({self.platform_filter.upper()}) — Hal {self.page + 1}/{max_page + 1}:**\n"
            + "\n".join(lines)
        )
        embed = discord.Embed(
            title="📊 Owner Global Hub — Pemantauan Lintas Server",
            description=header_summary[:4000],
            color=0x2B2D31,
        )
        embed.set_footer(text=f"Total cache tersimpan: {len(self.cog.cache.get('posted_ids', []))} item")
        return embed

    def update_components(self):
        self.clear_items()
        filters = [
            ("all", "Semua"),
            ("youtube", "🔴 YT"),
            ("threads", "🧵 Threads"),
            ("instagram", "🟣 IG"),
            ("tiktok", "⚫ TT"),
        ]
        for key, lbl in filters:
            btn = discord.ui.Button(
                label=lbl,
                style=discord.ButtonStyle.primary if self.platform_filter == key else discord.ButtonStyle.secondary,
                row=0,
            )
            btn.callback = self._make_filter_cb(key)
            self.add_item(btn)

        filtered = self._get_filtered_targets()
        max_page = max(0, (len(filtered) - 1) // self.per_page)

        btn_prev = discord.ui.Button(label="◀️ Prev", style=discord.ButtonStyle.secondary, disabled=(self.page <= 0), row=1)
        btn_prev.callback = self.btn_prev_cb
        self.add_item(btn_prev)

        btn_next = discord.ui.Button(label="Next ▶️", style=discord.ButtonStyle.secondary, disabled=(self.page >= max_page), row=1)
        btn_next.callback = self.btn_next_cb
        self.add_item(btn_next)

        btn_refresh = discord.ui.Button(label="🔄 Refresh", style=discord.ButtonStyle.secondary, row=1)
        btn_refresh.callback = self.btn_refresh_cb
        self.add_item(btn_refresh)

        btn_hub = discord.ui.Button(label="🌐 Kembali ke Hub", style=discord.ButtonStyle.primary, row=1)
        btn_hub.callback = self.btn_hub_cb
        self.add_item(btn_hub)

    def _make_filter_cb(self, key: str):
        async def _cb(interaction: discord.Interaction):
            self.platform_filter = key
            self.page = 0
            self.update_components()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        return _cb

    async def btn_prev_cb(self, interaction: discord.Interaction):
        self.page = max(0, self.page - 1)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_next_cb(self, interaction: discord.Interaction):
        self.page += 1
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_refresh_cb(self, interaction: discord.Interaction):
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_hub_cb(self, interaction: discord.Interaction):
        from .hub import MasterSocialHubView
        view = MasterSocialHubView(self.cog, interaction.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ClipperCreateRoleModal(discord.ui.Modal, title="Buat Role Clipper Otomatis"):
    def __init__(self, cog, guild: discord.Guild, parent_view):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view

        self.role_name = discord.ui.TextInput(
            label="Nama Role Clipper",
            default="Clipper",
            placeholder="Contoh: Clipper atau 🎬 Clipper",
            max_length=60,
            required=True,
        )
        self.role_color = discord.ui.TextInput(
            label="Warna Hex (Opsional)",
            default="#FE2C55",
            placeholder="#FE2C55",
            max_length=10,
            required=False,
        )
        self.add_item(self.role_name)
        self.add_item(self.role_color)

    async def on_submit(self, interaction: discord.Interaction):
        if not self.guild:
            return await interaction.response.send_message("Fitur ini hanya dapat digunakan di dalam server.", ephemeral=True)

        name = self.role_name.value.strip() or "Clipper"
        hex_raw = (self.role_color.value or "#FE2C55").strip().lstrip("#")
        color_val = 0xFE2C55
        try:
            if hex_raw:
                color_val = int(hex_raw, 16)
        except Exception:
            color_val = 0xFE2C55

        safe_perms = _build_safe_clipper_role_permissions(self.guild)
        try:
            new_role = await self.guild.create_role(
                name=name,
                permissions=safe_perms,
                colour=discord.Colour(color_val),
                hoist=True,
                mentionable=False,
                reason=f"Auto-created safe Clipper role by {interaction.user}",
            )
        except discord.Forbidden:
            return await interaction.response.send_message(
                "❌ Bot tidak memiliki izin `Manage Roles` di server ini.",
                ephemeral=True,
            )
        except Exception as e:
            return await interaction.response.send_message(
                f"❌ Gagal membuat role: {e}",
                ephemeral=True,
            )

        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        cfg["role_id"] = new_role.id
        self.cog._save_config()
        await refresh_clipper_panel_message(self.cog, self.guild)

        self.parent_view.update_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send(
            f"✅ Role {new_role.mention} berhasil dibuat otomatis tanpa izin Threads maupun kelola channel!",
            ephemeral=True,
        )


class ClipperInfoEditModal(discord.ui.Modal, title="Edit Syarat & Info Panel Clipper"):
    def __init__(self, cog, guild: discord.Guild, parent_view):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = get_clipper_guild_config(cog, guild.id)

        self.intro_input = discord.ui.TextInput(
            label="Teks Pengantar Panel Request",
            default=str(cfg.get("panel_intro") or DEFAULT_CLIPPER_INTRO),
            style=discord.TextStyle.paragraph,
            max_length=800,
            required=True,
        )
        self.syarat_input = discord.ui.TextInput(
            label="Isi Tombol Syarat & Info",
            default=str(cfg.get("syarat_info") or DEFAULT_CLIPPER_SYARAT),
            style=discord.TextStyle.paragraph,
            max_length=1500,
            required=True,
        )
        self.add_item(self.intro_input)
        self.add_item(self.syarat_input)

    async def on_submit(self, interaction: discord.Interaction):
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        cfg["panel_intro"] = self.intro_input.value.strip()
        cfg["syarat_info"] = self.syarat_input.value.strip()
        self.cog._save_config()
        await refresh_clipper_panel_message(self.cog, self.guild)

        self.parent_view.update_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send("✅ Syarat & info panel Clipper berhasil diperbarui.", ephemeral=True)


class ClipperFormatModal(discord.ui.Modal, title="Edit Style Kirim TikTok Clipper"):
    def __init__(self, cog, guild: discord.Guild, parent_view):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.parent_view = parent_view
        cfg = get_clipper_guild_config(cog, guild.id)

        self.content_input = discord.ui.TextInput(
            label="Pesan Pembuka (Tanpa Ping Massal / Role)",
            default=str(cfg.get("content") or "{ai_hype}"),
            placeholder="Contoh: {ai_hype} atau 🎬 Klip baru dari **{creator}**!",
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=True,
        )
        self.title_input = discord.ui.TextInput(
            label="Pola Judul Kartu",
            default=str(cfg.get("card_title") or "[{judul}]({url})"),
            placeholder="Variabel: {judul}, {creator}, {url}",
            max_length=256,
            required=True,
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi Konten",
            default=str(cfg.get("card_desc") or "{deskripsi}"),
            placeholder="Variabel: {deskripsi}, {judul}, {url}",
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=False,
        )
        self.btn_input = discord.ui.TextInput(
            label="Label Tombol (Opsional)",
            default=str(cfg.get("button_label") or ""),
            placeholder="Kosongkan untuk otomatis: Tonton di TikTok",
            max_length=80,
            required=False,
        )
        self.add_item(self.content_input)
        self.add_item(self.title_input)
        self.add_item(self.desc_input)
        self.add_item(self.btn_input)

    async def on_submit(self, interaction: discord.Interaction):
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        cleaned_content = strip_mass_mentions(self.content_input.value)
        if not cleaned_content:
            cleaned_content = "{ai_hype}" if cfg.get("use_ai_hype", True) else DEFAULT_CLIPPER_STATIC_TEXT

        cfg["content"] = cleaned_content
        cfg["use_ai_hype"] = ("{ai_hype}" in cleaned_content or "{aihype}" in cleaned_content)
        cfg["card_title"] = strip_mass_mentions(self.title_input.value) or "[{judul}]({url})"
        cfg["card_desc"] = strip_mass_mentions(self.desc_input.value) or "{deskripsi}"
        btn_val = self.btn_input.value.strip()
        cfg["button_label"] = btn_val if btn_val else None

        self.cog._save_config()
        await sync_clipper_guild_targets(self.cog, self.guild.id, sync_channel=False, sync_style=True)

        self.parent_view.update_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send("✅ Style kirim notifikasi TikTok Clipper berhasil diperbarui (mention massal tetap diblokir).", ephemeral=True)


class ClipperRequestModal(discord.ui.Modal, title="Ajukan Pemantauan TikTok Clipper"):
    def __init__(self, cog, guild: discord.Guild):
        super().__init__()
        self.cog = cog
        self.guild = guild

        self.tiktok_input = discord.ui.TextInput(
            label="Link / Username Profil TikTok",
            placeholder="https://www.tiktok.com/@username atau @username",
            max_length=150,
            required=True,
        )
        self.reason_input = discord.ui.TextInput(
            label="Jenis Konten / Catatan Singkat",
            placeholder="Contoh: Klip stream / highlight rutin server",
            style=discord.TextStyle.paragraph,
            max_length=500,
            required=True,
        )
        self.add_item(self.tiktok_input)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        if not self.guild:
            return await interaction.followup.send("Pengajuan hanya dapat dikirim dari dalam server.", ephemeral=True)

        raw_tt = self.tiktok_input.value.strip()
        clean_user = await async_resolve_tiktok_username(raw_tt)
        if not clean_user:
            return await interaction.followup.send(
                "❌ Link atau username TikTok tidak valid. Gunakan format `@username` atau `https://www.tiktok.com/@username`.",
                ephemeral=True,
            )

        for t in self.cog.config.get("targets", []):
            if t.get("platform") == "tiktok" and str(t.get("identifier", "")).lower() == clean_user.lower():
                t_gid = t.get("target_guild_id")
                if not t_gid or int(t_gid) == int(self.guild.id):
                    return await interaction.followup.send(
                        f"ℹ️ Akun TikTok **@{clean_user}** sudah terdaftar di pemantauan server ini.",
                        ephemeral=True,
                    )

        requests_list = self.cog.config.setdefault("clipper_requests", [])
        for r in requests_list:
            if r.get("status") != "pending":
                continue
            if int(r.get("guild_id") or 0) == int(self.guild.id) and str(r.get("tiktok_username", "")).lower() == clean_user.lower():
                return await interaction.followup.send(
                    f"⏳ Akun TikTok **@{clean_user}** sedang dalam proses verifikasi.",
                    ephemeral=True,
                )
            if int(r.get("guild_id") or 0) == int(self.guild.id) and int(r.get("user_id") or 0) == int(interaction.user.id):
                return await interaction.followup.send(
                    "⏳ Pengajuanmu sebelumnya masih menunggu verifikasi. Tunggu hasil konfirmasi lewat DM ya.",
                    ephemeral=True,
                )

        req_id = str(uuid.uuid4())[:6]
        req_data = {
            "id": req_id,
            "guild_id": self.guild.id,
            "guild_name": self.guild.name,
            "user_id": interaction.user.id,
            "user_tag": str(interaction.user),
            "user_display": interaction.user.display_name,
            "tiktok_username": clean_user,
            "tiktok_url": f"https://www.tiktok.com/@{clean_user}",
            "reason": self.reason_input.value.strip(),
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "reviewed_by": None,
            "reviewed_at": None,
            "reject_reason": None,
            "target_id": None,
            "review_messages": [],
        }

        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        review_card = build_clipper_review_v2_card(req_data, self.guild, cfg, status="pending")

        sent_locations = []
        owner_user = await resolve_bot_owner_user(self.cog)
        if owner_user:
            try:
                dm_ch = await owner_user.create_dm()
                dm_res = await send_v2_message(
                    self.cog.bot,
                    dm_ch.id,
                    [review_card],
                    allowed_mentions={"parse": []},
                )
                if isinstance(dm_res, dict) and dm_res.get("id"):
                    sent_locations.append({"channel_id": dm_ch.id, "message_id": int(dm_res["id"])})
            except Exception:
                pass

        rev_ch_id = cfg.get("review_channel_id")
        if rev_ch_id:
            ch_res = await send_v2_message(
                self.cog.bot,
                int(rev_ch_id),
                [review_card],
                allowed_mentions={"parse": []},
            )
            if isinstance(ch_res, dict) and ch_res.get("id"):
                sent_locations.append({"channel_id": int(rev_ch_id), "message_id": int(ch_res["id"])})

        req_data["review_messages"] = sent_locations
        requests_list.append(req_data)
        if len(requests_list) > 400:
            pending_only = [r for r in requests_list if r.get("status") == "pending"]
            done_only = [r for r in requests_list if r.get("status") != "pending"][-250:]
            self.cog.config["clipper_requests"] = done_only + pending_only
        self.cog._save_config()

        if not sent_locations:
            return await interaction.followup.send(
                f"⚠️ Pengajuan **@{clean_user}** tercatat (#{req_id}), tetapi kartu review gagal dikirim ke DM Owner (pastikan DM terbuka).",
                ephemeral=True,
            )

        await interaction.followup.send(
            f"✅ Pengajuan pemantauan TikTok **@{clean_user}** (`#{req_id}`) berhasil dikirim ke tahap verifikasi! Tunggu kabar hasilnya lewat DM ya.",
            ephemeral=True,
        )


class ClipperRejectModal(discord.ui.Modal, title="Tolak Pengajuan TikTok Clipper"):
    def __init__(self, cog, req_id: str, trigger_message: Optional[discord.Message] = None):
        super().__init__()
        self.cog = cog
        self.req_id = req_id
        self.trigger_message = trigger_message

        self.reason_input = discord.ui.TextInput(
            label="Alasan Penolakan (Opsional)",
            placeholder="Contoh: Akun belum memiliki klip aktif atau masih private",
            style=discord.TextStyle.paragraph,
            max_length=400,
            required=False,
        )
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        req_data = next((r for r in self.cog.config.get("clipper_requests", []) if r.get("id") == self.req_id), None)
        if not req_data:
            return await interaction.followup.send("Data pengajuan tidak ditemukan.", ephemeral=True)
        if req_data.get("status") != "pending":
            return await interaction.followup.send(f"Pengajuan #{self.req_id} sudah diproses sebelumnya (`{req_data.get('status')}`).", ephemeral=True)

        rej_reason = self.reason_input.value.strip() or "Belum memenuhi kriteria kelayakan saat ini"
        req_data["status"] = "rejected"
        req_data["reviewed_by"] = interaction.user.id
        req_data["reviewed_at"] = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
        req_data["reject_reason"] = rej_reason
        self.cog._save_config()

        guild = self.cog.bot.get_guild(int(req_data["guild_id"])) if req_data.get("guild_id") else None
        cfg = get_clipper_guild_config(self.cog, int(req_data["guild_id"])) if req_data.get("guild_id") else {}
        updated_card = build_clipper_review_v2_card(req_data, guild, cfg, status="rejected")

        updated_locs = set()
        if self.trigger_message:
            await edit_v2_message(self.cog.bot, self.trigger_message.channel.id, self.trigger_message.id, [updated_card])
            updated_locs.add((self.trigger_message.channel.id, self.trigger_message.id))
        for loc in req_data.get("review_messages", []):
            cid = loc.get("channel_id")
            mid = loc.get("message_id")
            if cid and mid and (int(cid), int(mid)) not in updated_locs:
                await edit_v2_message(self.cog.bot, int(cid), int(mid), [updated_card])

        dm_ok = False
        user_obj = self.cog.bot.get_user(int(req_data["user_id"]))
        if not user_obj and hasattr(self.cog.bot, "fetch_user"):
            try:
                user_obj = await self.cog.bot.fetch_user(int(req_data["user_id"]))
            except Exception:
                user_obj = None
        if user_obj:
            try:
                await user_obj.send(
                    f"❌ Pengajuan pemantauan TikTok **@{req_data.get('tiktok_username')}** di **{req_data.get('guild_name')}** belum disetujui.\n"
                    f"**Alasan:** {rej_reason}"
                )
                dm_ok = True
            except Exception:
                pass

        await interaction.followup.send(
            f"❌ Pengajuan `#{self.req_id}` (`@{req_data.get('tiktok_username')}`) ditolak."
            + (" Member telah diberitahu via DM." if dm_ok else " (DM member tertutup)"),
            ephemeral=True,
        )


class ClipperStudioView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not _is_clipper_moderator(self.cog, interaction.user):
            await interaction.response.send_message("Hanya Moderator (`Manage Server`) atau Owner Bot yang dapat mengatur Clipper Studio.", ephemeral=True)
            return False
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Menu konfigurasi ini hanya dapat diakses oleh pemanggil.", ephemeral=True)
            return False
        return True

    def build_embed(self) -> discord.Embed:
        if not self.guild:
            return discord.Embed(title="🎬 Clipper Studio", description="Buka menu ini di dalam server Discord.", color=0xFE2C55)

        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        role_id = cfg.get("role_id")
        role_obj = self.guild.get_role(int(role_id)) if role_id else None
        role_str = role_obj.mention if role_obj else (f"<@&{role_id}> *(hilang)*" if role_id else "*(Belum diatur)*")

        notif_id = cfg.get("notif_channel_id")
        notif_str = f"<#{notif_id}>" if notif_id else "*(Belum ditentukan Moderator)*"

        panel_ch = cfg.get("panel_channel_id")
        panel_str = f"<#{panel_ch}>" if panel_ch else "*(Belum dikirim)*"

        clipper_targets = [
            t for t in self.cog.config.get("targets", [])
            if t.get("is_clipper") and int(t.get("target_guild_id") or 0) == int(self.guild.id)
        ]
        pending_reqs = sum(
            1 for r in self.cog.config.get("clipper_requests", [])
            if int(r.get("guild_id") or 0) == int(self.guild.id) and r.get("status") == "pending"
        )
        approved_reqs = sum(
            1 for r in self.cog.config.get("clipper_requests", [])
            if int(r.get("guild_id") or 0) == int(self.guild.id) and r.get("status") == "approved"
        )
        rejected_reqs = sum(
            1 for r in self.cog.config.get("clipper_requests", [])
            if int(r.get("guild_id") or 0) == int(self.guild.id) and r.get("status") == "rejected"
        )

        style_mode = "Kartu" if cfg.get("use_card", True) else "Teks Biasa"
        hype_mode = "AKTIF" if cfg.get("use_ai_hype", True) else "MATI"
        sticky_mode = "AKTIF" if cfg.get("sticky_bottom", True) else "MATI"

        embed = discord.Embed(
            title=f"🎬 Clipper Studio — {self.guild.name}",
            description=(
                "Atur Role Clipper, channel notifikasi TikTok tujuan, syarat pengajuan, serta style pesan tanpa ping massal maupun mention role.\n\n"
                f"• **Role Clipper**: {role_str}\n"
                f"• **Channel Notif TikTok**: {notif_str}\n"
                f"• **Panel Request**: {panel_str} *(Sticky Bawah: `{sticky_mode}`)*\n"
                f"• **Style Notif**: `{style_mode}` • **AI Hype**: `{hype_mode}`\n"
                f"• **Pesan Pembuka**: `{str(cfg.get('content') or '{ai_hype}')[:80]}`\n"
                f"• **Mention / Ping**: `Nonaktif (Tanpa ping massal & role)`\n\n"
                f"**Statistik Server:** `{len(clipper_targets)}` akun TikTok Clipper • "
                f"Pending: `{pending_reqs}` | Disetujui: `{approved_reqs}` | Ditolak: `{rejected_reqs}`"
            ),
            color=0xFE2C55,
        )
        embed.set_footer(text="Gunakan kontrol di bawah atau perintah !clipperpanel / !clipperchannel")
        return embed

    def update_components(self):
        self.clear_items()
        if not self.guild:
            return

        cfg = get_clipper_guild_config(self.cog, self.guild.id)

        role_sel = discord.ui.RoleSelect(
            placeholder="Pilih Role Clipper (atau klik Buat Role Aman)",
            min_values=1,
            max_values=1,
            row=0,
        )
        role_sel.callback = self.role_select_cb
        self.add_item(role_sel)

        ch_sel = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            placeholder="Pilih Channel Notif TikTok Clipper",
            min_values=1,
            max_values=1,
            row=1,
        )
        ch_sel.callback = self.notif_channel_cb
        self.add_item(ch_sel)

        btn_create_role = discord.ui.Button(label="✨ Buat Role Aman", style=discord.ButtonStyle.success, row=2)
        btn_create_role.callback = self.btn_create_role_cb
        self.add_item(btn_create_role)

        btn_style = discord.ui.Button(
            label=f"🎨 Gaya: {'Kartu' if cfg.get('use_card', True) else 'Teks'}",
            style=discord.ButtonStyle.secondary,
            row=2,
        )
        btn_style.callback = self.btn_style_cb
        self.add_item(btn_style)

        btn_hype = discord.ui.Button(
            label=f"🤖 AI Hype: {'AKTIF' if cfg.get('use_ai_hype', True) else 'MATI'}",
            style=discord.ButtonStyle.success if cfg.get("use_ai_hype", True) else discord.ButtonStyle.secondary,
            row=2,
        )
        btn_hype.callback = self.btn_hype_cb
        self.add_item(btn_hype)

        btn_format = discord.ui.Button(label="✏️ Edit Format Kirim", style=discord.ButtonStyle.primary, row=2)
        btn_format.callback = self.btn_format_cb
        self.add_item(btn_format)

        btn_syarat = discord.ui.Button(label="📋 Edit Syarat & Info", style=discord.ButtonStyle.secondary, row=3)
        btn_syarat.callback = self.btn_syarat_cb
        self.add_item(btn_syarat)

        btn_send_panel = discord.ui.Button(label="📌 Kirim Panel Di Sini", style=discord.ButtonStyle.success, row=3)
        btn_send_panel.callback = self.btn_send_panel_cb
        self.add_item(btn_send_panel)

        btn_refresh_panel = discord.ui.Button(
            label="🔄 Update Panel",
            style=discord.ButtonStyle.primary,
            disabled=not (cfg.get("panel_channel_id") and cfg.get("panel_message_id")),
            row=3,
        )
        btn_refresh_panel.callback = self.btn_refresh_panel_cb
        self.add_item(btn_refresh_panel)

        btn_hub = discord.ui.Button(label="🌐 Hub", style=discord.ButtonStyle.secondary, row=3)
        btn_hub.callback = self.btn_hub_cb
        self.add_item(btn_hub)

        btn_accounts = discord.ui.Button(label="👥 Cek Akun Auto-Post", style=discord.ButtonStyle.secondary, row=4)
        btn_accounts.callback = self.btn_accounts_cb
        self.add_item(btn_accounts)

        btn_link_owner = discord.ui.Button(label="🔗 Pasangkan Pemilik", style=discord.ButtonStyle.primary, row=4)
        btn_link_owner.callback = self.btn_link_owner_cb
        self.add_item(btn_link_owner)

        btn_move_notif = discord.ui.Button(
            label="📲 Pindah Panel ke Notif",
            style=discord.ButtonStyle.primary,
            disabled=not bool(cfg.get("notif_channel_id")),
            row=4,
        )
        btn_move_notif.callback = self.btn_move_notif_cb
        self.add_item(btn_move_notif)

        sticky_on = bool(cfg.get("sticky_bottom", True))
        btn_sticky = discord.ui.Button(
            label=f"📌 Sticky Bawah: {'AKTIF' if sticky_on else 'MATI'}",
            style=discord.ButtonStyle.success if sticky_on else discord.ButtonStyle.secondary,
            row=4,
        )
        btn_sticky.callback = self.btn_sticky_cb
        self.add_item(btn_sticky)

    async def role_select_cb(self, interaction: discord.Interaction):
        role_id = int(interaction.data["values"][0])
        role = self.guild.get_role(role_id)
        if role and (role.is_default() or role.managed):
            return await interaction.response.send_message("Pilih role biasa (bukan @everyone atau role integrasi bot).", ephemeral=True)
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        cfg["role_id"] = role_id
        self.cog._save_config()
        await refresh_clipper_panel_message(self.cog, self.guild)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def notif_channel_cb(self, interaction: discord.Interaction):
        ch_id = int(interaction.data["values"][0])
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        cfg["notif_channel_id"] = ch_id
        self.cog._save_config()
        await sync_clipper_guild_targets(self.cog, self.guild.id, sync_channel=True, sync_style=False)
        await refresh_clipper_panel_message(self.cog, self.guild)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_create_role_cb(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ClipperCreateRoleModal(self.cog, self.guild, self))

    async def btn_style_cb(self, interaction: discord.Interaction):
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        cfg["use_card"] = not bool(cfg.get("use_card", True))
        self.cog._save_config()
        await sync_clipper_guild_targets(self.cog, self.guild.id, sync_channel=False, sync_style=True)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_hype_cb(self, interaction: discord.Interaction):
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        new_state = not bool(cfg.get("use_ai_hype", True))
        cfg["use_ai_hype"] = new_state
        if new_state:
            cur = strip_mass_mentions(cfg.get("content") or "")
            if cur in ("", DEFAULT_CLIPPER_STATIC_TEXT):
                cfg["content"] = "{ai_hype}"
            elif "{ai_hype}" not in cur and "{aihype}" not in cur:
                cfg["content"] = f"{{ai_hype}} {cur}".strip()
        else:
            cur = strip_mass_mentions(cfg.get("content") or "").replace("{ai_hype}", "").replace("{aihype}", "").strip()
            cfg["content"] = cur or DEFAULT_CLIPPER_STATIC_TEXT
        self.cog._save_config()
        await sync_clipper_guild_targets(self.cog, self.guild.id, sync_channel=False, sync_style=True)
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_format_cb(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ClipperFormatModal(self.cog, self.guild, self))

    async def btn_syarat_cb(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ClipperInfoEditModal(self.cog, self.guild, self))

    async def btn_send_panel_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        target_ch = interaction.channel
        ok, err_msg = await deploy_clipper_panel_to_channel(self.cog, self.guild, target_ch)
        if not ok:
            return await interaction.followup.send(f"❌ Gagal mengirim Panel Request: {err_msg}", ephemeral=True)
        self.update_components()
        await interaction.edit_original_response(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"✅ Panel Request TikTok Clipper berhasil dipindahkan & dipasang di <#{interaction.channel_id}>!", ephemeral=True)

    async def btn_move_notif_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        notif_id = cfg.get("notif_channel_id")
        target_ch = self.guild.get_channel(int(notif_id)) if notif_id else None
        if not target_ch:
            return await interaction.followup.send("❌ Channel Notif TikTok Clipper belum diatur atau tidak ditemukan.", ephemeral=True)
        ok, err_msg = await deploy_clipper_panel_to_channel(self.cog, self.guild, target_ch)
        if not ok:
            return await interaction.followup.send(f"❌ Gagal memindahkan Panel Request: {err_msg}", ephemeral=True)
        self.update_components()
        await interaction.edit_original_response(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"✅ Panel Request TikTok Clipper dipindahkan ke {target_ch.mention} (pesan panel lama sudah dihapus).", ephemeral=True)

    async def btn_sticky_cb(self, interaction: discord.Interaction):
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        new_val = not bool(cfg.get("sticky_bottom", True))
        cfg["sticky_bottom"] = new_val
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        if new_val and cfg.get("panel_channel_id"):
            ch = self.guild.get_channel(int(cfg["panel_channel_id"]))
            if ch:
                schedule_clipper_panel_reposition(self.cog, self.guild, ch, delay=0.5)

    async def btn_refresh_panel_cb(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ok = await refresh_clipper_panel_message(self.cog, self.guild)
        self.update_components()
        await interaction.edit_original_response(embed=self.build_embed(), view=self)
        if ok:
            cfg = get_clipper_guild_config(self.cog, self.guild.id)
            return await interaction.followup.send(f"✅ Panel terpasang di <#{cfg.get('panel_channel_id')}> berhasil diperbarui!", ephemeral=True)
        await interaction.followup.send("⚠️ Gagal mengedit panel lama (mungkin pesan sudah dihapus). Silakan klik **Kirim Panel Di Sini**.", ephemeral=True)

    async def btn_hub_cb(self, interaction: discord.Interaction):
        from .hub import MasterSocialHubView
        view = MasterSocialHubView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_accounts_cb(self, interaction: discord.Interaction):
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        embed = build_monitored_tiktok_channel_embed(self.cog, self.guild, cfg.get("notif_channel_id"))
        await interaction.response.send_message(embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def btn_link_owner_cb(self, interaction: discord.Interaction):
        view = ClipperOwnerLinkView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ClipperOwnerLinkView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, selected_target_id: Optional[str] = None):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.selected_target_id = selected_target_id
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not _is_clipper_moderator(self.cog, interaction.user):
            await interaction.response.send_message("Hanya Moderator (`Manage Server`) atau Owner Bot yang dapat memasangkan pemilik.", ephemeral=True)
            return False
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Menu ini hanya dapat diakses oleh pemanggil.", ephemeral=True)
            return False
        return True

    def _get_tiktok_targets(self) -> list:
        cfg = get_clipper_guild_config(self.cog, self.guild.id)
        notif_ch = cfg.get("notif_channel_id")
        all_tt = [
            t for t in self.cog.config.get("targets", [])
            if str(t.get("platform", "")).lower() == "tiktok"
            and (not t.get("target_guild_id") or int(t.get("target_guild_id")) == int(self.guild.id))
        ]
        if notif_ch:
            in_ch = [t for t in all_tt if int(t.get("target_channel_id") or 0) == int(notif_ch)]
            other = [t for t in all_tt if int(t.get("target_channel_id") or 0) != int(notif_ch)]
            return in_ch + other
        return all_tt

    def _get_selected_target(self) -> Optional[dict]:
        targets = self._get_tiktok_targets()
        if not targets:
            return None
        if self.selected_target_id:
            found = next((t for t in targets if t.get("id") == self.selected_target_id), None)
            if found:
                return found
        self.selected_target_id = targets[0].get("id")
        return targets[0]

    def build_embed(self) -> discord.Embed:
        targets = self._get_tiktok_targets()
        if not targets:
            return discord.Embed(
                title="🔗 Pasangkan Akun TikTok ↔ Profil Discord",
                description="Belum ada akun TikTok yang terdaftar di server ini.",
                color=0xFE2C55,
            )

        selected = self._get_selected_target()
        lines = []
        for idx, t in enumerate(targets[:25], 1):
            ident = str(t.get("identifier") or "").strip().lstrip("@")
            uid = t.get("owner_discord_id") or t.get("clipper_user_id")
            owner_str = f"<@{int(uid)}>" if uid else "*Belum ditautkan*"
            prefix = "👉 " if (selected and t.get("id") == selected.get("id")) else ""
            lines.append(f"{prefix}`{idx}.` **@{ident}** → {owner_str}")

        sel_ident = selected.get("identifier") if selected else "-"
        sel_uid = (selected.get("owner_discord_id") or selected.get("clipper_user_id")) if selected else None
        sel_owner = f"<@{int(sel_uid)}>" if sel_uid else "*Belum ditautkan*"
        return discord.Embed(
            title="🔗 Pasangkan Akun TikTok ↔ Profil Discord",
            description=(
                f"**Target Dipilih:** `@{sel_ident}` (Pemilik saat ini: {sel_owner})\n"
                "Pilih akun TikTok di dropdown pertama, lalu pilih member Discord di dropdown kedua.\n\n"
                + "\n".join(lines)
            ),
            color=0xFE2C55,
        )

    def update_components(self):
        self.clear_items()
        targets = self._get_tiktok_targets()
        selected = self._get_selected_target()

        if targets:
            opts = []
            for t in targets[:25]:
                ident = str(t.get("identifier") or "").strip().lstrip("@")
                uid = t.get("owner_discord_id") or t.get("clipper_user_id")
                d_name = str(t.get("display_name") or ident)
                desc = f"{d_name} • {'Tertaut' if uid else 'Belum ditautkan'}"
                opts.append(discord.SelectOption(
                    label=f"@{ident}"[:80],
                    description=desc[:100],
                    value=str(t.get("id") or ident),
                    default=bool(selected and t.get("id") == selected.get("id")),
                ))
            t_sel = discord.ui.Select(placeholder="Pilih Akun TikTok", options=opts, row=0)
            t_sel.callback = self.target_select_cb
            self.add_item(t_sel)

            u_sel = discord.ui.UserSelect(placeholder="Pilih Member Discord Pemilik Akun", min_values=1, max_values=1, row=1)
            u_sel.callback = self.user_select_cb
            self.add_item(u_sel)

            btn_unlink = discord.ui.Button(
                label="❌ Lepas Tautan",
                style=discord.ButtonStyle.danger,
                disabled=not bool(selected and (selected.get("owner_discord_id") or selected.get("clipper_user_id"))),
                row=2,
            )
            btn_unlink.callback = self.btn_unlink_cb
            self.add_item(btn_unlink)

        btn_back = discord.ui.Button(label="◀️ Kembali ke Studio", style=discord.ButtonStyle.secondary, row=2)
        btn_back.callback = self.btn_back_cb
        self.add_item(btn_back)

    async def target_select_cb(self, interaction: discord.Interaction):
        self.selected_target_id = interaction.data["values"][0]
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def user_select_cb(self, interaction: discord.Interaction):
        selected = self._get_selected_target()
        if not selected:
            return await interaction.response.send_message("Target TikTok tidak ditemukan.", ephemeral=True)
        picked_uid = int(interaction.data["values"][0])
        member = self.guild.get_member(picked_uid)
        selected["owner_discord_id"] = picked_uid
        if member:
            selected["owner_discord_name"] = member.display_name
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_unlink_cb(self, interaction: discord.Interaction):
        selected = self._get_selected_target()
        if selected:
            selected.pop("owner_discord_id", None)
            selected.pop("owner_discord_name", None)
            selected.pop("clipper_user_id", None)
            self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_back_cb(self, interaction: discord.Interaction):
        view = ClipperStudioView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


async def _approve_clipper_request(cog, interaction: discord.Interaction, req_id: str):
    await interaction.response.defer(ephemeral=True)
    req_data = next((r for r in cog.config.get("clipper_requests", []) if r.get("id") == req_id), None)
    if not req_data:
        return await interaction.followup.send("Data pengajuan tidak ditemukan.", ephemeral=True)
    if req_data.get("status") != "pending":
        return await interaction.followup.send(f"Pengajuan #{req_id} sudah diproses sebelumnya (`{req_data.get('status')}`).", ephemeral=True)

    guild_id = int(req_data["guild_id"])
    guild = cog.bot.get_guild(guild_id)
    if not guild:
        return await interaction.followup.send("❌ Server asal tidak ditemukan atau bot sudah keluar dari server.", ephemeral=True)

    cfg = get_clipper_guild_config(cog, guild_id)
    clean_user = req_data.get("tiktok_username")

    role_status_note = "Role Clipper belum diatur Moderator."
    role_id = cfg.get("role_id")
    member = guild.get_member(int(req_data["user_id"]))
    if not member and hasattr(guild, "fetch_member"):
        try:
            member = await guild.fetch_member(int(req_data["user_id"]))
        except Exception:
            member = None

    if role_id:
        role_obj = guild.get_role(int(role_id))
        if not role_obj:
            role_status_note = f"⚠️ Role <@&{role_id}> tidak ditemukan di server."
        elif not member:
            role_status_note = "⚠️ Pemohon tidak ditemukan di server (sudah keluar?)."
        else:
            try:
                await member.add_roles(role_obj, reason=f"Clipper request #{req_id} approved by {interaction.user}")
                role_status_note = f"✅ Role {role_obj.mention} berhasil diberikan."
            except discord.Forbidden:
                role_status_note = f"⚠️ Gagal memberi role {role_obj.mention} (pastikan posisi role bot lebih tinggi & punya Manage Roles)."
            except Exception as e:
                role_status_note = f"⚠️ Error memberi role: {e}"

    notif_ch_id = cfg.get("notif_channel_id")
    existing_target = next(
        (
            t for t in cog.config.get("targets", [])
            if t.get("platform") == "tiktok"
            and str(t.get("identifier", "")).lower() == str(clean_user).lower()
            and int(t.get("target_guild_id") or 0) == guild_id
        ),
        None,
    )

    raw_tmpl = strip_mass_mentions(cfg.get("content") or "{ai_hype}")
    if cfg.get("use_ai_hype", True):
        if "{ai_hype}" not in raw_tmpl and "{aihype}" not in raw_tmpl:
            raw_tmpl = f"{{ai_hype}} {raw_tmpl}".strip() if raw_tmpl != DEFAULT_CLIPPER_STATIC_TEXT else "{ai_hype}"
    else:
        raw_tmpl = raw_tmpl.replace("{ai_hype}", "").replace("{aihype}", "").strip() or DEFAULT_CLIPPER_STATIC_TEXT

    if existing_target:
        existing_target["is_clipper"] = True
        existing_target["clipper_user_id"] = int(req_data["user_id"])
        existing_target["owner_discord_id"] = int(req_data["user_id"])
        existing_target["owner_discord_name"] = req_data.get("user_display")
        existing_target["mention_role"] = "none"
        existing_target["live_enabled"] = False
        if notif_ch_id:
            existing_target["target_channel_id"] = int(notif_ch_id)
            existing_target["enabled"] = True
            existing_target.pop("pending_channel", None)
        target_obj = existing_target
    else:
        target_obj = {
            "id": str(uuid.uuid4())[:8],
            "platform": "tiktok",
            "identifier": clean_user,
            "display_name": clean_user,
            "sec_uid": None,
            "target_guild_id": guild_id,
            "target_channel_id": int(notif_ch_id) if notif_ch_id else None,
            "pending_channel": (notif_ch_id is None),
            "is_clipper": True,
            "clipper_user_id": int(req_data["user_id"]),
            "owner_discord_id": int(req_data["user_id"]),
            "owner_discord_name": req_data.get("user_display"),
            "mention_role": "none",
            "content": raw_tmpl,
            "custom_template": raw_tmpl,
            "card_title": cfg.get("card_title") or "[{judul}]({url})",
            "card_desc": cfg.get("card_desc") or "{deskripsi}",
            "button_label": cfg.get("button_label"),
            "use_card": bool(cfg.get("use_card", True)),
            "enabled": bool(notif_ch_id is not None),
            "video_enabled": True,
            "live_enabled": False,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        cog.config.setdefault("targets", []).append(target_obj)

    try:
        current_items = await cog._fetch_tiktok_content(clean_user)
        for it in current_items:
            if it.get("sec_uid") and not target_obj.get("sec_uid"):
                target_obj["sec_uid"] = it["sec_uid"]
            if it.get("creator") and target_obj.get("display_name") == clean_user:
                target_obj["display_name"] = it["creator"]
            if not it.get("is_live") and it.get("video_id"):
                cog._mark_posted_id_mem(it["video_id"])
        if hasattr(cog, "_flush_cache_async"):
            await cog._flush_cache_async(force=True)
    except Exception:
        pass

    req_data["status"] = "approved"
    req_data["reviewed_by"] = interaction.user.id
    req_data["reviewed_at"] = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    req_data["target_id"] = target_obj.get("id")
    cog._save_config()

    updated_card = build_clipper_review_v2_card(req_data, guild, cfg, status="approved")
    updated_locs = set()
    if interaction.message:
        await edit_v2_message(cog.bot, interaction.message.channel.id, interaction.message.id, [updated_card])
        updated_locs.add((interaction.message.channel.id, interaction.message.id))
    for loc in req_data.get("review_messages", []):
        cid = loc.get("channel_id")
        mid = loc.get("message_id")
        if cid and mid and (int(cid), int(mid)) not in updated_locs:
            await edit_v2_message(cog.bot, int(cid), int(mid), [updated_card])

    dm_ok = False
    user_obj = member or cog.bot.get_user(int(req_data["user_id"]))
    if not user_obj and hasattr(cog.bot, "fetch_user"):
        try:
            user_obj = await cog.bot.fetch_user(int(req_data["user_id"]))
        except Exception:
            user_obj = None
    if user_obj:
        try:
            ch_info = f"ke channel <#{notif_ch_id}>" if notif_ch_id else "setelah Moderator menetapkan channel tujuan"
            await user_obj.send(
                f"✅ Selamat! Pengajuan pemantauan TikTok **@{clean_user}** di **{guild.name}** telah **disetujui**!\n"
                f"Video TikTok barumu akan otomatis dikirim {ch_info}."
            )
            dm_ok = True
        except Exception:
            pass

    target_note = (
        f"✅ Target TikTok **@{clean_user}** aktif ke <#{notif_ch_id}>."
        if notif_ch_id
        else f"⏳ Target TikTok **@{clean_user}** tersimpan dan akan otomatis aktif begitu Moderator menentukan channel notif."
    )
    await interaction.followup.send(
        f"✅ Pengajuan `#{req_id}` disetujui!\n• {role_status_note}\n• {target_note}\n• DM pemohon: {'Terkirim' if dm_ok else 'Tertutup'}",
        ephemeral=True,
    )


async def handle_clipper_component_interaction(cog, interaction: discord.Interaction, custom_id: str):
    if custom_id == "clipper_panel:request":
        if not interaction.guild:
            return await interaction.response.send_message("Panel ini hanya bisa digunakan di dalam server.", ephemeral=True)
        return await interaction.response.send_modal(ClipperRequestModal(cog, interaction.guild))

    if custom_id == "clipper_panel:info":
        if not interaction.guild:
            return await interaction.response.send_message("Panel ini hanya bisa digunakan di dalam server.", ephemeral=True)
        cfg = get_clipper_guild_config(cog, interaction.guild.id)
        syarat = str(cfg.get("syarat_info") or DEFAULT_CLIPPER_SYARAT).strip()
        role_id = cfg.get("role_id")
        role_line = f"<@&{role_id}>" if role_id else "Role Clipper"
        notif_id = cfg.get("notif_channel_id")
        ch_line = f"<#{notif_id}>" if notif_id else "Ditentukan oleh Moderator"
        embed = discord.Embed(
            title="📋 Syarat & Info TikTok Clipper",
            description=(
                f"{syarat}\n\n"
                f"**Role yang Didapat:** {role_line}\n"
                f"**Channel Tujuan Auto-Kirim:** {ch_line}\n"
                f"**Notifikasi:** Tanpa ping massal maupun mention role."
            ),
            color=0xFE2C55,
        )
        return await interaction.response.send_message(embed=embed, ephemeral=True)

    if custom_id == "clipper_panel:accounts":
        if not interaction.guild:
            return await interaction.response.send_message("Panel ini hanya bisa digunakan di dalam server.", ephemeral=True)
        cfg = get_clipper_guild_config(cog, interaction.guild.id)
        embed = build_monitored_tiktok_channel_embed(cog, interaction.guild, cfg.get("notif_channel_id"))
        return await interaction.response.send_message(embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    if custom_id.startswith("clipper_review:approve:"):
        if not _is_clipper_owner(cog, interaction.user):
            return await interaction.response.send_message("❌ Hanya Owner Bot yang dapat menyetujui pengajuan ini.", ephemeral=True)
        req_id = custom_id.split("clipper_review:approve:", 1)[1].strip()
        return await _approve_clipper_request(cog, interaction, req_id)

    if custom_id.startswith("clipper_review:reject:"):
        if not _is_clipper_owner(cog, interaction.user):
            return await interaction.response.send_message("❌ Hanya Owner Bot yang dapat menolak pengajuan ini.", ephemeral=True)
        req_id = custom_id.split("clipper_review:reject:", 1)[1].strip()
        req_data = next((r for r in cog.config.get("clipper_requests", []) if r.get("id") == req_id), None)
        if not req_data:
            return await interaction.response.send_message("Data pengajuan tidak ditemukan.", ephemeral=True)
        if req_data.get("status") != "pending":
            return await interaction.response.send_message(f"Pengajuan #{req_id} sudah diproses (`{req_data.get('status')}`).", ephemeral=True)
        return await interaction.response.send_modal(ClipperRejectModal(cog, req_id, trigger_message=interaction.message))
