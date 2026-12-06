from .common import *
from .views import *


class ChatCommandsMixin:
    @commands.hybrid_group(name="ai", invoke_without_command=True, description="Panel Kontrol Induk AI Raka")
    async def ai(self, ctx: commands.Context, *, prompt: str = ""):
        if prompt:
            async with ctx.typing():
                self.active_sessions[ctx.channel.id] = time.time()
                await self.ensure_channel_history(ctx.channel)
                images = await self.get_images_from_message(ctx.message)
                ctx_data = self.get_brain_context(prompt, ctx.guild, ctx.channel.id)
                return await self.process_and_send_response(ctx.message, ctx.author, ctx_data, prompt, images, guild_id=getattr(ctx.guild, 'id', None))
        prefix = "/"
        embed = discord.Embed(title="Raka Control Panel", description=f"Halo, {ctx.author.mention}. Ini panel kontrol Raka berbasis Slash Commands. Karena banyaknya fitur, command telah dibagi menjadi 4 kategori:", color=0xFF0000)
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.add_field(name="1️⃣ Interaksi Utama (`/ai`)", value=f"`{prefix}ai rangkum`\n`{prefix}ai auto_tag_toggle`\n`{prefix}ai ngobrol`\n`{prefix}ai selesai`\n`{prefix}ai reset`\n`{prefix}ai atur`\n`{prefix}ai tanya`\n`{prefix}ai teka`\n`{prefix}ai teka_selesai`\n`{prefix}ai reset_jadwal`", inline=False)
        embed.add_field(name="2️⃣ Memori & Belajar (`/aimemori`)", value=f"`{prefix}aimemori pelajari`\n`{prefix}aimemori hasil_belajar`\n`{prefix}aimemori revisi_belajar`\n`{prefix}aimemori ingatan`\n`{prefix}aimemori lupakan`\n`{prefix}aimemori hapus_artikel`", inline=False)
        embed.add_field(name="3️⃣ Manajemen Emosi (`/aisifat`)", value=f"`{prefix}aisifat ngambek`\n`{prefix}aisifat hapus_ngambek`\n`{prefix}aisifat patuh`\n`{prefix}aisifat hapus_patuh`\n`{prefix}aisifat atur_sifat`\n`{prefix}aisifat hapus_sifat`", inline=False)
        embed.add_field(name="4️⃣ Keamanan & Filter (`/aifilter`)", value=f"`{prefix}aifilter tambah_kata`\n`{prefix}aifilter hapus_kata`\n`{prefix}aifilter tambah_tld`\n`{prefix}aifilter hapus_tld`\n`{prefix}aifilter tambah_whitelist`\n`{prefix}aifilter hapus_whitelist`\n`{prefix}aifilter blokir_gambar`\n`{prefix}aifilter hapus_gambar`\n`{prefix}aifilter channel_gambar`", inline=False)
        await ctx.send(embed=embed)

    @ai.command(name="rangkum", aliases=["summary", "tldr"], description="Rangkum pesan terbaru dalam channel ini menggunakan AI")
    @app_commands.describe(limit="Jumlah chat yang akan dirangkum (Default 100)")
    async def rangkum_chat(self, ctx: commands.Context, limit: int = 100):
        async with ctx.typing():
            messages = []
            try:
                async for msg in ctx.channel.history(limit=limit):
                    if not msg.author.bot and msg.content:
                        messages.append(f"{msg.author.display_name}: {msg.content}")
                messages.reverse()
                chat_log = "\n".join(messages)
                prompt = f"Gunakan fitur Google Search jika butuh referensi. Tugas lu merangkum {limit} chat terakhir. Pake bahasa tongkrongan Jakarta (sarkas). Kasih tau inti obrolannya apa, sapa aja yang lagi ribut. Langsung poinnya aja.\n\nLOG CHAT:\n{chat_log[:15000]}"
                res = await generate_smart_response([prompt])
                await send_long_message(ctx, res.text)
            except Exception as e:
                log.error(f"[AI_RANGKUM_ERROR] {e}")
                await ctx.send("Gagal ngerangkum nih otak gue, lagi ngebul. Coba lagi ntar ya.")

    @ai.command(name="auto_tag_toggle", description="Izinkan/Blokir bot untuk sewaktu-waktu nimbrung tanpa dipanggil")
    @commands.is_owner()
    async def toggle_auto_tag(self, ctx: commands.Context):
        guild_id_str = str(ctx.guild.id)
        if guild_id_str in self.auto_config["active_guilds"]:
            self.auto_config["active_guilds"].remove(guild_id_str)
            status = "MATI"
        else:
            self.auto_config["active_guilds"].append(guild_id_str)
            status = "NYALA"
        save_json_file(AUTO_CONFIG_PATH, self.auto_config)
        await ctx.send(f"Fitur auto-nimbrung di server ini sekarang: **{status}**")

    @ai.command(name="ngobrol", description="Aktifkan mode obrolan AI non-stop di channel ini")
    async def ngobrol_start(self, ctx: commands.Context):
        self.active_chats[ctx.channel.id] = True
        self.active_sessions[ctx.channel.id] = time.time()
        await ctx.send("Raka hadir di channel ini. Mode obrolan aktif tanpa perlu mention/prefix.")

    @ai.command(name="selesai", description="Matikan mode obrolan AI di channel ini")
    async def ngobrol_stop(self, ctx: commands.Context):
        self.active_chats.pop(ctx.channel.id, None)
        self.active_sessions.pop(ctx.channel.id, None)
        await ctx.send("Sip, sesi ngobrol di channel ini udah gue tutup. Bye.")

    @ai.command(name="reset", description="Reset ingatan jangka pendek sesi obrolan di channel ini")
    async def reset_chat(self, ctx: commands.Context):
        self.chat_history.pop(ctx.channel.id, None)
        self.channel_summaries.pop(ctx.channel.id, None)
        self.chat_overflow.pop(ctx.channel.id, None)
        await ctx.send("Riwayat dan ringkasan obrolan di channel ini berhasil direset.")

    @ai.command(name="atur", description="Set instruksi spesifik sementara (Khusus Owner)")
    @app_commands.describe(i="Sifat spesifik")
    @commands.is_owner()
    async def set_inst(self, ctx: commands.Context, *, i: str):
        self.system_instructions[ctx.channel.id] = i
        await ctx.send("Sip.")

    @ai.command(name="reset_jadwal", aliases=["hapus_semua_jadwal", "hj"], description="Reset semua pengingat yang dibuat oleh bot")
    @commands.is_owner()
    async def hapus_semua_jadwal(self, ctx: commands.Context):
        self.schedules["jobs"] = []
        save_json_file(SCHEDULE_FILE_PATH, self.schedules)
        await ctx.send("Sip bos, semua jadwal alarm dan pesan otomatis udah gue berangus.")

    @ai.command(name="tanya", description="Bicara atau tanyakan sesuatu langsung pada AI tanpa me-mention")
    @app_commands.describe(prompt="Topik yang ingin dibicarakan")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def tanya(self, ctx: commands.Context, *, prompt: str):
        async with ctx.typing():
            self.active_sessions[ctx.channel.id] = time.time()
            await self.ensure_channel_history(ctx.channel)
            images = await self.get_images_from_message(ctx.message)
            ctx_data = self.get_brain_context(prompt, ctx.guild, ctx.channel.id)
            await self.process_and_send_response(ctx.message, ctx.author, ctx_data, prompt, images, guild_id=getattr(ctx.guild, 'id', None))

    @ai.command(name="teka", aliases=["riddle"], description="Main teka-teki bilingual bersama Raka")
    async def ai_riddle(self, ctx: commands.Context):
        if not ctx.guild:
            return await ctx.send("Game teka-teki hanya tersedia di server / The riddle game is only available in a server.")

        interaction = getattr(ctx, "interaction", None)
        deferred = False
        if interaction and not interaction.response.is_done():
            try:
                await ctx.defer(ephemeral=True)
                deferred = True
            except (discord.HTTPException, discord.InteractionResponded):
                log.warning("Gagal menunda interaksi /ai teka di channel %s", ctx.channel.id)
        try:
            await self.start_riddle_game(ctx.channel, ctx.author)
        finally:
            if deferred:
                try:
                    await interaction.delete_original_response()
                except (discord.HTTPException, discord.InteractionResponded):
                    pass

    @ai.command(name="teka_selesai", description="Akhiri sesi teka-teki Raka di channel ini")
    async def ai_riddle_stop(self, ctx: commands.Context):
        session = self.active_riddles.get(ctx.channel.id)
        if not session:
            return await ctx.send("Tidak ada teka-teki aktif / No active riddle in this channel.")
        is_moderator = bool(ctx.guild and ctx.author.guild_permissions.manage_messages)
        if session["host_id"] != ctx.author.id and not is_moderator:
            return await ctx.send("Hanya pemulai atau moderator yang bisa mengakhiri game / Only the host or a moderator can end the game.")
        self.clear_riddle_session(ctx.channel.id)
        await ctx.send(
            f"Sesi teka-teki dihentikan / Riddle session ended. "
            f"Skor akhir / Final score: **{session.get('score', 0)}** jawaban benar."
        )

    @ai.group(name="learn", invoke_without_command=True, description="Perintah pembelajaran karakter AI")
    @commands.has_permissions(administrator=True)
    async def ai_learn(self, ctx: commands.Context):
        embed = self._build_learn_dashboard_embed(ctx.guild)
        view = AILearnDashboardView(self, ctx.guild)
        await ctx.send(embed=embed, view=view)

    @ai_learn.command(name="add", description="Tambah channel sumber belajar AI (Text, Voice, Stage, Thread)")
    @app_commands.describe(channel="Channel yang akan dijadikan sumber belajar")
    @commands.has_permissions(administrator=True)
    async def ai_learn_add(self, ctx: commands.Context, channel: Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.Thread]):
        await self.set_learn_channel(ctx, channel)

    @ai_learn.command(name="remove", description="Hapus channel dari daftar sumber belajar AI")
    @app_commands.describe(channel="Channel yang akan dihapus")
    @commands.has_permissions(administrator=True)
    async def ai_learn_remove(self, ctx: commands.Context, channel: Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.Thread]):
        await self.hapus_learn_channel(ctx, channel)

    @ai_learn.command(name="list", description="Lihat daftar channel belajar AI")
    @commands.has_permissions(administrator=True)
    async def ai_learn_list(self, ctx: commands.Context):
        await self.lihat_learn_channel(ctx)

    @ai_learn.command(name="now", description="Jalankan proses belajar AI sekarang dari seluruh channel terdaftar")
    @commands.is_owner()
    async def ai_learn_now(self, ctx: commands.Context):
        await self.learn_channel(ctx)

    @ai_learn.command(name="reset", description="Reset memori hasil belajar AI untuk server ini")
    @commands.is_owner()
    async def ai_learn_reset(self, ctx: commands.Context):
        await self.reset_memori_guild(ctx)
