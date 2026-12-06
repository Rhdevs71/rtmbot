from ..common import *


class GlobalTicketButtonView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Buka Tiket Bantuan", style=discord.ButtonStyle.success, emoji="🎫", custom_id="rtm_ticket_open")
    async def open_ticket_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_ticket_open(interaction)

class GlobalTicketCloseView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Tutup Tiket", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="rtm_ticket_close")
    async def close_ticket_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_ticket_close(interaction)

class TicketMessageModal(discord.ui.Modal, title="Atur Pesan Panel Tiket"):
    def __init__(self, cog_instance, guild_id, current_settings):
        super().__init__()
        self.cog = cog_instance
        self.guild_id = guild_id

        default_title = "🎫 Pusat Bantuan & Tiket Server"
        default_desc = (
            "Butuh bantuan, verifikasi staf, atau ingin melaporkan kendala?\n"
            "Klik tombol Buka Tiket di bawah untuk membuka kanal percakapan pribadi langsung bersama tim staf kami."
        )
        self.title_input = discord.ui.TextInput(
            label="Judul Panel Tiket",
            default=current_settings.get("ticket_panel_title") or default_title,
            max_length=100,
            required=True
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi / Isi Pesan Panel",
            default=current_settings.get("ticket_panel_desc") or default_desc,
            style=discord.TextStyle.paragraph,
            max_length=2000,
            required=True
        )
        self.add_item(self.title_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild_settings = self.cog.get_guild_settings(self.guild_id)
        guild_settings["ticket_panel_title"] = self.title_input.value.strip()
        guild_settings["ticket_panel_desc"] = self.desc_input.value.strip()
        self.cog.save_settings()
        await interaction.followup.send(
            embed=self.cog._create_embed(description="✅ Pesan panel tiket berhasil disimpan!", color=self.cog.color_success),
            ephemeral=True
        )

class TicketSetupView(discord.ui.View):
    def __init__(self, cog, guild, author):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.category_id = None
        self.support_role_id = None
        self.target_channel_id = None

        cat_select = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.category],
            placeholder="1. Pilih Kategori Kanal Tiket...",
            row=0
        )
        cat_select.callback = self.on_cat_select
        self.add_item(cat_select)

        role_select = discord.ui.RoleSelect(
            placeholder="2. Pilih Role Tim Staf Tiket...",
            row=1
        )
        role_select.callback = self.on_role_select
        self.add_item(role_select)

        target_ch_select = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text],
            placeholder="3. Pilih Kanal Penempatan Panel Tiket...",
            row=2
        )
        target_ch_select.callback = self.on_target_ch_select
        self.add_item(target_ch_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    async def on_cat_select(self, interaction: discord.Interaction):
        cat_val = interaction.data.get("values", [None])[0]
        if cat_val:
            self.category_id = int(cat_val)
            settings = self.cog.get_guild_settings(self.guild.id)
            settings["ticket_category_id"] = self.category_id
            self.cog.save_settings()
            await interaction.response.send_message(f"✅ Kategori tiket disimpan!", ephemeral=True)

    async def on_role_select(self, interaction: discord.Interaction):
        role_val = interaction.data.get("values", [None])[0]
        if role_val:
            self.support_role_id = int(role_val)
            settings = self.cog.get_guild_settings(self.guild.id)
            settings["ticket_support_role_id"] = self.support_role_id
            self.cog.save_settings()
            await interaction.response.send_message(f"✅ Role staf tiket disimpan!", ephemeral=True)

    async def on_target_ch_select(self, interaction: discord.Interaction):
        ch_val = interaction.data.get("values", [None])[0]
        if ch_val:
            self.target_channel_id = int(ch_val)
            await interaction.response.send_message(f"✅ Kanal target dipilih! Klik tombol 'Pasang Panel Tiket' di bawah untuk memposting.", ephemeral=True)

    @discord.ui.button(label="Edit Teks Pesan", style=discord.ButtonStyle.primary, emoji="✏️", row=3)
    async def edit_panel_text(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        await interaction.response.send_modal(TicketMessageModal(self.cog, self.guild.id, settings))

    @discord.ui.button(label="Pasang Panel Tiket", style=discord.ButtonStyle.success, emoji="🚀", row=3)
    async def deploy_ticket_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = self.cog.get_guild_settings(self.guild.id)
        target_ch = self.guild.get_channel(self.target_channel_id) if self.target_channel_id else interaction.channel
        if not target_ch or not target_ch.permissions_for(self.guild.me).send_messages:
            return await interaction.response.send_message("❌ Kanal target tidak valid atau bot tidak memiliki izin mengirim pesan.", ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        ticket_view = GlobalTicketButtonView(self.cog)

        panel_title = settings.get("ticket_panel_title") or "🎫 Pusat Bantuan & Tiket Server"
        panel_desc = settings.get("ticket_panel_desc") or (
            "Butuh bantuan, verifikasi staf, atau ingin melaporkan kendala?\n"
            "Klik tombol **Buka Tiket Bantuan** di bawah ini untuk memulai percakapan pribadi langsung dengan tim staf kami."
        )
        support_role = self.guild.get_role(settings.get("ticket_support_role_id")) if settings.get("ticket_support_role_id") else None

        card = build_v2_card(
            title=panel_title,
            description=f"> {panel_desc.replace(chr(10), chr(10) + '> ')}",
            fields=[
                {"name": "⏰ Waktu Respon", "value": "`Cepat & Tanggap`"},
                {"name": "🔒 Keamanan & Privasi", "value": "`Kanal Khusus Pribadi (Terenkripsi)`"},
                {"name": "🛡️ Tim Staf Siaga", "value": support_role.mention if support_role else "`Admin & Staf`"}
            ],
            color=0x2ECC71,
            footer="Klik tombol Buka Tiket Bantuan di bawah untuk membuat kanal tiket Anda."
        )
        components = [card, *ticket_view.to_components()]
        resp = await send_v2_message(self.cog.bot, target_ch.id, components)
        if not resp or "id" not in resp:
            embed = discord.Embed(
                title=panel_title,
                description=panel_desc,
                color=0x2ECC71
            )
            embed.add_field(name="🛡️ Tim Staf Siaga", value=support_role.mention if support_role else "Admin & Staf", inline=False)
            embed.set_footer(text="Klik tombol di bawah untuk membuka tiket bantuan.")
            await target_ch.send(embed=embed, view=ticket_view)
        else:
            register_view(self.cog.bot, ticket_view, message_id=int(resp["id"]))

        await interaction.followup.send(f"✅ Panel tiket berhasil dipasang di {target_ch.mention}!", ephemeral=True)
