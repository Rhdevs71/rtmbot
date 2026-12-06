from .common import *
from .engine import LicensingEngine
from .cards import build_license_reject_card


async def global_check_command_access(ctx: commands.Context) -> bool:
    engine: Optional[LicensingEngine] = getattr(ctx.bot, "licensing_engine", None)
    if not engine or not engine.paywall_enabled:
        return True

    if is_bot_owner(ctx.bot, ctx.author):
        return True

    cmd_name = ctx.command.qualified_name.split()[0].lower() if ctx.command else ""
    exempt_commands = {
        "rtm", "premium", "lisensi", "subscribe", "monetize", "paywall",
        "licensepanel", "manager", "managers", "pengelola", "contactowner",
        "hubungiowner", "konfirmasi", "supportowner", "whitelist", "pricing"
    }
    if cmd_name in exempt_commands:
        return True

    if not ctx.guild:
        is_user_lic, _ = await engine.check_user_premium(ctx.author.id)
        if not is_user_lic:
            card, view = await build_license_reject_card(ctx.bot, ctx.author, None, engine)
            try:
                await send_v2_message(ctx.bot, ctx.channel.id, [card], view=view)
            except Exception:
                await ctx.send("🔒 Fitur Direct Message memerlukan lisensi User VIP aktif.", delete_after=10)
            return False
        return True

    is_guild_lic, _ = await engine.check_guild_licensed(ctx.guild.id)
    if not is_guild_lic:
        card, view = await build_license_reject_card(ctx.bot, ctx.author, ctx.guild, engine)
        try:
            resp = await send_v2_message(ctx.bot, ctx.channel.id, [card], view=view)
            if not resp or not isinstance(resp, dict) or "id" not in resp:
                embed = discord.Embed(
                    title=f"💎 {get_bot_display_name(ctx.bot)} Premium",
                    description=f"Server **{ctx.guild.name}** belum memiliki lisensi aktif.",
                    color=0xE67E22
                )
                embed.add_field(name="ID Konfirmasi", value=f"`User ID: {ctx.author.id}`\n`Server ID: {ctx.guild.id}`")
                await ctx.send(embed=embed, view=view)
        except Exception as e:
            print(f"[LICENSING] Gagal kirim card reject: {e}")
        return False

    admin_command_prefixes = {
        "set", "setup", "config", "atur", "reset", "clear", "purge",
        "prefix", "backup", "restore", "cog", "embed", "broadcast", "say"
    }
    is_admin_feature = (
        cmd_name in admin_command_prefixes or
        getattr(ctx.command, "require_admin", False) or
        any("has_permissions" in str(getattr(ch, "__qualname__", "")) for ch in getattr(ctx.command, "checks", []))
    )

    if is_admin_feature:
        if not ctx.author.guild_permissions.administrator:
            await ctx.send("❌ Perintah ini membutuhkan hak akses Administrator di server ini.", delete_after=10)
            return False

        managers = engine.get_server_managers(ctx.guild.id)
        if managers and (str(ctx.author.id) not in managers) and (ctx.author.id != ctx.guild.owner_id):
            await ctx.send("⚠️ Anda belum terdaftar dalam kuota 8 Administrator pengelola bot di server ini. Hubungi pemilik server.", delete_after=10)
            return False

    return True

async def global_check_interaction_access(interaction: discord.Interaction) -> bool:
    if interaction.type not in (discord.InteractionType.application_command, discord.InteractionType.autocomplete):
        return True

    engine: Optional[LicensingEngine] = getattr(interaction.client, "licensing_engine", None)
    if not engine or not engine.paywall_enabled:
        return True

    if is_bot_owner(interaction.client, interaction.user):
        return True

    cmd_name = interaction.command.name.lower() if interaction.command else ""
    exempt_commands = {
        "rtm", "premium", "lisensi", "subscribe", "monetize", "paywall",
        "licensepanel", "manager", "managers", "pengelola", "contactowner",
        "hubungiowner", "konfirmasi", "supportowner", "whitelist", "pricing"
    }
    if cmd_name in exempt_commands:
        return True

    guild = interaction.guild
    user = interaction.user

    if not guild:
        is_u_lic, _ = await engine.check_user_premium(user.id)
        if not is_u_lic:
            card, view = await build_license_reject_card(interaction.client, user, None, engine)
            await send_v2_interaction(interaction.client, interaction, card, view=view, ephemeral=True)
            return False
        return True

    is_g_lic, _ = await engine.check_guild_licensed(guild.id)
    if not is_g_lic:
        card, view = await build_license_reject_card(interaction.client, user, guild, engine)
        await send_v2_interaction(interaction.client, interaction, card, view=view, ephemeral=True)
        return False

    return True
