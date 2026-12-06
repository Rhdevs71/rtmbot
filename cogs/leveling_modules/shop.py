from .common import *
from .views import *


class ShopMixin:
    @commands.command(name="manageitems", help="Buka panel admin untuk edit dan hapus item di toko")
    @commands.has_permissions(administrator=True)
    async def manageitems(self, ctx: commands.Context):
        with open(SHOP_FILE, 'r') as f:
            data = json.load(f)

        if not data:
            return await ctx.send("📭 Tidak ada item di shop.", ephemeral=True)

        view = CategoryDropdownView(self.bot, list(data.keys()))
        await ctx.send("📂 Pilih kategori item yang ingin kamu kelola:", view=view, ephemeral=True)

    @commands.hybrid_command(name="shop", description="Buka antarmuka toko interaktif untuk membeli item")
    async def shop(self, ctx: commands.Context):
        status = load_json(SHOP_STATUS_FILE)
        if not status.get("is_open", True):
            return await ctx.send("⚠️ Toko sedang *ditutup*.", ephemeral=True)

        self.shop_data = load_json(SHOP_FILE)
        self.collage_url = load_json(COLLAGE_FILE).get("collage_url")

        embed = discord.Embed(
            title="💎 reSwan Shop",
            color=discord.Color.blurple()
        )

        if self.collage_url:
            embed.set_image(url=self.collage_url)

        view = ShopCategoryView(self.bot, self.shop_data, ctx.author.id, ctx.guild.id)
        await ctx.send(embed=embed, view=view)

    @commands.command(name="toggleshop", help="Buka atau tutup akses ke shop utama")
    @commands.has_permissions(administrator=True)
    async def toggle_shop(self, ctx: commands.Context):
        status = load_json(SHOP_STATUS_FILE)
        status["is_open"] = not status.get("is_open", True)
        save_json(SHOP_STATUS_FILE, status)
        state = "🟢 TERBUKA" if status["is_open"] else "🔴 TERTUTUP"
        await ctx.send(f"Toko sekarang telah diatur ke: **{state}**", ephemeral=True)

    @commands.command(name="toggleexpshop", help="Buka atau tutup akses user untuk membeli EXP")
    @commands.has_permissions(administrator=True)
    async def toggle_exp_shop(self, ctx: commands.Context):
        status = load_json(SHOP_STATUS_FILE)
        status["exp_shop_open"] = not status.get("exp_shop_open", True)
        save_json(SHOP_STATUS_FILE, status)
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
            if not extra_1:
                return await ctx.send("⚠️ Argumen extra_1 harus diisi dengan ID Role.", ephemeral=True)
            item["role_id"] = int(extra_1)
            item["emoji"] = emoji_or_type or "👑"
        elif category_lower == "badges":
            item["emoji"] = emoji_or_type or "🎭"
            if extra_1:
                item["image_url"] = extra_1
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
                return await ctx.send("⚠️ Masukkan emoji_or_type sebagai tipe item.", ephemeral=True)
            item["type"] = emoji_or_type
            if emoji_or_type == "protection_shield":
                item["emoji"] = "🛡️"
            elif emoji_or_type == "gacha_medicine_box":
                item["emoji"] = "💊"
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
        await ctx.send(f"✅ Item baru di kategori **{category_lower}**: **{name}**")

    @commands.command(name="addcollage", help="Ubah gambar banner kolase pada shop")
    @commands.has_permissions(administrator=True)
    async def add_collage(self, ctx: commands.Context, url: str):
        if not url.startswith("http://") and not url.startswith("https://"):
            return await ctx.send("❌ URL gambar tidak valid.", ephemeral=True)

        save_json(COLLAGE_FILE, {"collage_url": url})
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
            await ctx.send(f"✅ Item **{name}** berhasil dihapus.", ephemeral=True)
        else:
            await ctx.send(f"❌ Item **{name}** tidak ditemukan.", ephemeral=True)
