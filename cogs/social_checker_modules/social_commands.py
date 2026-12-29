import time
from typing import Union
from .common import *
from .views import *


class SocialCheckerCommandsMixin:
    @commands.hybrid_command(name="social", aliases=["sosmed", "socialhub", "socialstudio"], description="Buka Master Social Hub dan dashboard konfigurasi media sosial")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def social_studio(self, ctx: commands.Context, target: Optional[str] = None):
        found = None
        if target:
            clean = target.lstrip("@").strip().lower()
            for t in self.config.get("targets", []):
                if clean in (t.get("identifier", "").lower(), t.get("display_name", "").lower(), t.get("id")):
                    found = t
                    break
            if not found:
                return await ctx.send(f"Target `{target}` tidak ditemukan.", ephemeral=True)

        if found:
            plat = found.get("platform")
            if plat == "instagram":
                view = InstagramStudioView(self, ctx.guild, ctx.author, initial_target=found)
            elif plat == "tiktok":
                view = TikTokStudioView(self, ctx.guild, ctx.author, initial_target=found)
            elif plat == "threads":
                view = ThreadsStudioView(self, ctx.guild, ctx.author, initial_target=found)
            else:
                view = YouTubeStudioView(self, ctx.guild, ctx.author, initial_target=found)
            return await ctx.send(embed=view.build_embed(), view=view, ephemeral=True)

        hub_view = MasterSocialHubView(self, ctx.guild, ctx.author)
        await ctx.send(embed=hub_view.build_embed(), view=hub_view, ephemeral=True)

    @commands.command(name="socialadd", aliases=["addsocial", "tambahsocial"])
    @commands.is_owner()
    async def social_add(self, ctx: commands.Context, platform: Literal["youtube", "tiktok", "instagram", "threads"], target: str, kanal: Optional[discord.TextChannel] = None):
        channel_to_use = kanal or ctx.channel
        plat = platform.lower()
        if plat == "youtube":
            return await self.yt_add(ctx, target, channel_to_use)
        elif plat == "tiktok":
            return await self.tt_add(ctx, target, channel_to_use)
        elif plat == "instagram":
            return await self.ig_add(ctx, target, channel_to_use)
        elif plat == "threads":
            return await self.threads_add(ctx, target, channel_to_use)

    @commands.command(name="socialremove", aliases=["rmsocial", "hapussocial"])
    @commands.is_owner()
    async def social_remove(self, ctx: commands.Context, target: str):
        clean_user = await async_resolve_tiktok_username(target)
        clean_ig = await async_resolve_instagram_username(target)
        clean_th = self._normalize_threads_username(target) if hasattr(self, "_normalize_threads_username") else target.lstrip("@").strip()
        raw_clean = target.lstrip("@").strip().lower()
        before_count = len(self.config["targets"])
        self.config["targets"] = [
            t for t in self.config["targets"]
            if not (
                clean_user.lower() in (t.get("identifier", "").lower(), t.get("display_name", "").lower(), t.get("id"))
                or clean_ig.lower() in (t.get("identifier", "").lower(), t.get("display_name", "").lower(), t.get("id"))
                or clean_th.lower() in (t.get("identifier", "").lower(), t.get("display_name", "").lower(), t.get("id"))
                or raw_clean in (t.get("identifier", "").lower(), t.get("display_name", "").lower(), t.get("id"))
            )
        ]
        if len(self.config["targets"]) < before_count:
            self._save_config()
            return await ctx.send(f"Target `{target}` berhasil dihapus dari pemantauan.", ephemeral=True)
        await ctx.send(f"Target `{target}` tidak ditemukan.", ephemeral=True)

    @commands.command(name="sociallist", aliases=["listsocial"])
    @commands.is_owner()
    async def social_list(self, ctx: commands.Context):
        targets = self.config.get("targets", [])
        if not targets:
            return await ctx.send("Belum ada target yang dipantau.", ephemeral=True)

        lines = ["**Daftar Pemantauan Media Sosial:**"]
        for idx, t in enumerate(targets, 1):
            plat = t.get("platform", "").capitalize()
            status = "AKTIF" if t.get("enabled", True) else "NONAKTIF"
            ch = f"<#{t['target_channel_id']}>"
            lines.append(f"{idx}. `[{plat}]` **{t['display_name']}** - {ch} [{status}]")
        await ctx.send("\n".join(lines), ephemeral=True)

    @commands.command(name="socialtest", aliases=["testsocial"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def social_test(self, ctx: commands.Context, url: str, kanal: Optional[discord.TextChannel] = None):
        target_ch = kanal or ctx.channel
        clean_url = url.strip()
        if "tiktok.com" in clean_url:
            return await self.tt_test(ctx, clean_url, target_ch)
        elif "threads.net" in clean_url:
            return await self.threads_test(ctx, clean_url, target_ch)
        elif "instagram.com" in clean_url:
            return await self.ig_test(ctx, clean_url, target_ch)
        else:
            return await self.yt_test(ctx, clean_url, target_ch)

    @commands.command(name="socialcheck", aliases=["checksocial"])
    @commands.is_owner()
    async def social_check(self, ctx: commands.Context):
        return await self.checker_check(ctx)

    @commands.group(name="checker")
    @commands.is_owner()
    async def checker_group(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await ctx.send("Gunakan `!checker list`, `!checker check`, `!checker interval`, `!checker cache`, `!checker resetcache`.", ephemeral=True)

    @checker_group.command(name="list")
    @commands.is_owner()
    async def checker_list(self, ctx: commands.Context):
        targets = self.config.get("targets", [])
        if not targets:
            return await ctx.send("Belum ada target yang dipantau di SocialChecker.", ephemeral=True)

        lines = ["**Daftar Seluruh Target SocialChecker:**"]
        for idx, t in enumerate(targets, 1):
            plat = t.get("platform", "").upper()
            status = "AKTIF" if t.get("enabled", True) else "NONAKTIF"
            ch = f"<#{t['target_channel_id']}>"
            lines.append(f"{idx}. `[{plat}]` **{t['display_name']}** - {ch} [{status}] Mode: `{t.get('message_mode', 'ai')}`")
        await ctx.send("\n".join(lines), ephemeral=True)

    @checker_group.command(name="check", description="Cek pembaruan semua target secara serentak")
    @commands.is_owner()
    async def checker_check(self, ctx: commands.Context):
        await ctx.defer(ephemeral=True)
        targets = [t for t in self.config["targets"] if t.get("enabled", True)]
        found_any = 0
        for t in targets:
            try:
                res = await self._process_single_target(t)
                if isinstance(res, int):
                    found_any += res
            except Exception as e:
                print(f"[SocialChecker] Error checking target {t.get('identifier')}: {e}")
        await ctx.send(f"Pengecekan serentak selesai. Ditemukan dan dikirim: {found_any} konten baru.", ephemeral=True)

    @checker_group.command(name="interval", description="Ubah interval polling checker dalam detik")
    @commands.is_owner()
    async def checker_interval(self, ctx: commands.Context, seconds: int):
        if seconds < 10:
            return await ctx.send("Interval minimum adalah 10 detik.", ephemeral=True)
        self.config["check_interval"] = seconds
        self._save_config()
        self.checker_loop.change_interval(seconds=seconds)
        await ctx.send(f"Interval polling berhasil diubah ke {seconds} detik.", ephemeral=True)

    @checker_group.command(name="cache", description="Lihat jumlah ID tersimpan di cache")
    @commands.is_owner()
    async def checker_cache(self, ctx: commands.Context):
        count = len(self.cache.get("posted_ids", []))
        await ctx.send(f"Jumlah riwayat ID konten di cache: **{count}** item.", ephemeral=True)

    @checker_group.command(name="resetcache", description="Reset cache ID yang sudah diposting")
    @commands.is_owner()
    async def checker_resetcache(self, ctx: commands.Context):
        reset_ts = time.time()
        self.cache["posted_ids"] = []
        self.cache["active_premieres"] = {}
        self.cache["premiere_announced_ids"] = []
        self.cache["tiktok_live_history"] = {}
        self.cache["cache_reset_at"] = reset_ts
        self.live_states.clear()
        if hasattr(self, "_live_offline_misses"):
            self._live_offline_misses.clear()
        self.ig_story_states.clear()
        self._save_cache()

        notif_cog = self.bot.get_cog("Content Radar & Feed") or self.bot.get_cog("ContentRadar")
        if notif_cog and hasattr(notif_cog, "config"):
            notif_cog.config["recent_video_ids"] = []
            notif_cog.config["cache_reset_at"] = reset_ts
            if hasattr(notif_cog, "save_config"):
                notif_cog.save_config()

        await ctx.send("✅ Cache riwayat ID (SocialChecker & Content Radar) berhasil dikosongkan total.", ephemeral=True)

    @commands.command(name="clipperstudio", aliases=["clippersetup"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def clipper_studio(self, ctx: commands.Context):
        if not ctx.guild:
            return await ctx.send("Perintah ini hanya dapat digunakan di dalam server.")
        view = ClipperStudioView(self, ctx.guild, ctx.author)
        await ctx.send(embed=view.build_embed(), view=view)

    @commands.command(name="clipperpanel", aliases=["sendclipperpanel"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def clipper_panel(self, ctx: commands.Context, target: Optional[Union[discord.TextChannel, str]] = None):
        if not ctx.guild:
            return await ctx.send("Perintah ini hanya dapat digunakan di dalam server.")
        if isinstance(target, str) and target.strip().lower() in ("edit", "update", "refresh"):
            ok = await refresh_clipper_panel_message(self, ctx.guild)
            if ok:
                cfg = get_clipper_guild_config(self, ctx.guild.id)
                return await ctx.send(f"✅ Panel Request TikTok Clipper di <#{cfg.get('panel_channel_id')}> berhasil diperbarui.")
            return await ctx.send("⚠️ Belum ada panel terpasang atau pesan panel sebelumnya sudah terhapus. Jalankan `!clipperpanel #channel` untuk mengirim panel baru.")

        target_ch = target if isinstance(target, discord.TextChannel) else ctx.channel
        cfg = get_clipper_guild_config(self, ctx.guild.id)
        card = build_clipper_panel_v2_card(ctx.guild, cfg)
        res = await send_v2_message(self.bot, target_ch.id, [card], allowed_mentions={"parse": []})
        if isinstance(res, dict) and "error_msg" in res:
            return await ctx.send(f"❌ Gagal mengirim Panel Request Clipper: {res['error_msg']}")
        cfg["panel_channel_id"] = target_ch.id
        if isinstance(res, dict) and res.get("id"):
            cfg["panel_message_id"] = int(res["id"])
        self._save_config()
        if target_ch.id != ctx.channel.id:
            await ctx.send(f"✅ Panel Request TikTok Clipper berhasil dipasang di {target_ch.mention}.")

    @commands.command(name="clipperchannel", aliases=["setclipperchannel"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def clipper_channel(self, ctx: commands.Context, kanal: discord.TextChannel):
        if not ctx.guild:
            return await ctx.send("Perintah ini hanya dapat digunakan di dalam server.")
        cfg = get_clipper_guild_config(self, ctx.guild.id)
        cfg["notif_channel_id"] = kanal.id
        self._save_config()
        await sync_clipper_guild_targets(self, ctx.guild.id, sync_channel=True, sync_style=False)
        await refresh_clipper_panel_message(self, ctx.guild)
        await ctx.send(
            f"✅ Channel notifikasi TikTok Clipper ditetapkan ke {kanal.mention}. "
            "Target Clipper aktif & panel telah diperbarui otomatis."
        )

    @commands.command(name="clipperlink", aliases=["linkclipper", "pairtiktok"])
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def clipper_link(self, ctx: commands.Context, tiktok_user: str, member: Optional[Union[discord.Member, str]] = None):
        if not ctx.guild:
            return await ctx.send("Perintah ini hanya dapat digunakan di dalam server.")
        clean_tt = await async_resolve_tiktok_username(tiktok_user)
        if not clean_tt:
            clean_tt = tiktok_user.strip().lstrip("@")
        matched_target = None
        for t in self.config.get("targets", []):
            if str(t.get("platform", "")).lower() != "tiktok":
                continue
            if t.get("target_guild_id") and int(t.get("target_guild_id")) != int(ctx.guild.id):
                continue
            if str(t.get("identifier", "")).strip().lstrip("@").lower() == clean_tt.lower():
                matched_target = t
                break
        if not matched_target:
            return await ctx.send(f"❌ Akun TikTok `@{clean_tt}` tidak ditemukan dalam daftar pemantauan server ini.")
        if isinstance(member, str) and member.strip().lower() in ("clear", "hapus", "unlink"):
            matched_target.pop("owner_discord_id", None)
            matched_target.pop("owner_discord_name", None)
            matched_target.pop("clipper_user_id", None)
            self._save_config()
            return await ctx.send(f"✅ Tautan pemilik Discord untuk TikTok `@{clean_tt}` telah dilepas.")
        if not isinstance(member, discord.Member):
            return await ctx.send("Format: `!clipperlink <username_tiktok> @member` (atau `clear` untuk melepas tautan).")
        matched_target["owner_discord_id"] = member.id
        matched_target["owner_discord_name"] = member.display_name
        self._save_config()
        await ctx.send(
            f"✅ Akun TikTok `@{clean_tt}` berhasil dipasangkan dengan {member.mention}!",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command(name="reqclipper", aliases=["clipperreq"])
    async def req_clipper(self, ctx: commands.Context):
        if not ctx.guild:
            return await ctx.send("Pengajuan hanya dapat dilakukan dari dalam server.")
        cfg = get_clipper_guild_config(self, ctx.guild.id)
        panel_ch_id = cfg.get("panel_channel_id")
        if panel_ch_id:
            return await ctx.send(
                f"📝 Untuk mengajukan pemantauan TikTok Clipper, klik tombol **Ajukan Pemantauan TikTok** di panel <#{panel_ch_id}>."
            )
        await ctx.send("⚠️ Panel Request Clipper belum dipasang oleh Moderator di server ini.")
