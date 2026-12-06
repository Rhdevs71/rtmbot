from .common import *
from .views import *


class DynamicVoiceRoomCommandsMixin:
    @commands.hybrid_command(
        name="knock",
        aliases=["vcknock", "ketukpintu"],
        description="Ketuk pintu ruangan sementara yang terkunci untuk meminta izin masuk dan berbicara"
    )
    @app_commands.describe(room="Pilih ruangan suara sementara yang ingin kamu masuki")
    async def knock(self, ctx: commands.Context, room: discord.VoiceChannel = None):
        if not ctx.guild:
            return await ctx.send("❌ Perintah ini hanya dapat digunakan di dalam server.", ephemeral=True)

        target_vc = room
        if not target_vc:
            config = self.guild_config.get(str(ctx.guild.id), {})
            cat_id = config.get("target_category_id")
            if cat_id:
                category = ctx.guild.get_channel(int(cat_id))
                if category and isinstance(category, discord.CategoryChannel):
                    locked_rooms = []
                    for vc in category.voice_channels:
                        if str(vc.id) in self.active_temp_channels:
                            if vc.overwrites_for(ctx.guild.default_role).connect is False:
                                locked_rooms.append(vc)
                    if len(locked_rooms) == 1:
                        target_vc = locked_rooms[0]
                    elif len(locked_rooms) > 1:
                        names_list = "\n".join(f"• {r.name} (ID: `{r.id}`)" for r in locked_rooms[:5])
                        return await ctx.send(
                            f"🔍 Ditemukan beberapa ruangan terkunci. Silakan sebutkan ruangannya, contoh:\n`/knock room:#nama-ruangan`\n\nDaftar ruangan:\n{names_list}",
                            ephemeral=True
                        )

        if not target_vc:
            return await ctx.send("❌ Silakan pilih atau sebutkan ruangan yang ingin kamu ketuk pintunya: `/knock room:#nama-ruangan`", ephemeral=True)

        vc_id_str = str(target_vc.id)
        if vc_id_str not in self.active_temp_channels:
            return await ctx.send("❌ Channel tersebut bukan ruangan suara sementara yang aktif.", ephemeral=True)

        channel_info = self.active_temp_channels[vc_id_str]
        owner_id = int(channel_info.get("owner_id", 0))

        if owner_id == ctx.author.id:
            return await ctx.send("ℹ️ Kamu adalah pemilik ruangan ini, kamu tidak perlu mengetuk pintu.", ephemeral=True)

        if ctx.author in target_vc.members:
            return await ctx.send("ℹ️ Kamu sudah berada di dalam ruangan ini.", ephemeral=True)

        owner = ctx.guild.get_member(owner_id)
        if not owner:
            return await ctx.send("❌ Pemilik ruangan sedang tidak ditemukan di server.", ephemeral=True)

        view = KnockDecisionView(self, ctx.author.id, target_vc.id)
        knock_embed = discord.Embed(
            title="🚪 Tamu Mengetuk Pintu!",
            description=(
                f"**{ctx.author.mention}** (`{ctx.author.display_name}`) sedang mengetuk pintu ruanganmu "
                f"dan meminta izin untuk bergabung serta berbicara di **{target_vc.name}**.\n\n"
                f"Pilih tindakan di bawah:"
            ),
            color=0xFEE75C
        )
        knock_embed.set_thumbnail(url=ctx.author.display_avatar.url)
        knock_embed.set_footer(text="Izin akan otomatis disematkan jika kamu klik Izinkan")

        sent_notif = False
        try:
            await target_vc.send(content=f"{owner.mention}", embed=knock_embed, view=view)
            sent_notif = True
        except Exception:
            try:
                await owner.send(embed=knock_embed, view=view)
                sent_notif = True
            except Exception:
                pass

        if sent_notif:
            await ctx.send(f"🚪 Kamu telah mengetuk pintu ruangan **{target_vc.name}**. Permintaan telah dikirim ke pemilik ({owner.display_name}). Mohon tunggu responnya!", ephemeral=True)
        else:
            await ctx.send("❌ Gagal mengirimkan ketukan pintu ke pemilik ruangan.", ephemeral=True)

    @commands.hybrid_group(name="vc", description="Kelola ruangan pribadimu", fallback="help")
    async def vc_group(self, ctx):
        if ctx.invoked_subcommand is None:
            embed = discord.Embed(
                title="🎙️ Panduan Ruang Suara Pribadi",
                description="Saat kamu bergabung ke Channel Pemicu, bot akan otomatis membuat ruangan suara baru khusus untukmu!",
                color=0x5865F2
            )
            embed.add_field(
                name="Perintah Utama:",
                value=(
                    "`/vc lock`: Gembok ruangan dari orang luar\n"
                    "`/vc unlock`: Buka gembok ruangan\n"
                    "`/vc limit <angka>`: Atur kapasitas kursi (0 = bebas)\n"
                    "`/vc rename <nama_baru>`: Ubah nama ruangan\n"
                    "`/vc grant @user`: Beri izin khusus teman masuk & bicara\n"
                    "`/vc revoke @user`: Cabut izin teman\n"
                    "`/vc kick @user`: Keluarkan member dari ruangan\n"
                    "`/vc transfer @user`: Alihkan kepemilikan ruangan\n"
                    "`/vc delete`: Tutup ruangan sekarang"
                ),
                inline=False
            )
            embed.add_field(
                name="Fitur Tamu:",
                value="`/knock [room]`: Minta izin masuk ke ruangan yang sedang digembok",
                inline=False
            )
            await ctx.send(embed=embed)

    @vc_group.command(name="lock", description="Gembok ruangan agar orang lain tidak bisa masuk")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_lock(self, ctx):
        try:
            vc = ctx.author.voice.channel
            current_ov = vc.overwrites_for(ctx.guild.default_role)
            current_ov.connect = False
            current_ov.speak = True
            await vc.set_permissions(ctx.guild.default_role, overwrite=current_ov, reason=f"Ruangan digembok oleh {ctx.author.display_name}")
            await ctx.send(f"🔐 Pintu ruangan {vc.name} telah digembok.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vc_group.command(name="unlock", description="Buka gembok ruangan agar siapa saja bisa masuk")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_unlock(self, ctx):
        try:
            vc = ctx.author.voice.channel
            current_ov = vc.overwrites_for(ctx.guild.default_role)
            current_ov.connect = True
            current_ov.speak = True
            await vc.set_permissions(ctx.guild.default_role, overwrite=current_ov, reason=f"Gembok dibuka oleh {ctx.author.display_name}")
            await ctx.send(f"🔓 Gembok ruangan {vc.name} telah dibuka.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vc_group.command(name="limit", description="Atur maksimal jumlah orang di ruangan")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_set_limit(self, ctx, limit: int):
        if limit < 0 or limit > 99:
            return await ctx.send("Bot: Batas user harus antara 0 hingga 99.", ephemeral=True)
        try:
            vc = ctx.author.voice.channel
            await vc.edit(user_limit=limit, reason=f"User limit diatur oleh {ctx.author.display_name}")
            await ctx.send(f"👥 Batas kursi diatur ke: {limit if limit > 0 else 'tak terbatas'}.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vc_group.command(name="rename", description="Ganti papan nama ruangan")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_rename(self, ctx, *, new_name: str):
        if len(new_name) < 2 or len(new_name) > 100:
            return await ctx.send("Bot: Nama channel harus antara 2 hingga 100 karakter.", ephemeral=True)
        try:
            vc = ctx.author.voice.channel
            await vc.edit(name=new_name, reason=f"Nama channel diubah oleh {ctx.author.display_name}")
            await ctx.send(f"✏️ Nama ruangan diubah menjadi {new_name}.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vc_group.command(name="kick", description="Keluarkan penyusup dari ruangan")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_kick(self, ctx, member: discord.Member):
        if member.id == ctx.author.id or member.bot:
            return await ctx.send("Bot: Kamu tidak bisa menendang dirimu sendiri atau bot.", ephemeral=True)
        vc = ctx.author.voice.channel
        if member.voice and member.voice.channel == vc:
            try:
                await member.move_to(None, reason=f"Dikeluarkan oleh pemilik ruangan {ctx.author.display_name}")
                await ctx.send(f"👢 {member.display_name} telah dikeluarkan dari ruangan.", ephemeral=True)
            except Exception as e:
                await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)
        else:
            await ctx.send("Bot: Pengguna tersebut tidak berada di ruanganmu.", ephemeral=True)

    @vc_group.command(name="grant", description="Beri izin teman khusus masuk dan berbicara")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_grant(self, ctx, member: discord.Member):
        if member.bot: return
        try:
            vc = ctx.author.voice.channel
            await vc.set_permissions(member, connect=True, speak=True, view_channel=True, reason=f"Izin diberikan oleh {ctx.author.display_name}")
            await ctx.send(f"✅ {member.display_name} sekarang diizinkan bergabung dan berbicara di ruanganmu.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vc_group.command(name="revoke", description="Cabut izin masuk dari user tertentu")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_revoke(self, ctx, member: discord.Member):
        if member.bot: return
        try:
            vc = ctx.author.voice.channel
            await vc.set_permissions(member, connect=False, reason=f"Izin dicabut oleh {ctx.author.display_name}")
            await ctx.send(f"❌ Izin akses {member.display_name} telah dicabut.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vc_group.command(name="transfer", description="Berikan hak milik ruangan ke temanmu")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_transfer_owner(self, ctx, new_owner: discord.Member):
        vc = ctx.author.voice.channel
        vc_id_str = str(vc.id)
        if new_owner.bot or new_owner.id == ctx.author.id: return
        try:
            self.active_temp_channels[vc_id_str]["owner_id"] = str(new_owner.id)
            save_temp_channels(self.active_temp_channels)

            old_owner_overwrites = vc.overwrites_for(ctx.author)
            old_owner_overwrites.manage_channels = None
            old_owner_overwrites.manage_roles = None
            old_owner_overwrites.mute_members = None
            old_owner_overwrites.deafen_members = None
            old_owner_overwrites.move_members = None
            await vc.set_permissions(ctx.author, overwrite=old_owner_overwrites)

            new_owner_overwrites = vc.overwrites_for(new_owner)
            new_owner_overwrites.manage_channels = True
            new_owner_overwrites.manage_roles = True
            new_owner_overwrites.mute_members = True
            new_owner_overwrites.deafen_members = True
            new_owner_overwrites.move_members = True
            await vc.set_permissions(new_owner, overwrite=new_owner_overwrites)

            await ctx.send(f"👑 Kepemilikan ruangan berhasil dialihkan ke {new_owner.mention}!", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan saat mengalihkan kepemilikan: {e}", ephemeral=True)

    @vc_group.command(name="delete", description="Tutup paksa dan hapus ruanganmu sekarang")
    @commands.check(lambda ctx: ctx.cog.is_owner_vc(ctx))
    async def vc_delete(self, ctx):
        vc = ctx.author.voice.channel
        vc_id_str = str(vc.id)
        try:
            if vc_id_str in self.active_temp_channels:
                del self.active_temp_channels[vc_id_str]
                save_temp_channels(self.active_temp_channels)
            await ctx.send("🛑 Ruangan telah dibongkar dan ditutup.", ephemeral=True)
            await vc.delete(reason=f"Ruangan dihapus oleh pemilik {ctx.author.display_name}")
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan saat menghapus channel: {e}", ephemeral=True)
