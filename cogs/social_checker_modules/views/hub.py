from ..common import *
from .youtube import YouTubeStudioView
from .threads import ThreadsStudioView
from .instagram import InstagramStudioView
from .tiktok import TikTokStudioView
from .clipper import ClipperStudioView, GlobalTargetsOverviewView, _is_clipper_owner


class MasterSocialHubView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Menu konfigurasi ini hanya dapat diakses oleh pemanggil.", ephemeral=True)
            return False
        return True

    def _get_platform_stats(self):
        targets = self.cog.config.get("targets", [])
        if self.guild:
            targets = [t for t in targets if t.get("target_guild_id") == self.guild.id or not t.get("target_guild_id")]

        stats = {
            "youtube": {"total": 0, "active": 0},
            "threads": {"total": 0, "active": 0},
            "instagram": {"total": 0, "active": 0},
            "tiktok": {"total": 0, "active": 0},
        }
        for t in targets:
            plat = t.get("platform", "").lower()
            if plat in stats:
                stats[plat]["total"] += 1
                if t.get("enabled", True):
                    stats[plat]["active"] += 1
        return stats

    def build_embed(self) -> discord.Embed:
        stats = self._get_platform_stats()
        interval = self.cog.config.get("check_interval", 60)
        cache_len = len(self.cog.cache.get("posted_ids", []))
        total_all = sum(s["total"] for s in stats.values())
        active_all = sum(s["active"] for s in stats.values())

        embed = discord.Embed(
            title="🌐 Master Social Hub - Pemantauan Media Sosial",
            description=(
                "Pusat kendali konfigurasi notifikasi media sosial server.\n"
                "Pilih platform di bawah untuk mengelola target, kanal, filter, dan format pesan.\n\n"
                f"**Ringkasan Status Sistem:**\n"
                f"• 🔴 **YouTube**: **{stats['youtube']['active']}/{stats['youtube']['total']}** channel aktif\n"
                f"• 🧵 **Threads**: **{stats['threads']['active']}/{stats['threads']['total']}** akun aktif\n"
                f"• 🟣 **Instagram**: **{stats['instagram']['active']}/{stats['instagram']['total']}** akun aktif\n"
                f"• ⚫ **TikTok**: **{stats['tiktok']['active']}/{stats['tiktok']['total']}** akun aktif\n\n"
                f"**Statistik Global:**\n"
                f"• 📡 Total Target: **{active_all}/{total_all}** aktif\n"
                f"• ⏱️ Interval Polling: **{interval} detik**\n"
                f"• 💾 Cache Terarsip: **{cache_len} konten**"
            ),
            color=0x2B2D31
        )
        embed.set_footer(text="Gunakan tombol di bawah untuk berpindah antar studio platform.")
        return embed

    def update_components(self):
        self.clear_items()

        btn_yt = discord.ui.Button(
            label="🔴 YouTube Studio",
            style=discord.ButtonStyle.danger,
            row=0
        )
        btn_yt.callback = self.btn_yt_callback
        self.add_item(btn_yt)

        btn_th = discord.ui.Button(
            label="🧵 Threads Studio",
            style=discord.ButtonStyle.secondary,
            row=0
        )
        btn_th.callback = self.btn_th_callback
        self.add_item(btn_th)

        btn_ig = discord.ui.Button(
            label="🟣 Instagram Studio",
            style=discord.ButtonStyle.primary,
            row=0
        )
        btn_ig.callback = self.btn_ig_callback
        self.add_item(btn_ig)

        btn_tt = discord.ui.Button(
            label="⚫ TikTok Studio",
            style=discord.ButtonStyle.secondary,
            row=0
        )
        btn_tt.callback = self.btn_tt_callback
        self.add_item(btn_tt)

        btn_check_all = discord.ui.Button(
            label="🔄 Cek Semua Sekarang",
            style=discord.ButtonStyle.success,
            row=1
        )
        btn_check_all.callback = self.btn_check_all_callback
        self.add_item(btn_check_all)

        btn_clearcache = discord.ui.Button(
            label="🧹 Reset Cache Global",
            style=discord.ButtonStyle.secondary,
            row=1
        )
        btn_clearcache.callback = self.btn_clearcache_callback
        self.add_item(btn_clearcache)

        btn_refresh = discord.ui.Button(
            label="♻️ Refresh Hub",
            style=discord.ButtonStyle.secondary,
            row=1
        )
        btn_refresh.callback = self.btn_refresh_callback
        self.add_item(btn_refresh)

        if _is_clipper_owner(self.cog, self.author):
            btn_global = discord.ui.Button(
                label="📊 Overview Global",
                style=discord.ButtonStyle.primary,
                row=2
            )
            btn_global.callback = self.btn_global_overview_callback
            self.add_item(btn_global)

        btn_clipper = discord.ui.Button(
            label="🎬 Clipper & Request",
            style=discord.ButtonStyle.secondary,
            row=2
        )
        btn_clipper.callback = self.btn_clipper_callback
        self.add_item(btn_clipper)

    async def btn_global_overview_callback(self, interaction: discord.Interaction):
        if not _is_clipper_owner(self.cog, interaction.user):
            return await interaction.response.send_message("Overview Global hanya dapat diakses oleh Owner Bot.", ephemeral=True)
        view = GlobalTargetsOverviewView(self.cog, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_clipper_callback(self, interaction: discord.Interaction):
        view = ClipperStudioView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_yt_callback(self, interaction: discord.Interaction):
        view = YouTubeStudioView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_th_callback(self, interaction: discord.Interaction):
        view = ThreadsStudioView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_ig_callback(self, interaction: discord.Interaction):
        view = InstagramStudioView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_tt_callback(self, interaction: discord.Interaction):
        view = TikTokStudioView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)

    async def btn_check_all_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        targets = [t for t in self.cog.config.get("targets", []) if t.get("enabled", True)]
        found_any = 0
        for t in targets:
            try:
                res = await self.cog._process_single_target(t)
                if isinstance(res, int):
                    found_any += res
            except Exception:
                pass
        self.update_components()
        await interaction.edit_original_response(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"Pengecekan serentak selesai. Ditemukan dan dikirim: {found_any} konten baru.", ephemeral=True)

    async def btn_clearcache_callback(self, interaction: discord.Interaction):
        total_cleared = len(self.cog.cache.get("posted_ids", []))
        self.cog.cache["posted_ids"] = []
        self.cog._save_cache()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"Cache global berhasil dikosongkan ({total_cleared} riwayat dibersihkan).", ephemeral=True)

    async def btn_refresh_callback(self, interaction: discord.Interaction):
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
