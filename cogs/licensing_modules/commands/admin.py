from ..common import *
from ..engine import LicensingEngine
from ..views import *




class AdminLicenseCommandsMixin:
    @commands.command(name="manager", aliases=["managers", "pengelola"])
    @commands.guild_only()
    async def cmd_server_manager(self, ctx: commands.Context):
        if not ctx.guild:
            return
        is_owner_user = is_bot_owner(self.bot, ctx.author)
        if not (is_owner_user or ctx.author.guild_permissions.administrator):
            return await ctx.send("❌ Hanya Administrator server yang dapat membuka panel pengelola bot.", delete_after=10)

        view = ServerManagerView(self.bot, self.engine, ctx.guild)
        embed = view.build_manager_embed()
        await ctx.send(embed=embed, view=view)

    @commands.command(name="botguilds", aliases=["serverlist", "servers", "daftarserves"])
    async def cmd_bot_guilds(self, ctx: commands.Context):
        if not is_bot_owner(self.bot, ctx.author):
            return await ctx.send("❌ Perintah ini khusus untuk Developer / Owner Bot.", delete_after=5)

        view = BotGuildsView(self.bot, self.engine)
        embed = await view.build_embed()
        await ctx.send(embed=embed, view=view)

    @commands.command(name="leaveserver", aliases=["keluarserver", "forceleave"])
    async def cmd_leave_server(self, ctx: commands.Context, guild_id: int):
        if not is_bot_owner(self.bot, ctx.author):
            return await ctx.send("❌ Perintah ini khusus untuk Developer / Owner Bot.", delete_after=5)

        target_guild = self.bot.get_guild(guild_id)
        if not target_guild:
            return await ctx.send(f"❌ Bot tidak berada di server dengan ID `{guild_id}`.")

        confirm_view = ConfirmLeaveView(self.bot, target_guild)
        await ctx.send(
            f"⚠️ **Konfirmasi Force Leave:** Yakin ingin mengeluarkan bot dari **{target_guild.name}** (`{target_guild.id}`)?",
            view=confirm_view
        )

    @commands.group(name="whitelist", invoke_without_command=True)
    async def whitelist_group(self, ctx: commands.Context):
        if not is_bot_owner(self.bot, ctx.author):
            return
        await ctx.send("Format: `!whitelist add <server_id> [durasi_hari]` atau `!whitelist remove <server_id>` atau `!whitelist list`")

    @whitelist_group.command(name="add")
    async def wl_add(self, ctx: commands.Context, server_id: int, days: Optional[int] = None, *, notes: str = "Manual CLI"):
        if not is_bot_owner(self.bot, ctx.author):
            return
        await self.engine.whitelist_guild(server_id, days=days, notes=notes, tier="lifetime" if not days else "premium")
        await ctx.send(f"✅ Server `{server_id}` berhasil dimasukkan ke whitelist (Durasi: {days or 'Lifetime'}).")

    @whitelist_group.command(name="remove")
    async def wl_remove(self, ctx: commands.Context, server_id: int):
        if not is_bot_owner(self.bot, ctx.author):
            return
        await self.engine.remove_guild_license(server_id)
        await ctx.send(f"✅ Server `{server_id}` berhasil dihapus dari whitelist.")

    @whitelist_group.command(name="list")
    async def wl_list(self, ctx: commands.Context):
        if not is_bot_owner(self.bot, ctx.author):
            return
        total = len(self.engine.whitelisted_guilds)
        items = [f"• `{gid}`: Exp `{info.get('expires_at') or 'Lifetime'}`" for gid, info in list(self.engine.whitelisted_guilds.items())[:20]]
        await ctx.send(f"**Total Server Whitelist ({total}):**\n" + ("\n".join(items) if items else "Belum ada server."))

    @commands.group(name="pricing", invoke_without_command=True)
    async def pricing_group(self, ctx: commands.Context):
        if not is_bot_owner(self.bot, ctx.author):
            return
        await ctx.send("Format: `!pricing list` atau `!pricing set <id> <harga> [diskon]` atau `!pricing remove <id>`")

    @pricing_group.command(name="list")
    async def pr_list(self, ctx: commands.Context):
        if not is_bot_owner(self.bot, ctx.author):
            return
        lines = []
        for p in self.engine.pricing_plans:
            lines.append(f"• `{p.get('id')}`: **{p.get('name')}** — {format_rupiah(p.get('price_idr', 0))} (Diskon: {p.get('discount_percent', 0)}%)")
        await ctx.send("**Daftar Paket Harga Aktif:**\n" + ("\n".join(lines) if lines else "Tidak ada paket."))

    @pricing_group.command(name="set")
    async def pr_set(self, ctx: commands.Context, plan_id: str, price: int, discount: int = 0, *, name: str = "Paket Khusus"):
        if not is_bot_owner(self.bot, ctx.author):
            return
        plan = {
            "id": plan_id.lower().strip(),
            "type": "single",
            "name": name,
            "price_idr": price,
            "discount_percent": max(0, min(100, discount)),
            "description": f"Paket lisensi resmi {get_bot_display_name(self.bot)}.",
            "is_active": True
        }
        await self.engine.save_pricing_plan(plan)
        await ctx.send(f"✅ Paket `{plan_id}` berhasil disimpan.")

    @pricing_group.command(name="combo")
    async def pr_combo(self, ctx: commands.Context, combo_id: str, price: int, discount: int = 0, *, details: str = "Paket Kombo Hemat"):
        if not is_bot_owner(self.bot, ctx.author):
            return
        plan = {
            "id": combo_id.lower().strip(),
            "type": "combo",
            "name": f"Kombo: {combo_id.replace('_', ' ').title()}",
            "price_idr": price,
            "discount_percent": max(0, min(100, discount)),
            "description": details,
            "is_active": True
        }
        await self.engine.save_pricing_plan(plan)
        await ctx.send(f"✅ Paket kombo `{combo_id}` berhasil disimpan.")

    @pricing_group.command(name="remove")
    async def pr_remove(self, ctx: commands.Context, plan_id: str):
        if not is_bot_owner(self.bot, ctx.author):
            return
        await self.engine.remove_pricing_plan(plan_id.lower().strip())
        await ctx.send(f"✅ Paket `{plan_id}` berhasil dihapus.")
