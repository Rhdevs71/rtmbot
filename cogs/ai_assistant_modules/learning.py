from .common import *
from .views import *


class LearningMixin:
    def get_brain_context(self, message_content, guild=None, channel_id=None):
        context = []
        msg_lower = message_content.lower()
        for key, info in self.brain.get('keywords', {}).items():
            if key in msg_lower:
                context.append(f"Fakta ({key}): {info}")

        relevant_articles = []
        for article in self.brain.get('articles', []):
            user_words = set(msg_lower.split())
            title_words = set(article['title'].lower().split())
            is_relevant = False
            if article['title'].lower() in msg_lower:
                is_relevant = True
            else:
                common_words = {'cara', 'yang', 'di', 'ke', 'dan', 'ini', 'itu', 'apa', 'gimana', 'siapa'}
                clean_title_words = title_words - common_words
                if clean_title_words and clean_title_words.intersection(user_words):
                    is_relevant = True
            if is_relevant:
                relevant_articles.append(f"REF: {article['title']}\n{article['content']}")

        final_context_str = ""
        if context:
            final_context_str += "[KAMUS DATA]:\n" + "\n".join(context) + "\n"
        if relevant_articles:
            final_context_str += "\n[ARTIKEL PENGETAHUAN]:\n" + "\n".join(relevant_articles[:2]) + "\n"

        if guild:
            roles = [f"{r.name} (ID: {r.id})" for r in guild.roles if r.name != "@everyone"]
            if roles:
                final_context_str += "\n[DAFTAR ROLE SERVER INI]:\n" + ", ".join(roles[:25]) + "\n"
            text_and_voice_channels = [f"{'🔊 ' if isinstance(c, discord.VoiceChannel) else '#'}{c.name} (ID: {c.id})" for c in (guild.text_channels + guild.voice_channels) if c.permissions_for(guild.me).send_messages]
            if text_and_voice_channels:
                final_context_str += "\n[DAFTAR CHANNEL TEKS & VOICE SERVER INI]:\n" + ", ".join(text_and_voice_channels[:40]) + "\n"

        if channel_id:
            summary_text = self.channel_summaries.get(channel_id, "")
            if summary_text:
                final_context_str += f"\n[RINGKASAN TOPIK OBROLAN SEBELUMNYA]:\n{summary_text}\n"
            if channel_id in self.chat_history:
                history_list = list(self.chat_history[channel_id])
                if history_list:
                    final_context_str += "\n[RIWAYAT 25 CHAT TERAKHIR DI CHANNEL INI (Urut Waktu)]:\n" + "\n".join(history_list) + "\n"

        try:
            from cogs.bot_knowledge_engine import find_relevant_knowledge
            codebase_kb = find_relevant_knowledge(message_content)
            if codebase_kb:
                final_context_str += f"\n[MEMORI INTERNAL KODE DAN FITUR BOT (Gunakan data ini untuk menjawab jika pengguna bertanya soal command atau fitur)]:\n{codebase_kb}\n"
        except Exception:
            pass

        return final_context_str

    def _build_learn_dashboard_embed(self, guild: discord.Guild) -> discord.Embed:
        guild_id_str = str(guild.id)
        ch_ids = self.learn_config.get(guild_id_str, [])
        channel_lines = []
        for ch_id in ch_ids:
            ch = self.bot.get_channel(ch_id)
            if not ch:
                channel_lines.append(f"• ❓ `(ID: {ch_id})` (Channel tidak ditemukan)")
            elif isinstance(ch, discord.VoiceChannel):
                channel_lines.append(f"• 🔊 {ch.mention} `(Voice Channel)`")
            elif isinstance(ch, discord.StageChannel):
                channel_lines.append(f"• 🎭 {ch.mention} `(Stage Channel)`")
            elif isinstance(ch, discord.Thread):
                channel_lines.append(f"• 🧵 {ch.mention} `(Thread: {ch.parent.name if ch.parent else 'Unknown'})`")
            else:
                channel_lines.append(f"• 💬 {ch.mention} `(Text Channel)`")

        channels_text = "\n".join(channel_lines) if channel_lines else "*Belum ada channel belajar yang didaftarkan.*"

        guild_learned = load_json_file(get_learned_path(guild.id), {"summary": ""})
        has_memory = bool(guild_learned.get("summary"))
        mem_status = "🟢 Terisi Aktif" if has_memory else "⚪ Belum Ada Memori"

        embed = discord.Embed(
            title="🧠 Dashboard Konfigurasi Pembelajaran AI",
            description=f"Kelola channel sumber pembelajaran untuk AI Raka di server **{guild.name}**.\nAI membaca riwayat chat dari channel yang didaftarkan (termasuk percakapan teks di Voice & Stage) untuk memahami karakter warga server.",
            color=0x2ECC71
        )
        embed.add_field(name=f"📚 Channel Belajar Terdaftar ({len(ch_ids)})", value=channels_text, inline=False)
        embed.add_field(name="🧠 Status Memori Server", value=mem_status, inline=True)
        embed.add_field(name="⏰ Jadwal Belajar Otomatis", value="Harian (Tiap Pukul 00:00 WIB)", inline=True)
        embed.set_footer(text="Gunakan dropdown di atas untuk menambah/menghapus channel sumber belajar.")
        return embed

    async def _execute_learning_pipeline(self, guild: discord.Guild, channel_ids: Optional[list] = None, limit_per_channel: int = 300) -> tuple[bool, str]:
        guild_id_str = str(guild.id)
        if channel_ids is None:
            channel_ids = self.learn_config.get(guild_id_str, [])
        if not channel_ids:
            return False, "Belum ada channel belajar yang didaftarkan untuk server ini."

        messages = []
        valid_channels = 0
        for ch_id in channel_ids:
            target_channel = self.bot.get_channel(ch_id)
            if not target_channel:
                continue
            if not hasattr(target_channel, "history"):
                continue
            try:
                async for msg in target_channel.history(limit=limit_per_channel):
                    if not msg.author.bot and msg.content:
                        messages.append(f"[{msg.author.display_name} - ID: {msg.author.id}]: {msg.content}")
                valid_channels += 1
            except Exception:
                continue

        if not messages:
            return False, f"Tidak ada pesan teks ditemukan di {valid_channels} channel belajar."

        messages.reverse()
        chat_log = "\n".join(messages)
        guild_learned = load_json_file(get_learned_path(guild.id), {"summary": ""})
        current_memory = guild_learned.get("summary", "")
        prompt = f"Tugas lu adalah menjadi Analis Data Tongkrongan.\nIni memori lama lu:\n{current_memory}\nLOG CHAT BARU:\n{chat_log[:25000]}\nATURAN MUTLAK:\n1. JANGAN PERNAH MENGHAPUS DATA USER LAMA! Jika user tidak aktif di log baru, DATA LAMA WAJIB DITULIS ULANG.\n2. Untuk tiap user, sertakan: Status Update, Kepribadian, Dinamika Hubungan, Skor Karma (-10 s/d +10).\n3. Format: [1. Topik Utama], [2. Inside Jokes], dan [3. Profil Karakter Tiap User]."

        try:
            res = await generate_smart_response([prompt])
            guild_learned["summary"] = res.text.strip()
            save_json_file(get_learned_path(guild.id), guild_learned)
            return True, res.text.strip()
        except Exception as e:
            return False, str(e)

    @commands.hybrid_group(name="aimemori", invoke_without_command=True, description="Panel Kontrol Memori & Pembelajaran AI")
    async def aimemori(self, ctx: commands.Context):
        await ctx.send("Gunakan subcommand. Ketik `/aimemori` untuk melihat opsi.", ephemeral=True)

    @commands.hybrid_group(name="aiconfig", invoke_without_command=True, description="Dashboard konfigurasi channel belajar AI")
    @commands.has_permissions(administrator=True)
    async def aiconfig(self, ctx: commands.Context):
        embed = self._build_learn_dashboard_embed(ctx.guild)
        view = AILearnDashboardView(self, ctx.guild)
        await ctx.send(embed=embed, view=view)

    @aiconfig.command(name="set_channel", aliases=["set_learn_channel"], description="Tambah channel sebagai sumber belajar AI di server ini")
    @app_commands.describe(channel="Channel teks, voice, stage, atau thread sumber belajar")
    @commands.has_permissions(administrator=True)
    async def set_learn_channel(self, ctx: commands.Context, channel: Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.Thread]):
        guild_id_str = str(ctx.guild.id)
        self.learn_config.setdefault(guild_id_str, [])
        if channel.id not in self.learn_config[guild_id_str]:
            self.learn_config[guild_id_str].append(channel.id)
            save_json_file(LEARN_CONFIG_PATH, self.learn_config)
            await ctx.send(f"✅ {channel.mention} ditambahkan sebagai sumber belajar AI di server ini.")
        else:
            await ctx.send(f"⚠️ {channel.mention} sudah ada di daftar sumber belajar.")

    @aiconfig.command(name="hapus_channel", aliases=["hapus_learn_channel"], description="Hapus channel dari daftar sumber belajar AI")
    @app_commands.describe(channel="Channel yang akan dihapus dari daftar belajar")
    @commands.has_permissions(administrator=True)
    async def hapus_learn_channel(self, ctx: commands.Context, channel: Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.Thread]):
        guild_id_str = str(ctx.guild.id)
        if channel.id in self.learn_config.get(guild_id_str, []):
            self.learn_config[guild_id_str].remove(channel.id)
            save_json_file(LEARN_CONFIG_PATH, self.learn_config)
            await ctx.send(f"🗑️ {channel.mention} dihapus dari daftar channel belajar.")
        else:
            await ctx.send(f"⚠️ {channel.mention} tidak ada di daftar belajar.")

    @aiconfig.command(name="lihat_channel", description="Lihat daftar channel belajar AI di server ini")
    @commands.has_permissions(administrator=True)
    async def lihat_learn_channel(self, ctx: commands.Context):
        embed = self._build_learn_dashboard_embed(ctx.guild)
        await ctx.send(embed=embed)

    @aiconfig.command(name="reset_memori", description="Hapus semua ingatan AI khusus server ini (Khusus Owner)")
    @commands.is_owner()
    async def reset_memori_guild(self, ctx: commands.Context):
        path = get_learned_path(ctx.guild.id)
        save_json_file(path, {"summary": ""})
        await ctx.send("🗑️ Memori AI untuk server ini udah direset bersih.")

    @aimemori.command(name="pelajari", aliases=["learn"], description="Picu proses AI untuk merangkum log obrolan dan mempelajari karakter server")
    @commands.is_owner()
    async def learn_channel(self, ctx: commands.Context):
        guild_id_str = str(ctx.guild.id)
        learn_channels = self.learn_config.get(guild_id_str, [])
        if not learn_channels:
            return await ctx.send("Belum ada channel belajar yang didaftarkan. Gunakan `/aiconfig` dulu.")
        await ctx.send(f"Bentar, gw baca-baca log dari {len(learn_channels)} channel buat update otak. Jangan diganggu...")
        async with ctx.typing():
            success, summary = await self._execute_learning_pipeline(ctx.guild)
            if success:
                await ctx.send("Selesai! Otak gw udah di-update berdasarkan riwayat chat server ini.")
            else:
                await ctx.send(f"Gagal belajar: {summary}")

    @aimemori.command(name="revisi_belajar", aliases=["rb", "rev"], description="Perbaiki paksa data ingatan/konteks yang AI simpan (Khusus Owner)")
    @app_commands.describe(instruksi="Instruksi perubahan, misal: 'Hapus data tentang si X'")
    @commands.is_owner()
    async def revise_learning(self, ctx: commands.Context, *, instruksi: str):
        await ctx.send("Merapihkan isi otak, bentar...")
        guild_id = ctx.guild.id if ctx.guild else None
        success = await self.apply_db_correction(instruksi, guild_id=guild_id)
        if success: await ctx.send("Sip, memori udah direvisi sesuai perintah bos.")
        else: await ctx.send("Gagal merevisi otak.")

    @aimemori.command(name="hasil_belajar", aliases=["hb", "summary_data"], description="Cek apa yang AI ketahui mengenai lingkungan server ini sejauh ini")
    async def show_learned_data(self, ctx: commands.Context):
        learned = self.learned_context.get("summary", "Belum ada data.")
        try:
            await send_long_message(ctx, f"**Hasil Analisis Jarkasih:**\n\n{learned}")
        except Exception as e:
            log.error(f"[AI_LEARNED_DATA_ERROR] {e}")
            await ctx.send("Gagal menampilkan data riwayat belajar. Coba lagi nanti.")

    @aimemori.command(name="ingatan", aliases=["otak", "brain"], description="Lihat list data teknis/kamus yang masuk ke database memori bot")
    async def show_brain(self, ctx: commands.Context):
        embed = discord.Embed(title="Isi Otak", color=discord.Color.green())
        kws = list(self.brain.get('keywords', {}).keys())
        arts = [a['title'] for a in self.brain.get('articles', [])]
        embed.add_field(name=f"Kamus ({len(kws)})", value=", ".join(kws[:20]) or "Kosong", inline=False)
        embed.add_field(name=f"Artikel ({len(arts)})", value="\n".join(arts[:10]) or "Kosong", inline=False)
        await ctx.send(embed=embed)

    @aimemori.command(name="hapus_artikel", aliases=["ha", "delart"], description="Hapus dokumen yang ada di otak AI (Khusus Owner)")
    @app_commands.describe(title="Judul artikel yang akan dihapus")
    @commands.is_owner()
    async def delete_article(self, ctx: commands.Context, *, title: str):
        self.brain['articles'] = [a for a in self.brain['articles'] if a['title'].lower() != title.lower()]
        save_json_file(BRAIN_FILE_PATH, self.brain)
        await ctx.send(f"Dihapus: {title}")

    @aimemori.command(name="lupakan", description="Hapus kamus kata pendek dari otak AI (Khusus Owner)")
    @app_commands.describe(keyword="Kata yang akan dilupakan bot")
    @commands.is_owner()
    async def forget_brain(self, ctx: commands.Context, keyword: str):
        if keyword.lower() in self.brain.get('keywords', {}):
            del self.brain['keywords'][keyword.lower()]
            save_json_file(BRAIN_FILE_PATH, self.brain)
            await ctx.send(f"Dihapus: {keyword}")
        else: await ctx.send("Ga ada.")

    @tasks.loop(minutes=1)
    async def schedule_checker(self):
        now_wib = datetime.utcnow() + timedelta(hours=7)
        current_time = now_wib.strftime("%H:%M")
        current_date_str = now_wib.strftime("%d-%m-%Y")
        current_date_obj = now_wib.date()

        schedules = self.schedules.get("jobs", [])
        to_remove = []

        for job in schedules:
            end_date_str = job.get("end_date")
            try:
                end_date_obj = datetime.strptime(end_date_str, "%d-%m-%Y").date()
            except Exception:
                to_remove.append(job)
                continue

            if current_date_obj > end_date_obj:
                to_remove.append(job)
                continue

            if current_time == job.get("time") and job.get("last_sent") != current_date_str:
                prompt = f"Tugas darurat lu sekarang: Buat pesan otomatis buat ngingetin orang dengan tema: '{job.get('theme')}'. Bikin dengan bahasa tongkrongan sarkas lu, wajib langsung to the point. HANYA KIRIMKAN TEKS PESANNYA SAJA TANPA BASA-BASI AWALAN."
                try:
                    res = await generate_smart_response([prompt])
                    msg_text = res.text.strip()
                    if msg_text:
                        if job.get("type") == "channel":
                            channel = self.bot.get_channel(int(job.get("target")))
                            if channel: await channel.send(msg_text)
                        elif job.get("type") == "dm":
                            user = await self.bot.fetch_user(int(job.get("target")))
                            if user: await user.send(msg_text)
                    job["last_sent"] = current_date_str
                    save_json_file(SCHEDULE_FILE_PATH, self.schedules)
                except Exception:
                    pass

        if to_remove:
            for r in to_remove:
                if r in schedules: schedules.remove(r)
            save_json_file(SCHEDULE_FILE_PATH, self.schedules)

    @schedule_checker.before_loop
    async def before_schedule_checker(self):
        await self.bot.wait_until_ready()

    @tasks.loop(hours=24)
    async def daily_learning(self):
        for guild in self.bot.guilds:
            try:
                await self._execute_learning_pipeline(guild, limit_per_channel=200)
            except Exception:
                continue

    @daily_learning.before_loop
    async def before_daily_learning(self):
        await self.bot.wait_until_ready()
