from .common import *
from .views import *


class EconomyMixin:
    @commands.command(name="uangall", help="Berikan RSWN ke seluruh member di server")
    @commands.has_permissions(administrator=True)
    async def give_all_money(self, ctx: commands.Context, amount: int):
        if amount <= 0:
            return await ctx.send("Jumlah RSWN harus positif.", ephemeral=True)
        await ctx.defer()

        bank_data = load_json(BANK_FILE)
        updated_users_count = 0
        for member in ctx.guild.members:
            if member.bot: continue
            user_id_str = str(member.id)
            bank_data.setdefault(user_id_str, {"balance": 0, "debt": 0})["balance"] += amount
            updated_users_count += 1

        save_json(BANK_FILE, bank_data)
        await ctx.send(f"✅ Berhasil memberikan **{amount} RSWN** kepada **{updated_users_count} anggota** di server ini!")

    @commands.command(name="xpall", help="Berikan EXP ke seluruh member di server")
    @commands.has_permissions(administrator=True)
    async def give_all_xp(self, ctx: commands.Context, amount: int):
        if amount <= 0:
            return await ctx.send("Jumlah EXP harus positif.", ephemeral=True)
        await ctx.defer()

        guild_id_str = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        level_data = all_level_data.setdefault(guild_id_str, {})

        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id_str, {})
        exp_per_level = guild_config.get("exp_per_level", 3500)
        max_level = guild_config.get("max_level", 0)

        updated_users_count = 0

        for member in ctx.guild.members:
            if member.bot: continue
            user_id_str = str(member.id)
            user_level_data = level_data.setdefault(user_id_str, {
                "exp": 0, "level": 0, "weekly_exp": 0, "badges": [], "last_active": None, "booster": {}
            })

            old_level = user_level_data.get("level", 0)
            user_level_data["exp"] += amount
            user_level_data.setdefault("weekly_exp", 0)
            user_level_data["weekly_exp"] += amount
            user_level_data["last_active"] = datetime.utcnow().isoformat()

            new_level = calculate_new_level(user_level_data["exp"], exp_per_level, max_level)
            if new_level > old_level:
                user_level_data["level"] = new_level
                await self.level_up(member, ctx.guild, ctx.channel, new_level, level_data)
            updated_users_count += 1

        all_level_data[guild_id_str] = level_data
        save_json(LEVEL_FILE, all_level_data)
        await ctx.send(f"✅ Berhasil memberikan **{amount} EXP** kepada **{updated_users_count} anggota** di server ini!")

    @commands.command(name="giveexp", help="Berikan EXP gratis kepada member tertentu")
    @commands.has_permissions(administrator=True)
    async def giveexp(self, ctx: commands.Context, member: discord.Member, amount: int):
        guild_id = str(ctx.guild.id)
        user_id = str(member.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.setdefault(guild_id, {})
        now = datetime.utcnow().isoformat()

        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})
        exp_per_level = guild_config.get("exp_per_level", 3500)
        max_level = guild_config.get("max_level", 0)

        user_level_data = data.setdefault(user_id, {"exp": 0, "level": 0, "last_active": now, "weekly_exp": 0, "badges": []})
        user_level_data["exp"] += amount
        user_level_data.setdefault("weekly_exp", 0)
        user_level_data["weekly_exp"] += amount
        user_level_data["last_active"] = now

        old_level = user_level_data.get("level", 0)
        new_level = calculate_new_level(user_level_data["exp"], exp_per_level, max_level)

        if new_level > old_level:
            user_level_data["level"] = new_level
            save_json(LEVEL_FILE, all_level_data)
            await self.level_up(member, ctx.guild, ctx.channel, new_level, data)
        else:
            save_json(LEVEL_FILE, all_level_data)

        await ctx.send(f"✅ Kamu telah memberikan **{amount} EXP** ke {member.mention}.", ephemeral=True)

    @commands.command(name="givecoins", help="Berikan RSWN gratis kepada member tertentu")
    @commands.has_permissions(administrator=True)
    async def givecoins(self, ctx: commands.Context, member: discord.Member, amount: int):
        bank_data = load_json(BANK_FILE)
        user_id = str(member.id)
        if user_id not in bank_data:
            bank_data[user_id] = {"balance": 0, "debt": 0}
        bank_data[user_id]["balance"] += amount
        save_json(BANK_FILE, bank_data)
        await ctx.send(f"✅ Kamu telah memberikan **{amount} 🪙RSWN gratis** ke {member.mention}.", ephemeral=True)

    @commands.hybrid_command(name="transfercoins", description="Transfer RSWN milikmu ke pengguna lain")
    async def transfercoins(self, ctx: commands.Context, member: discord.Member, amount: int):
        bank_data = load_json(BANK_FILE)
        sender_id = str(ctx.author.id)
        receiver_id = str(member.id)
        if sender_id not in bank_data or bank_data[sender_id].get("balance", 0) < amount:
            return await ctx.send("❌ Saldo tidak cukup!", ephemeral=True)
        if amount <= 0:
            return await ctx.send("❌ Jumlah transfer harus positif!", ephemeral=True)
        if receiver_id not in bank_data:
            bank_data[receiver_id] = {"balance": 0, "debt": 0}
        bank_data[sender_id]["balance"] -= amount
        bank_data[receiver_id]["balance"] += amount
        save_json(BANK_FILE, bank_data)
        await ctx.send(f"✅ Transfer **{amount} 🪙RSWN** ke {member.mention} berhasil.", ephemeral=True)

    @commands.command(name="setlevel", help="Ubah level member secara instan")
    @commands.has_permissions(administrator=True)
    async def setlevel(self, ctx: commands.Context, member: discord.Member, level: int):
        guild_id = str(ctx.guild.id)
        user_id = str(member.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.setdefault(guild_id, {})

        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})
        exp_per_level = guild_config.get("exp_per_level", 3500)

        user_level_data = data.setdefault(user_id, {"exp": 0, "level": 0, "weekly_exp": 0, "badges": []})
        user_level_data["exp"] = level * exp_per_level
        user_level_data["level"] = level
        save_json(LEVEL_FILE, all_level_data)
        await ctx.send(f"✅ Level {member.mention} telah diset menjadi **{level}**!")

    @commands.hybrid_command(name="leaderboard", description="Melihat peringkat 10 besar EXP di server ini")
    async def leaderboard(self, ctx: commands.Context):
        await ctx.defer()
        guild_id = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})
        if not data:
            return await ctx.send("Belum ada data EXP di server ini.")

        sorted_users = sorted(data.items(), key=lambda x: x[1].get('exp', 0), reverse=True)
        medals = ["🥇", "🥈", "🥉"] + [f"`#{i}`" for i in range(4, 11)]

        top_lines = []
        top_users_data = []
        for idx, (user_id, user_data) in enumerate(sorted_users[:10], start=1):
            user = ctx.guild.get_member(int(user_id))
            if user:
                medal = medals[idx - 1] if idx <= 10 else f"`#{idx}`"
                badges = " ".join(user_data.get("badges", []))
                badge_str = f" • {badges}" if badges else ""
                exp_val = user_data.get('exp', 0)
                lvl_val = user_data.get('level', 0)
                vc_sec = user_data.get('voice_time', 0)
                vc_str = f" | 🎙️ {format_voice_duration(vc_sec)}" if vc_sec > 0 else ""
                top_lines.append(f"{medal} **{user.display_name}**\nLevel **{lvl_val}** (EXP: `{exp_val:,}`){badge_str}{vc_str}")
                vc_card = format_card_voice_duration(vc_sec)
                top_users_data.append({
                    "member": user,
                    "name": user.display_name,
                    "rank": idx,
                    "score_str": f"{exp_val:,} EXP",
                    "sub_str": f"Lvl {lvl_val}" + (f" • {vc_card}" if vc_card else "")
                })

        if top_users_data:
            try:
                from cogs.card_generator import generate_weekly_leaderboard_card, clean_display_text
                card_buf = await generate_weekly_leaderboard_card(
                    guild=ctx.guild,
                    top_users_data=top_users_data,
                    title_tag="EXP LEADERBOARD",
                    subtitle_text=f"Top 10 Perolehan EXP & Aktivitas Server • {clean_display_text(ctx.guild.name, fallback='Server')}",
                    bot_name=(ctx.bot.user.display_name if ctx.bot.user else "ハキムラーマン")
                )
                if card_buf:
                    file = discord.File(fp=card_buf, filename="exp_leaderboard.png")
                    return await ctx.send(file=file)
            except Exception:
                pass

        v2_fields = [{
            "name": "🏆 TOP 10 PERINGKAT EXP SERVER",
            "value": "\n\n".join(top_lines) if top_lines else "Belum ada member yang memiliki EXP."
        }]

        card = build_v2_card(
            title=f"🏆 EXP Leaderboard | {ctx.guild.name}",
            description="Peringkat 10 anggota teratas dengan perolehan EXP dan level tertinggi di server ini.",
            fields=v2_fields,
            color=0xF1C40F,
            footer=f"Total Data: {len(data)} Member • Diperbarui: {datetime.now().strftime('%d/%m/%Y %H:%M')} WIB"
        )

        try:
            from cogs.v2_layout import send_v2_message
            resp = await send_v2_message(self.bot, ctx.channel.id, [card])
            if resp and (not isinstance(resp, dict) or "error_msg" not in resp):
                return
        except Exception:
            pass

        embed = discord.Embed(
            title=f"🏆 EXP Leaderboard | {ctx.guild.name}",
            description="\n\n".join(top_lines) if top_lines else "Belum ada member.",
            color=discord.Color.gold(),
            timestamp=datetime.now()
        )
        if ctx.guild.icon:
            embed.set_thumbnail(url=ctx.guild.icon.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="weekly", description="Melihat peringkat 10 besar EXP mingguan di server ini")
    async def weekly(self, ctx: commands.Context):
        await ctx.defer()
        guild_id = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})
        if not data:
            return await ctx.send("Belum ada data EXP di server ini.")

        valid_users = {uid: udata for uid, udata in data.items() if ctx.guild.get_member(int(uid))}
        sorted_users = sorted(valid_users.items(), key=lambda x: x[1].get('weekly_exp', 0), reverse=True)
        medals = ["🥇", "🥈", "🥉"] + [f"`#{i}`" for i in range(4, 11)]

        top_lines = []
        top_users_data = []
        for idx, (user_id, user_data) in enumerate(sorted_users[:10], start=1):
            user = ctx.guild.get_member(int(user_id))
            if user:
                medal = medals[idx - 1] if idx <= 10 else f"`#{idx}`"
                w_exp = user_data.get('weekly_exp', 0)
                w_vc = user_data.get('weekly_voice_time', 0)
                vc_info = f" | 🎙️ {format_voice_duration(w_vc)}" if w_vc > 0 else ""
                top_lines.append(f"{medal} **{user.display_name}**\nEXP Mingguan: `+{w_exp:,}`{vc_info}")
                top_users_data.append({
                    "member": user,
                    "name": user.display_name,
                    "rank": idx,
                    "score_str": f"+{w_exp:,} EXP",
                    "sub_str": format_weekly_card_duration(w_vc)
                })

        if top_users_data:
            try:
                from cogs.card_generator import generate_weekly_leaderboard_card
                card_buf = await generate_weekly_leaderboard_card(
                    guild=ctx.guild,
                    top_users_data=top_users_data,
                    title_tag="WEEKLY LEADERBOARD",
                    subtitle_text="Top 10 Perolehan EXP & Aktivitas Mingguan Server • Reset Otomatis Setiap Senin 00:00 UTC",
                    bot_name=(ctx.bot.user.display_name if ctx.bot.user else "ハキムラーマン")
                )
                if card_buf:
                    file = discord.File(fp=card_buf, filename="weekly_leaderboard.png")
                    return await ctx.send(file=file)
            except Exception:
                pass

        v2_fields = [{
            "name": "🏅 TOP 10 PEROLEHAN EXP MINGGU INI",
            "value": "\n\n".join(top_lines) if top_lines else "Belum ada aktivitas mingguan."
        }]

        card = build_v2_card(
            title=f"🏅 Weekly Leaderboard | {ctx.guild.name}",
            description="Peringkat anggota paling aktif mengumpulkan EXP selama minggu ini (reset otomatis setiap Senin).",
            fields=v2_fields,
            color=0x3498DB,
            footer=f"Reset mingguan: Senin 00:00 UTC • {datetime.now().strftime('%d/%m/%Y %H:%M')} WIB"
        )

        try:
            from cogs.v2_layout import send_v2_message
            resp = await send_v2_message(self.bot, ctx.channel.id, [card])
            if resp and (not isinstance(resp, dict) or "error_msg" not in resp):
                return
        except Exception:
            pass

        embed = discord.Embed(
            title=f"🏅 Weekly Leaderboard | {ctx.guild.name}",
            description="\n\n".join(top_lines) if top_lines else "Belum ada aktivitas mingguan.",
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        if ctx.guild.icon:
            embed.set_thumbnail(url=ctx.guild.icon.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(
        name="rank",
        aliases=["karturank", "rankdetektif", "detectiverank", "level", "lvl"],
        description="Lihat kartu lisensi resmi keanggotaan server, progress level, dan status RSWN"
    )
    @app_commands.describe(member="Pilih member untuk melihat rank mereka (opsional)")
    async def rank(self, ctx: commands.Context, member: discord.Member = None):
        await ctx.defer()

        target = member or ctx.author
        user_id = str(target.id)
        guild_id = str(ctx.guild.id)

        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})
        bank = load_json(BANK_FILE)

        sorted_users = sorted(data.items(), key=lambda x: x[1].get('exp', 0), reverse=True)
        rank_pos = 1
        for idx, (uid, udata) in enumerate(sorted_users):
            if uid == user_id:
                rank_pos = idx + 1
                break

        user_data = data.setdefault(user_id, {"level": 0, "exp": 0, "badges": []})
        user_bank = bank.get(user_id, {"balance": 0})

        level = user_data.get('level', 0)
        exp = user_data.get('exp', 0)
        balance = user_bank.get('balance', 0)
        before_unlocked = list(user_data.get("unlocked_badges") or [])
        sync_user_badges_in_memory(target, ctx.guild, user_data, balance=balance, guild_data=data)
        if user_data.get("unlocked_badges") != before_unlocked:
            save_json(LEVEL_FILE, all_level_data)
            mark_economy_dirty(self.bot, level=True)
        badges = user_data.get('badges', [])

        rank_image_file = await self.create_rank_image(target, level, exp, balance, ctx.guild, rank_pos, badges)
        await ctx.send(file=rank_image_file)

    @commands.command(name="reduceuser", help="Kurangi EXP dan RSWN dari member beserta alasannya")
    @commands.has_permissions(administrator=True)
    async def reduce_user(self, ctx: commands.Context, member: discord.Member, exp: int, rswn: int, reason: str):
        guild_id = str(ctx.guild.id)
        user_id = str(member.id)

        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})
        bank_data = load_json(BANK_FILE)

        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})
        exp_per_level = guild_config.get("exp_per_level", 3500)
        max_level = guild_config.get("max_level", 0)

        if user_id not in data:
            return await ctx.send("❌ Pengguna tidak ditemukan dalam data!", ephemeral=True)
        if data[user_id].get("exp", 0) < exp:
            return await ctx.send("❌ Pengguna tidak memiliki cukup EXP untuk dikurangi!", ephemeral=True)
        if user_id not in bank_data or bank_data[user_id].get("balance", 0) < rswn:
            return await ctx.send("❌ Pengguna tidak memiliki cukup RSWN untuk dikurangi!", ephemeral=True)

        data[user_id]["exp"] -= exp
        bank_data[user_id]["balance"] -= rswn
        data[user_id]["level"] = calculate_new_level(data[user_id]["exp"], exp_per_level, max_level)

        save_json(LEVEL_FILE, all_level_data)
        save_json(BANK_FILE, bank_data)
        await ctx.send(f"✅ {member.mention} telah dikurangi **{exp} EXP** dan **{rswn} RSWN**! Alasan: *{reason}*")

    @commands.command(name="resetall", help="Reset ulang seluruh EXP dan Rank semua orang di server")
    @commands.has_permissions(administrator=True)
    async def resetall(self, ctx: commands.Context):
        guild_id = str(ctx.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.get(guild_id, {})
        if not data:
            return await ctx.send("ℹ️ Tidak ada data untuk direset.", ephemeral=True)

        for user_id in data.keys():
            data[user_id]["exp"] = 0
            data[user_id]["weekly_exp"] = 0
            data[user_id]["level"] = 0
            data[user_id]["badges"] = []
        save_json(LEVEL_FILE, all_level_data)
        await ctx.send("✅ Semua data EXP, Level, dan Badge pengguna di server ini telah direset!")
