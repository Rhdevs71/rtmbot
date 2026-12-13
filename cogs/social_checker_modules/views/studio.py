from ..common import *


class SocialFormatEditorModal(discord.ui.Modal, title="Edit Pesan Notifikasi"):
    def __init__(self, cog, target: dict, author: discord.Member, parent_view):
        super().__init__()
        self.cog = cog
        self.target = target
        self.author = author
        self.parent_view = parent_view

        current_content = target.get("content") or target.get("custom_template") or "@everyone {ai_hype}"
        current_title = target.get("card_title") or "[{judul}]({url})"
        current_desc = target.get("card_desc") or "{deskripsi}"
        current_btn = target.get("button_label") or ""

        self.content_input = discord.ui.TextInput(
            label="Pesan Notifikasi & Mention",
            default=current_content,
            placeholder="Contoh: @everyone {ai_hype}\nBisa isi: @everyone, @here, @Role, {ai_hype}, {judul}, {url}",
            style=discord.TextStyle.paragraph,
            max_length=1500,
            required=True
        )
        self.title_input = discord.ui.TextInput(
            label="Pola Judul Kartu",
            default=current_title,
            placeholder="Variabel: {judul}, {channel}, {creator}, {url}",
            max_length=256,
            required=True
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi Konten",
            default=current_desc,
            placeholder="Variabel: {deskripsi}, {judul}, {url}",
            style=discord.TextStyle.paragraph,
            max_length=1000,
            required=False
        )
        self.btn_input = discord.ui.TextInput(
            label="Label Tombol (Opsional)",
            default=current_btn,
            placeholder="Kosongkan untuk otomatis platform (cth: Tonton di YouTube)",
            max_length=80,
            required=False
        )

        self.add_item(self.content_input)
        self.add_item(self.title_input)
        self.add_item(self.desc_input)
        self.add_item(self.btn_input)

    async def on_submit(self, interaction: discord.Interaction):
        new_content = self.content_input.value.strip()
        self.target["content"] = new_content
        self.target["custom_template"] = new_content

        # Keep mention_role in sync when user removes @everyone/@here/role from template
        if "@everyone" in new_content:
            self.target["mention_role"] = "@everyone"
        elif "@here" in new_content:
            self.target["mention_role"] = "@here"
        else:
            role_match = re.search(r'<@&(\d+)>', new_content)
            if role_match:
                self.target["mention_role"] = role_match.group(1)
            elif "{mention_role}" not in new_content and "{role}" not in new_content:
                self.target["mention_role"] = "none"

        self.target["card_title"] = self.title_input.value.strip()
        self.target["card_desc"] = self.desc_input.value.strip()
        val_btn = self.btn_input.value.strip()
        self.target["button_label"] = val_btn if val_btn else None

        self.cog._save_config()
        self.parent_view.update_components()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)

