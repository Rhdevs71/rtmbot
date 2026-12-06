from .common import *
from .views import *


class InsightCommunityMixin:
    @commands.hybrid_command(name="faq", description="Menampilkan FAQ dengan tombol.")
    async def faq_command(self, ctx: commands.Context):
        if ctx.message:
            try: await ctx.message.delete()
            except: pass
        if FAQ_CHANNEL_ID and ctx.guild and ctx.guild.get_channel(FAQ_CHANNEL_ID):
            if ctx.channel.id != FAQ_CHANNEL_ID:
                await ctx.send("Perintah ini hanya bisa digunakan di channel FAQ.", delete_after=5)
                return

        embed = discord.Embed(
            title="📚 FAQ - Njan Discord",
            description="Halo! Silakan pilih salah satu tombol di bawah untuk melihat informasi yang Anda butuhkan.",
            color=discord.Color.blue()
        )
        await ctx.send(embed=embed, view=FAQView(), delete_after=300)

    @commands.hybrid_command(name="getserverasset", description="Mengambil nama resmi, foto icon HD, dan banner server Discord.")
    @app_commands.describe(guild_id="ID Server target (opsional, default: server saat ini)")
    async def get_server_asset(self, ctx: commands.Context, guild_id: str = None):
        """Mengambil nama, icon HD, dan banner server untuk dokumentasi/web."""
        target_guild = ctx.guild
        if guild_id:
            try:
                gid = int(guild_id.strip())
                found = self.bot.get_guild(gid)
                if found:
                    target_guild = found
            except Exception:
                pass

        if not target_guild:
            await ctx.send("Server tidak ditemukan atau bot belum bergabung ke server tersebut.", ephemeral=True)
            return

        icon_url = target_guild.icon.replace(size=1024, format="png").url if target_guild.icon else None
        banner_url = target_guild.banner.replace(size=1024, format="png").url if target_guild.banner else None

        embed = discord.Embed(
            title=f"Aset Visual Resmi: {target_guild.name}",
            description=f"**ID Server:** `{target_guild.id}`\n**Total Member:** {getattr(target_guild, 'member_count', 'N/A'):,} Anggota",
            color=discord.Color.gold()
        )
        if icon_url:
            embed.set_thumbnail(url=icon_url)
            embed.add_field(name="Icon Resmi HD (1024px)", value=f"[Download Icon HD]({icon_url})", inline=True)
        if banner_url:
            embed.set_image(url=banner_url)
            embed.add_field(name="Banner Resmi HD (1024px)", value=f"[Download Banner HD]({banner_url})", inline=True)

        embed.set_footer(text=f"Disiapkan oleh {self.bot.user.display_name if self.bot.user else 'bot ini'} • {target_guild.name}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="getroleid", aliases=["idrole", "roleid"], description="Ambil dan salin ID role server via UI Dropdown tanpa perlu tag role.")
    async def get_role_id(self, ctx: commands.Context):
        if not ctx.guild:
            await ctx.send("Perintah ini hanya dapat digunakan di dalam server.", ephemeral=True)
            return

        embed = discord.Embed(
            title="🔍 Pemilih ID Role Server (Anti-Ping)",
            description="Pilih salah satu role pada menu dropdown di bawah untuk melihat dan menyalin ID-nya secara instan tanpa perlu melakukan tag/mention ke role tersebut.",
            color=discord.Color.blue()
        )
        embed.set_footer(text="Aman & Bersih • Salin ID role dengan sekali klik")
        await ctx.send(embed=embed, view=RoleIdView(), ephemeral=True)

    @commands.hybrid_command(name="help", aliases=["h", "bantuan"], description="Katalog lengkap seluruh perintah bot di website")
    async def help_command(self, ctx: commands.Context):
        engine = getattr(self.bot, "licensing_engine", None)

        if not is_bot_owner(self.bot, ctx.author):
            if engine and engine.paywall_enabled and ctx.guild:
                is_licensed, _ = await engine.check_guild_licensed(ctx.guild.id)
                if is_licensed:
                    perms = ctx.author.guild_permissions
                    if not (perms.manage_messages or perms.administrator):
                        mod_card = build_v2_card(
                            title="🔒 Akses Terbatas",
                            description=(
                                "Perintah `!help` hanya tersedia bagi anggota yang memiliki izin **Kelola Pesan** atau **Administrator** di server ini.\n\n"
                                "Server ini sudah berlisensi premium — namun akses katalog perintah dibatasi hanya untuk tim moderasi.\n\n"
                                "Hubungi admin server jika kamu merasa ini keliru."
                            ),
                            color=0xED4245,
                            footer=f"{self.bot.user.display_name if self.bot.user else 'Bot'} • Akses Moderasi Diperlukan",
                        )
                        if ctx.interaction:
                            await send_v2_interaction(self.bot, ctx.interaction, mod_card, ephemeral=True)
                        else:
                            await send_v2_message(self.bot, ctx.channel.id, [mod_card])
                        return
        bot_name = self.bot.user.display_name if self.bot.user else "Bot"
        title = f"📖 Panduan & Katalog Perintah {bot_name}"
        description = (
            "Seluruh dokumentasi dan panduan pemakaian **230 perintah aktif** kini dapat kamu akses langsung melalui situs web resmi kami:\n\n"
            "👉 **https://rtmbot.biz.id/commands**\n\n"
            "**Fitur Katalog Dokumentasi:**\n"
            "• **Pencarian Instan**: Cari nama perintah, alias, atau parameter secara cepat.\n"
            "• **Filter Lengkap**: Kategori Moderasi, Keuangan Kas Riil, Kamar Suara, Minigames, dll.\n"
            "• **Salin Syntax 1-Klik**: Salin format perintah langsung ke clipboard.\n"
            "• **Akses Ringan**: Nyaman dibuka melalui HP maupun PC."
        )
        buttons = [
            {
                "label": "Buka Katalog Perintah Web",
                "style": 5,
                "url": "https://rtmbot.biz.id/commands",
                "emoji": "📖"
            },
            {
                "label": "Website Resmi",
                "style": 5,
                "url": "https://rtmbot.biz.id",
                "emoji": "🌐"
            }
        ]
        view = HelpView()

        embed = discord.Embed(
            title=title,
            description=description,
            color=0x238636
        )
        embed.set_footer(text=f"{bot_name} • Dokumentasi & Direktori Perintah Resmi")

        card = build_v2_card(
            title=title,
            description=description,
            color=0x238636,
            buttons=buttons,
            footer=f"{bot_name} • Dokumentasi & Direktori Perintah Resmi"
        )

        if ctx.interaction:
            await send_v2_interaction(self.bot, ctx.interaction, card, ephemeral=False)
        else:
            resp = await send_v2_message(self.bot, ctx.channel.id, [card])
            if not resp or (isinstance(resp, dict) and "error_msg" in resp):
                await ctx.send(embed=embed, view=view)
