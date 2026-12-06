from .common import *


class NotifFormatEditorModal(discord.ui.Modal, title="Format Notifikasi Jalur"):
    def __init__(self, cog, path_id: str, type_key: str, parent_view):
        super().__init__()
        self.cog = cog
        self.path_id = path_id
        self.type_key = type_key
        self.parent_view = parent_view

        path_data = cog.config.get("notification_paths", {}).get(path_id, {})
        custom_msgs = path_data.get("custom_messages", {})
        msg_cfg = custom_msgs.get(type_key) or cog.default_messages.get(type_key, {})

        current_content = msg_cfg.get("content") or "@everyone {ai_hype}"
        current_title = msg_cfg.get("title") or "[{judul}]({url})"
        current_desc = msg_cfg.get("description") or "{deskripsi} {url}"
        current_btn = msg_cfg.get("button_label") or "Tonton Konten"

        self.content_input = discord.ui.TextInput(
            label="Isi Pesan Biasa (Gunakan {ai_hype} untuk AI)",
            style=discord.TextStyle.paragraph,
            default=current_content,
            required=False,
            max_length=2000
        )
        self.title_input = discord.ui.TextInput(
            label="Judul Utama [{judul}]({url})",
            style=discord.TextStyle.short,
            default=current_title,
            required=False,
            max_length=256
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi Utama ({deskripsi})",
            style=discord.TextStyle.paragraph,
            default=current_desc,
            required=False,
            max_length=2000
        )
        self.btn_input = discord.ui.TextInput(
            label="Label Tombol Tautan",
            style=discord.TextStyle.short,
            default=current_btn,
            required=False,
            max_length=80
        )

        self.add_item(self.content_input)
        self.add_item(self.title_input)
        self.add_item(self.desc_input)
        self.add_item(self.btn_input)

    async def on_submit(self, interaction: discord.Interaction):
        path_data = self.cog.config.get("notification_paths", {}).get(self.path_id)
        if not path_data:
            return await interaction.response.send_message("Jalur notifikasi tidak ditemukan.", ephemeral=True)
        if "custom_messages" not in path_data:
            path_data["custom_messages"] = {}
        if self.type_key not in path_data["custom_messages"]:
            path_data["custom_messages"][self.type_key] = self.cog.default_messages.get(self.type_key, {}).copy()

        cfg = path_data["custom_messages"][self.type_key]
        cfg["content"] = self.content_input.value.strip() or "@everyone {ai_hype}"

        raw_title = self.title_input.value.strip() or "[{judul}]({url})"
        clean_title = emoji.replace_emoji(raw_title, replace="").strip()
        clean_title = re.sub(r"\[\s+", "[", clean_title)
        clean_title = re.sub(r"\s+\]", "]", clean_title)
        cfg["title"] = clean_title

        cfg["description"] = self.desc_input.value.strip() or "{deskripsi}"
        cfg["button_label"] = self.btn_input.value.strip() or "Tonton Konten"

        self.cog.save_config()
        self.parent_view._update_items()
        await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)

