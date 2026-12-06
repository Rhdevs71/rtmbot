from .common import *
from .views import *


STATUS_LABEL = {
    "bot": "✅ milik bot",
    "trusted": "🔗 terpercaya",
    "unknown": "⚠️ asing",
    "locked": "⛔ tidak bisa dipindai",
}


class ConfirmWebhookDeleteView(discord.ui.View):
    def __init__(self, panel, author_id, webhook_id):
        super().__init__(timeout=30)
        self.panel = panel
        self.author_id = author_id
        self.webhook_id = webhook_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Ini bukan konfirmasi untukmu.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Ya, hapus", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.panel.delete_webhook_entry(interaction.guild, self.webhook_id)
        await interaction.response.edit_message(content="🗑️ Webhook dicabut.", view=None)
        await self.panel.refresh_panel_message()

    @discord.ui.button(label="Batal", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Dibatalkan.", view=None)


class WebhookGuardView(discord.ui.View):
    def __init__(self, cog, guild, author_id, records):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author_id = author_id
        self.records = records
        self.selected = None
        self.message = None
        self._fill_select()

    def _fill_select(self):
        usable = [r for r in self.records if r["status"] in {"bot", "trusted", "unknown"}][:25]
        if not usable:
            return
        options = [
            discord.SelectOption(
                label=("#" + r["channel"].name + " · " + r["webhook"].name)[:100],
                value=str(r["webhook"].id),
                description=STATUS_LABEL.get(r["status"], r["status"])[:100]
            )
            for r in usable
        ]
        select = discord.ui.Select(placeholder="Pilih webhook untuk dikelola", options=options)
        select.callback = self.on_select
        self.add_item(select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Panel ini bukan untukmu.", ephemeral=True)
            return False
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("Khusus Administrator.", ephemeral=True)
            return False
        return True

    async def on_select(self, interaction: discord.Interaction):
        self.selected = int(interaction.data["values"][0])
        await interaction.response.defer()

    @discord.ui.button(label="Trust", style=discord.ButtonStyle.success, emoji="🔗")
    async def trust(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.selected:
            return await interaction.response.send_message("Pilih webhook dulu.", ephemeral=True)
        self.cog.trust_webhook_entry(self.guild.id, self.selected)
        await interaction.response.send_message("🔗 Webhook ditandai terpercaya.", ephemeral=True)
        await self.refresh(interaction)

    @discord.ui.button(label="Hapus", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def remove(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.selected:
            return await interaction.response.send_message("Pilih webhook dulu.", ephemeral=True)
        view = ConfirmWebhookDeleteView(self.cog, self.author_id, self.selected)
        await interaction.response.send_message(
            f"Yakin mencabut webhook `{self.selected}`? Tindakan ini menghapusnya di Discord.",
            view=view,
            ephemeral=True
        )

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.secondary, emoji="🔄")
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        await self.refresh(interaction)

    async def refresh(self, interaction: discord.Interaction):
        records = await self.cog.collect_server_webhooks(self.guild)
        embed = self.cog.build_panel_embed(self.guild, records)
        self.records = records
        for item in list(self.children):
            if isinstance(item, discord.ui.Select):
                self.remove_item(item)
        self._fill_select()
        if self.message:
            try:
                await self.message.edit(embed=embed, view=self)
            except Exception:
                pass


class WebhookPanelMixin:
    async def collect_server_webhooks(self, guild):
        settings = self.get_guild_settings(guild.id)
        trusted = {str(item) for item in (settings.get("trusted_webhook_ids") or [])}
        bot_owned = self.get_infra_webhook_ids() | self.get_announcement_webhook_ids(guild.id)
        records = []
        semaphore = asyncio.Semaphore(5)

        async def fetch(channel):
            async with semaphore:
                try:
                    hooks = await channel.webhooks()
                except discord.Forbidden:
                    return channel, None
                except Exception:
                    return channel, None
                return channel, hooks

        results = await asyncio.gather(*(fetch(ch) for ch in guild.text_channels))
        for channel, hooks in results:
            if hooks is None:
                records.append({"channel": channel, "webhook": None, "status": "locked"})
                continue
            for hook in hooks:
                hook_id = str(hook.id)
                if hook.user and self.bot.user and hook.user.id == self.bot.user.id:
                    status = "bot"
                elif hook_id in bot_owned:
                    status = "bot"
                elif hook_id in trusted:
                    status = "trusted"
                else:
                    status = "unknown"
                records.append({"channel": channel, "webhook": hook, "status": status})
        return records

    def build_panel_embed(self, guild, records):
        settings = self.get_guild_settings(guild.id)
        enabled = settings.get("block_unknown_webhooks", True)
        counts = {"bot": 0, "trusted": 0, "unknown": 0, "locked": 0}
        for record in records:
            counts[record["status"]] = counts.get(record["status"], 0) + 1
        embed = discord.Embed(
            title=f"🔐 WEBHOOK GUARD — {guild.name}",
            description=(
                f"Monitoring: **{'ON' if enabled else 'OFF'}** • "
                f"Milik bot: **{counts['bot']}** • Terpercaya: **{counts['trusted']}** • "
                f"Asing: **{counts['unknown']}** • Tidak terbaca: **{counts['locked']}**"
            ),
            color=0x5865F2 if enabled else 0x95A5A6
        )
        for record in records:
            if record["status"] == "locked":
                embed.add_field(name=f"⛔ #{record['channel'].name}", value="Bot tidak punya izin memindai channel ini.", inline=False)
        shown = 0
        for record in records:
            if record["status"] == "locked" or shown >= 10:
                continue
            hook = record["webhook"]
            embed.add_field(
                name=f"#{record['channel'].name}",
                value=f"`{hook.name}` • …{str(hook.id)[-4:]} • {STATUS_LABEL.get(record['status'])}",
                inline=False
            )
            shown += 1
        embed.set_footer(text="Pilih webhook pada menu di bawah untuk Trust atau Hapus.")
        return embed

    async def send_webhook_panel(self, ctx):
        records = await self.collect_server_webhooks(ctx.guild)
        embed = self.build_panel_embed(ctx.guild, records)
        view = WebhookGuardView(self, ctx.guild, ctx.author.id, records)
        message = await ctx.send(embed=embed, view=view)
        view.message = message

    def trust_webhook_entry(self, guild_id, webhook_id):
        settings = self.get_guild_settings(guild_id)
        trusted = settings.setdefault("trusted_webhook_ids", [])
        webhook_id = str(webhook_id)
        if webhook_id not in trusted:
            trusted.append(webhook_id)
            self.save_settings()

    def untrust_webhook_entry(self, guild_id, webhook_id):
        settings = self.get_guild_settings(guild_id)
        trusted = settings.get("trusted_webhook_ids") or []
        webhook_id = str(webhook_id)
        if webhook_id in trusted:
            trusted.remove(webhook_id)
            self.save_settings()

    async def delete_webhook_entry(self, guild, webhook_id):
        try:
            webhook = await self.bot.fetch_webhook(int(webhook_id))
        except discord.NotFound:
            return False
        except Exception:
            return False
        if webhook.guild_id and int(webhook.guild_id) != int(guild.id):
            return False
        try:
            await webhook.delete(reason="Dihapus lewat panel Webhook Guard")
        except Exception:
            return False
        self.infra_webhooks = load_infra_config()
        return True

    async def refresh_panel_message(self):
        return None

    @commands.hybrid_command(name="webhooklist", description="Daftar seluruh webhook di semua channel server ini")
    @commands.has_permissions(administrator=True)
    async def webhook_list_cmd(self, ctx: commands.Context):
        await ctx.defer()
        records = await self.collect_server_webhooks(ctx.guild)
        grouped = {}
        locked = 0
        for record in records:
            if record["status"] == "locked":
                locked += 1
                continue
            grouped.setdefault(record["channel"], []).append(record)
        bot_name = self.bot.user.display_name if self.bot.user else "Bot"
        embed = discord.Embed(title=f"🔐 DAFTAR WEBHOOK — {ctx.guild.name}", color=0x5865F2)
        fields = 0
        hidden = 0
        for channel, items in grouped.items():
            if fields >= 25:
                hidden += 1
                continue
            lines = [
                f"`{item['webhook'].name}` • …{str(item['webhook'].id)[-4:]} • {STATUS_LABEL.get(item['status'])}"
                for item in items
            ]
            embed.add_field(name=f"#{channel.name}", value="\n".join(lines)[:1000], inline=False)
            fields += 1
        total = sum(len(v) for v in grouped.values())
        footer = f"{total} webhook di {len(grouped)} channel • {bot_name}"
        if hidden:
            footer += f" • +{hidden} channel disembunyikan"
        if locked:
            footer += f" • {locked} channel tidak terbaca"
        embed.set_footer(text=footer[:2000])
        if not fields:
            embed.description = "Tidak ada webhook di server ini."
        await ctx.send(embed=embed)

    @commands.command(name="setlogwebhook")
    @commands.is_owner()
    async def set_log_webhook(self, ctx: commands.Context, channel: discord.TextChannel = None):
        config = load_infra_config(self.settings_col)
        if channel is None:
            services = config.get("services") or {}
            lines = [f"Channel: <#{config.get('channel_id')}>" if config.get("channel_id") else "Channel: belum diatur"]
            for name in INFRA_SERVICES:
                entry = services.get(name) or {}
                lines.append(f"`{name}`: " + (("…" + str(entry.get("webhook_id"))[-4:]) if entry.get("webhook_id") else "belum ada"))
            return await ctx.send("\n".join(lines) + "\nGunakan `!setlogwebhook #channel` untuk mengatur.")
        old_services = dict(config.get("services") or {})
        config["channel_id"] = channel.id
        save_infra_config(config, self.settings_col)
        await self.ensure_infra_webhooks()
        new_ids = {str(item.get("webhook_id")) for item in ((self.infra_webhooks or {}).get("services") or {}).values()}
        for name, entry in old_services.items():
            old_id = str(entry.get("webhook_id") or "")
            if old_id and old_id not in new_ids:
                try:
                    stale = await self.bot.fetch_webhook(int(old_id))
                    await stale.delete(reason="Infrastruktur dipindahkan")
                except Exception:
                    pass
        created = ", ".join(sorted((self.infra_webhooks or {}).get("services") or {}))
        await ctx.send(f"✅ Infrastruktur webhook diatur ke {channel.mention}. Layanan: {created}")
