from ..common import *


class DynamicRoleSelect(discord.ui.Select):
    def __init__(self, roles_data, custom_id, placeholder_text="✨ Pilih role yang ingin kamu ambil", rule_type="free"):
        options = []
        for role_id_str, data in roles_data.items():
            desc = data.get('description', None)
            options.append(discord.SelectOption(
                label=data['label'],
                emoji=data.get('emoji', None),
                value=role_id_str,
                description=desc
            ))
        self.roles_data = roles_data
        self.rule_type = rule_type
        super().__init__(
            placeholder=placeholder_text,
            min_values=1,
            max_values=1,
            options=options,
            custom_id=custom_id
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if not guild:
            return await interaction.followup.send("❌ Interaksi ini hanya dapat digunakan di server.", ephemeral=True)

        member = interaction.user
        if not isinstance(member, discord.Member):
            member = guild.get_member(interaction.user.id)
            if not member:
                try:
                    member = await guild.fetch_member(interaction.user.id)
                except Exception:
                    member = interaction.user

        bot_member = guild.me or guild.get_member(interaction.client.user.id)
        if bot_member and not bot_member.guild_permissions.manage_roles:
            return await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Izin Bot Kurang",
                    description="Bot tidak memiliki izin **Manage Roles** di server ini. Hubungi administrator server.",
                    color=0xED4245
                ),
                ephemeral=True
            )

        if not self.values:
            return await interaction.followup.send("❌ Tidak ada role yang dipilih.", ephemeral=True)

        chosen_id = int(self.values[0])
        chosen_role = guild.get_role(chosen_id)
        if not chosen_role:
            return await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Role Tidak Ditemukan",
                    description="Role yang dipilih tidak ditemukan di server.",
                    color=0xED4245
                ),
                ephemeral=True
            )

        if bot_member and chosen_role.position >= bot_member.top_role.position:
            return await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Posisi Role Terlalu Tinggi",
                    description=f"Role **{chosen_role.name}** berada di atas atau sejajar dengan role tertinggi bot. Silakan posisikan role bot di atas role tersebut pada Server Settings.",
                    color=0xED4245
                ),
                ephemeral=True
            )

        role_info = self.roles_data.get(str(chosen_id), {})
        is_exclusive = role_info.get("exclusive", False) or (self.rule_type == "exclusive")

        try:
            if chosen_role in member.roles:
                if is_exclusive:
                    embed = discord.Embed(
                        title="ℹ️ Role Sudah Terpasang",
                        description=f"Kamu sudah memiliki role **{chosen_role.name}**!\n\n*(Role kategori ini wajib dipilih salah satu. Jika ingin berganti, silakan pilih role opsi lain)*",
                        color=0x5865F2
                    )
                else:
                    await member.remove_roles(chosen_role, reason="Role Panel Copot Role")
                    embed = discord.Embed(
                        title="➖ Role Dilepas",
                        description=f"Role **{chosen_role.name}** berhasil dilepas dari akunmu.",
                        color=0xFEE75C
                    )
            else:
                if is_exclusive:
                    other_roles = []
                    for r_id_str, r_meta in self.roles_data.items():
                        r_id = int(r_id_str)
                        if r_id != chosen_id and (r_meta.get("exclusive", False) or self.rule_type == "exclusive"):
                            r_obj = guild.get_role(r_id)
                            if r_obj and r_obj in member.roles:
                                other_roles.append(r_obj)
                    if other_roles:
                        await member.remove_roles(*other_roles, reason="Role Panel Saling Ganti")
                    await member.add_roles(chosen_role, reason="Role Panel Ambil Role")
                    if other_roles:
                        old_names = ", ".join(f"`{r.name}`" for r in other_roles)
                        embed = discord.Embed(
                            title="✅ Role Berhasil Dipasang",
                            description=f"Role kamu sekarang: **{chosen_role.name}**\n\n*(Role {old_names} otomatis digantikan)*",
                            color=0x57F287
                        )
                    else:
                        embed = discord.Embed(
                            title="✅ Role Berhasil Dipasang",
                            description=f"Role **{chosen_role.name}** berhasil ditambahkan ke akunmu!",
                            color=0x57F287
                        )
                else:
                    await member.add_roles(chosen_role, reason="Role Panel Ambil Role")
                    embed = discord.Embed(
                        title="✅ Role Berhasil Dipasang",
                        description=f"Role **{chosen_role.name}** berhasil ditambahkan ke akunmu!",
                        color=0x57F287
                    )
            embed.set_footer(text=f"Diperbarui untuk {member.display_name}")
            await interaction.followup.send(embed=embed, ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Izin Kurang",
                    description=f"Bot tidak memiliki izin untuk mengatur role **{chosen_role.name}**. Pastikan posisi role bot berada di atas role tersebut.",
                    color=0xED4245
                ),
                ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Terjadi Kesalahan",
                    description=f"Gagal memproses role: {e}",
                    color=0xED4245
                ),
                ephemeral=True
            )

