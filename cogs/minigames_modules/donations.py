from .common import *
from .views import *


class DonationsMixin:
    @commands.command(name="adddonasibtn")
    @commands.has_permissions(administrator=True)
    async def add_donation_button_cmd(self, ctx, label: str, url: str):
        if not url.startswith("http://") and not url.startswith("https://"):
            return await ctx.send("❌ URL tidak valid. Harus dimulai dengan `http://` atau `https://`.", ephemeral=True)
        data = load_json_from_root(self.DONATION_BUTTONS_FILE)
        new_button = {"label": label, "url": url}
        for btn in data:
            if btn["label"] == label or btn["url"] == url:
                return await ctx.send(f"❌ Tombol dengan label atau URL yang sama sudah ada: '{label}'.", ephemeral=True)
        data.append(new_button)
        save_json_to_root(data, self.DONATION_BUTTONS_FILE)
        await ctx.send(f"✅ Tombol donasi '{label}' berhasil ditambahkan!")

    @commands.command(name="listdonasibtn")
    @commands.has_permissions(administrator=True)
    async def list_donation_buttons_cmd(self, ctx):
        data = load_json_from_root(self.DONATION_BUTTONS_FILE)
        if not data:
            return await ctx.send("Tidak ada tombol donasi yang terdaftar.")
        fields = [{"name": f"Tombol #{i+1}", "value": f"Label: `{btn['label']}`\nURL: <{btn['url']}>"} for i, btn in enumerate(data)]
        card = build_v2_card(title="💸 Daftar Tombol Donasi", fields=fields, color=discord.Color.blue().value)
        await send_v2_message(self.bot, ctx.channel.id, [card])

    @commands.command(name="removedonasibtn")
    @commands.has_permissions(administrator=True)
    async def remove_donation_button_cmd(self, ctx, index: int):
        data = load_json_from_root(self.DONATION_BUTTONS_FILE)
        if not data or not (1 <= index <= len(data)):
            return await ctx.send(f"❌ Indeks tidak valid.", ephemeral=True)
        removed_button = data.pop(index - 1)
        save_json_to_root(data, self.DONATION_BUTTONS_FILE)
        await ctx.send(f"✅ Tombol donasi '{removed_button['label']}' berhasil dihapus.")
