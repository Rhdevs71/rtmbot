from .common import *
from .views import *
from .views import (
    _build_inventory_card,
    _build_manageitems_card,
    _build_shop_home_card,
)


class ShopMixin:
    @commands.command(name="manageitems", help="Buka panel admin untuk edit dan hapus item di toko")
    @commands.has_permissions(administrator=True)
    async def manageitems(self, ctx: commands.Context):
        data = load_json(SHOP_FILE)
        if not data:
            card = build_v2_card(title="📂 Kelola Item Toko", description="📭 Tidak ada item di shop.", color=0x95A5A6)
            return await send_v2_context(self.bot, ctx, card, ephemeral=True)

        card = _build_manageitems_card("Pilih kategori item yang ingin kamu kelola:")
        view = CategoryDropdownView(self.bot, list(data.keys()))
        await send_v2_context(self.bot, ctx, card, view=view, ephemeral=True)

    @commands.hybrid_command(name="shop", description="Buka antarmuka toko interaktif untuk membeli item")
    async def shop(self, ctx: commands.Context):
        status = load_json(SHOP_STATUS_FILE)
        if not status.get("is_open", True):
            card = build_v2_card(title="🛍️ Toko Ditutup", description="⚠️ Toko sedang *ditutup* sementara oleh admin.", color=0xE74C3C)
            return await send_v2_context(self.bot, ctx, card, ephemeral=True)

        self.shop_data = load_json(SHOP_FILE)
        self.collage_url = load_json(COLLAGE_FILE).get("collage_url")

        card = _build_shop_home_card(
            self.shop_data,
            str(ctx.author.id),
            str(ctx.guild.id),
            self.collage_url,
            member=ctx.author,
            guild=ctx.guild,
        )
        view = ShopCategoryView(self.bot, self.shop_data, ctx.author.id, ctx.guild.id)
        await send_v2_context(self.bot, ctx, card, view=view, ephemeral=False)

    @commands.command(name="tas", aliases=["inv", "inventory", "bag"], help="Buka tas inventaris untuk memakai item yang sudah dibeli")
    async def tas(self, ctx: commands.Context):
        uid = str(ctx.author.id)
        gid = str(ctx.guild.id)
        card, items = _build_inventory_card(ctx.author, uid, gid, guild=ctx.guild)
        owned_titles = load_json(LEVEL_FILE).get(gid, {}).get(uid, {}).get("owned_titles", [])
        view = InventoryView(self.bot, uid, gid, items, owned_titles, back_to_shop=False)
        await send_v2_context(self.bot, ctx, card, view=view, ephemeral=False)

    @commands.command(name="toggleshop", help="Buka atau tutup akses ke shop utama")
    @commands.has_permissions(administrator=True)
    async def toggle_shop(self, ctx: commands.Context):
        status = load_json(SHOP_STATUS_FILE)
        status["is_open"] = not status.get("is_open", True)
        save_json(SHOP_STATUS_FILE, status)
        sync_mongo_doc(self.bot, "shop_status", "global_shop_status", status)
        state = "🟢 TERBUKA" if status["is_open"] else "🔴 TERTUTUP"
        await ctx.send(f"Toko sekarang telah diatur ke: **{state}**", ephemeral=True)

    @commands.command(name="toggleexpshop", help="Buka atau tutup akses user untuk membeli EXP")
    @commands.has_permissions(administrator=True)
    async def toggle_exp_shop(self, ctx: commands.Context):
        status = load_json(SHOP_STATUS_FILE)
        status["exp_shop_open"] = not status.get("exp_shop_open", True)
        save_json(SHOP_STATUS_FILE, status)
        sync_mongo_doc(self.bot, "shop_status", "global_shop_status", status)
        state = "🟢 TERBUKA" if status["exp_shop_open"] else "🔴 TERTUTUP"
        await ctx.send(f"Toko pembelian EXP sekarang telah diatur ke: **{state}**", ephemeral=True)

    @commands.command(name="additem", help="Tambahkan item baru ke toko")
    @commands.has_permissions(administrator=True)
    async def add_item(self, ctx: commands.Context, category: str, name: str, price: int, description: str, emoji_or_type: str = None, stock: str = "unlimited", extra_1: str = None, extra_2: str = None):
        shop_data = load_json(SHOP_FILE)
        valid_categories = ["badges", "exp", "roles", "special_items"]
        category_lower = category.lower()

        if category_lower not in valid_categories:
            await ctx.send(f"⚠️ Kategori tidak valid. Gunakan: `{', '.join(valid_categories)}`.", ephemeral=True)
            return

        if category_lower not in shop_data:
            shop_data[category_lower] = []

        item = {
            "name": name,
            "price": price,
            "description": description,
            "stock": int(stock) if stock.lower() != "unlimited" else "unlimited"
        }

        if category_lower == "roles":
            if not extra_1 or not extra_1.isdigit():
                return await ctx.send("⚠️ Argumen extra_1 harus diisi dengan ID Role angka.", ephemeral=True)
            item["role_id"] = int(extra_1)
            item["emoji"] = emoji_or_type or "👑"
            if extra_2 and extra_2.isdigit() and int(extra_2) > 0:
                item["duration_days"] = int(extra_2)
        elif category_lower == "badges":
            item["emoji"] = emoji_or_type or "🎭"
            if extra_1 and get_badge_map and extra_1.strip() in get_badge_map():
                item["badge_id"] = extra_1.strip()
            else:
                if extra_1:
                    item["image_url"] = extra_1
                if badge_id_from_shop_item:
                    mapped_id = badge_id_from_shop_item(item)
                    if mapped_id:
                        item["badge_id"] = mapped_id
        elif category_lower == "exp":
            if not extra_1 or not extra_2:
                return await ctx.send("⚠️ extra_1 (Multiplier) dan extra_2 (Durasi) harus diisi.", ephemeral=True)
            try:
                item["multiplier"] = int(extra_1)
                item["duration_minutes"] = int(extra_2)
            except ValueError:
                return await ctx.send("⚠️ Multiplier dan durasi harus berupa angka.", ephemeral=True)
            item["type"] = "exp_booster"
            item["emoji"] = emoji_or_type or "🚀"
        elif category_lower == "special_items":
            if not emoji_or_type:
                return await ctx.send("⚠️ Masukkan jenis item: `mystery_crate`, `quest_reset`, `exp_booster`, atau `custom_title`.", ephemeral=True)
            item["type"] = emoji_or_type
            if emoji_or_type == "mystery_crate":
                item["emoji"] = "🎁"
            elif emoji_or_type == "quest_reset":
                item["emoji"] = "🎟️"
            elif emoji_or_type == "exp_booster":
                item["emoji"] = "⚡"
                item["multiplier"] = int(extra_1) if extra_1 and extra_1.isdigit() else 2
                item["duration_minutes"] = int(extra_2) if extra_2 and extra_2.isdigit() else 45
            elif emoji_or_type == "custom_title":
                item["emoji"] = "🏷️"
                item["title_value"] = extra_1 or name
            else:
                item["emoji"] = "📦"

        item_exists = False
        for i, existing_item in enumerate(shop_data.get(category_lower, [])):
            if existing_item['name'] == name:
                shop_data[category_lower][i] = item
                item_exists = True
                break

        if not item_exists:
            shop_data[category_lower].append(item)

        save_json(SHOP_FILE, shop_data)
        sync_mongo_doc(self.bot, "shop_items", "global_shop_items", shop_data)
        await ctx.send(f"✅ Item baru di kategori **{category_lower}**: **{name}**")

    @commands.command(name="addcollage", help="Ubah gambar banner kolase pada shop")
    @commands.has_permissions(administrator=True)
    async def add_collage(self, ctx: commands.Context, url: str):
        if not url.startswith("http://") and not url.startswith("https://"):
            return await ctx.send("❌ URL gambar tidak valid.", ephemeral=True)

        collage_data = {"collage_url": url}
        save_json(COLLAGE_FILE, collage_data)
        sync_mongo_doc(self.bot, "shop_collage", "global_shop_collage", collage_data)
        self.collage_url = url
        await ctx.send("✅ Gambar kolase berhasil diperbarui.", ephemeral=True)

    @commands.command(name="removeitem", help="Hapus item tertentu dari shop secara instan")
    @commands.has_permissions(administrator=True)
    async def remove_item(self, ctx: commands.Context, category: str, name: str):
        shop_data = load_json(SHOP_FILE)
        category_lower = category.lower()

        if category_lower not in shop_data:
            return await ctx.send(f"❌ Kategori **{category}** tidak ditemukan.", ephemeral=True)

        original_len = len(shop_data[category_lower])
        shop_data[category_lower] = [item for item in shop_data[category_lower] if item['name'].lower() != name.lower()]

        if len(shop_data[category_lower]) < original_len:
            save_json(SHOP_FILE, shop_data)
            sync_mongo_doc(self.bot, "shop_items", "global_shop_items", shop_data)
            await ctx.send(f"✅ Item **{name}** berhasil dihapus.", ephemeral=True)
        else:
            await ctx.send(f"❌ Item **{name}** tidak ditemukan.", ephemeral=True)