class ContentRadarStudioView(discord.ui.View):
    def __init__(self, cog, guild: discord.Guild, author: discord.Member, initial_path_id: Optional[str] = None):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = guild
        self.author = author
        self.selected_path_id = initial_path_id
        self.selected_type_key = "live"

        available_paths = self._get_guild_paths()
        if not self.selected_path_id and available_paths:
            self.selected_path_id = available_paths[0][0]

        self._update_items()

    def _get_guild_paths(self):
        result = []
        paths = self.cog.config.get("notification_paths", {})
        for pid, pdata in paths.items():
            src = self.cog.bot.get_channel(pdata.get("source_id"))
            tgt = self.cog.bot.get_channel(pdata.get("target_id"))
            if src and src.guild.id == self.guild.id:
                result.append((pid, src, tgt))
            elif tgt and tgt.guild.id == self.guild.id:
                result.append((pid, src, tgt))
        return result

    def _get_current_msg_config(self):
        if not self.selected_path_id:
            return self.cog.default_messages.get(self.selected_type_key, {})
        pdata = self.cog.config.get("notification_paths", {}).get(self.selected_path_id, {})
        customs = pdata.get("custom_messages", {})
        return customs.get(self.selected_type_key) or self.cog.default_messages.get(self.selected_type_key, {})

    def build_embed(self) -> discord.Embed:
        paths = self._get_guild_paths()
        if not paths:
            embed = discord.Embed(
                title="Studio Jalur Notifikasi",
                description="Belum ada jalur notifikasi yang terdaftar di server ini.\nGunakan perintah `!addpath <sumber> <tujuan>` untuk membuat jalur baru.",
                color=0xED4245
            )
            return embed

        current_path_tuple = None
        for p in paths:
            if p[0] == self.selected_path_id:
                current_path_tuple = p
                break
        if not current_path_tuple:
            current_path_tuple = paths[0]
            self.selected_path_id = current_path_tuple[0]

        pid, src_ch, tgt_ch = current_path_tuple
        src_name = f"<#{src_ch.id}>" if src_ch else f"`ID: {pid}`"
        tgt_name = f"<#{tgt_ch.id}>" if tgt_ch else "Belum diatur"

        msg_cfg = self._get_current_msg_config()
        type_name = TYPE_LABELS.get(self.selected_type_key, self.selected_type_key.upper())

        content_val = msg_cfg.get("content") or "@everyone {ai_hype}"
        title_val = msg_cfg.get("title") or "[{judul}]({url})"
        desc_val = msg_cfg.get("description") or "{deskripsi}"
        btn_val = msg_cfg.get("button_label") or "Tonton Konten"
        use_card = msg_cfg.get("use_embed", True)
        format_str = "Kartu Visual" if use_card else "Pesan Teks"

        embed = discord.Embed(
            title=f"Pengaturan Notifikasi: {type_name}",
            color=0xED4245
        )
        embed.description = (
            f"**ID Jalur:** `{pid}`\n"
            f"**Kanal Sumber:** {src_name}\n"
            f"**Kanal Tujuan:** {tgt_name}\n"
            f"**Format Tampilan:** `{format_str}`\n\n"
            f"**Isi Pesan Biasa:**\n> {content_val}\n\n"
            f"**Judul Utama:**\n> {title_val}\n\n"
            f"**Deskripsi Utama:**\n> {desc_val}\n\n"
            f"**Label Tombol:** `{btn_val}`\n\n"
            f"*Gunakan tombol di bawah untuk mengubah setelan atau menguji pengiriman.*"
        )
        return embed

    def _update_items(self):
        self.clear_items()
        paths = self._get_guild_paths()

        if not paths:
            return

        path_options = []
        for pid, src, tgt in paths[:25]:
            s_name = f"#{src.name}" if src else f"ID {pid[:8]}"
            t_name = f"#{tgt.name}" if tgt else "Target"
            label = f"{s_name} → {t_name}"
            is_def = (pid == self.selected_path_id)
            path_options.append(discord.SelectOption(label=label[:100], value=pid, default=is_def))

        path_select = discord.ui.Select(
            placeholder="Pilih Jalur Notifikasi...",
            options=path_options,
            row=0
        )

        async def path_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses ke panel ini.", ephemeral=True)
            self.selected_path_id = path_select.values[0]
            self._update_items()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

        path_select.callback = path_callback
        self.add_item(path_select)

        type_options = []
        for tkey, tlbl in TYPE_LABELS.items():
            is_def = (tkey == self.selected_type_key)
            type_options.append(discord.SelectOption(label=tlbl, value=tkey, default=is_def))

        type_select = discord.ui.Select(
            placeholder="Pilih Tipe Konten...",
            options=type_options,
            row=1
        )

        async def type_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses ke panel ini.", ephemeral=True)
            self.selected_type_key = type_select.values[0]
            self._update_items()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

        type_select.callback = type_callback
        self.add_item(type_select)

        edit_btn = discord.ui.Button(label="Ubah Teks", style=discord.ButtonStyle.primary, row=2)
        async def edit_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses.", ephemeral=True)
            if not self.selected_path_id:
                return await interaction.response.send_message("Pilih jalur notifikasi terlebih dahulu.", ephemeral=True)
            await interaction.response.send_modal(NotifFormatEditorModal(self.cog, self.selected_path_id, self.selected_type_key, self))
        edit_btn.callback = edit_callback
        self.add_item(edit_btn)

        format_btn = discord.ui.Button(label="Ganti Format", style=discord.ButtonStyle.secondary, row=2)
        async def format_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses.", ephemeral=True)
            if not self.selected_path_id:
                return await interaction.response.send_message("Pilih jalur notifikasi terlebih dahulu.", ephemeral=True)
            pdata = self.cog.config.get("notification_paths", {}).get(self.selected_path_id, {})
            if "custom_messages" not in pdata:
                pdata["custom_messages"] = self.cog.default_messages.copy()
            if self.selected_type_key not in pdata["custom_messages"]:
                pdata["custom_messages"][self.selected_type_key] = self.cog.default_messages.get(self.selected_type_key, {}).copy()
            curr = pdata["custom_messages"][self.selected_type_key].get("use_embed", True)
            pdata["custom_messages"][self.selected_type_key]["use_embed"] = not curr
            pdata["custom_messages"][self.selected_type_key]["_format_explicitly_set"] = True
            self.cog.save_config()
            self._update_items()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        format_btn.callback = format_callback
        self.add_item(format_btn)

        test_btn = discord.ui.Button(label="Tes Kirim", style=discord.ButtonStyle.success, row=2)
        async def test_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses.", ephemeral=True)
            await self._run_test_send(interaction)
        test_btn.callback = test_callback
        self.add_item(test_btn)

        del_btn = discord.ui.Button(label="Hapus Jalur", style=discord.ButtonStyle.danger, row=2)
        async def del_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses.", ephemeral=True)
            if self.selected_path_id in self.cog.config.get("notification_paths", {}):
                del self.cog.config["notification_paths"][self.selected_path_id]
                self.cog.save_config()
                self.selected_path_id = None
                self._update_items()
                await interaction.response.edit_message(embed=self.build_embed(), view=self)
            else:
                await interaction.response.send_message("Jalur tidak ditemukan.", ephemeral=True)
        del_btn.callback = del_callback
        self.add_item(del_btn)

        close_btn = discord.ui.Button(label="Tutup", style=discord.ButtonStyle.secondary, row=2)
        async def close_callback(interaction: discord.Interaction):
            if interaction.user.id != self.author.id:
                return await interaction.response.send_message("Anda tidak memiliki akses.", ephemeral=True)
            await interaction.response.defer()
            await interaction.delete_original_response()
            self.stop()
        close_btn.callback = close_callback
        self.add_item(close_btn)

    async def _run_test_send(self, interaction: discord.Interaction):
        pdata = self.cog.config.get("notification_paths", {}).get(self.selected_path_id)
        if not pdata:
            return await interaction.response.send_message("Jalur notifikasi tidak ditemukan.", ephemeral=True)

        target_ch_id = pdata.get("target_id")
        target_ch = self.cog.bot.get_channel(target_ch_id)
        if not target_ch:
            return await interaction.response.send_message(f"Kanal tujuan (ID: {target_ch_id}) tidak ditemukan.", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        msg_cfg = self._get_current_msg_config()
        if "tiktok" in self.selected_type_key:
            sample_creator = "TikTok Creator"
            if self.selected_type_key == "tiktok_live":
                sample_title = "Live Streaming TikTok - Sesi Ngobrol & Mabar"
                sample_url = "https://www.tiktok.com/@tiktok/live"
                sample_desc = "Sedang siaran langsung di TikTok! Yuk tonton keseruannya sekarang!"
            else:
                sample_title = "Video TikTok Terbaru Hari Ini"
                sample_url = "https://www.tiktok.com/@tiktok"
                sample_desc = "Cek video TikTok terbaru dan jangan lewatkan keseruannya!"
            sample_thumb = "https://images.unsplash.com/photo-1611162618071-b39a2ec055fb?w=800"
        elif "instagram" in self.selected_type_key:
            sample_creator = "Instagram Creator"
            if self.selected_type_key == "instagram_live":
                sample_title = "Live Streaming Instagram"
                sample_url = "https://www.instagram.com"
                sample_desc = "Yuk join Instagram Live sekarang juga!"
            else:
                sample_title = "Postingan & Reels Terbaru Instagram"
                sample_url = "https://www.instagram.com"
                sample_desc = "Ada postingan atau Reels baru di Instagram, cek sekarang!"
            sample_thumb = "https://images.unsplash.com/photo-1611162616305-c69b3fa7fbe0?w=800"
        else:
            sample_creator = "Luthfi Halimawan"
            sample_title = "SAFARI TV - UJI COBA LIVE STREAMING"
            sample_url = "https://www.youtube.com/watch?v=5dv55fcY9JI"
            sample_desc = "Ini adalah deskripsi uji coba format notifikasi."
            sample_thumb = "https://img.youtube.com/vi/5dv55fcY9JI/maxresdefault.jpg"

        intro_template = msg_cfg.get("content") or "@everyone {ai_hype}"
        if "{ai_hype}" in intro_template:
            ai_text = await self.cog._generate_jarkasih_hype(self.selected_type_key, channel_name=sample_creator, video_title=sample_title, video_desc=sample_desc)
            intro = intro_template.replace("{ai_hype}", ai_text)
        else:
            intro = intro_template

        intro = intro.replace("{judul}", sample_title).replace("{url}", sample_url).replace("{channel}", sample_creator).strip()

        card_title_template = msg_cfg.get("title") or "[{judul}]({url})"
        card_desc_template = msg_cfg.get("description") or "{deskripsi}"
        btn_label = msg_cfg.get("button_label") or "Tonton Konten"
        use_card = msg_cfg.get("use_embed", True)

        final_card_title = card_title_template.replace("{judul}", sample_title).replace("{url}", sample_url).replace("{channel}", sample_creator)
        try:
            final_card_title = emoji.replace_emoji(final_card_title, replace="").strip()
            final_card_title = re.sub(r"\[\s+", "[", final_card_title)
            final_card_title = re.sub(r"\s+\]", "]", final_card_title)
        except Exception:
            pass

        final_card_desc = card_desc_template.replace("{deskripsi}", sample_desc).replace("{judul}", sample_title).replace("{url}", sample_url).replace("{channel}", sample_creator)

        if not use_card:
            fallback_view = discord.ui.View()
            fallback_btn = discord.ui.Button(label=btn_label, style=discord.ButtonStyle.primary, url=sample_url)
            fallback_view.add_item(fallback_btn)
            text_to_send = f"{intro}\n{sample_url}" if sample_url not in intro else intro
            try:
                await target_ch.send(content=text_to_send, view=fallback_view)
                return await interaction.followup.send(f"Berhasil mengirim uji coba notifikasi teks biasa ke {target_ch.mention}.", ephemeral=True)
            except Exception as e:
                return await interaction.followup.send(f"Gagal mengirim notifikasi teks: {e}", ephemeral=True)

        from cogs.v2_layout import build_v2_card, send_v2_message
        buttons = [{
            "style": 5,
            "label": btn_label,
            "url": sample_url
        }]

        files = None
        attachment_fn = None
        try:
            import io
            dl_headers = {"User-Agent": "Mozilla/5.0"}
            timeout = aiohttp.ClientTimeout(total=5)
            async with aiohttp.ClientSession(timeout=timeout, headers=dl_headers) as sess:
                async with sess.get(sample_thumb) as r:
                    if r.status == 200:
                        img_bytes = await r.read()
                        if img_bytes:
                            files = [discord.File(io.BytesIO(img_bytes), filename="thumbnail.jpg")]
                            attachment_fn = "thumbnail.jpg"
        except Exception:
            files = None
            attachment_fn = None

        card = build_v2_card(
            title=final_card_title,
            description=final_card_desc,
            buttons=buttons,
            attachment_filename=attachment_fn,
            media_url=sample_thumb if not attachment_fn else None
        )

        res = await send_v2_message(self.cog.bot, target_ch.id, [card], files=files, content=intro)
        if res and not (isinstance(res, dict) and "error_msg" in res):
            await interaction.followup.send(f"Berhasil mengirim uji coba notifikasi kartu ke {target_ch.mention}.", ephemeral=True)
        else:
            await interaction.followup.send(f"Gagal mengirim kartu uji coba: {res}", ephemeral=True)
