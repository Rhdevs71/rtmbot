from ..common import *


class RolePanelCreateTextModal(discord.ui.Modal, title="Judul & Petunjuk Panel"):
    def __init__(self, parent_view):
        super().__init__()
        self.parent_view = parent_view

        self.title_input = discord.ui.TextInput(
            label="Judul Panel",
            default=parent_view.panel_title,
            max_length=100,
            required=True
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi / Petunjuk Ambil Role",
            default=parent_view.panel_desc,
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=True
        )
        self.placeholder_input = discord.ui.TextInput(
            label="Placeholder (Khusus Menu Dropdown)",
            default=parent_view.placeholder,
            max_length=100,
            required=False
        )
        self.add_item(self.title_input)
        self.add_item(self.desc_input)
        self.add_item(self.placeholder_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.parent_view.panel_title = self.title_input.value.strip()
        self.parent_view.panel_desc = self.desc_input.value.strip()
        self.parent_view.placeholder = self.placeholder_input.value.strip() or "✨ Pilih role yang ingin kamu ambil"
        embed = self.parent_view.build_embed()
        await interaction.response.edit_message(embed=embed, view=self.parent_view)

class RolePanelCreateView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.target_channel = None
        self.selected_roles = []
        self.mode = "select"
        self.panel_title = "🎭 AMBIL ROLE MANDIRI"
        self.panel_desc = "Pilih role yang kamu inginkan untuk membuka akses channel dan notifikasi server:"
        self.placeholder = "✨ Pilih role yang ingin kamu ambil"

        ch_select = discord.ui.ChannelSelect(
            channel_types=[discord.ChannelType.text],
            placeholder="1. Pilih kanal target tempat panel dipasang...",
            row=0
        )
        ch_select.callback = self.on_channel_select
        self.add_item(ch_select)

        role_select = discord.ui.RoleSelect(
            placeholder="2. Pilih role-role untuk dimasukkan (maks 25)...",
            min_values=1,
            max_values=25,
            row=1
        )
        role_select.callback = self.on_roles_select
        self.add_item(role_select)

        self.mode_btn = discord.ui.Button(
            label="Tampilan: Menu Dropdown",
            style=discord.ButtonStyle.secondary,
            emoji="📑",
            row=2
        )
        self.mode_btn.callback = self.on_toggle_mode
        self.add_item(self.mode_btn)

        self.text_btn = discord.ui.Button(
            label="Ubah Teks",
            style=discord.ButtonStyle.secondary,
            emoji="📝",
            row=2
        )
        self.text_btn.callback = self.on_edit_text
        self.add_item(self.text_btn)

        self.confirm_btn = discord.ui.Button(
            label="Terbitkan Panel",
            style=discord.ButtonStyle.success,
            emoji="🚀",
            row=2
        )
        self.confirm_btn.callback = self.on_confirm
        self.add_item(self.confirm_btn)

        self.cancel_btn = discord.ui.Button(
            label="Batal",
            style=discord.ButtonStyle.danger,
            emoji="✖️",
            row=2
        )
        self.cancel_btn.callback = self.on_cancel
        self.add_item(self.cancel_btn)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("❌ Menu ini hanya dapat diakses oleh moderator yang memanggilnya.", ephemeral=True)
            return False
        return True

    def build_embed(self) -> discord.Embed:
        ch_text = self.target_channel.mention if self.target_channel else "*Belum dipilih*"
        roles_text = f"**{len(self.selected_roles)} role** dipilih" if self.selected_roles else "*Belum dipilih*"
        mode_text = "Menu Dropdown" if self.mode == "select" else "Tombol (Button)"

        embed = discord.Embed(
            title="➕ Buat Panel Role Baru",
            description=(
                f"**Kanal Target:** {ch_text}\n"
                f"**Daftar Role:** {roles_text}\n"
                f"**Gaya Tampilan:** `{mode_text}`\n\n"
                f"**Judul:** {self.panel_title}\n"
                f"**Petunjuk:** *{self.panel_desc}*\n\n"
                "👉 Pilih kanal di menu 1 dan role di menu 2, lalu klik **Terbitkan Panel**!\n"
                "*(Setelah terbit, kamu bisa mengatur role mana yang saling menggantikan lewat menu Kelola)*"
            ),
            color=0x5865F2
        )
        return embed

    async def on_channel_select(self, interaction: discord.Interaction):
        ch_id = interaction.data.get("values", [None])[0]
        if ch_id:
            self.target_channel = self.guild.get_channel(int(ch_id))
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_roles_select(self, interaction: discord.Interaction):
        self.selected_roles = interaction.data.get("values", [])
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_toggle_mode(self, interaction: discord.Interaction):
        if self.mode == "select":
            self.mode = "button"
            self.mode_btn.label = "Tampilan: Tombol"
            self.mode_btn.emoji = "🔘"
        else:
            self.mode = "select"
            self.mode_btn.label = "Tampilan: Menu Dropdown"
            self.mode_btn.emoji = "📑"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_edit_text(self, interaction: discord.Interaction):
        modal = RolePanelCreateTextModal(self)
        await interaction.response.send_modal(modal)

    async def on_confirm(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        if not self.target_channel:
            return await interaction.followup.send("❌ Mohon pilih kanal target terlebih dahulu pada menu ke-1.", ephemeral=True)
        if not self.selected_roles:
            return await interaction.followup.send("❌ Mohon pilih minimal 1 role pada menu ke-2.", ephemeral=True)

        roles_data = {}
        for r_id_str in self.selected_roles:
            r = self.guild.get_role(int(r_id_str))
            if r and r < self.guild.me.top_role and not r.managed:
                roles_data[str(r.id)] = {
                    "label": r.name[:50],
                    "emoji": None,
                    "description": f"Role akses @{r.name}"[:100],
                    "exclusive": False
                }

        if not roles_data:
            return await interaction.followup.send("❌ Role yang dipilih berada di atas role bot atau merupakan managed role.", ephemeral=True)

        panel_data = {
            "channel_id": self.target_channel.id,
            "mode": self.mode,
            "rule_type": "free",
            "title": self.panel_title,
            "description": self.panel_desc,
            "placeholder": self.placeholder,
            "roles": roles_data,
            "roles_data": roles_data
        }

        card, fallback_embed, initial_view = self.cog._build_role_panel_render(self.guild, panel_data, "temp_id")
        components = [card, *initial_view.to_components()]

        resp = await send_v2_message(self.cog.bot, self.target_channel.id, components)
        if not resp or "id" not in resp:
            msg = await self.target_channel.send(embed=fallback_embed, view=initial_view)
            msg_id = msg.id
        else:
            msg_id = int(resp["id"])

        guild_settings = self.cog.get_guild_settings(self.guild.id)
        if "role_panels" not in guild_settings:
            guild_settings["role_panels"] = {}
        guild_settings["role_panels"][str(msg_id)] = panel_data
        self.cog.save_settings()

        await self.cog._sync_role_panel_message(self.guild, panel_data, str(msg_id))

        finish_embed = discord.Embed(
            title="🎉 Panel Role Berhasil Dipasang!",
            description=(
                f"Panel role berhasil dipasang di {self.target_channel.mention}!\n\n"
                f"• **ID Pesan:** `{msg_id}`\n"
                f"• **Jumlah Role:** `{len(roles_data)}` role\n"
                f"• **Gaya Tampilan:** `{'Tombol' if self.mode == 'button' else 'Menu Dropdown'}`\n\n"
                "💡 *Tips: Jika ada role yang ingin saling menggantikan (seperti Gender), klik **Kelola Panel Sekarang** lalu pilih **Atur Saling Ganti**.*"
            ),
            color=0x57F287
        )
        finish_view = RolePanelCreatedDoneView(self.cog, self.guild, interaction.user, str(msg_id))
        await interaction.edit_original_response(embed=finish_embed, view=finish_view)

    async def on_cancel(self, interaction: discord.Interaction):
        dash_view = RolePanelDashboardView(self.cog, self.guild, self.author)
        embed = dash_view.build_dashboard_embed()
        await interaction.response.edit_message(embed=embed, view=dash_view)

class RolePanelDashboardView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author

        settings = self.cog.get_guild_settings(guild.id)
        panels = settings.get("role_panels", {})

        if panels:
            options = []
            for msg_id_str, pdata in list(panels.items())[:25]:
                roles = pdata.get("roles") or pdata.get("roles_data") or {}
                ch = guild.get_channel(pdata.get("channel_id"))
                ch_name = ch.name if ch else "Kanal terhapus"
                mode_str = "Dropdown" if pdata.get("mode") == "select" else "Tombol"
                title_str = (pdata.get("title") or f"Panel {msg_id_str}")[:50]
                desc_str = f"{len(roles)} role | {mode_str} | #{ch_name}"[:100]
                options.append(discord.SelectOption(
                    label=title_str,
                    value=msg_id_str,
                    description=desc_str,
                    emoji="🎭"
                ))
            if options:
                panel_select = discord.ui.Select(
                    placeholder="Pilih panel yang ingin kamu kelola / edit...",
                    options=options,
                    row=0
                )
                panel_select.callback = self.on_select_panel
                self.add_item(panel_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("❌ Menu ini hanya dapat diakses oleh moderator yang memanggilnya.", ephemeral=True)
            return False
        return True

    async def on_select_panel(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        msg_id_str = interaction.data.get("values", [None])[0]
        if not msg_id_str:
            return
        manage_view = RolePanelManageView(self.cog, self.guild, self.author, msg_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.edit_original_response(embed=embed, view=manage_view)

    @discord.ui.button(label="Buat Panel Baru", style=discord.ButtonStyle.success, emoji="➕", row=1)
    async def create_new_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        create_view = RolePanelCreateView(self.cog, self.guild, self.author)
        embed = create_view.build_embed()
        await interaction.response.edit_message(embed=embed, view=create_view)

    def build_dashboard_embed(self) -> discord.Embed:
        settings = self.cog.get_guild_settings(self.guild.id)
        panels = settings.get("role_panels", {})
        count = len(panels)

        desc = (
            "Selamat datang di **Studio Panel Role**!\n\n"
            "Di sini kamu bisa membuat panel ambil role baru secara instan, "
            "mengatur role mana yang bebas diambil, atau menentukan role mana yang saling menggantikan.\n\n"
        )
        if count == 0:
            desc += "💡 *Belum ada panel aktif di server ini. Klik tombol **Buat Panel Baru** di bawah untuk memulai!*"
        else:
            desc += f"📊 Terdeteksi **{count} panel aktif** di server ini. Pilih panel pada menu dropdown di bawah untuk mengeditnya:"

        embed = discord.Embed(
            title="🎭 Studio Panel Role Mandiri",
            description=desc,
            color=0x5865F2
        )
        embed.set_footer(text=f"Server: {self.guild.name}")
        return embed

class RolePanelManageView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("❌ Menu ini hanya dapat diakses oleh moderator yang memanggilnya.", ephemeral=True)
            return False
        return True

    def get_panel_data(self) -> dict:
        settings = self.cog.get_guild_settings(self.guild.id)
        return settings.get("role_panels", {}).get(self.message_id_str, {})

    def build_manage_embed(self) -> discord.Embed:
        pdata = self.get_panel_data()
        if not pdata:
            return discord.Embed(description="❌ Data panel tidak ditemukan di database.", color=0xED4245)

        title = pdata.get("title", f"Panel {self.message_id_str}")
        desc = pdata.get("description", "Tidak ada deskripsi")
        ch = self.guild.get_channel(pdata.get("channel_id"))
        ch_mention = ch.mention if ch else "`Kanal Dihapus`"
        mode_str = "Dropdown Menu (Select)" if pdata.get("mode") == "select" else "Tombol Interaktif (Button)"
        panel_rule = pdata.get("rule_type", "free")
        roles = pdata.get("roles") or pdata.get("roles_data") or {}

        role_list = []
        for r_id, r_info in roles.items():
            r_obj = self.guild.get_role(int(r_id))
            r_tag = r_obj.mention if r_obj else f"`ID:{r_id}`"
            emoji = f"{r_info.get('emoji')} " if r_info.get('emoji') else ""
            desc_text = f" — *{r_info.get('description')}*" if r_info.get('description') else ""
            is_ex = r_info.get("exclusive", False) or (panel_rule == "exclusive")
            badge = "`[🔀 Saling Ganti]`" if is_ex else "`[✨ Bebas]`"
            role_list.append(f"> • {emoji}{r_tag} {badge}{desc_text}")

        roles_text = "\n".join(role_list) if role_list else "> *(Belum ada role)*"

        embed = discord.Embed(
            title=f"🛠️ Kelola: {title}",
            description=(
                f"**Kanal Target:** {ch_mention}\n"
                f"**ID Pesan:** `{self.message_id_str}`\n"
                f"**Tampilan:** `{mode_str}`\n\n"
                f"**Petunjuk Panel:**\n*{desc}*\n\n"
                f"**Daftar Role Aktif ({len(roles)}):**\n{roles_text}"
            ),
            color=0x5865F2
        )
        embed.set_footer(text="Role [Saling Ganti] akan menggantikan satu sama lain jika dipilih.")
        return embed

    @discord.ui.button(label="Tambah Role", style=discord.ButtonStyle.success, emoji="➕", row=0)
    async def add_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        pdata = self.get_panel_data()
        roles = pdata.get("roles") or pdata.get("roles_data") or {}
        if len(roles) >= 25:
            return await interaction.response.send_message("❌ Panel ini sudah mencapai batas maksimal 25 role.", ephemeral=True)
        view = RolePanelAddRolePickerView(self.cog, self.guild, self.author, self.message_id_str)
        embed = discord.Embed(
            title="➕ Tambah Role Baru ke Panel",
            description="Pilih role dari menu dropdown di bawah yang ingin kamu tambahkan ke panel ini:",
            color=0x5865F2
        )
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="Hapus Role", style=discord.ButtonStyle.danger, emoji="➖", row=0)
    async def remove_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        pdata = self.get_panel_data()
        roles = pdata.get("roles") or pdata.get("roles_data") or {}
        if not roles:
            return await interaction.response.send_message("❌ Belum ada role di panel ini untuk dihapus.", ephemeral=True)
        view = RolePanelRemoveRolePickerView(self.cog, self.guild, self.author, self.message_id_str)
        embed = discord.Embed(
            title="➖ Hapus Role dari Panel",
            description="Pilih role yang ingin kamu keluarkan dari panel ini:",
            color=0xED4245
        )
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="Atur Saling Ganti", style=discord.ButtonStyle.primary, emoji="🔀", row=0)
    async def config_exclusive_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        pdata = self.get_panel_data()
        roles = pdata.get("roles") or pdata.get("roles_data") or {}
        if not roles:
            return await interaction.response.send_message("❌ Tambahkan role ke panel terlebih dahulu sebelum mengatur role saling ganti.", ephemeral=True)
        view = RolePanelExclusiveConfigView(self.cog, self.guild, self.author, self.message_id_str)
        embed = discord.Embed(
            title="🔀 Atur Role Saling Ganti (Eksklusif)",
            description=(
                "Pilih role-role yang **saling menggantikan** satu sama lain jika dipilih oleh member (misalnya: Gender Pria vs Wanita).\n\n"
                "• **Role yang dicentang:** Member hanya bisa memilih salah satu di antara role tersebut.\n"
                "• **Role yang tidak dicentang:** Bebas diambil sebanyak apa pun tanpa melepas role lain.\n\n"
                "Pilih pada dropdown di bawah lalu klik **Simpan Pengaturan**:"
            ),
            color=0x5865F2
        )
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="Ganti Gaya (Menu/Tombol)", style=discord.ButtonStyle.secondary, emoji="🎨", row=1)
    async def toggle_mode_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        settings = self.cog.get_guild_settings(self.guild.id)
        pdata = settings.get("role_panels", {}).get(self.message_id_str)
        if not pdata:
            return
        curr_mode = pdata.get("mode", "select")
        pdata["mode"] = "button" if curr_mode == "select" else "select"
        self.cog.save_settings()
        await self.cog._sync_role_panel_message(self.guild, pdata, self.message_id_str)
        embed = self.build_manage_embed()
        await interaction.edit_original_response(embed=embed, view=self)

    @discord.ui.button(label="Ubah Teks & Judul", style=discord.ButtonStyle.secondary, emoji="📝", row=1)
    async def edit_text_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        pdata = self.get_panel_data()
        modal = RolePanelTextEditModal(self.cog, self.guild, self.author, self.message_id_str, pdata)
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="Hapus Panel", style=discord.ButtonStyle.danger, emoji="🗑️", row=2)
    async def delete_panel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        settings = self.cog.get_guild_settings(self.guild.id)
        pdata = settings.get("role_panels", {}).pop(self.message_id_str, None)
        self.cog.save_settings()
        if pdata:
            ch = self.guild.get_channel(pdata.get("channel_id"))
            if ch:
                try:
                    msg = await ch.fetch_message(int(self.message_id_str))
                    await msg.delete()
                except Exception:
                    pass
        dash_view = RolePanelDashboardView(self.cog, self.guild, self.author)
        embed = dash_view.build_dashboard_embed()
        await interaction.edit_original_response(embed=embed, view=dash_view)

    @discord.ui.button(label="Kembali ke Studio", style=discord.ButtonStyle.secondary, emoji="◀️", row=2)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        dash_view = RolePanelDashboardView(self.cog, self.guild, self.author)
        embed = dash_view.build_dashboard_embed()
        await interaction.edit_original_response(embed=embed, view=dash_view)

class RolePanelExclusiveConfigView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str

        settings = self.cog.get_guild_settings(guild.id)
        pdata = settings.get("role_panels", {}).get(message_id_str, {})
        roles = pdata.get("roles") or pdata.get("roles_data") or {}
        panel_rule = pdata.get("rule_type", "free")

        self.selected_exclusive = set()
        options = []
        for r_id_str, r_info in roles.items():
            r_obj = guild.get_role(int(r_id_str))
            r_name = r_obj.name if r_obj else f"Role {r_id_str}"
            is_ex = r_info.get("exclusive", False) or (panel_rule == "exclusive")
            if is_ex:
                self.selected_exclusive.add(r_id_str)
            options.append(discord.SelectOption(
                label=r_name[:50],
                value=r_id_str,
                description="Status: Saling Ganti" if is_ex else "Status: Bebas",
                default=is_ex,
                emoji="🔀" if is_ex else "✨"
            ))

        if options:
            select = discord.ui.Select(
                placeholder="Pilih role yang Saling Ganti (misal Gender)...",
                options=options[:25],
                min_values=0,
                max_values=len(options[:25]),
                row=0
            )
            select.callback = self.on_select_exclusive
            self.add_item(select)

        save_btn = discord.ui.Button(label="Simpan Pengaturan", style=discord.ButtonStyle.success, emoji="💾", row=1)
        save_btn.callback = self.on_save
        self.add_item(save_btn)

        back_btn = discord.ui.Button(label="Kembali", style=discord.ButtonStyle.secondary, emoji="◀️", row=1)
        back_btn.callback = self.on_back
        self.add_item(back_btn)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author.id

    async def on_select_exclusive(self, interaction: discord.Interaction):
        self.selected_exclusive = set(interaction.data.get("values", []))
        await interaction.response.defer()

    async def on_save(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        settings = self.cog.get_guild_settings(self.guild.id)
        pdata = settings.get("role_panels", {}).get(self.message_id_str)
        if pdata:
            roles = pdata.get("roles") or pdata.get("roles_data") or {}
            for r_id_str, r_info in roles.items():
                r_info["exclusive"] = (r_id_str in self.selected_exclusive)
            pdata["roles"] = roles
            pdata["roles_data"] = roles
            pdata["rule_type"] = "mixed"
            self.cog.save_settings()
            await self.cog._sync_role_panel_message(self.guild, pdata, self.message_id_str)

        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.edit_original_response(embed=embed, view=manage_view)

    async def on_back(self, interaction: discord.Interaction):
        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.response.edit_message(embed=embed, view=manage_view)

class RolePanelAddRolePickerView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str

        role_select = discord.ui.RoleSelect(
            placeholder="Pilih role yang ingin ditambahkan ke panel...",
            min_values=1,
            max_values=1,
            row=0
        )
        role_select.callback = self.on_role_chosen
        self.add_item(role_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author.id

    async def on_role_chosen(self, interaction: discord.Interaction):
        role_id_str = interaction.data.get("values", [None])[0]
        if not role_id_str:
            return
        role = self.guild.get_role(int(role_id_str))
        if not role:
            return await interaction.response.send_message("❌ Role tidak ditemukan.", ephemeral=True)
        if role >= self.guild.me.top_role or role.managed:
            return await interaction.response.send_message("❌ Role ini tidak dapat diatur oleh bot karena posisinya di atas bot atau dikelola oleh integrasi.", ephemeral=True)
        modal = RolePanelRoleDescModal(self.cog, self.guild, self.author, self.message_id_str, role)
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="Batal", style=discord.ButtonStyle.secondary, emoji="✖️", row=1)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.response.edit_message(embed=embed, view=manage_view)

class RolePanelRoleDescModal(discord.ui.Modal, title="Detail Role untuk Panel"):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str, role: discord.Role):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str
        self.role = role

        self.label_input = discord.ui.TextInput(
            label="Label Nama Role",
            default=role.name,
            max_length=50,
            required=True
        )
        self.emoji_input = discord.ui.TextInput(
            label="Emoji (Opsional)",
            placeholder="Contoh: 🎭 atau 🎮",
            required=False,
            max_length=10
        )
        self.desc_input = discord.ui.TextInput(
            label="Penjelasan / Deskripsi Role",
            placeholder=f"Contoh: Akses ruang obrolan dan role {role.name}",
            default=f"Role untuk {role.name}",
            max_length=100,
            required=True
        )
        self.add_item(self.label_input)
        self.add_item(self.emoji_input)
        self.add_item(self.desc_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        try:
            emoji = normalize_optional_component_emoji(self.emoji_input.value)
        except ValueError as exc:
            return await interaction.followup.send(f"❌ {exc}", ephemeral=True)

        settings = self.cog.get_guild_settings(self.guild.id)
        pdata = settings.get("role_panels", {}).get(self.message_id_str)
        if not pdata:
            return await interaction.followup.send("❌ Data panel tidak ditemukan.", ephemeral=True)

        if "roles" not in pdata:
            pdata["roles"] = {}

        pdata["roles"][str(self.role.id)] = {
            "label": self.label_input.value.strip(),
            "emoji": emoji,
            "description": self.desc_input.value.strip()
        }
        pdata["roles_data"] = pdata["roles"]
        self.cog.save_settings()

        await self.cog._sync_role_panel_message(self.guild, pdata, self.message_id_str)

        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.edit_original_response(embed=embed, view=manage_view)

class RolePanelRemoveRolePickerView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str

        settings = self.cog.get_guild_settings(guild.id)
        pdata = settings.get("role_panels", {}).get(message_id_str, {})
        roles = pdata.get("roles") or pdata.get("roles_data") or {}

        options = []
        for r_id, r_info in roles.items():
            r_obj = guild.get_role(int(r_id))
            r_name = r_obj.name if r_obj else f"Role {r_id}"
            options.append(discord.SelectOption(
                label=r_name[:50],
                value=r_id,
                description=(r_info.get("description") or f"ID: {r_id}")[:100],
                emoji="🗑️"
            ))

        if options:
            select = discord.ui.Select(
                placeholder="Pilih role yang ingin dihapus dari panel...",
                options=options,
                row=0
            )
            select.callback = self.on_remove_selected
            self.add_item(select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author.id

    async def on_remove_selected(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        r_id_str = interaction.data.get("values", [None])[0]
        if not r_id_str:
            return
        settings = self.cog.get_guild_settings(self.guild.id)
        pdata = settings.get("role_panels", {}).get(self.message_id_str)
        if pdata:
            roles = pdata.get("roles") or pdata.get("roles_data") or {}
            roles.pop(r_id_str, None)
            pdata["roles"] = roles
            pdata["roles_data"] = roles
            self.cog.save_settings()
            await self.cog._sync_role_panel_message(self.guild, pdata, self.message_id_str)

        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.edit_original_response(embed=embed, view=manage_view)

    @discord.ui.button(label="Batal", style=discord.ButtonStyle.secondary, emoji="✖️", row=1)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.response.edit_message(embed=embed, view=manage_view)

class RolePanelTextEditModal(discord.ui.Modal, title="Ubah Teks & Judul Panel"):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str, pdata: dict):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str

        self.title_input = discord.ui.TextInput(
            label="Judul Panel",
            default=pdata.get("title", "🎭 AMBIL ROLE MANDIRI"),
            max_length=100,
            required=True
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi / Petunjuk Ambil Role",
            default=pdata.get("description", "Pilih role yang kamu inginkan dari menu di bawah:"),
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=True
        )
        self.placeholder_input = discord.ui.TextInput(
            label="Teks Placeholder Dropdown",
            default=pdata.get("placeholder", "✨ Pilih role yang ingin kamu ambil"),
            max_length=100,
            required=False
        )
        self.add_item(self.title_input)
        self.add_item(self.desc_input)
        self.add_item(self.placeholder_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        settings = self.cog.get_guild_settings(self.guild.id)
        pdata = settings.get("role_panels", {}).get(self.message_id_str)
        if not pdata:
            return await interaction.followup.send("❌ Data panel tidak ditemukan.", ephemeral=True)

        pdata["title"] = self.title_input.value.strip()
        pdata["description"] = self.desc_input.value.strip()
        pdata["placeholder"] = self.placeholder_input.value.strip() or "✨ Pilih role yang ingin kamu ambil"
        self.cog.save_settings()

        await self.cog._sync_role_panel_message(self.guild, pdata, self.message_id_str)

        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.edit_original_response(embed=embed, view=manage_view)

class RolePanelCreatedDoneView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, message_id_str: str):
        super().__init__(timeout=180)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.message_id_str = message_id_str

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author.id

    @discord.ui.button(label="Kelola Panel Sekarang", style=discord.ButtonStyle.primary, emoji="🛠️")
    async def manage_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        manage_view = RolePanelManageView(self.cog, self.guild, self.author, self.message_id_str)
        embed = manage_view.build_manage_embed()
        await interaction.response.edit_message(embed=embed, view=manage_view)

    @discord.ui.button(label="Buka Studio", style=discord.ButtonStyle.secondary, emoji="🎭")
    async def studio_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        dash_view = RolePanelDashboardView(self.cog, self.guild, self.author)
        embed = dash_view.build_dashboard_embed()
        await interaction.response.edit_message(embed=embed, view=dash_view)
