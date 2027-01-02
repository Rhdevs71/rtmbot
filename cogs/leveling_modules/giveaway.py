from .common import *
from .views import *


class GiveawayMixin:
    async def _launch_giveaway(self, ctx: commands.Context, hadiah: str, durasi_menit: int, jumlah_pemenang: int, min_level: int = 0, min_messages: int = 0, req_role: Optional[discord.Role] = None):
        end_time = datetime.utcnow() + timedelta(minutes=durasi_menit)
        end_timestamp = int(end_time.timestamp())
        role_id = req_role.id if req_role else None

        from cogs.v2_layout import build_v2_card, send_v2_message

        syarat_list = [f"• **Level Minimal:** `{min_level}`"]
        if min_messages > 0:
            syarat_list.append(f"• **Pesan Minimal:** `{min_messages}`")
        if req_role:
            syarat_list.append(f"• **Role Wajib:** {req_role.mention}")

        card = build_v2_card(
            title=f"🎁 GIVEAWAY: {hadiah}",
            description=(
                f"Sebuah undian giveaway baru telah dimulai!\n"
                f"Klik tombol **Ikut Giveaway** di bawah ini untuk berpartisipasi.\n\n"
                f"**Hadiah:** 🏆 **{hadiah}**\n"
                f"**Jumlah Pemenang:** 👥 `{jumlah_pemenang}` Orang\n"
                f"**Waktu Berakhir:** ⏳ <t:{end_timestamp}:R> (<t:{end_timestamp}:f>)"
            ),
            fields=[
                {"name": "📜 Syarat & Ketentuan", "value": "\n".join(syarat_list)}
            ],
            color=0xF1C40F,
            footer="Klik tombol Ikut Giveaway di bawah untuk mendaftar!"
        )

        view = GiveawayJoinView(self.bot, None, min_level, min_messages, role_id)

        resp = await send_v2_message(self.bot, ctx.channel.id, [card])
        if not resp:
            embed = discord.Embed(
                title=f"🎁 GIVEAWAY: {hadiah}",
                description=(
                    f"**Hadiah:** 🏆 **{hadiah}**\n"
                    f"**Pemenang:** `{jumlah_pemenang}` Orang\n"
                    f"**Berakhir:** <t:{end_timestamp}:R>"
                ),
                color=0xF1C40F
            )
            embed.add_field(name="📜 Syarat", value="\n".join(syarat_list))
            msg = await ctx.send(embed=embed, view=view)
        else:
            msg_id = int(resp["id"])
            msg = await ctx.channel.fetch_message(msg_id)
            await msg.edit(view=view)

        view.message_id = msg.id
        self.giveaways[msg.id] = view.participants

        await asyncio.sleep(durasi_menit * 60)

        try:
            msg = await ctx.channel.fetch_message(msg.id)
        except Exception:
            return

        anim_texts = ["Mengocok dadu keberuntungan 🎲...", "Menyeleksi peserta yang beruntung 🔍...", "Menyiapkan hadiah untuk pemenang ⏳..."]
        for teks in anim_texts:
            anim_embed = discord.Embed(title="🎉 MENGUNGKAP PEMENANG... 🎉", description=teks, color=0xF1C40F)
            await msg.edit(embed=anim_embed, view=None)
            await asyncio.sleep(1.5)

        if len(view.participants) == 0:
            fail_card = build_v2_card(
                title="🎁 GIVEAWAY SELESAI",
                description=f"Hadiah: **{hadiah}**\n\n❌ Tidak ada peserta yang berpartisipasi atau memenuhi syarat pada giveaway ini.",
                color=0xED4245,
                footer="Giveaway berakhir tanpa pemenang."
            )
            resp = await send_v2_message(self.bot, ctx.channel.id, [fail_card])
            if not resp:
                fail_embed = discord.Embed(title="🎁 GIVEAWAY SELESAI", description=f"Hadiah: **{hadiah}**\nTidak ada peserta yang berpartisipasi.", color=0xED4245)
                await msg.edit(embed=fail_embed, view=None)
            return

        winner_count = min(jumlah_pemenang, len(view.participants))
        winners = random.sample(view.participants, winner_count)
        winner_mentions = ", ".join([f"<@{w}>" for w in winners])

        try:
            all_level_data = load_json(LEVEL_FILE)
            g_data = all_level_data.setdefault(str(ctx.guild.id), {})
            for w_uid in winners:
                w_entry = g_data.setdefault(str(w_uid), {"exp": 0, "level": 0, "badges": []})
                w_entry["giveaway_wins"] = int(w_entry.get("giveaway_wins", 0) or 0) + 1
                w_member = ctx.guild.get_member(int(w_uid))
                if w_member:
                    sync_user_badges_in_memory(w_member, ctx.guild, w_entry, guild_data=g_data)
            save_json(LEVEL_FILE, all_level_data)
            mark_economy_dirty(self.bot, level=True)
        except Exception:
            pass

        win_card = build_v2_card(
            title=f"🎉 PEMENANG GIVEAWAY: {hadiah} 🎉",
            description=(
                f"Selamat kepada pemenang yang beruntung!\n\n"
                f"🏆 **Hadiah:** **{hadiah}**\n"
                f"👑 **Pemenang:** {winner_mentions}\n\n"
                f"Total peserta: `{len(view.participants)}` orang.\n"
                f"Silakan hubungi staf/admin untuk mengklaim hadiah Anda!"
            ),
            color=0x57F287,
            footer=f"Giveaway Selesai • {winner_count} Pemenang Terpilih"
        )
        resp = await send_v2_message(self.bot, ctx.channel.id, [win_card])
        if not resp:
            win_embed = discord.Embed(
                title=f"🎉 PEMENANG GIVEAWAY: {hadiah} 🎉",
                description=f"**Hadiah:** {hadiah}\n**Pemenang:** {winner_mentions}",
                color=0x57F287
            )
            await msg.edit(embed=win_embed, view=None)
        await ctx.send(f"🎊 Selamat kepada {winner_mentions}! Kalian memenangkan **{hadiah}**! 🎁")

    @commands.hybrid_command(name="giveaway", aliases=["kocok", "gstart"], description="Mulai giveaway baru (ketik tanpa argumen untuk buka formulir)")
    @commands.has_permissions(administrator=True)
    async def start_giveaway(
        self,
        ctx: commands.Context,
        hadiah: Optional[str] = None,
        durasi_menit: Optional[int] = None,
        jumlah_pemenang: Optional[int] = None,
        min_level: int = 0,
        min_messages: int = 0,
        req_role: Optional[discord.Role] = None
    ):
        if hadiah is None or durasi_menit is None or jumlah_pemenang is None:
            if ctx.interaction:
                modal = GiveawayModal(self, ctx)
                await ctx.interaction.response.send_modal(modal)
                return
            else:
                view = discord.ui.View(timeout=120)
                btn = discord.ui.Button(label="Buka Form Giveaway", style=discord.ButtonStyle.primary, emoji="🎁")
                async def btn_cb(inter: discord.Interaction):
                    if inter.user.id != ctx.author.id:
                        return await inter.response.send_message("Bukan sesi Anda.", ephemeral=True)
                    await inter.response.send_modal(GiveawayModal(self, ctx))
                btn.callback = btn_cb
                view.add_item(btn)
                await ctx.send("Klik tombol di bawah ini untuk membuka formulir giveaway interaktif:", view=view)
                return

        await self._launch_giveaway(ctx, hadiah, durasi_menit, jumlah_pemenang, min_level, min_messages, req_role)

    @commands.hybrid_command(name="reroll", aliases=["kocokulang", "greroll"], description="Pilih ulang pemenang giveaway")
    @commands.has_permissions(administrator=True)
    async def reroll_giveaway(self, ctx: commands.Context, message_id: str):
        try:
            msg_id_int = int(message_id)
        except ValueError:
            return await ctx.send("❌ ID Pesan tidak valid. Pastikan kamu memasukkan deretan angka ID pesan.")

        participants = self.giveaways.get(msg_id_int)

        if not participants:
            return await ctx.send("❌ Data giveaway tidak ditemukan. Pastikan bot belum direstart sejak giveaway dibuat.")

        if len(participants) == 0:
            return await ctx.send("❌ Tidak ada peserta yang bisa diundi ulang untuk giveaway ini.")

        winner = random.choice(participants)

        embed = discord.Embed(
            title="🎲 REROLL GIVEAWAY 🎲",
            description=f"Pemenang baru telah terpilih!\nSelamat kepada <@{winner}>! 🎉",
            color=discord.Color.blue()
        )

        await ctx.send(content=f"<@{winner}>", embed=embed)
