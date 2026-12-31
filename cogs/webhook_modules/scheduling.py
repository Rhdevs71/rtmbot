from .common import *
from .views import *
from .new_year_card import NewYearBroadcastStore, WIB_TZ, dispatch_newyear_broadcast


class BroadcastSchedulingMixin:
    @tasks.loop(minutes=1)
    async def loop_destruct(self):
        data = self.load_json(self.destruct_file)
        now = datetime.utcnow()
        to_del = []
        for m_id, info in data.items():
            if now >= datetime.fromisoformat(info['time']):
                try:
                    ch = self.bot.get_channel(info['c']) or await self.bot.fetch_channel(info['c'])
                    msg = await ch.fetch_message(int(m_id))
                    await msg.delete()
                except: pass
                to_del.append(m_id)
        if to_del:
            for d in to_del: del data[d]
            self.save_json(self.destruct_file, data)

    @tasks.loop(minutes=1)
    async def loop_sch(self):
        schedules = self.load_scheduled_announcements()
        now_wib = datetime.now(self.wib_timezone)
        tasks_to_remove = []

        for job_id, job_data in list(schedules.items()):
            try:
                sch_wib = datetime.fromisoformat(job_data['scheduled_time']).astimezone(self.wib_timezone)
                if now_wib >= sch_wib:
                    payload, _ = self.build_payload(job_data, self.bot)

                    for cid in job_data.get('channels', []):
                        try:
                            ch = self.bot.get_channel(int(cid)) or await self.bot.fetch_channel(int(cid))
                            if not ch: continue
                            webhook = discord.utils.get(await ch.webhooks(), name="BroadcastNexus") or discord.utils.get(await ch.webhooks(), name="RTMBroadcast") or await ch.create_webhook(name="BroadcastNexus")
                            webhook_registry.expect_message(webhook.id)
                            sent = await webhook.send(wait=True, **payload)
                            if sent and job_data.get('destruct'): self.register_destruct(ch.guild.id, ch.id, sent.id, job_data['destruct'])
                        except: pass

                    rec = job_data.get('recurring')
                    if rec == 'daily': job_data['scheduled_time'] = (sch_wib + timedelta(days=1)).isoformat()
                    elif rec == 'weekly': job_data['scheduled_time'] = (sch_wib + timedelta(days=7)).isoformat()
                    else: tasks_to_remove.append(job_id)
            except:
                tasks_to_remove.append(job_id)

        if tasks_to_remove or any(c.get('recurring') in ['daily','weekly'] for c in schedules.values()):
            for d in tasks_to_remove: schedules.pop(d, None)
            self.save_scheduled_announcements(schedules)

    @tasks.loop(seconds=20)
    async def loop_newyear(self):
        try:
            if getattr(self.bot, 'is_bot_offline', lambda: False)():
                return
            lm = getattr(self.bot, 'leader_manager', None)
            if lm is not None and not getattr(lm, 'is_leader', True):
                return
            store = getattr(self, 'newyear_store', None) or NewYearBroadcastStore(self.bot)
            cfg = await asyncio.to_thread(store.load_config)
            if not cfg.get('enabled'):
                return
            sch_wib = datetime.fromisoformat(str(cfg.get('scheduled_wib'))).astimezone(WIB_TZ)
            now_wib = datetime.now(WIB_TZ)
            if now_wib < sch_wib:
                return
            await dispatch_newyear_broadcast(self.bot, store, cfg, respect_sent=True)
            cfg['enabled'] = False
            await asyncio.to_thread(store.save_config, cfg)
        except Exception as e:
            print(f"[BroadcastNexus] Error in loop_newyear: {e}")

    @loop_newyear.error
    async def on_loop_newyear_error(self, error):
        print(f"[BroadcastNexus] Unhandled loop_newyear error: {error}")

    @loop_destruct.before_loop
    @loop_sch.before_loop
    @loop_newyear.before_loop
    async def before_loops(self):
        await self.bot.wait_until_ready()

    def load_scheduled_announcements(self):
        if not os.path.exists(self.scheduled_announcements_file): return {}
        try:
            with open(self.scheduled_announcements_file, 'r', encoding='utf-8') as f: return json.load(f)
        except: return {}

    def save_scheduled_announcements(self, data):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.scheduled_announcements_file, 'w', encoding='utf-8') as f: json.dump(data, f, indent=4)

    @commands.command(name='schedule')
    @commands.has_permissions(manage_messages=True)
    async def schedule(self, ctx):
        try: await ctx.message.delete()
        except: pass
        view = ScheduleConfigView(self.bot)
        await ctx.send(embed=view.build_embed(), view=view)

    @commands.command(name='list_schedules')
    @commands.has_permissions(manage_messages=True)
    async def list_schedules(self, ctx):
        schedules = self.load_scheduled_announcements()
        if not schedules:
            return await ctx.send("Tidak ada pengumuman berjadwal.", ephemeral=True, delete_after=10)
        embed = discord.Embed(title="Pengumuman Berjadwal", color=discord.Color.blue())
        for job_id, data in schedules.items():
            try:
                dt = datetime.fromisoformat(data['scheduled_time']).astimezone(self.wib_timezone)
                ch = self.bot.get_channel(int(data.get('channels', [data.get('channel_id')])[0]))
                ch_str = ch.mention if ch else f"ID"
                c_text = data.get('content') or data.get('title') or "Tanpa teks"
                embed.add_field(name=f"ID: {job_id[:8]}", value=f"**Waktu:** `{dt.strftime('%H:%M WIB, %d-%m-%Y')}`\n**Kanal:** {ch_str}\n**Info:** `{truncate_text(c_text, 60)}`", inline=False)
            except: pass
        await ctx.send(embed=embed, ephemeral=True)
