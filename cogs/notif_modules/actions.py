from .common import *
from .views import *
import time


class RadarActionsMixin:
    @commands.command(name="resetcache")
    @commands.has_permissions(administrator=True)
    async def reset_cache(self, ctx, *, target: Optional[str] = None):
        if target and target.strip():
            raw_target = target.strip()
            uid = self._get_unique_video_id(raw_target) if hasattr(self, "_get_unique_video_id") else None
            if not uid:
                uid = raw_target
            variants = {uid}
            clean = uid
            for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
                if uid.startswith(pfx):
                    clean = uid[len(pfx):]
                    break
            variants.add(clean)
            for pfx in ("yt_", "tk_", "ig_", "story_", "ig_live_"):
                variants.add(f"{pfx}{clean}")

            recent_ids = self.config.get("recent_video_ids", [])
            new_recent = [x for x in recent_ids if x not in variants]
            removed_notif = len(recent_ids) - len(new_recent)
            self.config["recent_video_ids"] = new_recent
            live_ann = self.config.get("live_announced_yt_ids", [])
            self.config["live_announced_yt_ids"] = [x for x in live_ann if x not in variants]
            if hasattr(self, "_yt_probe_cache") and isinstance(self._yt_probe_cache, dict):
                self._yt_probe_cache.pop(clean, None)
            self.save_config()

            removed_sc = 0
            social_cog = self.bot.get_cog("SocialChecker")
            if social_cog and hasattr(social_cog, "cache"):
                posted = social_cog.cache.get("posted_ids", [])
                new_posted = [x for x in posted if x not in variants]
                removed_sc += len(posted) - len(new_posted)
                social_cog.cache["posted_ids"] = new_posted
                for map_key in ("active_premieres",):
                    m = social_cog.cache.get(map_key)
                    if isinstance(m, dict):
                        for vk in variants:
                            if vk in m:
                                m.pop(vk, None)
                                removed_sc += 1
                prem_ann = social_cog.cache.get("premiere_announced_ids", [])
                new_prem = [x for x in prem_ann if x not in variants]
                removed_sc += len(prem_ann) - len(new_prem)
                social_cog.cache["premiere_announced_ids"] = new_prem
                if hasattr(social_cog, "_save_cache"):
                    social_cog._save_cache()

            if hasattr(self, "_manual_reset_bypass_ids") and isinstance(self._manual_reset_bypass_ids, set):
                self._manual_reset_bypass_ids.update(variants)
            else:
                self._manual_reset_bypass_ids = set(variants)

            return await ctx.send(
                f"✅ Cache untuk ID `{clean}` berhasil dihapus (Notif: {removed_notif}, SocialChecker: {removed_sc}) tanpa mengganggu cache konten lain."
            )

        reset_ts = time.time()
        self.config["recent_video_ids"] = []
        self.config["live_announced_yt_ids"] = []
        self.config["cache_reset_at"] = reset_ts
        if hasattr(self, "_yt_probe_cache") and isinstance(self._yt_probe_cache, dict):
            self._yt_probe_cache.clear()
        self.save_config()

        social_cog = self.bot.get_cog("SocialChecker")
        if social_cog and hasattr(social_cog, "cache"):
            social_cog.cache["posted_ids"] = []
            if hasattr(social_cog, "live_states"):
                social_cog.live_states.clear()
            if hasattr(social_cog, "_live_offline_misses"):
                social_cog._live_offline_misses.clear()
            if hasattr(social_cog, "ig_story_states"):
                social_cog.ig_story_states.clear()
            social_cog.cache["active_premieres"] = {}
            social_cog.cache["premiere_announced_ids"] = []
            social_cog.cache["tiktok_live_history"] = {}
            social_cog.cache["cache_reset_at"] = reset_ts
            if hasattr(social_cog, "_save_cache"):
                social_cog._save_cache()
        else:
            sc_file = "data/social_checker_cache.json"
            if os.path.exists(sc_file):
                try:
                    with open(sc_file, "r", encoding="utf-8") as f:
                        sc_data = json.load(f)
                    sc_data["posted_ids"] = []
                    sc_data["active_premieres"] = {}
                    sc_data["premiere_announced_ids"] = []
                    sc_data["tiktok_live_history"] = {}
                    sc_data["cache_reset_at"] = reset_ts
                    with open(sc_file, "w", encoding="utf-8") as f:
                        json.dump(sc_data, f, indent=4)
                except Exception:
                    pass

        await ctx.send("✅ Cache ID video (Notif & SocialChecker) berhasil dibersihkan total. Konten non-live lebih lama dari **30 menit terakhir** tidak akan dikirim ulang.")

    @commands.command(name="addpath")
    @commands.has_permissions(administrator=True)
    async def add_notification_path(self, ctx, source_channel_id: int, target_channel_id: int):
        if not ctx.guild:
            await ctx.send("Perintah ini hanya dapat digunakan di dalam server.")
            return

        for path_id, data in self.config["notification_paths"].items():
            if data["source_id"] == source_channel_id and data["target_id"] == target_channel_id:
                return await ctx.send(f"Jalur notifikasi tersebut sudah ada dengan ID Jalur `{path_id}`.")

        new_path_id = str(uuid.uuid4())
        self.config["notification_paths"][new_path_id] = {
            "source_id": source_channel_id,
            "target_id": target_channel_id,
            "custom_messages": self._get_default_messages()
        }
        self.save_config()

        source_channel = self.bot.get_channel(source_channel_id)
        target_channel = self.bot.get_channel(target_channel_id)
        source_info = f"#{source_channel.name}" if source_channel else f"ID: {source_channel_id}"
        target_info = f"#{target_channel.name}" if target_channel else f"ID: {target_channel_id}"

        msg = f"Jalur notifikasi baru berhasil dibuat!\n"
        msg += f"Sumber: **{source_info}**\n"
        msg += f"Tujuan: **{target_info}**\n"
        msg += f"ID Jalur: `{new_path_id}`"
        await ctx.send(msg)

    @commands.command(name="removepath")
    @commands.has_permissions(administrator=True)
    async def remove_notification_path(self, ctx, path_id: str):
        if path_id in self.config["notification_paths"]:
            del self.config["notification_paths"][path_id]
            self.save_config()
            await ctx.send(f"Jalur notifikasi dengan ID `{path_id}` berhasil dihapus.")
        else:
            await ctx.send(f"Jalur notifikasi dengan ID `{path_id}` tidak ditemukan.")

    @commands.hybrid_command(name="notif", aliases=["notifstudio", "contentradar"], description="Buka studio pengaturan jalur notifikasi Discord")
    @commands.check_any(commands.is_owner(), commands.has_permissions(manage_guild=True))
    async def notif_studio(self, ctx: commands.Context):
        if not ctx.guild:
            return await ctx.send("Perintah ini hanya dapat digunakan di server.", ephemeral=True)
        view = ContentRadarStudioView(self, ctx.guild, ctx.author)
        await ctx.send(embed=view.build_embed(), view=view, ephemeral=True)

    @commands.command(name="config")
    @commands.has_permissions(administrator=True)
    async def start_config(self, ctx):
        if not ctx.guild:
            return await ctx.send("Perintah ini hanya dapat digunakan di dalam server.")
        view = ContentRadarStudioView(self, ctx.guild, ctx.author)
        await ctx.send(embed=view.build_embed(), view=view)

    @commands.command(name="checkcache")
    @commands.has_permissions(administrator=True)
    async def check_cache(self, ctx):
        recent_ids = self.config.get("recent_video_ids", [])

        if not recent_ids:
            await ctx.send("Cache saat ini kosong.")
            return

        embed = discord.Embed(
            title="📦 Isi Cache Video",
            description=f"Total {len(recent_ids)} video dalam cache:",
            color=0x00ff00
        )

        cache_list = []
        for i, video_id in enumerate(recent_ids[-20:], 1):
            cache_list.append(f"{i}. `{video_id}`")

        embed.add_field(
            name="Video Terbaru (max 20)",
            value="\n".join(cache_list) if cache_list else "Tidak ada video",
            inline=False
        )

        embed.set_footer(text=f"Total video dalam cache: {len(recent_ids)}")

        await ctx.send(embed=embed)