class DynamicRoleButton(discord.ui.Button):
    def __init__(self, role_id_str, data, message_id, rule_type="free"):
        super().__init__(
            label=data['label'],
            emoji=data.get('emoji', None),
            style=discord.ButtonStyle.secondary,
            custom_id=f"rolebtn_{message_id}_{role_id_str}"
        )
        self.role_id = int(role_id_str)
        self.message_id = str(message_id)
        self.rule_type = rule_type
        self.data = data

    async def callback(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if not guild:
            return await interaction.followup.send("❌ Interaksi ini hanya dapat digunakan di server.", ephemeral=True)

        member = interaction.user
        if not isinstance(member, discord.Member):
            member = guild.get_member(interaction.user.id)
            if not member:
                try:
                    member = await guild.fetch_member(interaction.user.id)
                except Exception:
                    member = interaction.user

        role = guild.get_role(self.role_id)
        if not role:
            return await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Role Tidak Ditemukan",
                    description="Role tidak ditemukan di server.",
                    color=0xED4245
                ),
                ephemeral=True
            )

        bot_member = guild.me or guild.get_member(interaction.client.user.id)
        if bot_member and not bot_member.guild_permissions.manage_roles:
            return await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Izin Bot Kurang",
                    description="Bot tidak memiliki izin **Manage Roles** di server ini. Hubungi administrator server.",
                    color=0xED4245
                ),
                ephemeral=True
            )

        if bot_member and role.position >= bot_member.top_role.position:
            return await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Posisi Role Terlalu Tinggi",
                    description=f"Role **{role.name}** berada di atas atau sejajar dengan role tertinggi bot. Silakan posisikan role bot di atas role tersebut pada Server Settings.",
                    color=0xED4245
                ),
                ephemeral=True
            )

        role_info = self.data or (getattr(self.view, "roles_data", {}).get(str(self.role_id), {}) if hasattr(self, "view") else {})
        is_exclusive = role_info.get("exclusive", False) or (self.rule_type == "exclusive")

        try:
            if role in member.roles:
                if is_exclusive:
                    embed = discord.Embed(
                        title="ℹ️ Role Sudah Terpasang",
                        description=f"Kamu sudah memiliki role **{role.name}**!\n\n*(Role kategori ini wajib dipilih salah satu. Jika ingin berganti, silakan klik role opsi lain)*",
                        color=0x5865F2
                    )
                else:
                    await member.remove_roles(role, reason="Role Panel Copot Role")
                    embed = discord.Embed(
                        title="➖ Role Dilepas",
                        description=f"Role **{role.name}** berhasil dilepas dari akunmu.",
                        color=0xFEE75C
                    )
            else:
                if is_exclusive:
                    panel_roles = getattr(self.view, "roles_data", {})
                    other_roles = []
                    for r_id_str, r_meta in panel_roles.items():
                        r_id = int(r_id_str)
                        if r_id != self.role_id and (r_meta.get("exclusive", False) or self.rule_type == "exclusive"):
                            r_obj = guild.get_role(r_id)
                            if r_obj and r_obj in member.roles:
                                other_roles.append(r_obj)
                    if other_roles:
                        await member.remove_roles(*other_roles, reason="Role Panel Saling Ganti")
                    await member.add_roles(role, reason="Role Panel Ambil Role")
                    if other_roles:
                        old_names = ", ".join(f"`{r.name}`" for r in other_roles)
                        embed = discord.Embed(
                            title="✅ Role Berhasil Dipasang",
                            description=f"Role kamu sekarang: **{role.name}**\n\n*(Role {old_names} otomatis digantikan)*",
                            color=0x57F287
                        )
                    else:
                        embed = discord.Embed(
                            title="✅ Role Berhasil Dipasang",
                            description=f"Role **{role.name}** berhasil ditambahkan ke akunmu!",
                            color=0x57F287
                        )
                else:
                    await member.add_roles(role, reason="Role Panel Ambil Role")
                    embed = discord.Embed(
                        title="✅ Role Berhasil Dipasang",
                        description=f"Role **{role.name}** berhasil ditambahkan ke akunmu!",
                        color=0x57F287
                    )
            embed.set_footer(text=f"Diperbarui untuk {member.display_name}")
            await interaction.followup.send(embed=embed, ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Izin Kurang",
                    description=f"Bot tidak memiliki izin untuk memberikan/mencabut role **{role.name}**. Pastikan posisi role bot berada di atas role tersebut.",
                    color=0xED4245
                ),
                ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Terjadi Kesalahan",
                    description=f"Gagal memproses role: {e}",
                    color=0xED4245
                ),
                ephemeral=True
            )

class DynamicRoleView(discord.ui.View):
    def __init__(self, mode, roles_data, message_id, placeholder_text="✨ Pilih role yang ingin kamu ambil", rule_type="free"):
        super().__init__(timeout=None)
        self.roles_data = roles_data or {}
        self.message_id = str(message_id)
        self.mode = mode
        self.placeholder_text = placeholder_text
        self.rule_type = rule_type
        if not self.roles_data:
            empty_btn = discord.ui.Button(label="Belum ada role yang ditambahkan", disabled=True, style=discord.ButtonStyle.secondary, custom_id=f"roleempty_{message_id}")
            self.add_item(empty_btn)
            return
        if mode == "select":
            self.add_item(DynamicRoleSelect(self.roles_data, f"roleselect_{message_id}", placeholder_text, rule_type))
        elif mode == "button":
            for role_id_str, data in self.roles_data.items():
                self.add_item(DynamicRoleButton(role_id_str, data, message_id, rule_type))
