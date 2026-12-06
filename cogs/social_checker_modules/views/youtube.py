from ..common import *

from .studio import SocialFormatEditorModal


class YouTubeAddAccountModal(discord.ui.Modal, title="Tambah Channel YouTube"):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, parent_view):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.author = author
        self.parent_view = parent_view

        self.channel_input = discord.ui.TextInput(
            label="Channel ID / Handle / Link YouTube",
            placeholder="Contoh: @MrBeast, UCX6OQ3DkcsbYNE6H8uQQuVA, atau link channel",
            max_length=150,
            required=True
        )
        self.add_item(self.channel_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        raw_ident = self.channel_input.value.strip()
        cid, name = await self.cog._resolve_youtube_channel(raw_ident)
        if not cid:
            return await interaction.followup.send("Channel YouTube tidak valid atau tidak ditemukan.", ephemeral=True)

        found_existing = None
        for t in self.cog.config.get("targets", []):
            if t.get("platform") == "youtube" and t.get("identifier") == cid:
                found_existing = t
                break

        if found_existing:
            self.parent_view.target = found_existing
            self.parent_view.update_components()
            await interaction.followup.send(f"Channel **{name}** (`{cid}`) sudah terdaftar dalam pemantauan.", ephemeral=True)
            return

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "youtube",
            "identifier": cid,
            "display_name": name,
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
            "shorts_enabled": True,
            "community_enabled": True,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        self.cog.config["targets"].append(new_target)
        self.cog._save_config()

        current_items = await self.cog._fetch_youtube_content(cid)
        for it in current_items:
            if not it.get("is_live") and it["video_id"] not in self.cog.cache["posted_ids"]:
                self.cog.cache["posted_ids"].append(it["video_id"])
        self.cog._save_cache()

        self.parent_view.target = new_target
        self.parent_view.update_components()
        await interaction.edit_original_response(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send(f"Berhasil menambahkan channel YouTube **{name}**!", ephemeral=True)

class YouTubeStudioView(discord.ui.View):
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
        targets = [t for t in self.cog.config.get("targets", []) if t.get("platform") == "youtube"]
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
                short_st = "S:ON" if t.get("shorts_enabled", True) else "S:OFF"
                desc = f"{ident[:30]} ({vid_st} | {live_st} | {short_st})"
                is_selected = (self.target and self.target.get("id") == t.get("id"))
                options.append(discord.SelectOption(
                    label=d_name[:80],
                    description=desc[:100],
                    value=t.get("id", ident),
                    default=is_selected,
                    emoji="▶️"
                ))

            target_select = discord.ui.Select(
                placeholder="Pilih Channel YouTube yang Ingin Diatur",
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
                label=f"📹 Video: {'AKTIF' if video_active else 'MATI'}",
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

            shorts_active = self.target.get("shorts_enabled", True)
            btn_shorts = discord.ui.Button(
                label=f"⚡ Shorts: {'AKTIF' if shorts_active else 'MATI'}",
                style=discord.ButtonStyle.success if shorts_active else discord.ButtonStyle.secondary,
                row=2
            )
            btn_shorts.callback = self.btn_shorts_callback
            self.add_item(btn_shorts)

            community_active = self.target.get("community_enabled", True)
            btn_community = discord.ui.Button(
                label=f"📝 Komunitas: {'AKTIF' if community_active else 'MATI'}",
                style=discord.ButtonStyle.success if community_active else discord.ButtonStyle.secondary,
                row=2
            )
            btn_community.callback = self.btn_community_callback
            self.add_item(btn_community)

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
                label="➕ Tambah Channel",
                style=discord.ButtonStyle.success,
                row=4
            )
            btn_add.callback = self.btn_add_callback
            self.add_item(btn_add)

            btn_delete = discord.ui.Button(
                label="🗑️ Hapus Channel",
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
                label="➕ Tambah Channel YouTube Baru",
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
                title="▶️ Studio Konfigurasi YouTube",
                description="Belum ada channel YouTube yang dipantau di server ini.\nKlik tombol **➕ Tambah Channel YouTube Baru** di bawah untuk mulai memantau.",
                color=0xFF0000
            )
            return embed

        name = self.target.get("display_name", self.target.get("identifier"))
        ident = self.target.get("identifier")
        ch_id = self.target.get("target_channel_id")
        ch_str = f"<#{ch_id}>" if ch_id else "*(Belum diatur)*"

        video_st = "🟢 Aktif" if self.target.get("video_enabled", True) else "🔴 Mati"
        live_st = "🟢 Aktif" if self.target.get("live_enabled", True) else "🔴 Mati"
        shorts_st = "🟢 Aktif" if self.target.get("shorts_enabled", True) else "🔴 Mati"
        community_st = "🟢 Aktif" if self.target.get("community_enabled", True) else "🔴 Mati"

        content_val = self.target.get("content") or self.target.get("custom_template") or "@everyone {ai_hype}"
        card_st = "Kartu" if self.target.get("use_card", True) else "Teks Biasa"
        is_active = self.target.get("enabled", True)
        status_st = "🟢 Berjalan (Aktif)" if is_active else "⏸️ Dijeda"
        card_title = self.target.get("card_title", "[{judul}]({url})")
        card_desc = self.target.get("card_desc", "{deskripsi}")

        embed = discord.Embed(
            title=f"▶️ All-in-One Studio YouTube: {name}",
            description=(
                f"**Nama Channel:** **{name}** (`{ident}`)\n"
                f"**Status Pemantauan:** {status_st}\n"
                f"**Kanal Tujuan Discord:** {ch_str}\n"
                f"**Gaya Tampilan Pesan:** `{card_st}`\n\n"
                f"**Filter Konten:**\n"
                f"• 📹 Video Reguler: **{video_st}**\n"
                f"• 🔴 Live Streaming: **{live_st}**\n"
                f"• ⚡ Shorts: **{shorts_st}**\n"
                f"• 📝 Post Komunitas: **{community_st}**\n\n"
                f"**Pesan Notifikasi:**\n"
                f"• 💬 Format Pesan: `{content_val}`\n"
                f"• 🏷️ Pola Judul: `{card_title}`\n"
                f"• 📝 Pola Deskripsi: `{card_desc}`"
            ),
            color=0xFF0000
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

    async def btn_shorts_callback(self, interaction: discord.Interaction):
        curr = self.target.get("shorts_enabled", True)
        self.target["shorts_enabled"] = not curr
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_community_callback(self, interaction: discord.Interaction):
        curr = self.target.get("community_enabled", True)
        self.target["community_enabled"] = not curr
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
        modal = YouTubeAddAccountModal(self.cog, self.guild, self.author, self)
        await interaction.response.send_modal(modal)

    async def btn_delete_callback(self, interaction: discord.Interaction):
        t_id = self.target.get("id") or self.target.get("identifier")
        d_name = self.target.get("display_name", self.target.get("identifier"))
        self.cog.config["targets"] = [t for t in self.cog.config.get("targets", []) if (t.get("id") != t_id and t.get("identifier") != t_id)]
        self.cog._save_config()
        self.target = None
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"Channel YouTube **{d_name}** berhasil dihapus dari pemantauan.", ephemeral=True)

    async def btn_test_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ch_id = self.target.get("target_channel_id")
        ch = interaction.guild.get_channel(ch_id) if ch_id and interaction.guild else None
        if not ch:
            return await interaction.followup.send("Kanal tujuan belum diatur atau tidak ditemukan di server ini.", ephemeral=True)

        cid = self.target.get("identifier")
        d_name = self.target.get("display_name", cid)
        items = await self.cog._fetch_youtube_content(cid)
        test_item = items[0] if items else None
        if not test_item:
            test_item = {
                "video_id": f"test_yt_{cid[:8]}",
                "title": f"Video Terbaru {d_name}",
                "description": f"Halo semua! Ini adalah simulasi uji coba notifikasi YouTube untuk channel {d_name}.",
                "url": f"https://www.youtube.com/channel/{cid}",
                "thumbnail": "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=800",
                "is_live": False,
                "is_short": False,
                "creator": d_name,
                "force_test": True,
            }
        else:
            meta = await self.cog._fetch_youtube_metadata(test_item["video_id"], test_item.get("is_live", False))
            if meta:
                test_item = dict(meta)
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
        count = await self.cog._clear_target_cache("youtube", ident)
        await interaction.followup.send(
            f"🧹 Berhasil membersihkan **{count}** cache riwayat untuk channel **{d_name}**!\n"
            f"Pemeriksaan berikutnya akan otomatis mendeteksi ulang video terbaru.",
            ephemeral=True
        )

    async def btn_hub_callback(self, interaction: discord.Interaction):
        from .hub import MasterSocialHubView
        hub_view = MasterSocialHubView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=hub_view.build_embed(), view=hub_view)
