from .common import *

class ConfigRatesModal(discord.ui.Modal, title="Konfigurasi Rate Server"):
    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = str(guild_id)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(self.guild_id, {})

        self.exp_msg = discord.ui.TextInput(label="EXP per Pesan Teks", default=str(guild_config.get("exp_per_msg", 10)), required=True)
        self.rswn_msg = discord.ui.TextInput(label="RSWN per Pesan Teks", default=str(guild_config.get("rswn_per_msg", 1)), required=True)
        self.exp_vc = discord.ui.TextInput(label="EXP per Menit VC", default=str(guild_config.get("exp_per_vc_min", 5)), required=True)
        self.rswn_vc = discord.ui.TextInput(label="RSWN per Menit VC", default=str(guild_config.get("rswn_per_vc_min", 10)), required=True)

        self.add_item(self.exp_msg)
        self.add_item(self.rswn_msg)
        self.add_item(self.exp_vc)
        self.add_item(self.rswn_vc)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            exp_msg_val = int(self.exp_msg.value)
            rswn_msg_val = int(self.rswn_msg.value)
            exp_vc_val = int(self.exp_vc.value)
            rswn_vc_val = int(self.rswn_vc.value)
        except ValueError:
            return await interaction.response.send_message("Semua nilai harus berupa angka!", ephemeral=True)

        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(self.guild_id, {})
        config["exp_per_msg"] = exp_msg_val
        config["rswn_per_msg"] = rswn_msg_val
        config["exp_per_vc_min"] = exp_vc_val
        config["rswn_per_vc_min"] = rswn_vc_val
        save_json(CONFIG_FILE, all_configs)

        embed = discord.Embed(title="Konfigurasi Rate Diperbarui", color=discord.Color.green())
        embed.add_field(name="Pesan Teks", value=f"EXP: {exp_msg_val}\nRSWN: {rswn_msg_val}", inline=True)
        embed.add_field(name="Voice Chat", value=f"EXP: {exp_vc_val}\nRSWN: {rswn_vc_val}", inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

class ConfigRatesButton(discord.ui.Button):
    def __init__(self, guild_id):
        super().__init__(label="Atur Konfigurasi Rate", style=discord.ButtonStyle.primary, emoji="⚙️")
        self.guild_id = guild_id

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ConfigRatesModal(self.guild_id))

class ConfigRatesView(discord.ui.View):
    def __init__(self, guild_id):
        super().__init__(timeout=120)
        self.add_item(ConfigRatesButton(guild_id))

