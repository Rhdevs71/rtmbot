from ..common import *


class AddFilterModal(discord.ui.Modal, title="Tambah Filter"):
    def __init__(self, cog_instance, filter_type):
        super().__init__()
        self.cog = cog_instance
        self.filter_type = filter_type
        self.item_to_add = discord.ui.TextInput(
            label=f"Masukkan {('kata' if filter_type == 'bad_words' else 'pola regex')} untuk ditambahkan",
            style=discord.TextStyle.paragraph
        )
        self.add_item(self.item_to_add)

    async def on_submit(self, interaction: discord.Interaction):
        filters = self.cog.get_guild_filters(interaction.guild_id)
        item = self.item_to_add.value.lower().strip()
        if item in filters[self.filter_type]:
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"❌ `{item}` sudah ada di filter.", color=self.cog.color_error), ephemeral=True)
        else:
            filters[self.filter_type].append(item)
            self.cog.save_filters()
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"✅ `{item}` berhasil ditambahkan ke filter.", color=self.cog.color_success), ephemeral=True)

class RemoveFilterModal(discord.ui.Modal, title="Hapus Filter"):
    def __init__(self, cog_instance, filter_type):
        super().__init__()
        self.cog = cog_instance
        self.filter_type = filter_type
        self.item_to_remove = discord.ui.TextInput(
            label=f"Masukkan {('kata' if filter_type == 'bad_words' else 'pola')} yang akan dihapus"
        )
        self.add_item(self.item_to_remove)

    async def on_submit(self, interaction: discord.Interaction):
        filters = self.cog.get_guild_filters(interaction.guild_id)
        item = self.item_to_remove.value.lower().strip()
        if item in filters[self.filter_type]:
            filters[self.filter_type].remove(item)
            self.cog.save_filters()
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"✅ `{item}` berhasil dihapus dari filter.", color=self.cog.color_success), ephemeral=True)
        else:
            await interaction.response.send_message(embed=self.cog._create_embed(description=f"❌ `{item}` tidak ditemukan di filter.", color=self.cog.color_error), ephemeral=True)

class FilterManageView(discord.ui.View):
    def __init__(self, cog_instance, author):
        super().__init__(timeout=180)
        self.cog = cog_instance
        self.author = author

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user == self.author

    @discord.ui.button(label="Tambah Kata Kasar", style=discord.ButtonStyle.primary, emoji="🤬")
    async def add_bad_word(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AddFilterModal(self.cog, "bad_words"))

    @discord.ui.button(label="Hapus Kata Kasar", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def remove_bad_word(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RemoveFilterModal(self.cog, "bad_words"))

    @discord.ui.button(label="Tambah Pola Link", style=discord.ButtonStyle.primary, emoji="🔗")
    async def add_link_pattern(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AddFilterModal(self.cog, "link_patterns"))

    @discord.ui.button(label="Hapus Pola Link", style=discord.ButtonStyle.danger, emoji="🔗")
    async def remove_link_pattern(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RemoveFilterModal(self.cog, "link_patterns"))

    @discord.ui.button(label="Lihat Semua Filter", style=discord.ButtonStyle.secondary, emoji="📋", row=2)
    async def view_filters(self, interaction: discord.Interaction, button: discord.ui.Button):
        filters = self.cog.get_guild_filters(interaction.guild_id)
        bad_words = ", ".join(f"`{w}`" for w in filters.get('bad_words', [])) or "Kosong"
        link_patterns = ", ".join(f"`{p}`" for p in filters.get('link_patterns', [])) or "Kosong"
        embed = self.cog._create_embed(title="Daftar Filter Aktif", color=self.cog.color_info)
        embed.add_field(name="🚫 Kata Kasar", value=bad_words[:1024], inline=False)
        embed.add_field(name="🔗 Pola Link", value=link_patterns[:1024], inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)
