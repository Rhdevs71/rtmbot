from ..common import *
from ..engine import LicensingEngine
from ..views import *
from ..cards import build_license_reject_card




class PublicLicenseCommandsMixin:
    @commands.command(name="rtm", aliases=["premium", "lisensi", "subscribe"])
    async def cmd_rtm_hub(self, ctx: commands.Context):
        card, view = await build_license_reject_card(self.bot, ctx.author, ctx.guild, self.engine)
        resp = await send_v2_message(self.bot, ctx.channel.id, [card], view=view)
        if not resp or not isinstance(resp, dict) or "id" not in resp:
            embed = discord.Embed(
                title=f"💎 {get_bot_display_name(self.bot)} Premium",
                description=f"Status lisensi dan opsi langganan untuk {ctx.author.mention}.",
                color=0xE67E22
            )
            for f in card.get("components", [{}])[0].get("content", "").split("\n\n"):
                if f.strip():
                    embed.add_field(name="Info", value=f.strip(), inline=False)
            await ctx.send(embed=embed, view=view)

    @commands.command(name="monetize", aliases=["paywall", "licensepanel"])
    async def cmd_monetize_dashboard(self, ctx: commands.Context):
        if not is_bot_owner(self.bot, ctx.author):
            return await ctx.send("❌ Perintah ini khusus untuk Developer / Owner Bot.", delete_after=5)

        view = OwnerDashboardView(self.bot, self.engine)
        embed = view.build_dashboard_embed()
        await ctx.send(embed=embed, view=view)

    @commands.command(name="contactowner", aliases=["hubungiowner", "konfirmasi", "supportowner"])
    async def cmd_contact_shortcut(self, ctx: commands.Context, *, pesan: Optional[str] = None):
        if not pesan:
            view = PublicLicenseActionView(self.bot, self.engine, target_user_id=ctx.author.id, target_guild_id=ctx.guild.id if ctx.guild else None)
            return await ctx.send("Silakan gunakan tombol di bawah untuk membuka tiket konfirmasi pembayaran langsung ke Owner:", view=view)

        tid = await self.engine.save_support_ticket({
            "user_id": str(ctx.author.id),
            "guild_id": str(ctx.guild.id if ctx.guild else 0),
            "user_name": str(ctx.author),
            "guild_name": ctx.guild.name if ctx.guild else "Direct Message",
            "subject": "Pesan Tiket Cepat via Command",
            "sender_account": "-",
            "proof_and_notes": pesan.strip()
        })

        owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
        try:
            owner_obj = await self.bot.fetch_user(int(owner_env))
        except (ValueError, discord.HTTPException) as exc:
            return await ctx.send(
                f"⚠️ Tiket `{tid}` tersimpan, tetapi akun Owner tidak dapat dihubungi: {exc}",
                delete_after=20
            )
        if not owner_obj:
            return await ctx.send(
                f"⚠️ Tiket `{tid}` tersimpan, tetapi akun Owner tidak ditemukan.",
                delete_after=20
            )

        embed = discord.Embed(
            title=f"📩 Tiket Baru: {tid}",
            description=f"Pengguna {ctx.author.mention} (`{ctx.author.id}`) mengirim pesan:",
            color=0x3498DB
        )
        embed.add_field(name="🌐 Server Asal", value=f"{ctx.guild.name if ctx.guild else 'DM'} (`{ctx.guild.id if ctx.guild else 'DM'}`)", inline=True)
        embed.add_field(name="💬 Pesan", value=pesan[:1000], inline=False)
        view = OwnerTicketDMView(self.bot, self.engine, ticket_id=tid, customer_id=ctx.author.id, target_guild_id=ctx.guild.id if ctx.guild else 0)
        try:
            ticket_message = await owner_obj.send(embed=embed, view=view)
            self.bot.add_view(view, message_id=ticket_message.id)
        except discord.HTTPException as exc:
            return await ctx.send(
                f"⚠️ Tiket `{tid}` tersimpan, tetapi notifikasi DM gagal dikirim: {exc}",
                delete_after=20
            )

        await ctx.send(f"✅ Tiket Anda (`{tid}`) berhasil diteruskan langsung ke Owner bot. Mohon tunggu konfirmasi di DM.", delete_after=15)