def _build_shop_home_card(
    shop_data: dict,
    user_id: str,
    guild_id: str,
    collage_url: Optional[str] = None,
    member=None,
    guild: Optional[discord.Guild] = None,
) -> dict:
    bank_data = load_json(BANK_FILE)
    level_data = load_json(LEVEL_FILE)
    inventory_data = load_json(INVENTORY_FILE)
    balance = bank_data.get(str(user_id), {}).get("balance", 0)
    g_data = level_data.setdefault(str(guild_id), {})
    user_lvl = g_data.setdefault(str(user_id), {"exp": 0, "level": 0, "badges": []})
    if member:
        before_u = list(user_lvl.get("unlocked_badges") or [])
        sync_user_badges_in_memory(member, guild, user_lvl, balance=balance, guild_data=g_data)
        if user_lvl.get("unlocked_badges") != before_u:
            save_json(LEVEL_FILE, level_data)

    mult, exp_iso = get_active_booster(user_lvl)
    inv_count = len(inventory_data.get(str(user_id), []))
    active_title = user_lvl.get("custom_title") or "Bawaan Server"
    total_badges = len([b for b in (get_badge_catalog() if get_badge_catalog else []) if b.get("id") != "locked"])
    unlocked_cnt = len(user_lvl.get("unlocked_badges") or [])

    booster_str = "Tidak aktif"
    if mult > 1 and exp_iso:
        try:
            rem_min = max(1, int((datetime.fromisoformat(exp_iso) - datetime.utcnow()).total_seconds() // 60))
            booster_str = f"x{mult} ({rem_min} menit tersisa)"
        except Exception:
            booster_str = f"x{mult}"

    cat_summary = []
    for key, label in (
        ("badges", "🎭 Badges"),
        ("exp", "⚡ EXP & Booster"),
        ("roles", "👑 Roles"),
        ("special_items", "🎁 Item & Utility"),
    ):
        cnt = len(shop_data.get(key, []))
        cat_summary.append(f"{label} (`{cnt}`)")

    return build_v2_card(
        title="💎 RTM Toko & Inventaris",
        description=(
            f"💰 **Saldo Kamu:** `{balance:,} RSWN`\n"
            f"⚡ **Booster Aktif:** `{booster_str}`\n"
            f"🏷️ **Gelar Kartu:** `{active_title}`\n"
            f"🏅 **Badge Terbuka:** `{unlocked_cnt}/{total_badges}`\n"
            f"🎒 **Isi Tas:** `{inv_count} item`\n\n"
            "Pilih kategori di bawah untuk melihat dan membeli item, buka **Tas Saya** untuk memakai item, atau atur **Koleksi Badge** untuk kartu `/rank`."
        ),
        fields=[{"name": "📦 Kategori Tersedia", "value": " • ".join(cat_summary)}],
        color=0x5865F2,
        media_url=collage_url or None,
        footer="Gunakan menu di bawah untuk belanja atau kelola badge (maks. 6 di kartu)",
    )


def _build_inventory_card(
    user: discord.abc.User,
    user_id: str,
    guild_id: str,
    guild: Optional[discord.Guild] = None,
) -> tuple:
    inventory_data = load_json(INVENTORY_FILE)
    level_data = load_json(LEVEL_FILE)
    bank_data = load_json(BANK_FILE)
    items = list(inventory_data.get(str(user_id), []))
    g_data = level_data.setdefault(str(guild_id), {})
    user_lvl = g_data.setdefault(str(user_id), {"exp": 0, "level": 0, "badges": []})
    balance = bank_data.get(str(user_id), {}).get("balance", 0)
    before_u = list(user_lvl.get("unlocked_badges") or [])
    sync_user_badges_in_memory(user, guild, user_lvl, balance=balance, guild_data=g_data)
    if user_lvl.get("unlocked_badges") != before_u:
        save_json(LEVEL_FILE, level_data)

    mult, exp_iso = get_active_booster(user_lvl)
    owned_titles = user_lvl.get("owned_titles", [])
    active_title = user_lvl.get("custom_title") or "Bawaan Server"
    equipped_ids = user_lvl.get("equipped_badges") or []
    equipped_mode = f"Manual ({len(equipped_ids)}/6)" if equipped_ids else "Otomatis (6 Terbaik)"

    fields = []
    if mult > 1 and exp_iso:
        try:
            rem_min = max(1, int((datetime.fromisoformat(exp_iso) - datetime.utcnow()).total_seconds() // 60))
            fields.append({"name": "⚡ Booster Sedang Aktif", "value": f"**x{mult}** ({rem_min} menit tersisa)"})
        except Exception:
            pass

    if not items and not owned_titles:
        fields.append({"name": "📦 Daftar Item", "value": "Tas kamu masih kosong. Kunjungi `/shop` untuk belanja!"})
        card = build_v2_card(
            title=f"🎒 Tas Inventaris • {getattr(user, 'display_name', 'Member')}",
            description=f"💰 Saldo: `{balance:,} RSWN` • 🏷️ Gelar: `{active_title}` • 🏅 Badge Kartu: `{equipped_mode}`",
            fields=fields,
            color=0x1ABC9C,
            footer="Klik Koleksi & Pasang Badge untuk mengatur badge kartu /rank",
        )
        return card, []

    lines = []
    for idx, it in enumerate(items[:20], 1):
        itype = it.get("type", "item")
        emoji = it.get("emoji", "📦")
        desc = ""
        if itype == "exp_booster":
            desc = f" — x{it.get('multiplier', 2)} ({it.get('duration_minutes', 30)} menit)"
        elif itype == "mystery_crate":
            desc = " — Buka untuk hadiah acak RSWN/EXP/Badge"
        elif itype == "quest_reset":
            desc = " — Reset cooldown quest harian hari ini"
        elif itype in ("protection_shield", "gacha_medicine_box"):
            desc = " — Item legacy (tukar menjadi kompensasi RSWN)"
        lines.append(f"`{idx}.` {emoji} **{it.get('name', 'Item')}**{desc}")

    for t in owned_titles[:5]:
        mark = " *(Aktif)*" if t == active_title else ""
        lines.append(f"🏷️ **Gelar:** `{t}`{mark}")

    fields.append({"name": "📦 Daftar Item Siap Pakai", "value": "\n".join(lines) if lines else "-"})
    card = build_v2_card(
        title=f"🎒 Tas Inventaris • {getattr(user, 'display_name', 'Member')}",
        description=f"💰 Saldo: `{balance:,} RSWN` • 🏷️ Gelar: `{active_title}` • 🏅 Badge Kartu: `{equipped_mode}`",
        fields=fields,
        color=0x1ABC9C,
        footer="Pilih item di dropdown untuk memakai, atau buka Koleksi Badges",
    )
    return card, items


def _build_shop_category_card(category: str, items: list, exp_shop_open: bool = True) -> dict:
    if category == "exp":
        if not exp_shop_open:
            return build_v2_card(
                title="⚡ Toko EXP",
                description="❌ Toko EXP sedang ditutup sementara oleh admin.",
                color=0xE74C3C,
            )
        return build_v2_card(
            title="⚡ Toko EXP & Booster",
            description=(
                f"• **EXP Langsung:** `{EXP_PRICE_PER_UNIT} RSWN / EXP` *(maksimal `{DAILY_EXP_LIMIT:,}` EXP/hari)*\n"
                f"• **Item Booster EXP:** Tersedia `{len(items)}` paket multiplier siap pakai."
            ),
            color=0xF1C40F,
            footer="Pilih tombol di bawah untuk membeli EXP langsung atau Booster",
        )

    cat_titles = {
        "badges": "🎭 Toko Badges Koleksi",
        "roles": "👑 Toko Roles Server",
        "special_items": "🎁 Toko Item & Utility",
    }
    title = cat_titles.get(category, f"🛍️ {category.title()}")
    if not items:
        empty_msg = (
            "Belum ada role toko di server ini. Admin bisa menambahkannya lewat `!additem roles`."
            if category == "roles"
            else "Belum ada item di kategori ini."
        )
        return build_v2_card(title=title, description=empty_msg, color=0xE67E22)

    fields = []
    for item in items[:15]:
        stock_str = "∞" if item.get("stock", "unlimited") == "unlimited" else str(item["stock"])
        fields.append({
            "name": f"{item.get('emoji', '🔸')} {item['name']} — {item['price']:,} RSWN (Stok: {stock_str})",
            "value": item.get("description", "-") or "-",
        })
    return build_v2_card(
        title=title,
        description="Pilih item dari dropdown di bawah untuk membeli langsung menggunakan RSWN.",
        fields=fields,
        color=0xE67E22,
        footer="Badge yang dibeli otomatis terbuka di koleksi & bisa dipasang ke kartu /rank",
    )


def _build_badges_card(
    user,
    user_id: str,
    guild_id: str,
    guild: Optional[discord.Guild] = None,
    cat_filter: str = "overview",
) -> tuple:
    level_data = load_json(LEVEL_FILE)
    bank_data = load_json(BANK_FILE)
    g_data = level_data.setdefault(str(guild_id), {})
    user_lvl = g_data.setdefault(str(user_id), {"exp": 0, "level": 0, "badges": []})
    balance = bank_data.get(str(user_id), {}).get("balance", 0)
    before_u = list(user_lvl.get("unlocked_badges") or [])
    sync_user_badges_in_memory(user, guild, user_lvl, balance=balance, guild_data=g_data)
    if user_lvl.get("unlocked_badges") != before_u:
        save_json(LEVEL_FILE, level_data)

    catalog = [b for b in (get_badge_catalog() if get_badge_catalog else []) if b.get("id") != "locked"]
    catalog_map = get_badge_map() if get_badge_map else {}
    unlocked_ids = list(user_lvl.get("unlocked_badges") or [])
    unlocked_set = set(unlocked_ids)
    equipped_ids = [b for b in (user_lvl.get("equipped_badges") or []) if b in unlocked_set][:6]
    active_preview = select_display_badges(user_lvl, max_badges=6) if select_display_badges else []

    active_names = [f"`{e.get('name', e.get('id'))}`" for e in active_preview]
    mode_lbl = "Manual" if equipped_ids else "Otomatis (6 Terbaik)"
    header_desc = (
        f"🏅 **Badge Terbuka:** `{len(unlocked_set)}/{len(catalog)}`\n"
        f"⚙️ **Mode Tampil Kartu Rank:** `{mode_lbl}`\n"
        f"🎴 **Badge Ditampilkan (Maks 6):** " + (" • ".join(active_names) if active_names else "*Belum ada badge terbuka*")
    )

    cat_names = {
        "overview": "Ringkasan Semua Kategori",
        "exp": "⚡ EXP",
        "wealth": "💰 Kekayaan (RSWN)",
        "voice": "🎙️ Voice Chat",
        "chat": "💬 Chat Aktif",
        "streak": "🔥 Streak & Harian",
        "special": "👑 Spesial & Veteran",
        "shop": "🛍️ Koleksi Shop & Mystery",
        "event": "🎯 Event & Quest",
    }

    lines = []
    if cat_filter == "overview":
        for ckey in ("exp", "wealth", "voice", "chat", "streak", "special", "shop", "event"):
            cat_items = [b for b in catalog if b.get("category") == ckey]
            got_items = [b for b in cat_items if b.get("id") in unlocked_set]
            next_locked = next((b for b in cat_items if b.get("id") not in unlocked_set), None)
            next_str = f"Target berikutnya: **{next_locked['name']}** (*{next_locked['requirement']}*)" if next_locked else "✅ Semua badge kategori ini terbuka!"
            lines.append(f"**{cat_names.get(ckey, ckey)}** (`{len(got_items)}/{len(cat_items)}`)\n└ {next_str}")
    else:
        filtered = [b for b in catalog if b.get("category") == cat_filter]
        for b in filtered:
            bid = b.get("id")
            mark = "✅" if bid in unlocked_set else "🔒"
            eq_tag = " `[TERPASANG]`" if bid in {e.get("id") for e in active_preview} else ""
            lines.append(f"{mark} **{b['name']}**{eq_tag} — *{b['requirement']}*")

    card = build_v2_card(
        title=f"🏅 Koleksi Badges • {cat_names.get(cat_filter, cat_filter)}",
        description=header_desc,
        fields=[{"name": "📋 Daftar Badge & Syarat Perolehan", "value": "\n".join(lines)[:1000] if lines else "-"}],
        color=0xD4AF37,
        footer="Pilih hingga 6 badge di dropdown untuk ditampilkan pada kartu /rank & Booster",
    )
    return card, user_lvl


def _build_manageitems_card(desc: str) -> dict:
    return build_v2_card(
        title="🛠️ Panel Kelola Item Shop",
        description=desc,
        color=0x5865F2,
    )


async def _update_v2_reply(interaction: discord.Interaction, card: dict, view: discord.ui.View = None):
    if update_v2_interaction:
        return await update_v2_interaction(interaction.client, interaction, card, view=view)
    return None


class OwnerGuardedView(discord.ui.View):
    def __init__(self, user_id, timeout=120):
        super().__init__(timeout=timeout)
        self.user_id = str(user_id)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message(
                "❌ Menu toko/tas ini hanya bisa digunakan oleh pemiliknya. Ketik `/shop` atau `!tas` sendiri.",
                ephemeral=True,
            )
            return False
        return True


class AdminShopView(discord.ui.View):
    def __init__(self, timeout=60):
        super().__init__(timeout=timeout)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        perms = getattr(interaction.user, "guild_permissions", None)
        if not (perms and perms.administrator):
            await interaction.response.send_message("❌ Hanya Administrator yang dapat mengelola item toko.", ephemeral=True)
            return False
        return True


class EXPInputModal(discord.ui.Modal, title="Beli EXP Langsung"):
    def __init__(self, user_id, guild_id):
        super().__init__()
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        self.exp_amount_input = discord.ui.TextInput(
            label="Berapa EXP yang ingin kamu beli?",
            placeholder=f"Maksimal {DAILY_EXP_LIMIT} EXP per hari.",
            min_length=1,
            max_length=5,
            required=True,
            style=discord.TextStyle.short
        )
        self.add_item(self.exp_amount_input)

    async def on_submit(self, interaction: discord.Interaction):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("❌ Interaksi bukan milikmu.", ephemeral=True)
            return
        shop_status = load_json(SHOP_STATUS_FILE)
        if not shop_status.get("exp_shop_open", True):
            await interaction.response.send_message("❌ Pembelian EXP sedang ditutup oleh admin.", ephemeral=True)
            return
        try:
            amount_to_buy = int(self.exp_amount_input.value)
            if amount_to_buy <= 0:
                await interaction.response.send_message("Jumlah EXP harus lebih dari 0.", ephemeral=True)
                return
        except ValueError:
            await interaction.response.send_message("Jumlah EXP harus berupa angka.", ephemeral=True)
            return

        level_data = load_json(LEVEL_FILE)
        bank_data = load_json(BANK_FILE)
        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(self.guild_id, {})

        user_data = level_data.setdefault(self.guild_id, {}).setdefault(self.user_id, {})
        bank_user = bank_data.setdefault(self.user_id, {"balance": 0, "debt": 0})
        last_purchase_date_str = user_data.get("last_exp_purchase_date")
        exp_purchased_today = user_data.get("exp_purchased_today", 0)
        today = datetime.utcnow().date()

        if last_purchase_date_str:
            try:
                last_purchase_date = datetime.fromisoformat(last_purchase_date_str).date()
                if last_purchase_date != today:
                    exp_purchased_today = 0
                    user_data["last_exp_purchase_date"] = today.isoformat()
            except ValueError:
                exp_purchased_today = 0
                user_data["last_exp_purchase_date"] = today.isoformat()
        else:
            user_data["last_exp_purchase_date"] = today.isoformat()

        if exp_purchased_today + amount_to_buy > DAILY_EXP_LIMIT:
            remaining_limit = DAILY_EXP_LIMIT - exp_purchased_today
            await interaction.response.send_message(
                f"❌ Kamu hanya bisa membeli maksimal **{DAILY_EXP_LIMIT} EXP** per hari. Sisa limit: **{remaining_limit} EXP**.",
                ephemeral=True
            )
            return

        total_cost = amount_to_buy * EXP_PRICE_PER_UNIT
        if bank_user['balance'] < total_cost:
            await interaction.response.send_message(f"❌ Saldo RSWN kamu tidak cukup! Kamu butuh **{total_cost:,} RSWN**.", ephemeral=True)
            return

        bank_user['balance'] -= total_cost
        user_data["exp"] = user_data.get("exp", 0) + amount_to_buy
        user_data["exp_purchased_today"] = exp_purchased_today + amount_to_buy
        user_data.setdefault('weekly_exp', 0)
        user_data.setdefault('last_active', datetime.utcnow().isoformat())

        exp_per_level = guild_config.get("exp_per_level", 3500)
        max_level = guild_config.get("max_level", 0)
        new_level = calculate_new_level(user_data["exp"], exp_per_level, max_level)

        save_json(LEVEL_FILE, level_data)
        save_json(BANK_FILE, bank_data)
        mark_economy_dirty(interaction.client, level=True, bank=True)
        await interaction.response.send_message(f"✅ Berhasil membeli **{amount_to_buy:,} EXP** seharga **{total_cost:,} RSWN**!", ephemeral=True)

        if new_level > user_data.get('level', 0):
            user_data['level'] = new_level
            save_json(LEVEL_FILE, level_data)
            mark_economy_dirty(interaction.client, level=True)
            cog = interaction.client.get_cog("Progression & Economy")
            member = interaction.guild.get_member(int(self.user_id))
            if cog and member:
                await cog.level_up(member, interaction.guild, interaction.channel, new_level, level_data.get(self.guild_id))


class PurchaseDropdown(discord.ui.Select):
    def __init__(self, category, items, user_id, guild_id):
        self.category = category
        self.items = items
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        options = []
        for item in items[:25]:
            label = f"{item.get('name')} — {item['price']:,} RSWN"
            if item.get('stock', 'unlimited') != 'unlimited':
                label += f" | Stok: {item['stock']}"
            options.append(discord.SelectOption(
                label=label[:100],
                value=item['name'][:100],
                description=(item.get('description', '') or item.get('name', ''))[:100]
            ))
        super().__init__(placeholder=f"Pilih item dari {category.replace('_', ' ').title()}", options=options)

    async def callback(self, interaction: discord.Interaction):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("❌ Menu ini bukan milikmu.", ephemeral=True)
            return

        selected_item_name = self.values[0]
        fresh_shop = load_json(SHOP_FILE)
        fresh_items = fresh_shop.get(self.category, self.items)
        item = next((i for i in fresh_items if i.get('name') == selected_item_name), None)
        if not item:
            await interaction.response.send_message("Item tidak ditemukan.", ephemeral=True)
            return

        if item.get("stock", "unlimited") != "unlimited" and int(item["stock"]) <= 0:
            await interaction.response.send_message("Stok item ini sudah habis!", ephemeral=True)
            return

        level_data = load_json(LEVEL_FILE)
        bank_data = load_json(BANK_FILE)
        inventory_data = load_json(INVENTORY_FILE)

        user_data = level_data.setdefault(self.guild_id, {}).setdefault(self.user_id, {})
        bank_user = bank_data.setdefault(self.user_id, {"balance": 0, "debt": 0})
        inventory_user = inventory_data.setdefault(self.user_id, [])

        badge_id = badge_id_from_shop_item(item) if (self.category == "badges" and badge_id_from_shop_item) else None
        if self.category == "badges":
            already_emoji = item.get('emoji') and item.get('emoji') in user_data.get("badges", [])
            already_id = badge_id and badge_id in user_data.get("unlocked_badges", [])
            if already_emoji or already_id:
                await interaction.response.send_message("Kamu sudah memiliki badge ini.", ephemeral=True)
                return
        if self.category == "roles" and item['name'] in user_data.get("purchased_roles", []):
            await interaction.response.send_message("Kamu sudah memiliki role ini.", ephemeral=True)
            return
        if item.get("type") == "custom_title":
            title_val = item.get("title_value") or item["name"]
            if title_val in user_data.get("owned_titles", []):
                user_data["custom_title"] = title_val
                save_json(LEVEL_FILE, level_data)
                mark_economy_dirty(interaction.client, level=True)
                await interaction.response.send_message(f"🏷️ Kamu sudah punya gelar `{title_val}` — langsung dipasang ke kartu `/rank`!", ephemeral=True)
                return

        if bank_user.get('balance', 0) < item['price']:
            await interaction.response.send_message(f"❌ Saldo RSWN kamu tidak cukup! Butuh **{item['price']:,} RSWN**.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        bank_user['balance'] -= item['price']
        purchase_successful = False
        message_to_send = ""

        if self.category == "badges":
            if item.get('emoji'):
                user_data.setdefault("badges", []).append(item.get('emoji', '🏅'))
            if badge_id:
                unlocked_list = user_data.setdefault("unlocked_badges", [])
                if badge_id not in unlocked_list:
                    unlocked_list.append(badge_id)
                eq_list = user_data.get("equipped_badges")
                if isinstance(eq_list, list) and len(eq_list) < 6 and badge_id not in eq_list:
                    eq_list.append(badge_id)
            if item.get("image_url"):
                user_data["image_url"] = item["image_url"]
                try:
                    timeout = aiohttp.ClientTimeout(total=6)
                    async with aiohttp.ClientSession(timeout=timeout) as session:
                        async with session.get(item["image_url"]) as resp:
                            if resp.status == 200:
                                avatar_bytes = await resp.read()
                                file = discord.File(fp=io.BytesIO(avatar_bytes), filename="avatar.png")
                                await interaction.user.send(content="Pembelian berhasil. Ini file avatarnya:", file=file)
                except Exception:
                    pass
            message_to_send = f"✅ Kamu berhasil membeli badge {item.get('emoji', '')} `{item['name']}` seharga **{item['price']:,} RSWN**! Badge ini kini bisa dipasang di kartu `/rank`."
            purchase_successful = True
        elif self.category == "roles":
            role_id = item.get("role_id")
            role = interaction.guild.get_role(int(role_id)) if role_id and str(role_id).isdigit() else None
            if not role:
                bank_user['balance'] += item['price']
                await interaction.followup.send("❌ Role server tidak ditemukan atau ID role belum diatur admin. Saldo dikembalikan.", ephemeral=True)
                return
            try:
                await interaction.user.add_roles(role, reason=f"Pembelian shop: {item['name']}")
                user_data.setdefault("purchased_roles", []).append(item['name'])
                dur_days = int(item.get("duration_days") or 0)
                if dur_days > 0:
                    exp_dt = (datetime.utcnow() + timedelta(days=dur_days)).isoformat()
                    user_data.setdefault("active_timed_roles", []).append({
                        "name": item["name"],
                        "role_id": role.id,
                        "expires_at": exp_dt,
                    })
                    message_to_send = f"✅ Role `{item['name']}` diberikan untuk **{dur_days} hari**!"
                else:
                    message_to_send = f"✅ Role `{item['name']}` berhasil diberikan permanen!"
                purchase_successful = True
            except discord.Forbidden:
                bank_user['balance'] += item['price']
                await interaction.followup.send("❌ Bot tidak punya izin memberikan role tersebut. Saldo dikembalikan.", ephemeral=True)
                return
            except Exception as e:
                bank_user['balance'] += item['price']
                await interaction.followup.send(f"❌ Gagal memberikan role: {e}. Saldo dikembalikan.", ephemeral=True)
                return
        elif self.category == "exp":
            mult = int(item.get("multiplier", 2) or 2)
            dur = int(item.get("duration_minutes", 30) or 30)
            user_data["booster"] = {
                "exp_multiplier": mult,
                "expires_at": (datetime.utcnow() + timedelta(minutes=dur)).isoformat(),
            }
            message_to_send = f"✅ Booster EXP **x{mult}** (`{item['name']}`) langsung aktif selama **{dur} menit**!"
            purchase_successful = True
        elif self.category == "special_items":
            item_type = item.get('type')
            if item_type == "custom_title":
                title_val = item.get("title_value") or item["name"]
                user_data.setdefault("owned_titles", []).append(title_val)
                user_data["custom_title"] = title_val
                message_to_send = f"✅ Gelar `{title_val}` dibeli dan langsung dipasang ke sertifikat `/rank`!"
                purchase_successful = True
            else:
                inv_entry = {
                    "id": f"{int(time.time() * 1000)}_{random.randint(100, 999)}",
                    "name": item['name'],
                    "type": item_type,
                    "emoji": item.get("emoji", "📦"),
                }
                if item.get("multiplier"):
                    inv_entry["multiplier"] = int(item["multiplier"])
                if item.get("duration_minutes"):
                    inv_entry["duration_minutes"] = int(item["duration_minutes"])
                inventory_user.append(inv_entry)
                purchase_successful = True
                message_to_send = f"✅ `{item['name']}` masuk ke **🎒 Tas Saya**! Gunakan lewat tombol **Tas Saya** di `/shop` atau ketik `!tas`."

        if purchase_successful:
            if item.get("stock", "unlimited") != "unlimited":
                item["stock"] = max(0, int(item["stock"]) - 1)
                for cat in fresh_shop:
                    for i, existing_item in enumerate(fresh_shop[cat]):
                        if existing_item.get('name') == item['name']:
                            fresh_shop[cat][i] = item
                            break
                save_json(SHOP_FILE, fresh_shop)
                sync_mongo_doc(interaction.client, "shop_items", "global_shop_items", fresh_shop)

            save_json(LEVEL_FILE, level_data)
            save_json(BANK_FILE, bank_data)
            save_json(INVENTORY_FILE, inventory_data)
            mark_economy_dirty(interaction.client, level=True, bank=True)
            sync_mongo_doc(interaction.client, "inventories", "global_inventories", inventory_data)

            await interaction.followup.send(message_to_send, ephemeral=True)
        else:
            bank_user['balance'] += item['price']
            await interaction.followup.send("Terjadi kesalahan saat pembelian.", ephemeral=True)


class UseItemDropdown(discord.ui.Select):
    def __init__(self, items, owned_titles, user_id, guild_id, back_to_shop=False, shop_data=None):
        self.items = items
        self.owned_titles = owned_titles
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        self.back_to_shop = back_to_shop
        self.shop_data = shop_data or {}

        options = []
        for idx, it in enumerate(items[:20]):
            options.append(discord.SelectOption(
                label=f"{it.get('name', 'Item')} (#{idx + 1})"[:100],
                value=f"inv:{idx}",
                description=f"Pakai item tipe {it.get('type', 'item')}"[:100],
                emoji=it.get("emoji") if isinstance(it.get("emoji"), str) and len(it.get("emoji")) <= 4 else None,
            ))
        for t in owned_titles[:5]:
            options.append(discord.SelectOption(
                label=f"Pasang Gelar: {t}"[:100],
                value=f"title:{t[:90]}",
                description="Tampilkan gelar ini di sertifikat /rank kamu",
                emoji="🏷️",
            ))

        super().__init__(placeholder="Pilih item dari tas untuk digunakan...", options=options[:25])

    async def callback(self, interaction: discord.Interaction):
        if str(interaction.user.id) != self.user_id:
            await interaction.response.send_message("❌ Tas ini bukan milikmu.", ephemeral=True)
            return

        val = self.values[0]
        level_data = load_json(LEVEL_FILE)
        bank_data = load_json(BANK_FILE)
        inventory_data = load_json(INVENTORY_FILE)
        all_configs = load_json(CONFIG_FILE)
        user_data = level_data.setdefault(self.guild_id, {}).setdefault(self.user_id, {})
        bank_user = bank_data.setdefault(self.user_id, {"balance": 0, "debt": 0})
        user_inv = inventory_data.setdefault(self.user_id, [])

        if val.startswith("title:"):
            chosen_title = val[len("title:"):]
            if chosen_title not in user_data.get("owned_titles", []):
                return await interaction.response.send_message("❌ Gelar tersebut belum kamu miliki.", ephemeral=True)
            user_data["custom_title"] = chosen_title
            save_json(LEVEL_FILE, level_data)
            mark_economy_dirty(interaction.client, level=True)
            result_msg = f"🏷️ Gelar kartu `/rank` kamu sekarang diganti menjadi **{chosen_title}**!"
        elif val.startswith("inv:"):
            try:
                idx = int(val.split(":", 1)[1])
            except ValueError:
                return await interaction.response.send_message("❌ Item tidak valid.", ephemeral=True)
            if idx < 0 or idx >= len(user_inv):
                return await interaction.response.send_message("❌ Item sudah tidak ada di tas.", ephemeral=True)

            chosen = user_inv[idx]
            itype = chosen.get("type")

            if itype == "exp_booster":
                mult = int(chosen.get("multiplier", 2) or 2)
                dur = int(chosen.get("duration_minutes", 45) or 45)
                user_data["booster"] = {
                    "exp_multiplier": mult,
                    "expires_at": (datetime.utcnow() + timedelta(minutes=dur)).isoformat(),
                }
                user_inv.pop(idx)
                result_msg = f"⚡ Booster **{chosen.get('name')}** aktif! EXP & RSWN chat/voice **x{mult}** selama **{dur} menit**."
            elif itype == "quest_reset":
                last_q = user_data.get("last_completed_quest")
                already_today = False
                if last_q:
                    try:
                        already_today = datetime.fromisoformat(last_q).date() == datetime.utcnow().date()
                    except Exception:
                        already_today = False
                if not already_today:
                    return await interaction.response.send_message("ℹ️ Kamu belum menyelesaikan quest hari ini, tiket belum terpakai.", ephemeral=True)
                user_data["last_completed_quest"] = None
                user_inv.pop(idx)
                result_msg = "🎟️ Tiket dipakai! Cooldown quest harian hari ini direset — silakan jalankan `/complete_quest` lagi."
            elif itype == "mystery_crate":
                user_inv.pop(idx)
                roll = random.random()
                if roll < 0.50:
                    rswn_win = random.randint(600, 2400)
                    bank_user["balance"] = bank_user.get("balance", 0) + rswn_win
                    result_msg = f"🎁 Mystery Box dibuka! Kamu mendapat **{rswn_win:,} 🪙 RSWN**!"
                elif roll < 0.85:
                    exp_win = random.randint(600, 2000)
                    user_data["exp"] = user_data.get("exp", 0) + exp_win
                    user_data["weekly_exp"] = user_data.get("weekly_exp", 0) + exp_win
                    guild_cfg = all_configs.get(self.guild_id, {})
                    new_lvl = calculate_new_level(user_data["exp"], guild_cfg.get("exp_per_level", 3500), guild_cfg.get("max_level", 0))
                    if new_lvl > user_data.get("level", 0):
                        user_data["level"] = new_lvl
                    result_msg = f"🎁 Mystery Box dibuka! Kamu mendapat **+{exp_win:,} EXP**!"
                else:
                    owned_unlocked = user_data.setdefault("unlocked_badges", [])
                    cand_ids = ["mystery", "starlight_gem", "royal_flame", "phantom_skull", "cyber_bot", "chill_peace", "event_star"]
                    cand_id = next((bid for bid in cand_ids if bid not in owned_unlocked), None)
                    if cand_id:
                        owned_unlocked.append(cand_id)
                        bonus_c = 500
                        bank_user["balance"] = bank_user.get("balance", 0) + bonus_c
                        b_name = get_badge_map().get(cand_id, {}).get("name", cand_id) if get_badge_map else cand_id
                        result_msg = f"🎁 JACKPOT! Kamu membuka Badge Langka **{b_name}** + **{bonus_c:,} RSWN**!"
                    else:
                        bonus_c = 1800
                        bank_user["balance"] = bank_user.get("balance", 0) + bonus_c
                        result_msg = f"🎁 Mystery Box dibuka! Kamu mendapat **{bonus_c:,} 🪙 RSWN**!"
            elif itype in ("protection_shield", "gacha_medicine_box"):
                user_inv.pop(idx)
                refund = 1000
                bank_user["balance"] = bank_user.get("balance", 0) + refund
                result_msg = f"♻️ Item lama `{chosen.get('name')}` berhasil ditukar menjadi kompensasi **{refund:,} RSWN**!"
            else:
                return await interaction.response.send_message(f"ℹ️ Item `{chosen.get('name')}` adalah koleksi pasif.", ephemeral=True)

            save_json(LEVEL_FILE, level_data)
            save_json(BANK_FILE, bank_data)
            save_json(INVENTORY_FILE, inventory_data)
            mark_economy_dirty(interaction.client, level=True, bank=True)
            sync_mongo_doc(interaction.client, "inventories", "global_inventories", inventory_data)
        else:
            return await interaction.response.send_message("❌ Pilihan tidak dikenal.", ephemeral=True)

        card, updated_items = _build_inventory_card(interaction.user, self.user_id, self.guild_id, guild=interaction.guild)
        updated_titles = load_json(LEVEL_FILE).get(self.guild_id, {}).get(self.user_id, {}).get("owned_titles", [])
        new_view = InventoryView(interaction.client, self.user_id, self.guild_id, updated_items, updated_titles, back_to_shop=self.back_to_shop, shop_data=self.shop_data)
        await _update_v2_reply(interaction, card, new_view)
        await interaction.followup.send(result_msg, ephemeral=True)


class InventoryView(OwnerGuardedView):
    def __init__(self, bot, user_id, guild_id, items, owned_titles, back_to_shop=False, shop_data=None):
        super().__init__(user_id, timeout=120)
        self.bot = bot
        self.guild_id = str(guild_id)
        self.back_to_shop = back_to_shop
        self.shop_data = shop_data or {}
        if items or owned_titles:
            self.add_item(UseItemDropdown(items, owned_titles, user_id, guild_id, back_to_shop=back_to_shop, shop_data=self.shop_data))
        self.add_item(OpenBadgesButton(self.shop_data, user_id, guild_id))
        if back_to_shop:
            self.add_item(BackToCategoryButton(self.shop_data, user_id, guild_id))


class BadgeCategoryFilterSelect(discord.ui.Select):
    def __init__(self, shop_data, user_id, guild_id, active_cat: str = "overview"):
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        cats = [
            ("overview", "📋 Ringkasan Semua Kategori"),
            ("exp", "⚡ EXP"),
            ("wealth", "💰 Kekayaan RSWN"),
            ("voice", "🎙️ Voice Chat"),
            ("chat", "💬 Chat Aktif"),
            ("streak", "🔥 Streak & Harian"),
            ("special", "👑 Spesial & Veteran"),
            ("shop", "🛍️ Koleksi Shop & Mystery"),
            ("event", "🎯 Event & Quest"),
        ]
        options = [
            discord.SelectOption(label=lbl, value=val, default=(val == active_cat))
            for val, lbl in cats
        ]
        super().__init__(placeholder="Filter kategori badge...", options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        chosen_cat = self.values[0]
        card, user_lvl = _build_badges_card(interaction.user, self.user_id, self.guild_id, guild=interaction.guild, cat_filter=chosen_cat)
        view = BadgeCollectionView(interaction.client, self.shop_data, self.user_id, self.guild_id, user_lvl, cat_filter=chosen_cat)
        await _update_v2_reply(interaction, card, view)


class BadgeEquipSelect(discord.ui.Select):
    def __init__(self, shop_data, user_id, guild_id, unlocked_ids: list, equipped_ids: list, cat_filter: str = "overview"):
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        self.cat_filter = cat_filter
        catalog_map = get_badge_map() if get_badge_map else {}
        equipped_set = set(equipped_ids or [])
        options = []
        for bid in unlocked_ids[:25]:
            entry = catalog_map.get(bid, {})
            options.append(discord.SelectOption(
                label=str(entry.get("name", bid))[:100],
                value=bid[:100],
                description=str(entry.get("requirement", ""))[:100],
                default=(bid in equipped_set),
            ))
        max_v = min(6, len(options))
        super().__init__(
            placeholder="Pilih hingga 6 badge untuk dipasang di kartu",
            min_values=1,
            max_values=max_v,
            options=options,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        picked = list(self.values)[:6]
        level_data = load_json(LEVEL_FILE)
        user_lvl = level_data.setdefault(self.guild_id, {}).setdefault(self.user_id, {"exp": 0, "level": 0, "badges": []})
        unlocked_set = set(user_lvl.get("unlocked_badges") or [])
        user_lvl["equipped_badges"] = [b for b in picked if b in unlocked_set][:6]
        save_json(LEVEL_FILE, level_data)
        mark_economy_dirty(interaction.client, level=True)

        card, refreshed_lvl = _build_badges_card(interaction.user, self.user_id, self.guild_id, guild=interaction.guild, cat_filter=self.cat_filter)
        view = BadgeCollectionView(interaction.client, self.shop_data, self.user_id, self.guild_id, refreshed_lvl, cat_filter=self.cat_filter)
        await _update_v2_reply(interaction, card, view)


class BadgeAutoModeButton(discord.ui.Button):
    def __init__(self, shop_data, user_id, guild_id, cat_filter: str = "overview"):
        super().__init__(label="🔄 Mode Otomatis (6 Terbaik)", style=discord.ButtonStyle.primary, row=2)
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        self.cat_filter = cat_filter

    async def callback(self, interaction: discord.Interaction):
        level_data = load_json(LEVEL_FILE)
        user_lvl = level_data.setdefault(self.guild_id, {}).setdefault(self.user_id, {"exp": 0, "level": 0, "badges": []})
        user_lvl.pop("equipped_badges", None)
        save_json(LEVEL_FILE, level_data)
        mark_economy_dirty(interaction.client, level=True)

        card, refreshed_lvl = _build_badges_card(interaction.user, self.user_id, self.guild_id, guild=interaction.guild, cat_filter=self.cat_filter)
        view = BadgeCollectionView(interaction.client, self.shop_data, self.user_id, self.guild_id, refreshed_lvl, cat_filter=self.cat_filter)
        await _update_v2_reply(interaction, card, view)


class BadgeCollectionView(OwnerGuardedView):
    def __init__(self, bot, shop_data, user_id, guild_id, user_lvl: dict, cat_filter: str = "overview"):
        super().__init__(user_id, timeout=120)
        self.bot = bot
        self.shop_data = shop_data
        self.guild_id = str(guild_id)
        self.cat_filter = cat_filter
        self.add_item(BadgeCategoryFilterSelect(shop_data, user_id, guild_id, active_cat=cat_filter))
        unlocked_ids = list((user_lvl or {}).get("unlocked_badges") or [])
        equipped_ids = list((user_lvl or {}).get("equipped_badges") or [])
        if unlocked_ids:
            self.add_item(BadgeEquipSelect(shop_data, user_id, guild_id, unlocked_ids, equipped_ids, cat_filter=cat_filter))
        self.add_item(BadgeAutoModeButton(shop_data, user_id, guild_id, cat_filter=cat_filter))
        self.add_item(OpenInventoryButton(shop_data, user_id, guild_id, row=2))
        self.add_item(BackToCategoryButton(shop_data, user_id, guild_id, row=2))


class OpenBadgesButton(discord.ui.Button):
    def __init__(self, shop_data, user_id, guild_id, row: int = 1):
        super().__init__(label="🏅 Koleksi & Pasang Badge", style=discord.ButtonStyle.primary, row=row)
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)

    async def callback(self, interaction: discord.Interaction):
        fresh_shop = load_json(SHOP_FILE)
        card, user_lvl = _build_badges_card(interaction.user, self.user_id, self.guild_id, guild=interaction.guild, cat_filter="overview")
        view = BadgeCollectionView(interaction.client, fresh_shop, self.user_id, self.guild_id, user_lvl, cat_filter="overview")
        await _update_v2_reply(interaction, card, view)


class OpenInventoryButton(discord.ui.Button):
    def __init__(self, shop_data, user_id, guild_id, row: int = 1):
        super().__init__(label="🎒 Tas Saya", style=discord.ButtonStyle.secondary, row=row)
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)

    async def callback(self, interaction: discord.Interaction):
        card, items = _build_inventory_card(interaction.user, self.user_id, self.guild_id, guild=interaction.guild)
        owned_titles = load_json(LEVEL_FILE).get(self.guild_id, {}).get(self.user_id, {}).get("owned_titles", [])
        view = InventoryView(interaction.client, self.user_id, self.guild_id, items, owned_titles, back_to_shop=True, shop_data=self.shop_data)
        await _update_v2_reply(interaction, card, view)


class BuyEXPButton(discord.ui.Button):
    def __init__(self, user_id, guild_id):
        super().__init__(label="Beli EXP Langsung!", style=discord.ButtonStyle.success, emoji="⚡")
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(EXPInputModal(self.user_id, self.guild_id))


class BuyEXPBoosterButton(discord.ui.Button):
    def __init__(self, shop_data, user_id, guild_id):
        super().__init__(label="Beli Item Booster EXP", style=discord.ButtonStyle.primary, emoji="🚀")
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)

    async def callback(self, interaction: discord.Interaction):
        fresh_shop = load_json(SHOP_FILE)
        exp_boosters = fresh_shop.get("exp", [])
        if not exp_boosters:
            await interaction.response.send_message("❌ Tidak ada item booster EXP yang tersedia.", ephemeral=True)
            return

        fields = []
        for item in exp_boosters:
            stock_str = "∞" if item.get("stock", "unlimited") == "unlimited" else str(item["stock"])
            fields.append({
                "name": f"{item.get('emoji', '⚡')} {item['name']} — {item['price']:,} RSWN | Stok: {stock_str}",
                "value": item.get("description", "-") or "-",
            })
        card = build_v2_card(
            title="🚀 Beli Item Booster EXP",
            description="Pilih item booster EXP di bawah untuk langsung diaktifkan.",
            fields=fields,
            color=0x3498DB,
        )
        view = OwnerGuardedView(self.user_id, timeout=90)
        view.add_item(PurchaseDropdown("exp", exp_boosters, self.user_id, self.guild_id))
        view.add_item(BackToEXPMenuButton(fresh_shop, self.user_id, self.guild_id))
        await _update_v2_reply(interaction, card, view)


class BackToEXPMenuButton(discord.ui.Button):
    def __init__(self, shop_data, user_id, guild_id):
        super().__init__(label="⬅️ Kembali ke Menu EXP", style=discord.ButtonStyle.secondary)
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)

    async def callback(self, interaction: discord.Interaction):
        fresh_shop = load_json(SHOP_FILE)
        card = _build_shop_category_card("exp", fresh_shop.get("exp", []), exp_shop_open=True)
        view = OwnerGuardedView(self.user_id, timeout=90)
        view.add_item(BuyEXPButton(self.user_id, self.guild_id))
        view.add_item(BuyEXPBoosterButton(self.shop_data, self.user_id, self.guild_id))
        view.add_item(BackToCategoryButton(self.shop_data, self.user_id, self.guild_id))
        await _update_v2_reply(interaction, card, view)


class ShopCategorySelect(discord.ui.Select):
    def __init__(self, shop_data, user_id, guild_id):
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)
        options = [
            discord.SelectOption(label="🎭 Badges", value="badges"),
            discord.SelectOption(label="⚡ EXP & Booster", value="exp"),
            discord.SelectOption(label="👑 Roles", value="roles"),
            discord.SelectOption(label="🎁 Item & Utility", value="special_items")
        ]
        super().__init__(placeholder="Pilih kategori item", options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        category = self.values[0]
        shop_status = load_json(SHOP_STATUS_FILE)
        fresh_shop = load_json(SHOP_FILE)
        exp_open = shop_status.get("exp_shop_open", True)

        if not exp_open and category == "exp":
            card = _build_shop_category_card("exp", [], exp_shop_open=False)
            view = OwnerGuardedView(self.user_id, timeout=90)
            view.add_item(BackToCategoryButton(fresh_shop, self.user_id, self.guild_id))
            await _update_v2_reply(interaction, card, view)
            return

        if category == "exp":
            card = _build_shop_category_card("exp", fresh_shop.get("exp", []), exp_shop_open=True)
            view = OwnerGuardedView(self.user_id, timeout=90)
            view.add_item(BuyEXPButton(self.user_id, self.guild_id))
            view.add_item(BuyEXPBoosterButton(fresh_shop, self.user_id, self.guild_id))
            view.add_item(BackToCategoryButton(fresh_shop, self.user_id, self.guild_id))
            await _update_v2_reply(interaction, card, view)
            return

        items = fresh_shop.get(category, [])
        card = _build_shop_category_card(category, items, exp_shop_open=exp_open)
        view = OwnerGuardedView(self.user_id, timeout=90)
        if items:
            view.add_item(PurchaseDropdown(category, items, self.user_id, self.guild_id))
        if category == "badges":
            view.add_item(OpenBadgesButton(fresh_shop, self.user_id, self.guild_id, row=1))
        view.add_item(BackToCategoryButton(fresh_shop, self.user_id, self.guild_id, row=1))
        await _update_v2_reply(interaction, card, view)


class BackToCategoryButton(discord.ui.Button):
    def __init__(self, shop_data, user_id, guild_id, row: int = 1):
        super().__init__(label="⬅️ Kembali ke Shop", style=discord.ButtonStyle.secondary, row=row)
        self.shop_data = shop_data
        self.user_id = str(user_id)
        self.guild_id = str(guild_id)

    async def callback(self, interaction: discord.Interaction):
        current_shop_data = load_json(SHOP_FILE)
        current_collage_url = load_json(COLLAGE_FILE).get("collage_url")
        card = _build_shop_home_card(
            current_shop_data,
            self.user_id,
            self.guild_id,
            current_collage_url,
            member=interaction.user,
            guild=interaction.guild,
        )
        view = ShopCategoryView(interaction.client, current_shop_data, self.user_id, self.guild_id)
        await _update_v2_reply(interaction, card, view)


class ShopCategoryView(OwnerGuardedView):
    def __init__(self, bot, shop_data, user_id, guild_id):
        super().__init__(user_id, timeout=120)
        self.bot = bot
        self.shop_data = shop_data
        self.guild_id = str(guild_id)
        self.add_item(ShopCategorySelect(shop_data, user_id, guild_id))
        self.add_item(OpenInventoryButton(shop_data, user_id, guild_id, row=1))
        self.add_item(OpenBadgesButton(shop_data, user_id, guild_id, row=1))

class CategoryDropdown(discord.ui.Select):
    def __init__(self, bot, categories):
        self.bot = bot
        options = [discord.SelectOption(label=cat) for cat in categories]
        super().__init__(placeholder="Pilih kategori...", options=options)

    async def callback(self, interaction: discord.Interaction):
        card = _build_manageitems_card(f"📦 Kategori dipilih: **{self.values[0]}**")
        await _update_v2_reply(interaction, card, ItemSelectionView(self.bot, self.values[0]))


class ItemDropdown(discord.ui.Select):
    def __init__(self, bot, category):
        self.bot = bot
        self.category = category
        data = load_json(SHOP_FILE)
        options = []
        for i, item in enumerate(data.get(category, [])):
            options.append(discord.SelectOption(
                label=item.get("name", f"Item {i}")[:100],
                value=str(i)
            ))
        if not options:
            options.append(discord.SelectOption(label="(Kosong)", value="-1"))
        super().__init__(placeholder="Pilih item...", options=options)

    async def callback(self, interaction: discord.Interaction):
        index = int(self.values[0])
        if index < 0:
            return await interaction.response.send_message("ℹ️ Kategori ini masih kosong.", ephemeral=True)
        card = _build_manageitems_card(f"🔧 Kelola item dari kategori **{self.category}**:")
        await _update_v2_reply(interaction, card, ItemActionView(self.bot, self.category, index))


class EditItemButton(discord.ui.Button):
    def __init__(self, bot, category, index):
        super().__init__(label="Edit", style=discord.ButtonStyle.primary)
        self.bot = bot
        self.category = category
        self.index = index

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(EditItemModal(self.bot, self.category, self.index))


class RestockItemButton(discord.ui.Button):
    def __init__(self, bot, category, index):
        super().__init__(label="Restock", style=discord.ButtonStyle.secondary)
        self.bot = bot
        self.category = category
        self.index = index

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(RestockModal(self.bot, self.category, self.index))


class DeleteItemButton(discord.ui.Button):
    def __init__(self, bot, category, index):
        super().__init__(label="Hapus", style=discord.ButtonStyle.danger)
        self.bot = bot
        self.category = category
        self.index = index

    async def callback(self, interaction: discord.Interaction):
        data = load_json(SHOP_FILE)
        items = data.get(self.category, [])
        if self.index < 0 or self.index >= len(items):
            return await interaction.response.send_message("❌ Item sudah dihapus.", ephemeral=True)
        item_name = items[self.index]["name"]
        items.pop(self.index)
        save_json(SHOP_FILE, data)
        sync_mongo_doc(self.bot, "shop_items", "global_shop_items", data)
        card = _build_manageitems_card(f"🗑️ Item **{item_name}** berhasil dihapus.")
        await _update_v2_reply(interaction, card, None)


class ItemActionView(AdminShopView):
    def __init__(self, bot, category, index):
        super().__init__(timeout=60)
        self.add_item(EditItemButton(bot, category, index))
        self.add_item(RestockItemButton(bot, category, index))
        self.add_item(DeleteItemButton(bot, category, index))


class ItemSelectionView(AdminShopView):
    def __init__(self, bot, category):
        super().__init__(timeout=60)
        self.bot = bot
        self.category = category
        self.add_item(ItemDropdown(bot, category))


class CategoryDropdownView(AdminShopView):
    def __init__(self, bot, categories):
        super().__init__(timeout=60)
        self.add_item(CategoryDropdown(bot, categories))

class EditItemModal(discord.ui.Modal, title="Edit Item"):
    def __init__(self, bot, category, index):
        super().__init__()
        self.bot = bot
        self.category = category
        self.index = index
        data = load_json(SHOP_FILE)
        existing = (data.get(category, []) or [{}])[index] if index < len(data.get(category, [])) else {}
        self.name = discord.ui.TextInput(label="Nama Baru", default=str(existing.get("name", ""))[:100], required=True)
        self.description = discord.ui.TextInput(label="Deskripsi Baru", default=str(existing.get("description", ""))[:400], required=True)
        self.emoji = discord.ui.TextInput(label="Emoji Baru", default=str(existing.get("emoji") or ""), required=False)
        self.price = discord.ui.TextInput(label="Harga Baru", default=str(existing.get("price", 0)), required=True)
        self.image_url = discord.ui.TextInput(label="Image URL", default=str(existing.get("image_url") or ""), required=False)
        self.add_item(self.name)
        self.add_item(self.description)
        self.add_item(self.emoji)
        self.add_item(self.price)
        self.add_item(self.image_url)

    async def on_submit(self, interaction: discord.Interaction):
        perms = getattr(interaction.user, "guild_permissions", None)
        if not (perms and perms.administrator):
            return await interaction.response.send_message("❌ Hanya Administrator.", ephemeral=True)
        try:
            new_price = int(self.price.value.strip())
            if new_price < 0:
                return await interaction.response.send_message("❌ Harga tidak boleh negatif.", ephemeral=True)
        except ValueError:
            return await interaction.response.send_message("❌ Harga harus berupa angka.", ephemeral=True)

        data = load_json(SHOP_FILE)
        item = data[self.category][self.index]
        item["name"] = self.name.value.strip()
        item["description"] = self.description.value.strip()
        item["emoji"] = self.emoji.value.strip() or None
        item["price"] = new_price
        item["image_url"] = self.image_url.value.strip() or None
        save_json(SHOP_FILE, data)
        sync_mongo_doc(self.bot, "shop_items", "global_shop_items", data)
        await interaction.response.send_message("✅ Item diperbarui & disinkronkan.", ephemeral=True)


class RestockModal(discord.ui.Modal, title="Restock Item"):
    def __init__(self, bot, category, index):
        super().__init__()
        self.bot = bot
        self.category = category
        self.index = index
        self.stock = discord.ui.TextInput(label="Stok Baru (angka atau unlimited)", placeholder="Contoh: 10 atau unlimited", required=True)
        self.add_item(self.stock)

    async def on_submit(self, interaction: discord.Interaction):
        perms = getattr(interaction.user, "guild_permissions", None)
        if not (perms and perms.administrator):
            return await interaction.response.send_message("❌ Hanya Administrator.", ephemeral=True)
        raw_s = self.stock.value.strip().lower()
        if raw_s == "unlimited":
            new_stock = "unlimited"
        else:
            try:
                new_stock = int(raw_s)
                if new_stock < 0:
                    return await interaction.response.send_message("❌ Stok tidak boleh negatif.", ephemeral=True)
            except ValueError:
                return await interaction.response.send_message("❌ Masukkan angka atau `unlimited`.", ephemeral=True)

        data = load_json(SHOP_FILE)
        item = data[self.category][self.index]
        item["stock"] = new_stock
        save_json(SHOP_FILE, data)
        sync_mongo_doc(self.bot, "shop_items", "global_shop_items", data)
        await interaction.response.send_message(f"📦 Stok diperbarui menjadi `{new_stock}`.", ephemeral=True)

class GiveawayModal(discord.ui.Modal, title="Buat Giveaway Baru"):
    def __init__(self, cog, ctx):
        super().__init__()
        self.cog = cog
        self.ctx = ctx
        self.prize_input = discord.ui.TextInput(
            label="Nama Hadiah",
            placeholder="Contoh: Discord Nitro 1 Bulan / Steam Wallet",
            max_length=200,
            required=True
        )
        self.duration_input = discord.ui.TextInput(
            label="Durasi (contoh: 10m, 1h, 2d)",
            placeholder="10m = 10 menit, 1h = 1 jam, 1d = 1 hari",
            default="10m",
            max_length=20,
            required=True
        )
        self.winners_input = discord.ui.TextInput(
            label="Jumlah Pemenang",
            placeholder="1",
            default="1",
            max_length=5,
            required=True
        )
        self.min_level_input = discord.ui.TextInput(
            label="Syarat Minimal Level (Opsional)",
            placeholder="0",
            default="0",
            max_length=5,
            required=False
        )
        self.add_item(self.prize_input)
        self.add_item(self.duration_input)
        self.add_item(self.winners_input)
        self.add_item(self.min_level_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prize = self.prize_input.value.strip()
        dur_str = self.duration_input.value.strip().lower()

        minutes = 10
        try:
            if dur_str.endswith("m"):
                minutes = int(dur_str[:-1])
            elif dur_str.endswith("h"):
                minutes = int(dur_str[:-1]) * 60
            elif dur_str.endswith("d"):
                minutes = int(dur_str[:-1]) * 1440
            else:
                minutes = int(dur_str)
        except ValueError:
            minutes = 10

        try:
            winners = int(self.winners_input.value.strip())
        except ValueError:
            winners = 1

        try:
            min_lvl = int(self.min_level_input.value.strip()) if self.min_level_input.value.strip() else 0
        except ValueError:
            min_lvl = 0

        await interaction.followup.send("✅ Giveaway sedang disiapkan...", ephemeral=True)
        await self.cog._launch_giveaway(
            self.ctx,
            hadiah=prize,
            durasi_menit=minutes,
            jumlah_pemenang=winners,
            min_level=min_lvl
        )


class GiveawayJoinView(discord.ui.View):
    def __init__(self, bot, message_id, min_level, min_messages, req_role_id):
        super().__init__(timeout=None)
        self.bot = bot
        self.message_id = message_id
        self.min_level = min_level
        self.min_messages = min_messages
        self.req_role_id = req_role_id
        self.participants = []

    @discord.ui.button(label="Ikut Giveaway 🎉 (0)", style=discord.ButtonStyle.success, custom_id="giveaway_join_btn")
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = str(interaction.user.id)
        guild_id = str(interaction.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        user_data = all_level_data.get(guild_id, {}).get(user_id, {})

        if user_data.get("level", 0) < self.min_level:
            return await interaction.response.send_message(f"❌ Level kamu belum cukup! Minimal level **{self.min_level}**.", ephemeral=True)

        if user_data.get("msg_count", 0) < self.min_messages:
            return await interaction.response.send_message(f"❌ Total pesan kamu belum cukup! Minimal **{self.min_messages}** pesan.", ephemeral=True)

        if self.req_role_id:
            role = interaction.guild.get_role(self.req_role_id)
            if role and role not in interaction.user.roles:
                return await interaction.response.send_message(f"❌ Kamu harus memiliki role {role.mention} untuk ikut.", ephemeral=True)

        if interaction.user.id in self.participants:
            return await interaction.response.send_message("ℹ️ Kamu sudah terdaftar di giveaway ini!", ephemeral=True)

        self.participants.append(interaction.user.id)
        try:
            g_data = all_level_data.setdefault(guild_id, {})
            u_entry = g_data.setdefault(user_id, {"exp": 0, "level": 0, "badges": []})
            u_entry["giveaway_entries"] = int(u_entry.get("giveaway_entries", 0) or 0) + 1
            sync_user_badges_in_memory(interaction.user, interaction.guild, u_entry, guild_data=g_data)
            save_json(LEVEL_FILE, all_level_data)
            mark_economy_dirty(self.bot, level=True)
        except Exception:
            pass
        button.label = f"Ikut Giveaway 🎉 ({len(self.participants)})"
        try:
            await interaction.response.edit_message(view=self)
            await interaction.followup.send("✅ Kamu berhasil terdaftar ke dalam undian giveaway! Semoga beruntung 🍀", ephemeral=True)
        except Exception:
            try:
                await interaction.response.send_message("✅ Kamu berhasil terdaftar ke dalam undian giveaway! Semoga beruntung 🍀", ephemeral=True)
            except Exception:
                pass
