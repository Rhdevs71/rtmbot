from ..common import *
from .studio import SocialFormatEditorModal


class ThreadsAddAccountModal(discord.ui.Modal, title="Tambah Akun Threads"):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, parent_view):
        super().__init__()
        self.cog = cog
        self.guild = guild
        self.author = author
        self.parent_view = parent_view

        self.username_input = discord.ui.TextInput(
            label="Username Akun Threads",
            placeholder="Contoh: zuck (atau link profil https://threads.net/@zuck)",
            max_length=100,
            required=True
        )
        self.add_item(self.username_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        raw_user = self.username_input.value.strip()
        clean_user, display_name = await self.cog._resolve_threads_user(raw_user)
        if not clean_user:
            return await interaction.followup.send("Nama pengguna Threads tidak valid atau tidak ditemukan.", ephemeral=True)

        found_existing = None
        for t in self.cog.config.get("targets", []):
            if t.get("platform") == "threads" and t.get("identifier", "").lower() == clean_user.lower():
                found_existing = t
                break

        if found_existing:
            self.parent_view.target = found_existing
            self.parent_view.update_components()
            await interaction.followup.send(f"Akun **@{clean_user}** sudah terdaftar dalam pemantauan.", ephemeral=True)
            return

        new_target = {
            "id": str(uuid.uuid4())[:8],
            "platform": "threads",
            "identifier": clean_user,
            "display_name": display_name or f"@{clean_user}",
            "target_guild_id": self.guild.id if self.guild else None,
            "target_channel_id": interaction.channel_id,
            "content": "@everyone {ai_hype}",
            "custom_template": "@everyone {ai_hype}",
            "card_title": "[{judul}]({url})",
            "card_desc": "{deskripsi}",
            "button_label": None,
            "use_card": True,
            "enabled": True,
            "added_at": datetime.now(timezone.utc).isoformat(),
        }
        self.cog.config.setdefault("targets", []).append(new_target)
        self.cog._save_config()

        current_items = await self.cog._fetch_threads_content(clean_user)
        for it in current_items:
            if it["video_id"] not in self.cog.cache.get("posted_ids", []):
                self.cog.cache.setdefault("posted_ids", []).append(it["video_id"])
        self.cog._save_cache()

        self.parent_view.target = new_target
        self.parent_view.update_components()
        await interaction.edit_original_response(embed=self.parent_view.build_embed(), view=self.parent_view)
        await interaction.followup.send(f"Berhasil menambahkan akun Threads **@{clean_user}**!", ephemeral=True)


class ThreadsStudioView(discord.ui.View):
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
        targets = [t for t in self.cog.config.get("targets", []) if t.get("platform") == "threads"]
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
                st = "AKTIF" if t.get("enabled", True) else "MATI"
                desc = f"@{ident} ({st})"
                is_selected = (self.target and self.target.get("id") == t.get("id"))
                options.append(discord.SelectOption(
                    label=d_name[:80],
                    description=desc[:100],
                    value=t.get("id", ident),
                    default=is_selected,
                    emoji="🧵"
                ))

            target_select = discord.ui.Select(
                placeholder="Pilih Akun Threads yang Ingin Diatur",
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

            use_card = self.target.get("use_card", True)
            btn_card = discord.ui.Button(
                label=f"🎨 Gaya: {'Kartu' if use_card else 'Teks'}",
                style=discord.ButtonStyle.secondary,
                row=2
            )
            btn_card.callback = self.btn_card_callback
            self.add_item(btn_card)

            btn_format = discord.ui.Button(
                label="✏️ Edit Pesan",
                style=discord.ButtonStyle.secondary,
                row=2
            )
            btn_format.callback = self.btn_format_callback
            self.add_item(btn_format)

            is_active = self.target.get("enabled", True)
            btn_status = discord.ui.Button(
                label=f"⏸️ {'Status: Aktif' if is_active else 'Status: Dijeda'}",
                style=discord.ButtonStyle.success if is_active else discord.ButtonStyle.secondary,
                row=2
            )
            btn_status.callback = self.btn_status_callback
            self.add_item(btn_status)

            btn_test = discord.ui.Button(
                label="🧪 Tes Kirim",
                style=discord.ButtonStyle.primary,
                row=2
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
                label="➕ Tambah Akun Threads Baru",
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
                title="🧵 Studio Konfigurasi Threads",
                description="Belum ada akun Threads yang dipantau di server ini.\nKlik tombol **➕ Tambah Akun Threads Baru** di bawah untuk mulai memantau.",
                color=0x111111
            )
            return embed

        name = self.target.get("display_name", self.target.get("identifier"))
        ident = self.target.get("identifier")
        ch_id = self.target.get("target_channel_id")
        ch_str = f"<#{ch_id}>" if ch_id else "*(Belum diatur)*"

        content_val = self.target.get("content") or self.target.get("custom_template") or "@everyone {ai_hype}"
        card_st = "Kartu Gambar" if self.target.get("use_card", True) else "Teks Biasa"
        is_active = self.target.get("enabled", True)
        status_st = "🟢 Berjalan (Aktif)" if is_active else "⏸️ Dijeda"
        card_title = self.target.get("card_title", "[{judul}]({url})")
        card_desc = self.target.get("card_desc", "{deskripsi}")

        embed = discord.Embed(
            title=f"🧵 Studio Threads: @{ident}",
            description=(
                f"**Profil:** **{name}** (`@{ident}`)\n"
                f"**Status Pemantauan:** {status_st}\n"
                f"**Kanal Tujuan Discord:** {ch_str}\n"
                f"**Gaya Tampilan:** `{card_st}`\n\n"
                f"**Pesan Notifikasi:**\n"
                f"• 💬 Format Pesan: `{content_val}`\n"
                f"• 🏷️ Pola Judul: `{card_title}`\n"
                f"• 📝 Pola Deskripsi: `{card_desc}`"
            ),
            color=0x111111
        )
        embed.set_footer(text="Gunakan tombol di bawah untuk mengatur kanal notifikasi, gaya pesan, atau menambah target.")
        return embed

    async def target_select_callback(self, interaction: discord.Interaction):
        selected_val = interaction.data["values"][0]
        for t in self.get_targets():
            if t.get("id") == selected_val or t.get("identifier") == selected_val:
                self.target = t
                break
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def channel_select_callback(self, interaction: discord.Interaction):
        selected_id = int(interaction.data["values"][0])
        self.target["target_channel_id"] = selected_id
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_card_callback(self, interaction: discord.Interaction):
        self.target["use_card"] = not self.target.get("use_card", True)
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_format_callback(self, interaction: discord.Interaction):
        modal = SocialFormatEditorModal(self.cog, self.target, self.author, self)
        await interaction.response.send_modal(modal)

    async def btn_status_callback(self, interaction: discord.Interaction):
        self.target["enabled"] = not self.target.get("enabled", True)
        self.cog._save_config()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def btn_test_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ch_id = self.target.get("target_channel_id")
        ch = interaction.guild.get_channel(ch_id) if ch_id and interaction.guild else None
        if not ch:
            return await interaction.followup.send("Kanal tujuan belum diatur atau tidak ditemukan di server ini.", ephemeral=True)

        ident = self.target.get("identifier")
        d_name = self.target.get("display_name", f"@{ident}")
        posts = await self.cog._fetch_threads_content(ident)
        if posts:
            test_item = dict(posts[0])
        else:
            test_item = {
                "video_id": f"threads_test_{int(datetime.now(timezone.utc).timestamp())}",
                "code": "test123",
                "url": f"https://www.threads.net/@{ident}",
                "creator": d_name,
                "username": ident,
                "avatar_url": None,
                "description": f"Ini adalah pengujian kartu notifikasi Threads dari @{ident}.",
                "title": f"Threads Baru dari @{ident}",
                "timestamp": int(datetime.now(timezone.utc).timestamp()),
                "thumbnail": None,
                "media_url": None,
                "likes_str": "128",
                "replies_str": "16",
                "platform": "threads",
                "is_live": False,
                "is_story": False
            }
        test_item["force_test"] = True
        sent = await self.cog._send_content_card(self.target, test_item)
        if sent:
            await interaction.followup.send(f"Berhasil mengirimkan preview notifikasi Threads ke {ch.mention}!", ephemeral=True)
        else:
            await interaction.followup.send(f"Gagal mengirim preview ke {ch.mention}. Pastikan izin bot di kanal tersebut mencukupi.", ephemeral=True)

    async def btn_add_callback(self, interaction: discord.Interaction):
        modal = ThreadsAddAccountModal(self.cog, self.guild, self.author, self)
        await interaction.response.send_modal(modal)

    async def btn_delete_callback(self, interaction: discord.Interaction):
        ident = self.target.get("identifier")
        self.cog.config["targets"] = [t for t in self.cog.config.get("targets", []) if t.get("id") != self.target.get("id")]
        self.cog._save_config()
        self.target = None
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"Akun Threads **@{ident}** berhasil dihapus dari pemantauan.", ephemeral=True)

    async def btn_clearcache_callback(self, interaction: discord.Interaction):
        ident = self.target.get("identifier")
        count_removed = 0
        current_cache = self.cog.cache.get("posted_ids", [])
        new_cache = []
        for vid in current_cache:
            if f"threads_" in str(vid):
                count_removed += 1
            else:
                new_cache.append(vid)
        self.cog.cache["posted_ids"] = new_cache
        self.cog._save_cache()
        await interaction.response.send_message(f"Cache riwayat Threads berhasil dibersihkan ({count_removed} ID di-reset).", ephemeral=True)

    async def btn_hub_callback(self, interaction: discord.Interaction):
        from .hub import MasterSocialHubView
        hub_view = MasterSocialHubView(self.cog, self.guild, self.author)
        await interaction.response.edit_message(embed=hub_view.build_embed(), view=hub_view)
