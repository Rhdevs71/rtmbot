from ..common import *

from .studio import SocialFormatEditorModal


class TikTokAddAccountModal(discord.ui.Modal, title="Tambah Akun TikTok"):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, parent_view):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.author = author
        self.parent_view = parent_view

        self.username_input = discord.ui.TextInput(
            label="Username / Link Akun TikTok",
            placeholder="Contoh: @khaby.lame atau https://www.tiktok.com/@khaby.lame",
            max_length=100,
            required=True
        )
        self.add_item(self.username_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        raw_user = self.username_input.value.strip()
        clean_user = await async_resolve_tiktok_username(raw_user)
        if not clean_user:
            return await interaction.followup.send("Nama pengguna atau tautan akun TikTok tidak valid.", ephemeral=True)

        found_existing = None
        for t in self.cog.config.get("targets", []):
            if t.get("platform") == "tiktok" and t.get("identifier", "").lower() == clean_user.lower():
                found_existing = t
                break

        if found_existing:
            self.parent_view.target = found_existing
            self.parent_view.update_components()
            await interaction.followup.send(f"Akun TikTok **@{clean_user}** sudah terdaftar dalam pemantauan.", ephemeral=True)
            return

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "tiktok",
            "identifier": clean_user,
            "display_name": clean_user,
            "sec_uid": None,
            "target_guild_id": self.guild.id if self.guild else None,
            "target_channel_id": interaction.channel_id,
            "content": "@everyone {ai_hype}",
            "custom_template": "@everyone {ai_hype}",
            "card_title": "[{judul}]({url})",
            "card_desc": "{deskripsi}",
            "button_label": None,
            "use_card": True,
            "enabled": True,
            "video_enabled": True,
            "live_enabled": True,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        self.cog.config["targets"].append(new_target)
        self.cog._save_config()

        current_items = await self.cog._fetch_tiktok_content(clean_user)
        for it in current_items:
            if it.get("sec_uid") and not new_target.get("sec_uid"):
                new_target["sec_uid"] = it["sec_uid"]
            if it.get("creator") and new_target.get("display_name") == clean_user:
                new_target["display_name"] = it["creator"]
            if not it.get("is_live") and it["video_id"] not in self.cog.cache["posted_ids"]:
                self.cog.cache["posted_ids"].append(it["video_id"])
        self.cog._save_config()
        self.cog._save_cache()

        self.parent_view.target = new_target
        self.parent_view.update_components()
        await interaction.edit_original_response(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send(f"Berhasil menambahkan akun TikTok **@{clean_user}**!", ephemeral=True)

class TikTokStudioView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, initial_target: Optional[dict] = None):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.target = initial_target
        self.update_components()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("Menu konfigurasi ini hanya dapat diakses oleh pemanggil.", ephemeral=True)
            return False
        return True

    def get_targets(self) -> list:
        targets = [t for t in self.cog.config.get("targets", []) if t.get("platform") == "tiktok"]
        if self.guild:
            g_targets = [t for t in targets if t.get("target_guild_id") == self.guild.id]
            if g_targets:
                return g_targets
        return targets

    def update_components(self):
        self.clear_items()
        targets = self.get_targets()

        if targets:
            if not self.target or self.target not in targets:
                self.target = targets[0]

            options = []
            for t in targets[:25]:
                d_name = t.get("display_name", t.get("identifier"))
                ident = t.get("identifier")
                vid_st = "V:ON" if t.get("video_enabled", True) else "V:OFF"
                live_st = "L:ON" if t.get("live_enabled", True) else "L:OFF"
                desc = f"@{ident} ({vid_st} | {live_st})"
                is_selected = (self.target and self.target.get("id") == t.get("id"))
                options.append(discord.SelectOption(
                    label=d_name[:80],
                    description=desc[:100],
                    value=t.get("id", ident),
                    default=is_selected,
                    emoji="🎵"
                ))

            target_select = discord.ui.Select(
                placeholder="Pilih Akun TikTok yang Ingin Diatur",
                options=options,
                row=0
            )
            target_select.callback = self.target_select_callback
            self.add_item(target_select)

        if self.target:
            channel_select = discord.ui.ChannelSelect(
                channel_types=[discord.ChannelType.text],
                placeholder="Pilih Kanal Discord untuk Notifikasi",
                min_values=1,
                max_values=1,
                row=1
            )
            channel_select.callback = self.channel_select_callback
            self.add_item(channel_select)

            video_active = self.target.get("video_enabled", True)
            btn_video = discord.ui.Button(
                label=f"🎬 Video: {'AKTIF' if video_active else 'MATI'}",
                style=discord.ButtonStyle.success if video_active else discord.ButtonStyle.secondary,
                row=2
            )
            btn_video.callback = self.btn_video_callback
            self.add_item(btn_video)

            live_active = self.target.get("live_enabled", True)
            btn_live = discord.ui.Button(
                label=f"🔴 Live: {'AKTIF' if live_active else 'MATI'}",
                style=discord.ButtonStyle.success if live_active else discord.ButtonStyle.secondary,
                row=2
            )
            btn_live.callback = self.btn_live_callback
            self.add_item(btn_live)

            use_card = self.target.get("use_card", True)
            btn_card = discord.ui.Button(
                label=f"🎨 Gaya: {'Kartu' if use_card else 'Teks'}",
                style=discord.ButtonStyle.secondary,
                row=3
            )
            btn_card.callback = self.btn_card_callback
            self.add_item(btn_card)

            btn_format = discord.ui.Button(
                label="✏️ Edit Pesan",
                style=discord.ButtonStyle.secondary,
                row=3
            )
            btn_format.callback = self.btn_format_callback
            self.add_item(btn_format)

            is_active = self.target.get("enabled", True)
            btn_status = discord.ui.Button(
                label=f"⏸️ {'Status: Aktif' if is_active else 'Status: Dijeda'}",
                style=discord.ButtonStyle.success if is_active else discord.ButtonStyle.secondary,
                row=3
            )
            btn_status.callback = self.btn_status_callback
            self.add_item(btn_status)

            btn_test = discord.ui.Button(
                label="🧪 Tes Kirim",
                style=discord.ButtonStyle.primary,
                row=3
            )
            btn_test.callback = self.btn_test_callback
            self.add_item(btn_test)

            btn_add = discord.ui.Button(
                label="➕ Tambah Akun",
                style=discord.ButtonStyle.success,
                row=4
            )
            btn_add.callback = self.btn_add_callback
            self.add_item(btn_add)

            btn_delete = discord.ui.Button(
                label="🗑️ Hapus Akun",
                style=discord.ButtonStyle.danger,
                row=4
            )
            btn_delete.callback = self.btn_delete_callback
            self.add_item(btn_delete)

            btn_clearcache = discord.ui.Button(
                label="🧹 Bersihkan Cache",
                style=discord.ButtonStyle.secondary,
                row=4
            )
            btn_clearcache.callback = self.btn_clearcache_callback
            self.add_item(btn_clearcache)

            btn_hub = discord.ui.Button(
                label="🌐 Hub",
                style=discord.ButtonStyle.primary,
                row=4
            )
            btn_hub.callback = self.btn_hub_callback
            self.add_item(btn_hub)
        else:
            btn_add = discord.ui.Button(
                label="➕ Tambah Akun TikTok Baru",
                style=discord.ButtonStyle.success,
                row=0
            )
            btn_add.callback = self.btn_add_callback
            self.add_item(btn_add)

            btn_hub = discord.ui.Button(
                label="🌐 Kembali ke Hub",
                style=discord.ButtonStyle.secondary,
                row=1
            )
            btn_hub.callback = self.btn_hub_callback
            self.add_item(btn_hub)

    def build_embed(self) -> discord.Embed:
        if not self.target:
            embed = discord.Embed(
                title="🎵 Studio Konfigurasi TikTok",
                description="Belum ada akun TikTok yang dipantau di server ini.\nKlik tombol **➕ Tambah Akun TikTok Baru** di bawah untuk mulai memantau.",
                color=0x00F2FE
            )
            return embed

        name = self.target.get("display_name", self.target.get("identifier"))
        ident = self.target.get("identifier")
        ch_id = self.target.get("target_channel_id")
        ch_str = f"<#{ch_id}>" if ch_id else "*(Belum diatur)*"

        video_st = "🟢 Aktif" if self.target.get("video_enabled", True) else "🔴 Mati"
        live_st = "🟢 Aktif" if self.target.get("live_enabled", True) else "🔴 Mati"

        content_val = self.target.get("content") or self.target.get("custom_template") or "@everyone {ai_hype}"
        card_st = "Kartu" if self.target.get("use_card", True) else "Teks Biasa"
        is_active = self.target.get("enabled", True)
        status_st = "🟢 Berjalan (Aktif)" if is_active else "⏸️ Dijeda"
        card_title = self.target.get("card_title", "[{judul}]({url})")
        card_desc = self.target.get("card_desc", "{deskripsi}")

        embed = discord.Embed(
            title=f"🎵 All-in-One Studio TikTok: @{ident}",
            description=(
                f"**Nama Akun:** **{name}**\n"
                f"**Status Pemantauan:** {status_st}\n"
                f"**Kanal Tujuan Discord:** {ch_str}\n"
                f"**Gaya Tampilan Pesan:** `{card_st}`\n\n"
                f"**Filter Konten:**\n"
                f"• 🎬 Video Feed: **{video_st}**\n"
                f"• 🔴 Live Streaming: **{live_st}**\n\n"
                f"**Pesan Notifikasi:**\n"
                f"• 💬 Format Pesan: `{content_val}`\n"
                f"• 🏷️ Pola Judul: `{card_title}`\n"
                f"• 📝 Pola Deskripsi: `{card_desc}`"
            ),
            color=0x00F2FE
        )
        embed.set_footer(text="Gunakan tombol di bawah. Klik 'Edit Pesan' untuk mengatur teks, mention, dan AI Hype.")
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

    async def btn_video_callback(self, interaction: discord.Interaction):
        curr = self.target.get("video_enabled", True)
        self.target["video_enabled"] = not curr
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_live_callback(self, interaction: discord.Interaction):
        curr = self.target.get("live_enabled", True)
        self.target["live_enabled"] = not curr
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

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

    async def btn_format_callback(self, interaction: discord.Interaction):
        modal = SocialFormatEditorModal(self.cog, self.target, self.author, self)
        await interaction.response.send_modal(modal)

    async def btn_add_callback(self, interaction: discord.Interaction):
        modal = TikTokAddAccountModal(self.cog, self.guild, self.author, self)
        await interaction.response.send_modal(modal)

    async def btn_delete_callback(self, interaction: discord.Interaction):
        t_id = self.target.get("id") or self.target.get("identifier")
        d_name = self.target.get("display_name", self.target.get("identifier"))
        self.cog.config["targets"] = [t for t in self.cog.config.get("targets", []) if (t.get("id") != t_id and t.get("identifier") != t_id)]
        self.cog._save_config()
        self.target = None
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"Akun TikTok **{d_name}** berhasil dihapus dari pemantauan.", ephemeral=True)

    async def btn_test_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ch_id = self.target.get("target_channel_id")
        ch = interaction.guild.get_channel(ch_id) if ch_id and interaction.guild else None
        if not ch:
            return await interaction.followup.send("Kanal tujuan belum diatur atau tidak ditemukan di server ini.", ephemeral=True)

        clean_user = self.target.get("identifier")
        items = await self.cog._fetch_tiktok_content(clean_user, self.target.get("sec_uid"))
        test_item = items[0] if items else None
        if not test_item:
            test_item = {
                "video_id": f"test_tt_{clean_user}",
                "title": f"Video Terbaru @{clean_user}",
                "description": f"Halo semua! Ini adalah simulasi uji coba notifikasi TikTok untuk akun @{clean_user}.",
                "creator": self.target.get("display_name", clean_user),
                "url": f"https://www.tiktok.com/@{clean_user}",
                "thumbnail": "https://images.unsplash.com/photo-1611162618071-b39a2ec055fb?w=800",
                "is_live": False,
                "force_test": True,
            }
        else:
            test_item = dict(test_item)
            test_item["force_test"] = True

        sent = await self.cog._send_content_card(self.target, test_item)
        if sent:
            await interaction.followup.send(f"Berhasil mengirimkan preview notifikasi ke {ch.mention}!", ephemeral=True)
        else:
            await interaction.followup.send(f"Gagal mengirim preview ke {ch.mention}. Pastikan izin bot mencukupi.", ephemeral=True)

    async def btn_clearcache_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ident = self.target.get("identifier")
        d_name = self.target.get("display_name", ident)
        count = await self.cog._clear_target_cache("tiktok", ident)
        await interaction.followup.send(
            f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk TikTok **@{d_name}**!\n"
            f"Pemeriksaan berikutnya akan otomatis mendeteksi ulang video/live terbaru.",
            ephemeral=True
        )

    async def btn_hub_callback(self, interaction: discord.Interaction):
        from .hub import MasterSocialHubView
        hub_view = MasterSocialHubView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=hub_view.build_embed(), view=hub_view)
