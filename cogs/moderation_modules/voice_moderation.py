import re
import discord
from discord.ext import commands
from discord import app_commands
from typing import Optional, Literal
from .common import *


class VoiceModerationMixin:
    def _is_voice_moderator(self, member: discord.Member) -> bool:
        if member.guild_permissions.administrator:
            return True
        perms = member.guild_permissions
        return perms.move_members or perms.mute_members or perms.deafen_members or perms.manage_guild

    def _parse_excluded_user_ids(
        self,
        exclude_member: Optional[discord.Member],
        exclude_users: Optional[str],
    ) -> set:
        ids = set()
        if exclude_member:
            ids.add(exclude_member.id)
        if exclude_users:
            for raw_id in re.findall(r"\d{15,22}", str(exclude_users)):
                try:
                    ids.add(int(raw_id))
                except ValueError:
                    pass
        return ids

    def _is_excluded_member(
        self,
        target: discord.Member,
        excluded_user_ids: set,
        exclude_role: Optional[discord.Role],
    ) -> bool:
        if excluded_user_ids and target.id in excluded_user_ids:
            return True
        if exclude_role and exclude_role in target.roles:
            return True
        return False

    def _format_exclusion_summary(
        self,
        guild: discord.Guild,
        excluded_user_ids: set,
        exclude_role: Optional[discord.Role],
    ) -> Optional[str]:
        parts = []
        if excluded_user_ids:
            user_labels = []
            for uid in sorted(excluded_user_ids):
                m_obj = guild.get_member(uid) if guild and hasattr(guild, "get_member") else None
                user_labels.append(f"{m_obj.display_name} ({uid})" if m_obj else str(uid))
            parts.append(", ".join(user_labels))
        if exclude_role:
            parts.append(f"Role @{exclude_role.name}")
        return ", ".join(parts) if parts else None

    def _filter_bulk_voice_targets(
        self,
        target_channel: discord.VoiceChannel,
        guild: discord.Guild,
        role: Optional[discord.Role],
        excluded_user_ids: set,
        exclude_role: Optional[discord.Role],
        extra_predicate=None,
    ):
        candidates = list(target_channel.members)
        if role:
            candidates = [m for m in candidates if role in m.roles]

        valid_targets = []
        excluded_count = 0
        for m in candidates:
            if m.id == self.bot.user.id:
                continue
            if m.top_role >= guild.me.top_role:
                continue
            if self._is_excluded_member(m, excluded_user_ids, exclude_role):
                excluded_count += 1
                continue
            if extra_predicate and not extra_predicate(m):
                continue
            valid_targets.append(m)

        return valid_targets, excluded_count

    @commands.hybrid_command(name="voicemute", aliases=["vmute", "vcmute", "servermute"], description="Server Mute atau Unmute member di Voice Channel")
    @commands.guild_only()
    @app_commands.default_permissions(mute_members=True)
    @app_commands.describe(
        action="Pilih tindakan: Mute atau Unmute",
        member="Member spesifik yang ingin di-mute/unmute (opsional)",
        all_members="Terapkan ke SEMUA member di Voice Channel (True/False)",
        role="Terapkan ke member yang memiliki role ini di Voice Channel (opsional)",
        channel="Voice Channel target (opsional, default: VC tempat Anda berada)",
        exclude_member="1 member yang dikecualikan agar status suaranya tidak diubah (opsional)",
        exclude_role="Role yang dikecualikan agar status suara pemiliknya tidak diubah (opsional)",
        exclude_users="Banyak member yang dikecualikan: mention @user1 @user2 atau ID dipisah spasi/koma (opsional)"
    )
    async def voice_mute(
        self,
        ctx: commands.Context,
        action: Literal["Mute", "Unmute"],
        member: Optional[discord.Member] = None,
        all_members: bool = False,
        role: Optional[discord.Role] = None,
        channel: Optional[discord.VoiceChannel] = None,
        exclude_member: Optional[discord.Member] = None,
        exclude_role: Optional[discord.Role] = None,
        exclude_users: Optional[str] = None
    ):
        await ctx.defer(ephemeral=True)
        if not self._is_voice_moderator(ctx.author):
            await ctx.send(embed=self._create_embed(description="❌ Anda tidak memiliki izin moderasi untuk menjalankan perintah ini.", color=self.color_error), ephemeral=True)
            return

        is_mute = (action == "Mute")
        action_str = "Mute" if is_mute else "Unmute"

        if not member and not all_members and not role:
            await ctx.send(
                embed=self._create_embed(
                    description=f"❌ Tentukan target untuk {action_str}: pilih parameter `member`, aktifkan `all_members: True`, atau tentukan `role`.",
                    color=self.color_error
                ),
                ephemeral=True
            )
            return

        excluded_user_ids = self._parse_excluded_user_ids(exclude_member, exclude_users)
        target_channel = channel or (ctx.author.voice.channel if ctx.author.voice else None)

        if member:
            if self._is_excluded_member(member, excluded_user_ids, exclude_role):
                await ctx.send(embed=self._create_embed(description=f"ℹ️ **{member.display_name}** masuk dalam daftar pengecualian sehingga tidak di-{action_str.lower()}.", color=self.color_info), ephemeral=True)
                return
            if not member.voice or not member.voice.channel:
                await ctx.send(embed=self._create_embed(description=f"❌ {member.display_name} sedang tidak berada di Voice Channel mana pun.", color=self.color_error), ephemeral=True)
                return
            if member.id == self.bot.user.id:
                await ctx.send(embed=self._create_embed(description="❌ Bot tidak dapat mengubah status suaranya sendiri.", color=self.color_error), ephemeral=True)
                return
            if member.top_role >= ctx.guild.me.top_role and member.id != ctx.guild.owner_id:
                await ctx.send(embed=self._create_embed(description="❌ Bot tidak dapat mengubah status suara member ini karena perannya lebih tinggi atau setara dengan bot.", color=self.color_error), ephemeral=True)
                return

            if member.voice.mute == is_mute:
                status_text = "sudah dalam kondisi termute" if is_mute else "tidak dalam kondisi termute"
                await ctx.send(embed=self._create_embed(description=f"ℹ️ {member.display_name} {status_text}.", color=self.color_info), ephemeral=True)
                return

            try:
                await member.edit(mute=is_mute)
                status_done = "dimatikan suaranya (Server Muted)" if is_mute else "diaktifkan kembali suaranya (Server Unmuted)"
                await ctx.send(embed=self._create_embed(description=f"✅ Suara **{member.display_name}** berhasil {status_done}.", color=self.color_success), ephemeral=True)
                await self.log_action(ctx.guild, f"🎙️ Voice {action_str}", {"Member": f"{member.display_name} ({member.id})", "Channel": member.voice.channel.name, "Status": action_str}, self.color_warning)
            except discord.Forbidden:
                await ctx.send(embed=self._create_embed(description="❌ Bot tidak memiliki izin (Mute Members) untuk mengubah status suara member tersebut.", color=self.color_error), ephemeral=True)
            except Exception as e:
                await ctx.send(embed=self._create_embed(description=f"❌ Terjadi kesalahan: {e}", color=self.color_error), ephemeral=True)
            return

        if not target_channel:
            await ctx.send(
                embed=self._create_embed(
                    description="❌ Anda harus bergabung ke Voice Channel terlebih dahulu atau tentukan parameter `channel`.",
                    color=self.color_error
                ),
                ephemeral=True
            )
            return

        valid_targets, excluded_count = self._filter_bulk_voice_targets(
            target_channel,
            ctx.guild,
            role,
            excluded_user_ids,
            exclude_role,
            extra_predicate=lambda m: bool(m.voice and m.voice.mute != is_mute),
        )

        if not valid_targets:
            extra_note = f" ({excluded_count} member masuk pengecualian.)" if excluded_count > 0 else ""
            await ctx.send(embed=self._create_embed(description=f"ℹ️ Tidak ada member di **{target_channel.name}** yang perlu di-{action_str.lower()}.{extra_note}", color=self.color_info), ephemeral=True)
            return

        success_count = 0
        failed_count = 0
        for m in valid_targets:
            try:
                await m.edit(mute=is_mute)
                success_count += 1
            except Exception:
                failed_count += 1

        verb = "dimatikan suaranya (Mute)" if is_mute else "dinyalakan suaranya (Unmute)"
        desc = f"✅ Berhasil mengatur **{success_count}** member di Voice Channel **{target_channel.name}** menjadi {verb}."
        if excluded_count > 0:
            desc += f"\n🛡️ Sebanyak **{excluded_count}** member dikecualikan."
        if failed_count > 0:
            desc += f"\n⚠️ Sebanyak **{failed_count}** member gagal diubah statusnya."

        log_fields = {
            "Channel": target_channel.name,
            "Total Terkena": f"{success_count} member",
            "Status": action_str,
            "Filter Role": role.name if role else "Semua Anggota",
        }
        exclusion_summary = self._format_exclusion_summary(ctx.guild, excluded_user_ids, exclude_role)
        if exclusion_summary:
            log_fields["Pengecualian"] = f"{exclusion_summary} ({excluded_count} member)"

        await ctx.send(embed=self._create_embed(description=desc, color=self.color_success), ephemeral=True)
        await self.log_action(
            ctx.guild,
            f"🎙️ Bulk Voice {action_str}",
            log_fields,
            self.color_warning
        )

    @commands.hybrid_command(name="voicedeafen", aliases=["vdeafen", "vcdeafen", "serverdeafen"], description="Server Deafen atau Undeafen member di Voice Channel")
    @commands.guild_only()
    @app_commands.default_permissions(deafen_members=True)
    @app_commands.describe(
        action="Pilih tindakan: Deafen atau Undeafen",
        member="Member spesifik yang ingin di-deafen/undeafen (opsional)",
        all_members="Terapkan ke SEMUA member di Voice Channel (True/False)",
        role="Terapkan ke member yang memiliki role ini di Voice Channel (opsional)",
        channel="Voice Channel target (opsional, default: VC tempat Anda berada)",
        exclude_member="1 member yang dikecualikan agar status pendengarannya tidak diubah (opsional)",
        exclude_role="Role yang dikecualikan agar status pendengaran pemiliknya tidak diubah (opsional)",
        exclude_users="Banyak member yang dikecualikan: mention @user1 @user2 atau ID dipisah spasi/koma (opsional)"
    )
    async def voice_deafen(
        self,
        ctx: commands.Context,
        action: Literal["Deafen", "Undeafen"],
        member: Optional[discord.Member] = None,
        all_members: bool = False,
        role: Optional[discord.Role] = None,
        channel: Optional[discord.VoiceChannel] = None,
        exclude_member: Optional[discord.Member] = None,
        exclude_role: Optional[discord.Role] = None,
        exclude_users: Optional[str] = None
    ):
        await ctx.defer(ephemeral=True)
        if not self._is_voice_moderator(ctx.author):
            await ctx.send(embed=self._create_embed(description="❌ Anda tidak memiliki izin moderasi untuk menjalankan perintah ini.", color=self.color_error), ephemeral=True)
            return

        is_deaf = (action == "Deafen")
        action_str = "Deafen" if is_deaf else "Undeafen"

        if not member and not all_members and not role:
            await ctx.send(
                embed=self._create_embed(
                    description=f"❌ Tentukan target untuk {action_str}: pilih parameter `member`, aktifkan `all_members: True`, atau tentukan `role`.",
                    color=self.color_error
                ),
                ephemeral=True
            )
            return

        excluded_user_ids = self._parse_excluded_user_ids(exclude_member, exclude_users)
        target_channel = channel or (ctx.author.voice.channel if ctx.author.voice else None)

        if member:
            if self._is_excluded_member(member, excluded_user_ids, exclude_role):
                await ctx.send(embed=self._create_embed(description=f"ℹ️ **{member.display_name}** masuk dalam daftar pengecualian sehingga tidak di-{action_str.lower()}.", color=self.color_info), ephemeral=True)
                return
            if not member.voice or not member.voice.channel:
                await ctx.send(embed=self._create_embed(description=f"❌ {member.display_name} sedang tidak berada di Voice Channel mana pun.", color=self.color_error), ephemeral=True)
                return
            if member.id == self.bot.user.id:
                await ctx.send(embed=self._create_embed(description="❌ Bot tidak dapat mengubah status pendengarannya sendiri.", color=self.color_error), ephemeral=True)
                return
            if member.top_role >= ctx.guild.me.top_role and member.id != ctx.guild.owner_id:
                await ctx.send(embed=self._create_embed(description="❌ Bot tidak dapat mengubah status pendengaran member ini karena perannya lebih tinggi atau setara dengan bot.", color=self.color_error), ephemeral=True)
                return

            if member.voice.deaf == is_deaf:
                status_text = "sudah dalam kondisi ditulikan" if is_deaf else "tidak dalam kondisi ditulikan"
                await ctx.send(embed=self._create_embed(description=f"ℹ️ {member.display_name} {status_text}.", color=self.color_info), ephemeral=True)
                return

            try:
                await member.edit(deafen=is_deaf)
                status_done = "ditulikan (Server Deafened)" if is_deaf else "dibuka kembali pendengarannya (Server Undeafened)"
                await ctx.send(embed=self._create_embed(description=f"✅ **{member.display_name}** berhasil {status_done}.", color=self.color_success), ephemeral=True)
                await self.log_action(ctx.guild, f"🎧 Voice {action_str}", {"Member": f"{member.display_name} ({member.id})", "Channel": member.voice.channel.name, "Status": action_str}, self.color_warning)
            except discord.Forbidden:
                await ctx.send(embed=self._create_embed(description="❌ Bot tidak memiliki izin (Deafen Members) untuk mengubah status pendengaran member tersebut.", color=self.color_error), ephemeral=True)
            except Exception as e:
                await ctx.send(embed=self._create_embed(description=f"❌ Terjadi kesalahan: {e}", color=self.color_error), ephemeral=True)
            return

        if not target_channel:
            await ctx.send(
                embed=self._create_embed(
                    description="❌ Anda harus bergabung ke Voice Channel terlebih dahulu atau tentukan parameter `channel`.",
                    color=self.color_error
                ),
                ephemeral=True
            )
            return

        valid_targets, excluded_count = self._filter_bulk_voice_targets(
            target_channel,
            ctx.guild,
            role,
            excluded_user_ids,
            exclude_role,
            extra_predicate=lambda m: bool(m.voice and m.voice.deaf != is_deaf),
        )

        if not valid_targets:
            extra_note = f" ({excluded_count} member masuk pengecualian.)" if excluded_count > 0 else ""
            await ctx.send(embed=self._create_embed(description=f"ℹ️ Tidak ada member di **{target_channel.name}** yang perlu di-{action_str.lower()}.{extra_note}", color=self.color_info), ephemeral=True)
            return

        success_count = 0
        failed_count = 0
        for m in valid_targets:
            try:
                await m.edit(deafen=is_deaf)
                success_count += 1
            except Exception:
                failed_count += 1

        verb = "ditulikan (Deafen)" if is_deaf else "dibuka kembali pendengarannya (Undeafen)"
        desc = f"✅ Berhasil mengatur **{success_count}** member di Voice Channel **{target_channel.name}** menjadi {verb}."
        if excluded_count > 0:
            desc += f"\n🛡️ Sebanyak **{excluded_count}** member dikecualikan."
        if failed_count > 0:
            desc += f"\n⚠️ Sebanyak **{failed_count}** member gagal diubah statusnya."

        log_fields = {
            "Channel": target_channel.name,
            "Total Terkena": f"{success_count} member",
            "Status": action_str,
            "Filter Role": role.name if role else "Semua Anggota",
        }
        exclusion_summary = self._format_exclusion_summary(ctx.guild, excluded_user_ids, exclude_role)
        if exclusion_summary:
            log_fields["Pengecualian"] = f"{exclusion_summary} ({excluded_count} member)"

        await ctx.send(embed=self._create_embed(description=desc, color=self.color_success), ephemeral=True)
        await self.log_action(
            ctx.guild,
            f"🎧 Bulk Voice {action_str}",
            log_fields,
            self.color_warning
        )
