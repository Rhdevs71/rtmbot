from .common import *
from .views import *


class EntertainmentCommandsMixin:
    @commands.hybrid_command(name="pranknama", aliases=["hewanlucu", "ubahsemua"], description="Prank ubah nama semua member server jadi nama hewan lucu sementara.")
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def pranknama(self, ctx, duration: str = None):
        """Ubah nickname semua member di server menjadi nama hewan lucu!
        Format waktu: 10m (menit), 2h (jam), 1d (hari). Contoh: !pranknama 1h
        """

        parsed_seconds = None
        expires_at = None
        if duration:
            parsed_seconds = self.parse_duration(duration)
            if parsed_seconds is None:
                await ctx.send("❌ Format durasi salah! Gunakan format seperti: `10m` (10 menit), `2h` (2 jam), atau `1d` (1 hari).")
                return
            expires_at = time.time() + parsed_seconds

        dur_msg = f"selama **{duration}**" if duration else "selamanya (atau sampai direset)"

        embed = discord.Embed(
            title="⚠️ Konfirmasi Prank Nickname",
            description=f"Apakah kamu yakin ingin mengubah **SEMUA** nickname member (termasuk bot ini sendiri) di server ini {dur_msg}? (Balas dengan `ya` atau `tidak`)",
            color=discord.Color.yellow()
        )
        await ctx.send(embed=embed)

        def check(m):
            return m.author == ctx.author and m.channel == ctx.channel and m.content.lower() in ["ya", "tidak"]

        try:
            response = await self.bot.wait_for("message", check=check, timeout=30.0)
            if response.content.lower() == "tidak":
                await ctx.send("Dibatalkan. Hufh, member server aman dari kejahilanmu! 😌")
                return
        except asyncio.TimeoutError:
            await ctx.send("Waktu habis! Perintah dibatalkan.")
            return

        await ctx.send("🔄 Mulai mengubah nickname semua member menjadi nama hewan lucu... Mohon tunggu!")

        success = 0
        failed = 0
        used_nicknames = set()
        assigned_nicknames = {}
        original_nicknames = {}

        for member in ctx.guild.members:
            if member.bot and member.id != self.bot.user.id:
                continue

            if member != ctx.guild.owner and ctx.guild.me.top_role <= member.top_role and member.id != self.bot.user.id:
                failed += 1
                continue

            if member == ctx.guild.owner:
                failed += 1
                continue

            new_nickname = None
            attempts = 0
            while attempts < 100:
                random_animal = random.choice(self.hewan_lucu)
                last_char = random_animal[-1]
                repeated_chars = last_char * random.randint(8, 14)
                candidate = f"{random_animal[:-1]}{repeated_chars}"
                if candidate not in used_nicknames:
                    new_nickname = candidate
                    used_nicknames.add(candidate)
                    break
                attempts += 1

            if not new_nickname:
                new_nickname = f"{random_animal[:-1]}{repeated_chars}{random.randint(1, 99)}"
                used_nicknames.add(new_nickname)

            original_nick = member.nick

            try:
                await member.edit(nick=new_nickname)
                assigned_nicknames[str(member.id)] = new_nickname
                original_nicknames[str(member.id)] = original_nick
                success += 1
                await asyncio.sleep(1.2)
            except Exception:
                failed += 1

        prank_data = {
            "_id": str(ctx.guild.id),
            "active": True,
            "expires_at": expires_at,
            "activation_channel_id": str(ctx.channel.id),
            "nicknames": assigned_nicknames,
            "original_nicknames": original_nicknames
        }
        if self.col is not None:
            try:
                await asyncio.to_thread(lambda: self.col.replace_one({"_id": str(ctx.guild.id)}, prank_data, upsert=True))
            except Exception as e:
                log.warning(f"⚠️ [Fun] Gagal menyimpan data prank ke database: {e}")

        await ctx.send(f"✅ Selesai! Berhasil mengubah nickname **{success}** member (termasuk bot ini sendiri).\n❌ Gagal mengubah **{failed}** member.\n⏰ Prank aktif {dur_msg}.")

    @commands.hybrid_command(name="resetnama", description="Hapus nickname semua member agar kembali normal setelah prank.")
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def resetnama(self, ctx):
        """Hapus nickname semua member agar kembali normal."""

        embed = discord.Embed(
            title="⚠️ Konfirmasi Reset Nickname",
            description="Apakah kamu yakin ingin me-reset nickname **SEMUA** member di server ini ke kondisi awal sebelum prank? (Balas dengan `ya` atau `tidak`)",
            color=discord.Color.yellow()
        )
        await ctx.send(embed=embed)

        def check(m):
            return m.author == ctx.author and m.channel == ctx.channel and m.content.lower() in ["ya", "tidak"]

        try:
            response = await self.bot.wait_for("message", check=check, timeout=30.0)
            if response.content.lower() == "tidak":
                await ctx.send("Dibatalkan.")
                return
        except asyncio.TimeoutError:
            await ctx.send("Waktu habis! Perintah dibatalkan.")
            return

        await ctx.send("🔄 Mengembalikan semua nickname menjadi normal... Harap bersabar!")

        doc = None
        if self.col is not None:
            try:
                doc = await asyncio.to_thread(lambda: self.col.find_one({"_id": str(ctx.guild.id)}))
            except Exception as e:
                log.warning(f"⚠️ [Fun] Gagal membaca data prank di resetnama: {e}")
        original_nicks = doc.get("original_nicknames", {}) if doc else {}

        success = 0
        failed = 0

        for member in ctx.guild.members:
            if member.bot and member.id != self.bot.user.id:
                continue

            if member == ctx.guild.owner:
                continue

            if ctx.guild.me.top_role <= member.top_role and member.id != self.bot.user.id:
                continue

            member_id_str = str(member.id)
            if member_id_str in original_nicks:
                orig_nick = original_nicks[member_id_str]
                try:
                    await member.edit(nick=orig_nick)
                    success += 1
                    await asyncio.sleep(1.2)
                except Exception:
                    failed += 1
            else:
                try:
                    if member.nick is not None:
                        await member.edit(nick=None)
                        success += 1
                        await asyncio.sleep(1.2)
                except Exception:
                    failed += 1

        if self.col is not None:
            try:
                await asyncio.to_thread(lambda: self.col.delete_one({"_id": str(ctx.guild.id)}))
            except Exception as e:
                log.warning(f"⚠️ [Fun] Gagal menghapus doc prank di resetnama: {e}")
        await ctx.send(f"✅ Selesai! Berhasil mereset nickname **{success}** member kembali ke semula.\n❌ Gagal mereset **{failed}** member.")

    @commands.hybrid_command(name="roast", description="Minta Raka buat nge-roast (ngejek) seseorang atau diri sendiri.")
    async def roast(self, ctx, user: discord.Member = None):
        await ctx.defer()
        target = user or ctx.author

        prompt = (
            f"Lu adalah Raka, cowok gaul yang suka ngomong sarkas, nyelekit, tapi tetep lucu. "
            f"Coba roast (ejek dengan gaya bercanda yang agak tajam) orang yang namanya {target.display_name}. "
            "Gunakan bahasa gaul Indonesia (lu/gue, anjir, dll). Jangan terlalu toxic sampai SARA/NSFW, tapi pastikan roastingannya pedas dan ngena. Maksimal 3 kalimat aja."
        )

        try:
            response = await generate_smart_response(prompt)
            result_text = response.text
        except Exception as e:
            result_text = f"Gagal mikir roastingan: {e}"

        embed = discord.Embed(
            title=f"🔥 Roasting untuk {target.display_name}",
            description=result_text,
            color=discord.Color.red()
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="ship", description="Cek persentase kecocokan jodoh antara dua orang!")
    async def ship(self, ctx, user1: discord.Member, user2: discord.Member = None):
        await ctx.defer()

        if user2 is None:
            user2 = ctx.author

        if user1 == user2:
            await ctx.send("Lu mau ship sama diri sendiri? Jomblo banget sih bang. 🗿")
            return

        seed = int(user1.id) + int(user2.id)
        random.seed(seed)
        percent = random.randint(0, 100)
        random.seed()

        bar_length = 10
        filled = int((percent / 100) * bar_length)
        bar = "❤️" * filled + "🖤" * (bar_length - filled)

        prompt = (
            f"Lu adalah Raka, teman yang suka julid dan ngeledek soal percintaan. "
            f"Tingkat kecocokan antara {user1.display_name} dan {user2.display_name} adalah {percent}%. "
            f"Berikan komentar lucu, sarkas, atau menyemangati (tergantung persentasenya) tentang hubungan mereka berdua. "
            f"Gunakan bahasa gaul Indonesia."
        )

        try:
            response = await generate_smart_response(prompt)
            result_text = response.text
        except Exception as e:
            result_text = f"Komentar Raka error: {e}"

        embed = discord.Embed(
            title="💘 Matchmaker 💘",
            description=f"**{user1.display_name}** x **{user2.display_name}**\n\nKecocokan: **{percent}%**\n{bar}\n\n**Komentar Raka:**\n{result_text}",
            color=discord.Color.pink()
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="8ball", description="Tanya apa saja ke Magic 8-Ball ala Raka yang sarkas.")
    async def eight_ball(self, ctx, *, pertanyaan: str):
        await ctx.defer()

        prompt = (
            f"Lu adalah Raka yang sedang bertugas jadi Magic 8-Ball. "
            f"Seseorang bertanya: '{pertanyaan}'. "
            f"Berikan jawaban singkat (seperti magic 8-ball pada umumnya: ya, tidak, mungkin, tanya lagi nanti) "
            f"TAPI tambahkan komentar nyinyir, lucu, atau ngeledek setelahnya pakai bahasa gaul."
        )

        try:
            response = await generate_smart_response(prompt)
            result_text = response.text
        except Exception as e:
            result_text = f"Otak Raka error: {e}"

        embed = discord.Embed(
            title="🎱 Magic 8-Ball Raka",
            color=discord.Color.dark_theme()
        )
        embed.add_field(name="Pertanyaan", value=pertanyaan, inline=False)
        embed.add_field(name="Jawaban Raka", value=result_text, inline=False)
        await ctx.send(embed=embed)
