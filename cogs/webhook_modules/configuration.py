from .common import *
from .views import *


class BroadcastConfigurationMixin:
    def _load_all_button_actions(self):
        if not os.path.exists(self.config_file): return
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f: all_configs = json.load(f)
            for g in all_configs.values():
                for c in g.values():
                    for conf in c.values():
                        for btn in conf.get('buttons', []) + conf.get('dropdowns', []):
                            if btn.get('id'):
                                self.button_actions[btn['id']] = {'action': btn.get('action'), 'value': btn.get('value')}
        except: pass

    def save_config_to_file(self, guild_id, channel_id, config_name, config_data):
        os.makedirs(self.data_dir, exist_ok=True)
        all_configs = {}
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f: all_configs = json.load(f)
            except: pass

        g_id, c_id = str(guild_id), str(channel_id)
        if g_id not in all_configs: all_configs[g_id] = {}
        if c_id not in all_configs[g_id]: all_configs[g_id][c_id] = {}
        all_configs[g_id][c_id][config_name] = config_data

        with open(self.config_file, 'w', encoding='utf-8') as f: json.dump(all_configs, f, indent=4)

    def load_single_role_messages(self):
        if not os.path.exists(self.single_role_file): return {}
        try:
            with open(self.single_role_file, 'r', encoding='utf-8') as f: return json.load(f)
        except: return {}

    def save_single_role_messages(self):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.single_role_file, 'w', encoding='utf-8') as f: json.dump(self.single_role_messages, f, indent=4)

    @commands.command(name='load_config')
    @commands.has_permissions(manage_webhooks=True)
    async def load_config(self, ctx, config_name: str, channel_id: str = None):
        target = await self.get_target_channel(ctx, channel_id)
        if not target:
            return await ctx.send("Kanal tidak valid.", ephemeral=True)
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f: all_configs = json.load(f)
            config_data = all_configs[str(target.guild.id)][str(target.id)][config_name]
            view = WebhookConfigView(self.bot, [target], initial_config=config_data)
            await ctx.send(embed=view.build_embed(), view=view)
        except Exception:
            await ctx.send("Konfigurasi tidak ditemukan.", ephemeral=True)

    @commands.command(name='backup_config')
    @commands.has_permissions(manage_webhooks=True)
    async def backup_config(self, ctx, message_id: int):
        try:
            msg = await ctx.channel.fetch_message(message_id)
            with open(self.config_file, 'r', encoding='utf-8') as f: all_configs = json.load(f)
            config_data = all_configs[str(ctx.guild.id)][str(ctx.channel.id)][str(msg.id)]

            os.makedirs(self.data_dir, exist_ok=True)
            backup_configs = {}
            if os.path.exists(self.backup_file):
                try:
                    with open(self.backup_file, 'r', encoding='utf-8') as f: backup_configs = json.load(f)
                except: pass

            g_id, c_id, m_id = str(ctx.guild.id), str(ctx.channel.id), str(msg.id)
            if g_id not in backup_configs: backup_configs[g_id] = {}
            if c_id not in backup_configs[g_id]: backup_configs[g_id][c_id] = {}
            backup_configs[g_id][c_id][m_id] = config_data

            with open(self.backup_file, 'w', encoding='utf-8') as f: json.dump(backup_configs, f, indent=4)
            await ctx.send(f"Pesan `{msg.id}` dicadangkan.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Gagal mencadangkan: {e}", ephemeral=True)

    @commands.command(name='list_configs')
    @commands.has_permissions(manage_webhooks=True)
    async def list_configs(self, ctx):
        if not ctx.guild: return
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f: all_configs = json.load(f)
            g_configs = all_configs.get(str(ctx.guild.id))
            if not g_configs: raise ValueError
            embed = discord.Embed(title=f"Konfigurasi Tersimpan", color=discord.Color.blue())
            for c_id, configs in g_configs.items():
                ch = ctx.guild.get_channel(int(c_id))
                ch_name = ch.name if ch else str(c_id)
                c_list = "\n".join([f"`{n}`" for n in configs.keys()])
                if c_list: embed.add_field(name=f"#{ch_name}", value=c_list, inline=False)
            await ctx.send(embed=embed, ephemeral=True)
        except:
            await ctx.send("Tidak ada konfigurasi tersimpan.", ephemeral=True)

    @commands.command(name='set_single_role')
    @commands.has_permissions(manage_roles=True)
    async def set_single_role(self, ctx, message_id: int, channel_id: str = None):
        try: await ctx.message.delete()
        except: pass
        target = await self.get_target_channel(ctx, channel_id)
        if not target: return await ctx.send("Kanal tidak valid.", ephemeral=True)
        try:
            msg = await target.fetch_message(message_id)
            g_id, m_id = str(target.guild.id), str(msg.id)
            if g_id not in self.single_role_messages: self.single_role_messages[g_id] = []
            if m_id in self.single_role_messages[g_id]:
                self.single_role_messages[g_id].remove(m_id)
                status = "dihapus"
            else:
                self.single_role_messages[g_id].append(m_id)
                status = "diaktifkan"
            self.save_single_role_messages()
            await ctx.send(f"Single role pesan `{m_id}` {status}.", ephemeral=True)
        except Exception:
            await ctx.send("Pesan tidak ditemukan atau bot tidak memiliki akses.", ephemeral=True)
