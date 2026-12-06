from ..common import *


class TextModal(discord.ui.Modal, title='Masukkan Teks'):
    def __init__(self, key, config, view):
        super().__init__()
        self.key = key
        self.config = config
        self.view = view
        self.text_input = discord.ui.TextInput(
            label=self.get_label(key),
            style=discord.TextStyle.paragraph if key in ['desc', 'content'] else discord.TextStyle.short,
            default=config.get(key, ''),
            required=False,
            max_length=4000 if key in ['desc', 'content'] else 256
        )
        self.add_item(self.text_input)

    def get_label(self, key):
        labels = {
            'author': 'Nama Pengirim',
            'avatar': 'URL Foto Pengirim',
            'title': 'Judul Embed',
            'desc': 'Deskripsi Embed',
            'content': 'Teks Pesan Biasa',
        }
        return labels.get(key, key.capitalize())

    async def on_submit(self, interaction: discord.Interaction):
        self.config[self.key] = self.text_input.value or None
        await interaction.response.edit_message(embed=self.view.build_embed())

class ButtonsModal(discord.ui.Modal, title='Edit JSON Tombol'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.buttons_input = discord.ui.TextInput(
            label='Data Tombol (JSON)',
            style=discord.TextStyle.paragraph,
            placeholder='[{"label": "Web", "style": "grey", "action": "url", "value": "https://..."}]',
            default=json.dumps(config.get('buttons', []), indent=2),
            required=False
        )
        self.add_item(self.buttons_input)

    async def on_submit(self, interaction: discord.Interaction):
        val = self.buttons_input.value.strip()
        if not val:
            self.config['buttons'] = []
            return await interaction.response.edit_message(embed=self.view.build_embed())
        try:
            buttons_data = json.loads(val)
            if not isinstance(buttons_data, list):
                raise ValueError
            self.config['buttons'] = buttons_data
            await interaction.response.edit_message(embed=self.view.build_embed())
        except (json.JSONDecodeError, ValueError):
            await interaction.response.send_message("Format JSON tidak valid.", ephemeral=True)

class DropdownModal(discord.ui.Modal, title='Edit JSON Dropdown'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.drops_input = discord.ui.TextInput(
            label='Data Dropdown (JSON)',
            style=discord.TextStyle.paragraph,
            placeholder='[{"placeholder": "Pilih", "options": [{"label": "A", "value": "1", "action": "role"}]}]',
            default=json.dumps(config.get('dropdowns', []), indent=2),
            required=False
        )
        self.add_item(self.drops_input)

    async def on_submit(self, interaction: discord.Interaction):
        val = self.drops_input.value.strip()
        if not val:
            self.config['dropdowns'] = []
            return await interaction.response.edit_message(embed=self.view.build_embed())
        try:
            drops_data = json.loads(val)
            if not isinstance(drops_data, list):
                raise ValueError
            self.config['dropdowns'] = drops_data
            await interaction.response.edit_message(embed=self.view.build_embed())
        except (json.JSONDecodeError, ValueError):
            await interaction.response.send_message("Format JSON tidak valid.", ephemeral=True)

class AIWriterModal(discord.ui.Modal, title='AI Auto-Writer'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.prompt_input = discord.ui.TextInput(
            label='Perintah untuk AI',
            style=discord.TextStyle.paragraph,
            placeholder='Bikinin pengumuman mabar nanti malam jam 8 bahasa tongkrongan...',
            required=True
        )
        self.add_item(self.prompt_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            model = genai.GenerativeModel('gemini-2.5-flash')
            prompt = f"Buatkan pengumuman Discord: {self.prompt_input.value}. Balas HANYA dengan JSON murni tanpa format markdown: {{\"title\": \"Judul\", \"desc\": \"Deskripsi embed panjang\", \"content\": \"Teks biasa opsional\", \"color\": \"#HexColorTerkaitTema\"}}"
            res = await model.generate_content_async(prompt)
            clean_json = res.text.replace('```json', '').replace('```', '').strip()
            data = json.loads(clean_json)
            self.config.update(data)
            await interaction.message.edit(embed=self.view.build_embed())
            await interaction.followup.send("AI berhasil merakit pengumuman!", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Gagal pakai AI: {e}", ephemeral=True)

class DestructModal(discord.ui.Modal, title='Auto-Hapus (Self Destruct)'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.min_input = discord.ui.TextInput(
            label='Menit',
            placeholder='Misal: 60',
            default=str(config.get('destruct', '')),
            required=False
        )
        self.add_item(self.min_input)

    async def on_submit(self, interaction: discord.Interaction):
        val = self.min_input.value.strip()
        if val.isdigit():
            self.config['destruct'] = int(val)
        else:
            self.config['destruct'] = None
        await interaction.response.edit_message(embed=self.view.build_embed())

class UrlInputModal(discord.ui.Modal, title='Tautan Link URL'):
    def __init__(self, config, parent_view, builder_message, label, style):
        super().__init__()
        self.config = config
        self.parent_view = parent_view
        self.builder_message = builder_message
        self.btn_label = label
        self.btn_style = style
        self.url_input = discord.ui.TextInput(
            label='Alamat Web (URL)',
            placeholder='https://example.com',
            max_length=500,
            required=True
        )
        self.add_item(self.url_input)

    async def on_submit(self, interaction: discord.Interaction):
        url = self.url_input.value.strip()
        if not (url.startswith('http://') or url.startswith('https://')):
            return await interaction.response.send_message("❌ URL harus dimulai dengan `http://` atau `https://`", ephemeral=True)
        if 'buttons' not in self.config or not isinstance(self.config['buttons'], list):
            self.config['buttons'] = []
        self.config['buttons'].append({
            "label": self.btn_label,
            "style": self.btn_style,
            "action": "url",
            "value": url
        })
        try:
            await self.builder_message.edit(embed=self.parent_view.build_embed())
        except Exception:
            pass
        await interaction.response.send_message(f"✅ Tombol Link URL `{self.btn_label}` berhasil ditambahkan!", ephemeral=True)

class ZeroJsonActionPickerView(discord.ui.View):
    def __init__(self, config, parent_view, builder_message, label, style):
        super().__init__(timeout=180)
        self.config = config
        self.parent_view = parent_view
        self.builder_message = builder_message
        self.btn_label = label
        self.btn_style = style
        self.ticket_category_id = None
        self.ticket_support_role_id = None

        self.action_select = discord.ui.Select(
            placeholder="Pilih Aksi Tombol (100% No-JSON)...",
            options=[
                discord.SelectOption(label="Ambil Role Mandiri", value="role", emoji="🎭", description="Member klik untuk ambil / lepas role"),
                discord.SelectOption(label="Buka Tiket Bantuan", value="ticket", emoji="🎫", description="Buat kanal tiket privat bersama tim staf"),
                discord.SelectOption(label="Buka Link URL", value="url", emoji="🔗", description="Membuka link website luar"),
                discord.SelectOption(label="Buka Akses Kanal", value="channel", emoji="📢", description="Membuka akses ke text/voice channel"),
                discord.SelectOption(label="Terjemahkan AI", value="translate", emoji="🌐", description="Terjemahkan teks embed otomatis"),
                discord.SelectOption(label="Mode Manual (Advanced/JSON)", value="manual", emoji="⚙️", description="Ketik ID target atau JSON manual")
            ],
            row=0
        )
        self.action_select.callback = self.on_action_selected
        self.add_item(self.action_select)

    async def on_action_selected(self, interaction: discord.Interaction):
        selected = self.action_select.values[0]
        if selected == "role":
            self.clear_items()
            role_select = discord.ui.RoleSelect(placeholder="Pilih Role yang ingin diberikan...", row=0)
            async def role_cb(inter: discord.Interaction):
                role_id = inter.data.get("values", [None])[0]
                if role_id:
                    if 'buttons' not in self.config or not isinstance(self.config['buttons'], list):
                        self.config['buttons'] = []
                    self.config['buttons'].append({
                        "label": self.btn_label,
                        "style": self.btn_style,
                        "action": "role",
                        "value": str(role_id)
                    })
                    try:
                        await self.builder_message.edit(embed=self.parent_view.build_embed())
                    except Exception:
                        pass
                    await inter.response.send_message(f"✅ Tombol Ambil Role `{self.btn_label}` (<@&{role_id}>) berhasil ditambahkan!", ephemeral=True)
            role_select.callback = role_cb
            self.add_item(role_select)
            await interaction.response.edit_message(content="👉 **Pilih role** dari menu dropdown di bawah:", view=self)

        elif selected == "ticket":
            self.clear_items()
            cat_select = discord.ui.ChannelSelect(
                channel_types=[discord.ChannelType.category],
                placeholder="1. Pilih Kategori Kanal Tiket (Opsional)...",
                row=0
            )
            async def cat_cb(inter: discord.Interaction):
                self.ticket_category_id = inter.data.get("values", [None])[0]
                await inter.response.send_message("✅ Kategori dipilih! Sekarang pilih role staf di bawah.", ephemeral=True)
            cat_select.callback = cat_cb
            self.add_item(cat_select)

            role_select = discord.ui.RoleSelect(
                placeholder="2. Pilih Role Tim Staf Tiket (Opsional)...",
                row=1
            )
            async def role_cb(inter: discord.Interaction):
                self.ticket_support_role_id = inter.data.get("values", [None])[0]
                await inter.response.send_message("✅ Role staf dipilih! Klik 'Simpan Tombol Tiket' di bawah.", ephemeral=True)
            role_select.callback = role_cb
            self.add_item(role_select)

            save_btn = discord.ui.Button(label="Simpan Tombol Tiket", style=discord.ButtonStyle.success, emoji="💾", row=2)
            async def save_cb(inter: discord.Interaction):
                cfg_val = {
                    "category_id": str(self.ticket_category_id) if self.ticket_category_id else "",
                    "allowed_roles": [str(self.ticket_support_role_id)] if self.ticket_support_role_id else [],
                    "blocked_roles": []
                }
                if 'buttons' not in self.config or not isinstance(self.config['buttons'], list):
                    self.config['buttons'] = []
                self.config['buttons'].append({
                    "label": self.btn_label,
                    "style": self.btn_style,
                    "action": "ticket",
                    "value": cfg_val
                })
                try:
                    await self.builder_message.edit(embed=self.parent_view.build_embed())
                except Exception:
                    pass
                await inter.response.send_message(f"✅ Tombol Buka Tiket `{self.btn_label}` berhasil ditambahkan tanpa JSON!", ephemeral=True)
            save_btn.callback = save_cb
            self.add_item(save_btn)

            await interaction.response.edit_message(content="👉 **Konfigurasi Tombol Tiket:**\nPilih kategori & role staf, lalu klik **Simpan Tombol Tiket**:", view=self)

        elif selected == "url":
            modal = UrlInputModal(self.config, self.parent_view, self.builder_message, self.btn_label, self.btn_style)
            await interaction.response.send_modal(modal)

        elif selected == "channel":
            self.clear_items()
            ch_select = discord.ui.ChannelSelect(
                channel_types=[discord.ChannelType.text, discord.ChannelType.voice],
                placeholder="Pilih kanal target...",
                row=0
            )
            async def ch_cb(inter: discord.Interaction):
                ch_id = inter.data.get("values", [None])[0]
                if ch_id:
                    if 'buttons' not in self.config or not isinstance(self.config['buttons'], list):
                        self.config['buttons'] = []
                    self.config['buttons'].append({
                        "label": self.btn_label,
                        "style": self.btn_style,
                        "action": "channel",
                        "value": str(ch_id)
                    })
                    try:
                        await self.builder_message.edit(embed=self.parent_view.build_embed())
                    except Exception:
                        pass
                    await inter.response.send_message(f"✅ Tombol Buka Kanal `{self.btn_label}` (<#{ch_id}>) berhasil ditambahkan!", ephemeral=True)
            ch_select.callback = ch_cb
            self.add_item(ch_select)
            await interaction.response.edit_message(content="👉 **Pilih kanal target** yang akan dibuka saat tombol diklik:", view=self)

        elif selected == "translate":
            self.clear_items()
            lang_select = discord.ui.Select(
                placeholder="Pilih Bahasa Tujuan...",
                options=[
                    discord.SelectOption(label="Indonesia", value="Indonesia", emoji="🇮🇩"),
                    discord.SelectOption(label="English", value="English", emoji="🇬🇧"),
                    discord.SelectOption(label="Japanese", value="Japanese", emoji="🇯🇵"),
                    discord.SelectOption(label="Arabic", value="Arabic", emoji="🇸🇦"),
                    discord.SelectOption(label="Spanish", value="Spanish", emoji="🇪🇸")
                ],
                row=0
            )
            async def lang_cb(inter: discord.Interaction):
                lang = inter.data.get("values", ["English"])[0]
                if 'buttons' not in self.config or not isinstance(self.config['buttons'], list):
                    self.config['buttons'] = []
                self.config['buttons'].append({
                    "label": self.btn_label,
                    "style": self.btn_style,
                    "action": "translate",
                    "value": lang
                })
                try:
                    await self.builder_message.edit(embed=self.parent_view.build_embed())
                except Exception:
                    pass
                await inter.response.send_message(f"✅ Tombol Terjemahan AI (`{lang}`) berhasil ditambahkan!", ephemeral=True)
            lang_select.callback = lang_cb
            self.add_item(lang_select)
            await interaction.response.edit_message(content="👉 **Pilih bahasa target terjemahan:**", view=self)

        elif selected == "manual":
            await interaction.response.send_modal(ButtonBuilderModal(self.config, self.parent_view))

class ButtonVisualInitModal(discord.ui.Modal, title='Tambah Tombol Aksi'):
    def __init__(self, config, parent_view, builder_message):
        super().__init__()
        self.config = config
        self.parent_view = parent_view
        self.builder_message = builder_message
        self.label_input = discord.ui.TextInput(
            label='Label / Teks Tombol',
            placeholder='Misal: Ambil Role Notif / Buka Tiket',
            max_length=80,
            required=True
        )
        self.style_input = discord.ui.TextInput(
            label='Warna Tombol (blurple/green/red/grey)',
            placeholder='blurple, green, red, atau grey',
            default='blurple',
            max_length=20,
            required=False
        )
        self.add_item(self.label_input)
        self.add_item(self.style_input)

    async def on_submit(self, interaction: discord.Interaction):
        style = self.style_input.value.strip().lower()
        if style not in ['blurple', 'green', 'red', 'grey']:
            style = 'blurple'
        label = self.label_input.value.strip()
        picker_view = ZeroJsonActionPickerView(self.config, self.parent_view, self.builder_message, label, style)
        await interaction.response.send_message(
            content=f"👉 **Tombol:** `{label}` (Warna: `{style}`)\nSekarang pilih aksi tombol dari menu di bawah (100% No-JSON):",
            view=picker_view,
            ephemeral=True
        )

class ButtonBuilderModal(discord.ui.Modal, title='Wizard Tambah Tombol'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.label_input = discord.ui.TextInput(label='Teks Tombol', placeholder='Misal: Buka Web', max_length=80)
        self.style_input = discord.ui.TextInput(label='Warna (blurple/green/red/grey)', default='blurple', max_length=20)
        self.action_input = discord.ui.TextInput(label='Aksi (role/ticket/channel/url/translate)', placeholder='Misal: url', max_length=50)
        self.value_input = discord.ui.TextInput(label='ID Target / Link URL / Bahasa', placeholder='ID Angka / https://... / English', max_length=500)
        self.add_item(self.label_input)
        self.add_item(self.style_input)
        self.add_item(self.action_input)
        self.add_item(self.value_input)

    async def on_submit(self, interaction: discord.Interaction):
        style_val = self.style_input.value.strip().lower()
        if style_val not in ['blurple', 'green', 'red', 'grey']:
            style_val = 'blurple'
        action_val = self.action_input.value.strip().lower()
        new_btn = {
            "label": self.label_input.value.strip(),
            "style": style_val,
            "action": action_val,
            "value": self.value_input.value.strip()
        }
        if 'buttons' not in self.config or not isinstance(self.config['buttons'], list):
            self.config['buttons'] = []
        self.config['buttons'].append(new_btn)
        await interaction.response.edit_message(embed=self.view.build_embed())

class ColorModal(discord.ui.Modal, title='Pilih Warna Kustom'):
    def __init__(self, config, view, color_message):
        super().__init__()
        self.config = config
        self.view = view
        self.color_message = color_message
        self.color_input = discord.ui.TextInput(
            label='Masukkan kode Hex kustom:',
            style=discord.TextStyle.short,
            placeholder='#2b2d31',
            default=config.get('color', ''),
            required=False
        )
        self.add_item(self.color_input)

    async def on_submit(self, interaction: discord.Interaction):
        color_str = self.color_input.value.strip()
        try:
            if color_str:
                if not color_str.startswith('#'):
                    color_str = '#' + color_str
                int(color_str.replace('#', ''), 16)
            self.config['color'] = color_str or None
            await interaction.response.edit_message(embed=self.view.build_embed())
            await self.color_message.delete()
        except ValueError:
            await interaction.response.send_message("Kode warna tidak valid.", ephemeral=True)

class ColorView(discord.ui.View):
    def __init__(self, config, parent_view):
        super().__init__(timeout=60)
        self.config = config
        self.parent_view = parent_view
        colors = [
            ("Biru", "#3498DB"), ("Merah", "#E74C3C"), ("Hijau", "#2ECC71"),
            ("Emas", "#F1C40F"), ("Ungu", "#9B59B6"), ("Oranye", "#E67E22"),
            ("Abu-abu", "#95A5A6"), ("Biru Tua", "#0000FF"), ("Cyan", "#00FFFF"),
            ("Merah Tua", "#8B0000"), ("Hijau Tua", "#006400"), ("Coklat", "#A52A2A")
        ]
        for label, hex_val in colors:
            btn = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary)
            btn.callback = self.make_callback(hex_val)
            self.add_item(btn)

    def make_callback(self, hex_val):
        async def callback(interaction: discord.Interaction):
            self.config['color'] = hex_val
            await interaction.response.edit_message(embed=self.parent_view.build_embed(), view=self.parent_view)
            self.stop()
        return callback

    @discord.ui.button(label="Pilih Kustom", style=discord.ButtonStyle.primary)
    async def custom_color_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ColorModal(self.config, self.parent_view, interaction.message))
        self.stop()

    async def on_timeout(self):
        if self.message:
            try: await self.message.delete()
            except: pass

class SaveConfigModal(discord.ui.Modal, title='Simpan Konfigurasi'):
    def __init__(self, config, cog, target_channel):
        super().__init__()
        self.config = config
        self.cog = cog
        self.target_channel = target_channel
        self.name_input = discord.ui.TextInput(
            label='Nama Konfigurasi',
            placeholder='e.g., "Pesan Selamat Datang"',
            required=True
        )
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction):
        config_name = self.name_input.value
        self.cog.save_config_to_file(self.target_channel.guild.id, self.target_channel.id, config_name, self.config)
        await interaction.response.send_message(f"Konfigurasi '{config_name}' berhasil disimpan!", ephemeral=True)

class InteractiveView(discord.ui.View):
    def __init__(self, config):
        super().__init__(timeout=None)
        for b in config.get('buttons', []):
            if b.get('action') == 'url':
                self.add_item(discord.ui.Button(label=b.get('label'), url=b.get('value')))
            else:
                style = {'blurple': discord.ButtonStyle.blurple, 'green': discord.ButtonStyle.green, 'red': discord.ButtonStyle.red, 'grey': discord.ButtonStyle.grey}.get(b.get('style'), discord.ButtonStyle.blurple)
                self.add_item(discord.ui.Button(label=b.get('label'), style=style, custom_id=b.get('id')))

        for d in config.get('dropdowns', []):
            opts = [discord.SelectOption(label=o['label'], value=o['value']) for o in d.get('options', [])]
            if opts:
                sel = discord.ui.Select(custom_id=d.get('id'), placeholder=d.get('placeholder', 'Pilih...'), options=opts)
                self.add_item(sel)

class UnifiedContentModal(discord.ui.Modal, title='Form Konten & Pesan'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.content_input = discord.ui.TextInput(
            label="Pesan Teks Biasa (Mention / Ping / Teks)",
            style=discord.TextStyle.paragraph,
            default=config.get('content', '') or '',
            required=False,
            max_length=2000,
            placeholder="Teks pengantar di luar kotak kartu (misal mention role/everyone)..."
        )
        self.title_input = discord.ui.TextInput(
            label="Judul Pesan",
            style=discord.TextStyle.short,
            default=config.get('title', '') or '',
            required=False,
            max_length=256,
            placeholder="Judul pengumuman..."
        )
        self.desc_input = discord.ui.TextInput(
            label="Deskripsi / Isi Pesan",
            style=discord.TextStyle.paragraph,
            default=config.get('desc', '') or '',
            required=False,
            max_length=4000,
            placeholder="Tuliskan isi pengumuman secara rinci di sini..."
        )
        self.media_input = discord.ui.TextInput(
            label="URL Media / Foto / GIF / Banner",
            style=discord.TextStyle.short,
            default=config.get('media_url', '') or '',
            required=False,
            placeholder="https://..."
        )
        self.add_item(self.content_input)
        self.add_item(self.title_input)
        self.add_item(self.desc_input)
        self.add_item(self.media_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.config['content'] = self.content_input.value or None
        self.config['title'] = self.title_input.value or None
        self.config['desc'] = self.desc_input.value or None
        self.config['media_url'] = self.media_input.value or None
        if self.config.get('media_only') and (self.config['title'] or self.config['desc'] or self.config['content']):
            self.config['media_only'] = False
        await interaction.response.edit_message(embed=self.view.build_embed())

class MediaOnlyModal(discord.ui.Modal, title='Kirim Media / Gambar Aja'):
    def __init__(self, config, view):
        super().__init__()
        self.config = config
        self.view = view
        self.media_input = discord.ui.TextInput(
            label="URL Media (Gambar / GIF / Banner)",
            style=discord.TextStyle.short,
            default=config.get('media_url', '') or '',
            required=True,
            placeholder="https://link-gambar-atau-gif.png"
        )
        self.caption_input = discord.ui.TextInput(
            label="Pesan Singkat (Opsional)",
            style=discord.TextStyle.paragraph,
            default=config.get('content', '') or '',
            required=False,
            placeholder="Bisa dikosongkan jika hanya ingin gambar/media murni..."
        )
        self.add_item(self.media_input)
        self.add_item(self.caption_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.config['media_url'] = self.media_input.value or None
        self.config['content'] = self.caption_input.value or None
        self.config['title'] = None
        self.config['desc'] = None
        self.config['media_only'] = True
        await interaction.response.edit_message(embed=self.view.build_embed())
