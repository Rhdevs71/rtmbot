from .common import *
from .views import *


class LevelConfigMixin:
    @commands.command(name="setlevelconfig", help="Atur kebutuhan EXP per level dan batas Max Level server")
    @commands.has_permissions(administrator=True)
    async def set_level_config(self, ctx: commands.Context, exp_per_level: int, max_level: int):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(guild_id, {})
        config["exp_per_level"] = exp_per_level
        config["max_level"] = max_level
        save_json(CONFIG_FILE, all_configs)
        await ctx.send(f"✅ Pengaturan Level berhasil diubah!\nEXP per Level: **{exp_per_level}**\nMax Level: **{max_level if max_level > 0 else 'Tidak Terbatas'}**")

    @commands.command(name="setlevelbadge", help="Atur badge khusus yang diberikan otomatis saat capai level tertentu")
    @commands.has_permissions(administrator=True)
    async def set_level_badge(self, ctx: commands.Context, level: int, emoji: str):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(guild_id, {})
        badges = config.setdefault("level_badges", {"5": "🥉", "10": "🥈", "15": "🥇"})
        badges[str(level)] = emoji
        save_json(CONFIG_FILE, all_configs)
        await ctx.send(f"✅ Badge untuk **Level {level}** berhasil diatur menjadi {emoji}")

    @commands.command(name="removelevelbadge", help="Hapus pengaturan badge pada level tertentu")
    @commands.has_permissions(administrator=True)
    async def remove_level_badge(self, ctx: commands.Context, level: int):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        badges = config.get("level_badges", {})
        if str(level) in badges:
            del badges[str(level)]
            save_json(CONFIG_FILE, all_configs)
            await ctx.send(f"✅ Pengaturan badge untuk **Level {level}** berhasil dihapus.")
        else:
            await ctx.send(f"❌ Tidak ada badge yang diatur untuk **Level {level}**.")

    @commands.command(name="viewlevelconfig", help="Lihat daftar konfigurasi badge dan role level server")
    @commands.has_permissions(administrator=True)
    async def view_level_config(self, ctx: commands.Context):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        badges = config.get("level_badges", {"5": "🥉", "10": "🥈", "15": "🥇"})
        roles = config.get("level_roles", {})

        embed = discord.Embed(title="Pengaturan Level Server", color=discord.Color.gold())

        desc_badges = ""
        for level in sorted(badges.keys(), key=int):
            desc_badges += f"**Level {level}** ➜ {badges[level]}\n"
        embed.add_field(name="Badges", value=desc_badges if desc_badges else "Tidak ada", inline=False)

        desc_roles = ""
        for level in sorted(roles.keys(), key=int):
            role_id = roles[level]
            desc_roles += f"**Level {level}** ➜ <@&{role_id}>\n"
        embed.add_field(name="Roles", value=desc_roles if desc_roles else "Tidak ada", inline=False)

        await ctx.send(embed=embed, ephemeral=True)

    @commands.command(name="levelannounce", aliases=["setlevelannouncement"], help="Atur channel dan kustom pesan pengumuman naik level")
    @commands.has_permissions(administrator=True)
    async def set_level_announcement(self, ctx: commands.Context, channel: discord.TextChannel = None, pesan: str = None):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(guild_id, {})

        if channel:
            config["announce_channel"] = channel.id
        if pesan:
            config["levelup_message"] = pesan

        save_json(CONFIG_FILE, all_configs)
        await ctx.send("✅ Konfigurasi pengumuman level berhasil diperbarui.", ephemeral=True)

    @commands.command(name="configrates", help="Buka panel untuk mengatur pendapatan EXP dan RSWN server")
    @commands.has_permissions(administrator=True)
    async def configrates(self, ctx: commands.Context):
        embed = discord.Embed(
            title="Pengaturan Rate Server",
            description="Klik tombol di bawah untuk mengatur jumlah base EXP dan RSWN yang didapat member.",
            color=discord.Color.blue()
        )
        view = ConfigRatesView(ctx.guild.id)
        await ctx.send(embed=embed, view=view)

    @commands.command(name="setlevelrole", help="Atur role yang diberikan otomatis saat capai level tertentu")
    @commands.has_permissions(administrator=True)
    async def set_level_role(self, ctx: commands.Context, level: int, role: discord.Role):
        if level <= 0:
            return await ctx.send("❌ Level harus lebih besar dari 0.")
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.setdefault(guild_id, {})
        if "level_roles" not in config:
            config["level_roles"] = {}
        config["level_roles"][str(level)] = role.id
        save_json(CONFIG_FILE, all_configs)
        await ctx.send(f"✅ Role {role.mention} akan diberikan saat mencapai **Level {level}**.")

    @commands.command(name="removelevelrole", help="Hapus pengaturan role pada level tertentu")
    @commands.has_permissions(administrator=True)
    async def remove_level_role(self, ctx: commands.Context, level: int):
        guild_id = str(ctx.guild.id)
        all_configs = load_json(CONFIG_FILE)
        config = all_configs.get(guild_id, {})
        level_roles = config.get("level_roles", {})
        if str(level) in level_roles:
            del level_roles[str(level)]
            save_json(CONFIG_FILE, all_configs)
            await ctx.send(f"✅ Pengaturan role untuk **Level {level}** dihapus.")
        else:
            await ctx.send(f"❌ Tidak ada pengaturan role untuk **Level {level}**.")
