from .common import *
from .views import *
from .new_year_card import NewYearBroadcastStore


class BroadcastCoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.button_actions = {}
        self.active_tickets = {}
        self.data_dir = 'data'
        self.config_file = os.path.join(self.data_dir, 'webhook.json')
        self.backup_file = os.path.join(self.data_dir, 'configbackup.json')
        self.scheduled_announcements_file = os.path.join(self.data_dir, 'scheduled_announcements.json')
        self.destruct_file = os.path.join(self.data_dir, 'broadcast_destructs.json')
        self.wib_timezone = pytz.timezone('Asia/Jakarta')
        self.newyear_store = NewYearBroadcastStore(bot)

        self.loop_destruct.start()
        self.loop_sch.start()
        self.loop_newyear.start()
        self.single_role_file = os.path.join(self.data_dir, 'single_role_messages.json')
        self.single_role_messages = self.load_single_role_messages()

    def cog_unload(self):
        self.loop_destruct.cancel()
        self.loop_sch.cancel()
        self.loop_newyear.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        self._load_all_button_actions()

    async def get_target_channel(self, ctx, identifier):
        if not identifier:
            return ctx.channel
        try:
            channel_id = int(re.sub(r'\D', '', str(identifier)))
            channel = self.bot.get_channel(channel_id)
            if not channel:
                channel = await self.bot.fetch_channel(channel_id)
            return channel
        except Exception:
            return None

    def load_json(self, path):
        if not os.path.exists(path): return {}
        try:
            with open(path, 'r', encoding='utf-8') as f: return json.load(f)
        except: return {}

    def save_json(self, path, data):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f: json.dump(data, f, indent=4)

    def register_destruct(self, g_id, c_id, m_id, mins):
        data = self.load_json(self.destruct_file)
        dt = (datetime.utcnow() + timedelta(minutes=mins)).isoformat()
        data[str(m_id)] = {'g': g_id, 'c': c_id, 'time': dt}
        self.save_json(self.destruct_file, data)

    def build_payload(self, config, bot):
        embed = None
        color = int(config.get('color', '#2b2d31').replace('#', ''), 16) if config.get('color') else 0x2b2d31

        if config.get('media_only') and config.get('media_url') and not config.get('title') and not config.get('desc'):
            embed = discord.Embed(color=color)
            embed.set_image(url=config['media_url'])
        elif config.get('title') or config.get('desc') or config.get('color') or config.get('media_url'):
            embed = discord.Embed(title=config.get('title'), description=config.get('desc'), color=color)
            if config.get('media_url'):
                embed.set_image(url=config['media_url'])

        for obj in config.get('buttons', []) + config.get('dropdowns', []):
            if obj.get('action') != 'url' and not obj.get('id'):
                obj['id'] = str(uuid.uuid4())
            if obj.get('id'):
                self.button_actions[obj['id']] = {'action': obj.get('action'), 'value': obj.get('value')}

        view = InteractiveView(config) if (config.get('buttons') or config.get('dropdowns')) else None

        card = None
        if config.get('title') or config.get('desc') or config.get('media_url'):
            from cogs.v2_layout import build_v2_card
            card_buttons = []
            for b in config.get('buttons', []):
                btn_dict = {
                    'label': b.get('label', 'Tombol'),
                    'style': 5 if b.get('action') == 'url' else 1
                }
                if b.get('action') == 'url':
                    btn_dict['url'] = b.get('value')
                else:
                    btn_dict['custom_id'] = b.get('id')
                card_buttons.append(btn_dict)
            card = build_v2_card(
                title=config.get('title'),
                description=config.get('desc'),
                color=color,
                buttons=card_buttons if card_buttons else None,
                media_url=config.get('media_url')
            )

        content_val = config.get('content')
        if not content_val and not embed and config.get('media_url'):
            content_val = config.get('media_url')

        payload = {
            'content': content_val,
            'username': config.get('author') or (bot.user.name if getattr(bot, 'user', None) else "Bot"),
            'avatar_url': config.get('avatar') or (bot.user.display_avatar.url if getattr(bot, 'user', None) else None),
            'embeds': [embed] if embed else []
        }
        if view:
            payload['view'] = view
        if card:
            payload['card'] = card
        return payload, view

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        try:
            if interaction.type != discord.InteractionType.component: return
            if not interaction.data: return
            cid = interaction.data.get('custom_id')
            data = self.button_actions.get(cid)
            if not data and interaction.data.get('values'):
                val = interaction.data['values'][0]
                if isinstance(val, str):
                    data = self.button_actions.get(val)
            if not data: return

            action, value = data.get('action'), data.get('value')

            if action == 'role':
                try:
                    role_to_add = interaction.guild.get_role(int(value)) if interaction.guild else None
                    if not role_to_add: return await interaction.response.send_message("Role hilang.", ephemeral=True)
                    if role_to_add in interaction.user.roles:
                        return await interaction.response.send_message(f"Sudah memiliki role **{role_to_add.name}**.", ephemeral=True)

                    is_single = str(interaction.guild.id) in self.single_role_messages and str(interaction.message.id) in self.single_role_messages[str(interaction.guild.id)]
                    to_remove = []
                    if is_single:
                        msg_role_ids = set()
                        for comp in interaction.message.components:
                            for child in comp.children:
                                btn_data = self.button_actions.get(child.custom_id)
                                if btn_data and btn_data.get('action') == 'role':
                                    try: msg_role_ids.add(int(btn_data.get('value')))
                                    except: pass
                        for r in interaction.user.roles:
                            if r.id in msg_role_ids and r.id != role_to_add.id:
                                to_remove.append(r)

                    if to_remove: await interaction.user.remove_roles(*to_remove)
                    await interaction.user.add_roles(role_to_add)
                    await interaction.response.send_message(f"Role **{role_to_add.name}** ditambahkan!", ephemeral=True)
                except Exception as e:
                    await interaction.response.send_message(f"Error: {e}", ephemeral=True)

            elif action == 'ticket':
                cfg = value if isinstance(value, dict) else {'category_id': value, 'allowed_roles': [], 'blocked_roles': []}
                cat_id = int(cfg.get('category_id')) if cfg.get('category_id') else None
                allowed = [int(r) for r in cfg.get('allowed_roles', []) if r]
                blocked = [int(r) for r in cfg.get('blocked_roles', []) if r]
                u_roles = [r.id for r in interaction.user.roles] if hasattr(interaction.user, 'roles') else []

                if any(r in blocked for r in u_roles): return await interaction.response.send_message("Akses ditolak.", ephemeral=True)
                if allowed and not any(r in allowed for r in u_roles): return await interaction.response.send_message("Akses ditolak.", ephemeral=True)
                if interaction.user.id in self.active_tickets: return await interaction.response.send_message("Tiket aktif sudah ada.", ephemeral=True)

                await interaction.response.defer(ephemeral=True)

                guild_settings = {}
                settings_path = "data/settings.json"
                if os.path.exists(settings_path) and interaction.guild:
                    try:
                        with open(settings_path, 'r', encoding='utf-8') as f:
                            settings_data = json.load(f)
                            guild_settings = settings_data.get(str(interaction.guild.id), {})
                    except Exception:
                        pass

                if not cat_id and guild_settings.get("ticket_category_id"):
                    cat_id = guild_settings.get("ticket_category_id")

                category = interaction.guild.get_channel(cat_id) if (interaction.guild and cat_id) else None

                support_role_id = None
                if allowed:
                    support_role_id = allowed[0]
                elif guild_settings.get("ticket_support_role_id"):
                    support_role_id = guild_settings.get("ticket_support_role_id")
                else:
                    support_role_id = int(os.getenv("TICKET_SUPPORT_ROLE_ID", 1264935423184998422))

                specific_role = interaction.guild.get_role(support_role_id) if (interaction.guild and support_role_id) else None
                if not specific_role and interaction.guild:
                    specific_role = next((r for r in interaction.guild.roles if r.permissions.manage_channels or r.permissions.administrator), None)

                if not interaction.guild:
                    return await interaction.followup.send("Tiket hanya dapat dibuat di server.", ephemeral=True)

                ow = {
                    interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
                    interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, manage_messages=True)
                }
                if specific_role: ow[specific_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

                tc = await interaction.guild.create_text_channel(
                    f"ticket-{interaction.user.name.lower()}",
                    overwrites=ow,
                    category=category,
                    topic=f"Tiket Bantuan untuk {interaction.user.name} (ID: {interaction.user.id})"
                )
                cid = str(uuid.uuid4())
                self.button_actions[cid] = {'action': 'close_ticket', 'value': str(interaction.user.id)}
                view = discord.ui.View(timeout=None)
                view.add_item(discord.ui.Button(label="Tutup Tiket", style=discord.ButtonStyle.red, custom_id=cid, emoji="🔒"))

                from cogs.v2_layout import build_v2_card, send_v2_message
                card = build_v2_card(
                    title=f"🎫 Tiket Bantuan • {interaction.user.display_name}",
                    description=(
                        f"Halo {interaction.user.mention}, selamat datang di kanal dukungan pribadi Anda!\n"
                        "Silakan jelaskan kendala atau pertanyaan Anda dengan jelas.\n"
                        "Tim staf kami akan segera merespons Anda secepatnya."
                    ),
                    fields=[
                        {"name": "👤 Pembuat Tiket", "value": f"{interaction.user.mention} (`{interaction.user.id}`)"},
                        {"name": "🛡️ Tim Staf", "value": specific_role.mention if specific_role else "`Staf / Admin`"}
                    ],
                    color=0x2ECC71,
                    footer="Klik tombol Tutup Tiket di bawah jika urusan Anda telah selesai."
                )
                staff_ping = specific_role.mention if specific_role else ""
                resp = await send_v2_message(self.bot, tc.id, [card])
                if not resp or not isinstance(resp, dict) or "id" not in resp:
                    await tc.send(f"Tiket dari {interaction.user.mention} {staff_ping}", view=view)
                else:
                    real_msg = await tc.fetch_message(int(resp["id"]))
                    await real_msg.edit(view=view)
                    if staff_ping:
                        await tc.send(f"{interaction.user.mention} {staff_ping}", delete_after=5)

                await interaction.followup.send(f"✅ Tiket dibuka: {tc.mention}", ephemeral=True)
                self.active_tickets[interaction.user.id] = tc.id
                self.bot.loop.create_task(self.delete_ticket_after_delay(tc, interaction.user.id))

            elif action == 'close_ticket':
                uid = int(value)
                is_staff = False
                if interaction.guild and hasattr(interaction.user, 'guild_permissions'):
                    is_staff = interaction.user.guild_permissions.manage_channels or interaction.user.guild_permissions.administrator
                is_creator = interaction.user.id == uid
                if not is_creator and not is_staff:
                    return await interaction.response.send_message("🚫 Anda tidak memiliki izin untuk menutup tiket ini.", ephemeral=True)
                await interaction.response.defer()
                if uid in self.active_tickets: del self.active_tickets[uid]
                try: await interaction.channel.delete()
                except: pass

            elif action == 'channel':
                try:
                    tc = interaction.guild.get_channel(int(value)) if interaction.guild else None
                    if tc:
                        await tc.set_permissions(interaction.user, view_channel=True)
                        await interaction.response.send_message(f"Akses ke {tc.mention} dibuka!", ephemeral=True)
                except:
                    await interaction.response.send_message("Gagal akses kanal.", ephemeral=True)

            elif action == 'translate':
                await interaction.response.defer(ephemeral=True)
                txt = interaction.message.content or ""
                if interaction.message.embeds: txt += "\n" + (interaction.message.embeds[0].description or "")
                try:
                    res = await genai.GenerativeModel('gemini-2.5-flash').generate_content_async(f"Terjemahkan ke {value}:\n{txt}")
                    await interaction.followup.send(res.text, ephemeral=True)
                except Exception as e: await interaction.followup.send(f"Error AI: {e}", ephemeral=True)
        except Exception as e:
            logging.error(f"[WEBHOOK_INTERACTION_ERROR] {e}")

    async def delete_ticket_after_delay(self, channel, user_id):
        await asyncio.sleep(3300)
        if user_id in self.active_tickets and self.active_tickets[user_id] == channel.id:
            try:
                await channel.send("⚠️ **Peringatan:** Kanal tiket ini tidak memiliki aktivitas staf selama 55 menit dan akan dihapus otomatis dalam **5 menit**.")
            except Exception:
                pass
            await asyncio.sleep(300)
            if user_id in self.active_tickets and self.active_tickets[user_id] == channel.id:
                replied = False
                async for msg in channel.history(limit=50):
                    if msg.author.guild_permissions.manage_channels and msg.author.id != self.bot.user.id:
                        replied = True
                        break
                if not replied:
                    try: await channel.delete()
                    except: pass
                    if user_id in self.active_tickets: del self.active_tickets[user_id]
