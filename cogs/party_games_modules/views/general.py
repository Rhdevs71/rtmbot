from ..common import *


class RoleQuantityModal(discord.ui.Modal):
    def __init__(self, game_cog, role_name, current_quantity, total_players, message_to_update_id, channel_id):
        super().__init__(title=f"Atur Jumlah {role_name}")
        self.game_cog = game_cog
        self.role_name = role_name
        self.total_players = total_players
        self.message_to_update_id = message_to_update_id
        self.channel_id = channel_id

        self.quantity_input = discord.ui.TextInput(
            label=f"Jumlah {role_name} (Max: {total_players})",
            placeholder=f"Masukkan jumlah {role_name} (saat ini: {current_quantity})",
            default=str(current_quantity),
            style=discord.TextStyle.short,
            custom_id="role_quantity",
            max_length=2,
            required=True
        )
        self.add_item(self.quantity_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        try:
            new_quantity = int(self.quantity_input.value)
            if new_quantity < 0:
                return await interaction.followup.send("Jumlah peran tidak boleh negatif.", ephemeral=True)
            if new_quantity > self.total_players:
                return await interaction.followup.send(f"Jumlah peran melebihi total pemain ({self.total_players}).", ephemeral=True)

            current_config = self.game_cog.global_werewolf_config.setdefault('default_config', {})
            current_roles = current_config.setdefault('roles', {})
            current_roles[self.role_name] = new_quantity
            save_json_to_root(self.game_cog.global_werewolf_config, 'data/global_werewolf_config.json')

            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Jumlah {self.role_name} diatur ke {new_quantity} oleh {interaction.user.display_name}.")

            try:
                channel = self.game_cog.bot.get_channel(self.channel_id)
                if channel:
                    message = await channel.fetch_message(self.message_to_update_id)
                    updated_view = WerewolfRoleSetupView(
                        self.game_cog,
                        self.channel_id,
                        self.total_players,
                        self.game_cog.global_werewolf_config.get('default_config', {})
                    )
                    await message.edit(embed=updated_view.create_embed(), view=updated_view)
                    print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Pesan setup Werewolf di channel {channel.name} diperbarui setelah modal submit.")
            except discord.NotFound:
                print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Pesan setup Werewolf tidak ditemukan untuk update setelah modal submit.")
            except Exception as e:
                print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Error update pesan setup Werewolf setelah modal submit: {e}")

            await interaction.followup.send(f"Jumlah **{self.role_name}** berhasil diatur ke `{new_quantity}`.", ephemeral=True)

        except ValueError:
            await interaction.followup.send("Input tidak valid. Harap masukkan angka.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Terjadi kesalahan: {e}", ephemeral=True)

class WerewolfRoleSetupView(discord.ui.View):
    def __init__(self, game_cog, channel_id, total_players, current_config):
        super().__init__(timeout=300)
        self.game_cog = game_cog
        self.channel_id = channel_id
        self.total_players = total_players
        self.current_roles_config = current_config.get('roles', {}).copy()

        self.available_roles = game_cog.werewolf_roles_data.get('roles', {})

        self._add_role_buttons()

        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] WerewolfRoleSetupView diinisialisasi untuk channel {channel_id}.")

    def _add_role_buttons(self):
        for item in list(self.children):
            if isinstance(item, discord.ui.Button) and item.custom_id.startswith("set_role_"):
                self.remove_item(item)

        roles_to_display = [role for role in self.available_roles.keys() if role != "Warga Polos"]
        roles_to_display.sort(key=lambda r: self.game_cog.werewolf_roles_data['roles'][r].get('order', 99))

        current_row = 0
        buttons_in_row = 0
        for i, role_name in enumerate(roles_to_display):
            current_value = self.current_roles_config.get(role_name, 0)
            button = discord.ui.Button(
                label=f"{role_name} ({current_value})",
                style=discord.ButtonStyle.primary,
                custom_id=f"set_role_{role_name}",
                row=current_row
            )
            button.callback = self._role_button_callback
            self.add_item(button)

            buttons_in_row += 1
            if buttons_in_row >= 5:
                current_row += 1
                buttons_in_row = 0
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Role buttons Werewolf ditambahkan.")

    async def _role_button_callback(self, interaction: discord.Interaction):
        role_name = interaction.data['custom_id'].replace("set_role_", "")
        current_quantity = self.current_roles_config.get(role_name, 0)

        message_to_update_id = interaction.message.id

        modal = RoleQuantityModal(
            self.game_cog,
            role_name,
            current_quantity,
            self.total_players,
            message_to_update_id,
            self.channel_id
        )
        await interaction.response.send_modal(modal)

    def calculate_balance(self):
        total_special_roles_count = sum(self.current_roles_config.values())
        werewolf_count = self.current_roles_config.get('Werewolf', 0) + self.current_roles_config.get('Alpha Werewolf', 0) + self.current_roles_config.get('Mata-Mata Werewolf', 0)
        villager_count = self.total_players - total_special_roles_count

        warnings = []
        if total_special_roles_count > self.total_players:
            warnings.append("⚠️ Jumlah peran khusus melebihi total pemain! Kurangi beberapa peran.")
        if werewolf_count == 0 and self.total_players > 0 and self.total_players >= 3:
            warnings.append("⛔ Tidak ada Werewolf! Game mungkin tidak valid atau membosankan.")
        if werewolf_count > 0 and werewolf_count >= (self.total_players / 2):
            warnings.append("⛔ Jumlah Werewolf terlalu banyak (>= 50% pemain)! Game mungkin tidak seimbang.")
        if villager_count < 0:
            warnings.append("⚠️ Jumlah Warga Polos murni negatif! Pastikan total peran khusus tidak melebihi total pemain.")
        if self.total_players < 3:
            warnings.append("⚠️ Jumlah pemain terlalu sedikit untuk distribusi peran yang bermakna.")
        if 3 <= self.total_players <= 8:
            if self.current_roles_config.get('Werewolf', 0) == 0 and self.current_roles_config.get('Alpha Werewolf', 0) == 0: warnings.append("⚠️ Disarankan ada setidaknya 1 Werewolf untuk 3-8 pemain.")
            if self.current_roles_config.get('Dokter', 0) == 0: warnings.append("⚠️ Disarankan ada setidaknya 1 Dokter untuk 3-8 pemain.")
            if self.current_roles_config.get('Peramal', 0) == 0: warnings.append("⚠️ Disarankan ada setidaknya 1 Peramal untuk 3-8 pemain.")


        return villager_count, warnings

    def create_embed(self):
        self.current_roles_config = self.game_cog.global_werewolf_config.get('default_config', {}).get('roles', {}).copy()

        villager_count, warnings = self.calculate_balance()

        embed = discord.Embed(
            title="🐺 Pengaturan Peran Werewolf (Global) 🐺",
            description=f"Total Pemain: **{self.total_players}**\n\nAtur jumlah peran untuk game ini dengan mengklik tombol peran:",
            color=discord.Color.blue()
        )

        roles_text = ""
        sorted_role_names = sorted(
            [role_name for role_name in self.available_roles.keys() if role_name != "Warga Polos"],
            key=lambda r: self.available_roles[r].get('order', 99)
        )

        for role_name in sorted_role_names:
            count = self.current_roles_config.get(role_name, 0)
            roles_text += f"- **{role_name}**: `{count}`\n"
        roles_text += f"- **Warga Polos**: `{max(0, villager_count)}` (Otomatis Dihitung)\n\n"

        if warnings:
            roles_text += "\n" + "\n".join(warnings)
            embed.color = discord.Color.red()
        else:
            embed.color = discord.Color.green()

        embed.add_field(name="Komposisi Peran Saat Ini", value=roles_text, inline=False)


        return embed

    @discord.ui.button(label="Selesai Mengatur", style=discord.ButtonStyle.success, custom_id="finish_role_setup", row=4)
    async def finish_setup_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Tombol 'Selesai Mengatur' diklik oleh {interaction.user.display_name}.")

        if not interaction.user.guild_permissions.manage_guild:
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Bukan admin server, blokir selesai pengaturan.")
            return await interaction.response.send_message("Hanya administrator server yang bisa menyelesaikan pengaturan peran.", ephemeral=True)

        await interaction.response.defer()

        self.current_roles_config = self.game_cog.global_werewolf_config.get('default_config', {}).get('roles', {}).copy()

        villager_count, warnings = self.calculate_balance()
        if warnings and any("⛔" in w for w in warnings):
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Peringatan kritis komposisi peran: {warnings}.")
            await interaction.followup.send("Ada masalah kritis dengan komposisi peran yang dipilih. Mohon perbaiki sebelum melanjutkan.", ephemeral=True)
            return

        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Konfigurasi peran global Werewolf sudah disimpan (oleh modal).")

        for item in self.children:
            item.disabled = True

        embed = interaction.message.embeds[0]
        embed.description = f"**Komposisi peran untuk game ini telah diatur (Global)!**\n\nTotal Pemain: **{self.total_players}**"
        embed.color = discord.Color.green()
        embed.set_footer(text="Host bisa gunakan !ww mulai untuk memulai game!")

        await interaction.message.edit(embed=embed, view=self)
        self.stop()
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Pengaturan Werewolf selesai, view dihentikan.")
