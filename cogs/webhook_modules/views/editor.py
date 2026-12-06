from .components import *
from ..common import *


class WebhookConfigView(discord.ui.View):
    def __init__(self, bot, channels, initial_config=None, msg_id_to_edit=None):
        super().__init__(timeout=600)
        self.bot = bot
        self.channels = channels
        self.config = initial_config or {}
        self.msg_id_to_edit = msg_id_to_edit
        self.config.setdefault('pin', False)
        self.config.setdefault('lock', False)

    def build_embed(self):
        ch_mentions = " ".join([ch.mention for ch in self.channels][:5])
        if len(self.channels) > 5: ch_mentions += f" (+{len(self.channels)-5} lainnya)"

        mode_text = f"EDIT PESAN ID: {self.msg_id_to_edit}" if self.msg_id_to_edit else "BUAT BARU"
        embed = discord.Embed(
            title=f"Konfigurasi Pesan | {mode_text}",
            description=f"Target: {ch_mentions}",
            color=0x2b2d31
        )
        embed.add_field(name="Judul", value=f"`{truncate_text(self.config.get('title'))}`", inline=False)
        embed.add_field(name="Deskripsi", value=f"`{truncate_text(self.config.get('desc'))}`", inline=False)
        embed.add_field(name="Warna", value=f"`{truncate_text(self.config.get('color'))}`", inline=False)
        embed.add_field(name="Pesan Teks", value=f"`{truncate_text(self.config.get('content'))}`", inline=False)
        embed.add_field(name="Media URL", value=f"`{truncate_text(self.config.get('media_url'))}`", inline=False)
        embed.add_field(name="Pengirim", value=f"`{truncate_text(self.config.get('author'))}`", inline=False)
        embed.add_field(name="Foto Pengirim", value=f"`{truncate_text(self.config.get('avatar'))}`", inline=False)
        embed.add_field(name="Interaktif", value=f"Tombol: `{len(self.config.get('buttons', []))}` | Dropdown: `{len(self.config.get('dropdowns', []))}`", inline=False)

        pin_lock = f"Pin: {'✅' if self.config['pin'] else '❌'} | Lock: {'✅' if self.config['lock'] else '❌'}"
        destruct = f"💣 Auto-Hapus: {self.config['destruct']} Menit" if self.config.get('destruct') else "💣 Auto-Hapus: ❌"
        mode_status = "🖼️ Mode Media Aja" if self.config.get('media_only') else "📄 Mode Pesan & Kartu"
        embed.add_field(name="Status & Ekstra", value=f"{mode_status}\n{pin_lock}\n{destruct}", inline=False)

        return embed

    @discord.ui.button(label="📝 Edit Konten & Pesan", style=discord.ButtonStyle.primary, row=0)
    async def unified_content_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(UnifiedContentModal(self.config, self))

    @discord.ui.button(label="🖼️ Kirim Media Aja", style=discord.ButtonStyle.secondary, row=0)
    async def media_only_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(MediaOnlyModal(self.config, self))

    @discord.ui.button(label="Warna", style=discord.ButtonStyle.secondary, row=0)
    async def color_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(view=ColorView(self.config, self))

    @discord.ui.button(label="Pengirim", style=discord.ButtonStyle.secondary, row=0)
    async def author_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TextModal('author', self.config, self))

    @discord.ui.button(label="Foto Pengirim", style=discord.ButtonStyle.secondary, row=0)
    async def avatar_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TextModal('avatar', self.config, self))

    @discord.ui.button(label="🤖 AI Auto-Writer", style=discord.ButtonStyle.primary, row=1)
    async def ai_writer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AIWriterModal(self.config, self))

    @discord.ui.button(label="Tambah Tombol (+)", style=discord.ButtonStyle.green, row=1)
    async def add_btn_wizard(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ButtonVisualInitModal(self.config, self, interaction.message))

    @discord.ui.button(label="JSON Tombol", style=discord.ButtonStyle.secondary, row=1)
    async def buttons_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ButtonsModal(self.config, self))

    @discord.ui.button(label="JSON Dropdown", style=discord.ButtonStyle.secondary, row=1)
    async def drops_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DropdownModal(self.config, self))

    @discord.ui.button(label="Hapus Tombol & Menu", style=discord.ButtonStyle.red, row=1)
    async def clear_btns(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.config['buttons'] = []
        self.config['dropdowns'] = []
        await interaction.response.edit_message(embed=self.build_embed())

    @discord.ui.button(label="Toggle Pin & Lock", style=discord.ButtonStyle.secondary, row=2)
    async def toggle_pin_lock(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.config['pin'] = not self.config['pin']
        self.config['lock'] = not self.config['lock']
        await interaction.response.edit_message(embed=self.build_embed())

    @discord.ui.button(label="💣 Auto-Hapus", style=discord.ButtonStyle.secondary, row=2)
    async def destruct_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DestructModal(self.config, self))

    @discord.ui.button(label="Preview (Sini Aja)", style=discord.ButtonStyle.secondary, row=2)
    async def preview_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        cog_instance = self.bot.get_cog('BroadcastNexus') or self.bot.get_cog('Broadcast & Webhooks')
        if not cog_instance:
            return await interaction.followup.send("Modul broadcast tidak ditemukan.", ephemeral=True)
        payload, view = cog_instance.build_payload(self.config, self.bot)

        if payload.get('card'):
            from cogs.v2_layout import send_v2_interaction
            try:
                await send_v2_interaction(self.bot, interaction, payload['card'], view=view, ephemeral=True)
                return
            except Exception:
                pass

        preview_kwargs = {}
        content_header = "👀 **[PREVIEW PESAN]**\n"

        if payload.get('content'):
            preview_kwargs['content'] = content_header + payload['content']
        else:
            preview_kwargs['content'] = content_header

        if payload.get('embeds'):
            preview_kwargs['embeds'] = payload['embeds']

        if view:
            preview_kwargs['view'] = view

        try:
            await interaction.followup.send(**preview_kwargs, ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Gagal nampilin preview: {e}", ephemeral=True)

    @discord.ui.button(label="Simpan Konfig", style=discord.ButtonStyle.grey, row=2)
    async def save_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.bot.get_cog('BroadcastNexus') or self.bot.get_cog('Broadcast & Webhooks')
        await interaction.response.send_modal(SaveConfigModal(self.config, cog, self.channels[0]))

    @discord.ui.button(label="Kirim Pesan", style=discord.ButtonStyle.green, row=2)
    async def send_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        cog = self.bot.get_cog('BroadcastNexus') or self.bot.get_cog('Broadcast & Webhooks')
        if not cog:
            return await interaction.followup.send("Modul broadcast tidak ditemukan.", ephemeral=True)

        success_count = 0
        errors_log = []

        for ch in self.channels:
            try:
                payload, view = cog.build_payload(self.config, self.bot)

                if self.msg_id_to_edit:
                    try:
                        msg = await ch.fetch_message(self.msg_id_to_edit)
                        if payload.get('card'):
                            from cogs.v2_layout import edit_v2_message
                            try:
                                resp = await edit_v2_message(self.bot, ch.id, self.msg_id_to_edit, [payload['card']], content=payload.get('content', ''), view=view)
                                if resp and not (isinstance(resp, dict) and 'error_msg' in resp):
                                    success_count += 1
                                    continue
                            except Exception:
                                pass
                        edit_payload = {}
                        if 'content' in payload and payload['content']:
                            edit_payload['content'] = payload['content']
                        if 'embeds' in payload and payload['embeds']:
                            edit_payload['embeds'] = payload['embeds']
                        if view:
                            edit_payload['view'] = view

                        await msg.edit(**edit_payload)
                        success_count += 1
                        continue
                    except Exception as e:
                        errors_log.append(f"Gagal edit di {ch.name}: {str(e)}")
                        continue

                sent_success = False
                webhook = discord.utils.get(await ch.webhooks(), name="BroadcastNexus") or discord.utils.get(await ch.webhooks(), name="RTMBroadcast")
                if not webhook:
                    try:
                        webhook = await ch.create_webhook(name="BroadcastNexus")
                    except Exception:
                        webhook = None

                sent_msg_id = None
                if webhook and payload.get('card'):
                    from cogs.v2_layout import send_v2_webhook
                    try:
                        resp = await send_v2_webhook(
                            self.bot,
                            webhook,
                            [payload['card']],
                            content=payload.get('content', '') or '',
                            username=payload.get('username'),
                            avatar_url=payload.get('avatar_url')
                        )
                        if resp and not (isinstance(resp, dict) and 'error_msg' in resp):
                            sent_success = True
                            if isinstance(resp, dict) and 'id' in resp:
                                sent_msg_id = int(resp['id'])
                            elif hasattr(resp, 'id'):
                                sent_msg_id = resp.id
                    except Exception:
                        sent_success = False

                if not sent_success:
                    if webhook:
                        send_kw = {
                            'content': payload.get('content'),
                            'username': payload.get('username'),
                            'avatar_url': payload.get('avatar_url'),
                            'embeds': payload.get('embeds', [])
                        }
                        if view:
                            send_kw['view'] = view
                        webhook_registry.expect_message(webhook.id)
                        sent_msg = await webhook.send(wait=True, **send_kw)
                        if sent_msg:
                            sent_success = True
                            sent_msg_id = sent_msg.id
                    else:
                        from cogs.v2_layout import send_v2_message
                        if payload.get('card'):
                            try:
                                resp = await send_v2_message(self.bot, ch.id, [payload['card']], content=payload.get('content', ''), view=view)
                                if resp and not (isinstance(resp, dict) and 'error_msg' in resp):
                                    sent_success = True
                                    if isinstance(resp, dict) and 'id' in resp:
                                        sent_msg_id = int(resp['id'])
                                    elif hasattr(resp, 'id'):
                                        sent_msg_id = resp.id
                            except Exception:
                                pass
                        if not sent_success:
                            sent_msg = await ch.send(content=payload.get('content'), embeds=payload.get('embeds', []), view=view)
                            if sent_msg:
                                sent_success = True
                                sent_msg_id = sent_msg.id

                if sent_success:
                    success_count += 1
                    if sent_msg_id:
                        cog.save_config_to_file(ch.guild.id, ch.id, str(sent_msg_id), self.config)

                    if self.config.get('pin') and sent_msg_id:
                        try:
                            msg_to_pin = await ch.fetch_message(sent_msg_id)
                            await msg_to_pin.pin()
                        except Exception:
                            pass

                    if self.config.get('lock'):
                        try:
                            await ch.set_permissions(ch.guild.default_role, send_messages=False)
                        except Exception:
                            pass

                    if self.config.get('destruct') and sent_msg_id:
                        cog.register_destruct(ch.guild.id, ch.id, sent_msg_id, self.config['destruct'])

            except Exception as e:
                errors_log.append(f"{ch.name}: {str(e)}")

        report_message = f"Berhasil diproses di {success_count}/{len(self.channels)} channel!"
        if errors_log:
            report_message += "\n**Error Info:**\n"
            for err in errors_log[:5]:
                report_message += err + "\n"
            if len(errors_log) > 5:
                report_message += "...dan error lainnya."

        await interaction.followup.send(report_message, ephemeral=True)
        try:
            await interaction.message.delete()
        except Exception:
            pass