class SocialCheckerStudioView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, platform_filter: Optional[str] = None, initial_target: Optional[dict] = None):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.platform_filter = platform_filter
        self.target = initial_target
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Menu ini hanya dapat diakses oleh moderator yang memanggilnya.", ephemeral=True)
            return False
        return True

    def get_targets(self) -> list:
        targets = self.cog.config.get("targets", [])
        if self.platform_filter:
            targets = [t for t in targets if t.get("platform") == self.platform_filter]
        if self.guild:
            guild_targets = [t for t in targets if t.get("target_guild_id") == self.guild.id]
            if guild_targets:
                return guild_targets
        return targets

    def update_components(self):
        self.clear_items()
        targets = self.get_targets()

        if targets:
            if not self.target or self.target not in targets:
                self.target = targets[0]

            options = []
            for t in targets[:25]:
                plat_code = t.get("platform", "youtube")
                p_name = "YouTube" if plat_code == "youtube" else ("TikTok" if plat_code == "tiktok" else "Instagram")
                d_name = t.get("display_name", t.get("identifier"))
                is_selected = (self.target and self.target.get("id") == t.get("id"))
                options.append(discord.SelectOption(
                    label=d_name[:80],
                    description=f"{p_name} ({t.get('identifier')[:40]})",
                    value=t.get("id", t.get("identifier")),
                    default=is_selected
                ))

            target_select = discord.ui.Select(
                placeholder="Pilih target yang ingin diatur",
                options=options,
                row=0
            )
            target_select.callback = self.target_select_callback
            self.add_item(target_select)

        if self.target:
            channel_select = discord.ui.ChannelSelect(
                channel_types=[discord.ChannelType.text],
                placeholder="Pilih kanal tujuan di Discord",
                min_values=1,
                max_values=1,
                row=1
            )
            channel_select.callback = self.channel_select_callback
            self.add_item(channel_select)

            btn_format = discord.ui.Button(label="Ubah Teks", style=discord.ButtonStyle.primary, row=2)
            btn_format.callback = self.btn_format_callback
            self.add_item(btn_format)

            use_card = self.target.get("use_card", True)
            card_lbl = "Gaya: Kartu" if use_card else "Gaya: Teks"
            btn_card = discord.ui.Button(label=card_lbl, style=discord.ButtonStyle.secondary, row=2)
            btn_card.callback = self.btn_card_callback
            self.add_item(btn_card)

            btn_test = discord.ui.Button(label="Tes Kirim", style=discord.ButtonStyle.success, row=2)
            btn_test.callback = self.btn_test_callback
            self.add_item(btn_test)

            is_active = self.target.get("enabled", True)
            status_lbl = "Status: Aktif" if is_active else "Status: Dijeda"
            btn_status = discord.ui.Button(label=status_lbl, style=discord.ButtonStyle.secondary, row=2)
            btn_status.callback = self.btn_status_callback
            self.add_item(btn_status)

            btn_delete = discord.ui.Button(label="Hapus", style=discord.ButtonStyle.danger, row=2)
            btn_delete.callback = self.btn_delete_callback
            self.add_item(btn_delete)

            btn_clearcache = discord.ui.Button(label="🧹 Bersihkan Cache", style=discord.ButtonStyle.secondary, row=3)
            btn_clearcache.callback = self.btn_clearcache_callback
            self.add_item(btn_clearcache)

    def build_embed(self) -> discord.Embed:
        if not self.target:
            embed = discord.Embed(
                title="Pengaturan Notifikasi Media Sosial",
                description="Belum ada channel atau akun yang dipantau.\nGunakan `/social add` untuk menambahkan pemantauan baru.",
                color=0x5865F2
            )
            return embed

        platform = self.target.get("platform", "youtube").capitalize()
        name = self.target.get("display_name", self.target.get("identifier"))
        ident = self.target.get("identifier")
        ch_id = self.target.get("target_channel_id")
        ch_str = f"<#{ch_id}>" if ch_id else "Belum diatur"

        content_val = self.target.get("content") or self.target.get("custom_template") or "@everyone {ai_hype}"
        title_tmpl = self.target.get("card_title") or "[{judul}]({url})"
        desc_tmpl = self.target.get("card_desc") or "{deskripsi}"
        target_plat = self.target.get("platform")
        if target_plat == "tiktok":
            default_btn = "Buka di TikTok"
        elif target_plat == "instagram":
            default_btn = "Buka di Instagram"
        else:
            default_btn = "Tonton di YouTube"
        btn_label = self.target.get("button_label") or default_btn
        use_card = self.target.get("use_card", True)
        card_status = "Kartu" if use_card else "Teks biasa"
        is_enabled = self.target.get("enabled", True)
        status_str = "Aktif" if is_enabled else "Dijeda"

        embed = discord.Embed(
            title=f"Pengaturan Notifikasi {platform}: {name}",
            description=(
                f"**ID Target:** `{ident}`\n"
                f"**Status:** {status_str}\n"
                f"**Kanal Tujuan:** {ch_str}\n"
                f"**Gaya Tampilan:** `{card_status}`\n\n"
                f"**Isi Pesan Biasa:**\n> {content_val}\n\n"
                f"**Judul Utama:**\n> `{title_tmpl}`\n"
                f"**Deskripsi Utama:**\n> `{desc_tmpl}`\n"
                f"**Label Tombol:** `{btn_label}`"
            ),
            color=0x00F2FE if self.target.get("platform") == "tiktok" else 0xFF0000
        )
        embed.set_footer(text="Gunakan tombol di bawah untuk mengubah setelan.")
        return embed

    async def target_select_callback(self, interaction: discord.Interaction):
        selected_val = interaction.data["values"][0]
        targets = self.get_targets()
        found = next((t for t in targets if t.get("id") == selected_val or t.get("identifier") == selected_val), None)
        if found:
            self.target = found
            self.update_components()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def channel_select_callback(self, interaction: discord.Interaction):
        selected_channel_id = int(interaction.data["values"][0])
        self.target["target_channel_id"] = selected_channel_id
        if interaction.guild:
            self.target["target_guild_id"] = interaction.guild.id
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_format_callback(self, interaction: discord.Interaction):
        modal = SocialFormatEditorModal(self.cog, self.target, self.author, self)
        await interaction.response.send_modal(modal)

    async def btn_card_callback(self, interaction: discord.Interaction):
        curr = self.target.get("use_card", True)
        self.target["use_card"] = not curr
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_status_callback(self, interaction: discord.Interaction):
        curr = self.target.get("enabled", True)
        self.target["enabled"] = not curr
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_test_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ch_id = self.target.get("target_channel_id")
        ch = interaction.guild.get_channel(ch_id) if ch_id and interaction.guild else None
        if not ch:
            return await interaction.followup.send("Kanal tujuan belum diatur atau tidak ditemukan.", ephemeral=True)

        plat = self.target.get("platform", "youtube")
        d_name = self.target.get("display_name", self.target.get("identifier"))
        if plat == "tiktok":
            target_ident = normalize_tiktok_username(self.target.get("identifier"))
            sample_url = f"https://www.tiktok.com/@{target_ident}"
            sample_thumb = "https://images.unsplash.com/photo-1611162618071-b39a2ec055fb?w=800"
        elif plat == "instagram":
            target_ident = normalize_instagram_username(self.target.get("identifier"))
            sample_url = f"https://www.instagram.com/{target_ident}/"
            sample_thumb = "https://images.unsplash.com/photo-1611262588024-d12430b98920?w=800"
        else:
            sample_url = "https://www.youtube.com"
            sample_thumb = "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=800"
        sample_item = {
            "video_id": "test_sample_" + str(uuid.uuid4())[:6],
            "title": f"Uji Coba Konten {d_name}",
            "description": "Pesan uji coba notifikasi otomatis. Pengaturan berhasil disimpan.",
            "url": sample_url,
            "thumbnail": sample_thumb,
            "published": datetime.now(timezone.utc).isoformat(),
            "uploader": d_name,
            "duration": "01:00",
            "is_live": False
        }

        success = await self.cog._send_content_card(self.target, sample_item)
        if success:
            await interaction.followup.send(f"Notifikasi uji coba berhasil dikirim ke {ch.mention}.", ephemeral=True)
        else:
            await interaction.followup.send(f"Gagal mengirim notifikasi uji coba ke {ch.mention}.", ephemeral=True)

    async def btn_delete_callback(self, interaction: discord.Interaction):
        t_id = self.target.get("id") or self.target.get("identifier")
        d_name = self.target.get("display_name", self.target.get("identifier"))
        self.cog.config["targets"] = [t for t in self.cog.config.get("targets", []) if (t.get("id") != t_id and t.get("identifier") != t_id)]
        self.cog._save_config()
        self.target = None
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"Pemantauan untuk {d_name} berhasil dihapus.", ephemeral=True)

    async def btn_clearcache_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        plat = self.target.get("platform")
        ident = self.target.get("identifier")
        d_name = self.target.get("display_name", ident)
        count = await self.cog._clear_target_cache(plat, ident)
        await interaction.followup.send(
            f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk **{d_name}** ({plat.capitalize()})!\n"
            f"Pemeriksaan berikutnya akan mendeteksi ulang postingan/konten terbaru.",
            ephemeral=True
        )
