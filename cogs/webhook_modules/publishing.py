from .common import *
from .views import *


class BroadcastPublishingMixin:
    @commands.command(aliases=['swh'])
    @commands.has_permissions(manage_webhooks=True)
    async def send_webhook(self, ctx, *channels: str):
        try: await ctx.message.delete()
        except: pass
        targets = []
        for c in channels:
            cid = re.sub(r'\D', '', c)
            if cid:
                ch = self.bot.get_channel(int(cid)) or await self.bot.fetch_channel(int(cid))
                if ch: targets.append(ch)
        if not targets: targets = [ctx.channel]
        view = WebhookConfigView(self.bot, targets)
        msg = await ctx.send(embed=view.build_embed(), view=view)
        view.message = msg

    @commands.command(aliases=['eb'])
    @commands.has_permissions(manage_messages=True)
    async def edit_broadcast(self, ctx, msg_id: int, channel_id: str = None):
        try: await ctx.message.delete()
        except: pass
        cid = int(re.sub(r'\D', '', channel_id)) if channel_id else ctx.channel.id
        ch = self.bot.get_channel(cid) or await self.bot.fetch_channel(cid)
        try:
            msg = await ch.fetch_message(msg_id)
            cfg = {'content': msg.content}
            if msg.embeds:
                e = msg.embeds[0]
                cfg.update({'title': e.title, 'desc': e.description, 'color': f"#{e.color.value:06x}" if e.color else None, 'media_url': e.image.url if e.image else None})
            view = WebhookConfigView(self.bot, [ch], cfg, msg_id)
            m = await ctx.send(embed=view.build_embed(), view=view)
            view.message = m
        except:
            await ctx.send("Pesan gagal diambil.", ephemeral=True, delete_after=5)

    @commands.command(name='announcement')
    @commands.has_permissions(manage_messages=True)
    async def announcement(self, ctx, channel_id: str = None):
        try: await ctx.message.delete()
        except Exception: pass
        target = await self.get_target_channel(ctx, channel_id)
        if not target or not isinstance(target, discord.TextChannel):
            return await ctx.send("Kanal tidak valid.", ephemeral=True, delete_after=5)
        view = AnnouncementConfigView(self.bot, target)
        msg = await ctx.send(embed=view.build_embed(), view=view)
        view.message = msg

    @commands.command(name='send_media', aliases=['sm'])
    @commands.has_permissions(manage_messages=True)
    async def send_media(self, ctx, channel_id: str = None):
        target = await self.get_target_channel(ctx, channel_id)
        if not target:
            return await ctx.send("Kanal tujuan tidak valid.", delete_after=5)

        source_msg = None

        if ctx.message.attachments:
            source_msg = ctx.message
        elif ctx.message.reference:
            try:
                source_msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                if not source_msg.attachments:
                    return await ctx.send("Pesan yang dibalas tidak memiliki media.", delete_after=5)
            except Exception:
                return await ctx.send("Pesan yang dibalas tidak ditemukan.", delete_after=5)
        else:
            prompt_msg = await ctx.send(f"Kirim foto/video kamu sekarang di sini untuk diteruskan ke {target.mention}.\nWaktu tunggumu **3 menit** (biar aman pas upload).\nKetik `batal` buat cancel.")

            def check(m):
                return m.author == ctx.author and m.channel == ctx.channel

            try:
                msg = await self.bot.wait_for('message', timeout=180.0, check=check)
                if msg.content.strip().lower() == 'batal':
                    try: await prompt_msg.delete()
                    except: pass
                    try: await msg.delete()
                    except: pass
                    return await ctx.send("Operasi dibatalkan.", delete_after=5)

                if not msg.attachments:
                    try: await prompt_msg.delete()
                    except: pass
                    return await ctx.send("Gagal: Pesanmu barusan gak ada file/media-nya.", delete_after=5)

                source_msg = msg
                try: await prompt_msg.delete()
                except: pass
            except asyncio.TimeoutError:
                try: await prompt_msg.delete()
                except: pass
                return await ctx.send("Waktu habis. Proses dibatalkan otomatis.", delete_after=5)

        processing_msg = await ctx.send("Sedang memproses dan mengirim media...")
        try:
            files = []
            for attachment in source_msg.attachments:
                files.append(await attachment.to_file())

            content_to_send = source_msg.content
            if content_to_send and content_to_send.startswith(('!send_media', '!sm')):
                if channel_id:
                    content_to_send = content_to_send.replace(f'!send_media {channel_id}', '').replace(f'!sm {channel_id}', '').strip()
                else:
                    content_to_send = content_to_send.replace('!send_media', '').replace('!sm', '').strip()
                if not content_to_send:
                    content_to_send = None

            await target.send(content=content_to_send, files=files)
            await processing_msg.edit(content=f"✅ Media berhasil terkirim ke {target.mention}!", delete_after=5)

            try: await ctx.message.delete()
            except: pass
            if source_msg.id != ctx.message.id:
                try: await source_msg.delete()
                except: pass
        except Exception as e:
            await processing_msg.edit(content=f"❌ Gagal mengirim media: {e}", delete_after=10)
