from .common import *
from .views import *


class DynamicVoiceAdminCommandsMixin:
    @commands.hybrid_group(name="vcadmin", description="Admin: Kelola konfigurasi channel suara sementara", fallback="help")
    async def vcadmin_group(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send("Gunakan subcommand seperti `/vcadmin settrigger` atau `/vcadmin setcat`.", ephemeral=True)

    @vcadmin_group.command(name="settrigger", description="Admin: Atur channel pemicu untuk join-to-create")
    @commands.has_permissions(administrator=True)
    async def set_trigger_channel(self, ctx, channel: discord.VoiceChannel):
        try:
            self.guild_config[str(ctx.guild.id)] = self.guild_config.get(str(ctx.guild.id), {})
            self.guild_config[str(ctx.guild.id)]['trigger_vc_id'] = channel.id
            save_guild_config(self.guild_config)
            await ctx.send(f"Bot: Saluran pemicu untuk server ini telah diatur ke {channel.mention}.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vcadmin_group.command(name="setcat", description="Admin: Atur kategori tempat channel sementara dibuat")
    @commands.has_permissions(administrator=True)
    async def set_target_category(self, ctx, category: discord.CategoryChannel):
        try:
            self.guild_config[str(ctx.guild.id)] = self.guild_config.get(str(ctx.guild.id), {})
            self.guild_config[str(ctx.guild.id)]['target_category_id'] = category.id
            save_guild_config(self.guild_config)
            await ctx.send(f"Bot: Kategori target untuk saluran sementara telah diatur ke {category.mention}.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)

    @vcadmin_group.command(name="reset", description="Admin: Hapus total/reset pengaturan trigger & kategori (Mematikan fitur Temp VC)")
    @commands.has_permissions(administrator=True)
    async def reset_config(self, ctx):
        try:
            guild_id_str = str(ctx.guild.id)
            if guild_id_str in self.guild_config:
                self.guild_config[guild_id_str].pop('trigger_vc_id', None)
                self.guild_config[guild_id_str].pop('target_category_id', None)
                save_guild_config(self.guild_config)
                await ctx.send("🧹 Konfigurasi berhasil dihapus! Fitur Join-to-Create sekarang dalam kondisi **MATI** di server ini.", ephemeral=True)
            else:
                await ctx.send("❌ Server ini belum memiliki pengaturan Temp VC.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"❌ Terjadi kesalahan: {e}", ephemeral=True)

    @vcadmin_group.command(name="transfer", description="Admin: Paksa alihkan hak milik sebuah ruangan sementara")
    @commands.has_permissions(administrator=True)
    async def admin_vc_transfer_owner(self, ctx, channel: discord.VoiceChannel, new_owner: discord.Member):
        channel_id_str = str(channel.id)
        if channel_id_str not in self.active_temp_channels or new_owner.bot: return

        old_owner_id = self.active_temp_channels[channel_id_str].get('owner_id')
        old_owner = ctx.guild.get_member(int(old_owner_id)) if old_owner_id else None

        try:
            self.active_temp_channels[channel_id_str]['owner_id'] = str(new_owner.id)
            save_temp_channels(self.active_temp_channels)

            if old_owner and old_owner.id != new_owner.id:
                old_owner_overwrites = channel.overwrites_for(old_owner)
                old_owner_overwrites.manage_channels = None
                old_owner_overwrites.manage_roles = None
                old_owner_overwrites.mute_members = None
                old_owner_overwrites.deafen_members = None
                old_owner_overwrites.move_members = None
                await channel.set_permissions(old_owner, overwrite=old_owner_overwrites)

            new_owner_overwrites = channel.overwrites_for(new_owner)
            new_owner_overwrites.manage_channels = True
            new_owner_overwrites.manage_roles = True
            new_owner_overwrites.mute_members = True
            new_owner_overwrites.deafen_members = True
            new_owner_overwrites.move_members = True
            await channel.set_permissions(new_owner, overwrite=new_owner_overwrites)

            await ctx.send(f"👑 Kepemilikan saluran {channel.mention} dialihkan ke {new_owner.mention}.", ephemeral=True)
        except Exception as e:
            await ctx.send(f"Bot: Terjadi kesalahan: {e}", ephemeral=True)
