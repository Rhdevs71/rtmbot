import asyncio
import logging
import random
import struct
import time
from collections import deque
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from cogs.v2_layout import build_v2_card, edit_v2_message, send_v2_interaction, send_v2_message
from .equalizer import (
    MusicSettingsStore,
    build_audio_filter,
    clamp_float,
)
from .extractor import TrackInfo, resolve_audio_track, resolve_play_input, strip_emojis
from .playlist import PlaylistStore, build_auto_dj_query, pick_mood_queries, pick_random_dj_name
from .views import (
    EffectsPanelView,
    EqualizerPanelView,
    MusicPlayerView,
    build_effects_card,
    build_equalizer_card,
    build_music_player_card,
    build_playlist_v2_card,
    format_duration,
)
from .voice import (
    cleanup_voice_state,
    collect_voice_diagnostics,
    ensure_opus_loaded,
    find_ffmpeg_executable,
    safe_connect_voice,
    wait_until_voice_encryption_ready,
)

log = logging.getLogger("MusicCog")


class _FFmpegLogSink:
    def __init__(self, guild_id: int, title: str):
        self.guild_id = guild_id
        self.title = title
        self._buf = bytearray()

    def write(self, data: bytes) -> int:
        if not data:
            return 0
        self._buf.extend(data)
        while b"\n" in self._buf:
            idx = self._buf.index(b"\n")
            line = bytes(self._buf[:idx]).decode("utf-8", errors="ignore").strip()
            del self._buf[:idx + 1]
            if line:
                log.warning("FFmpeg [guild=%s | %s]: %s", self.guild_id, self.title[:40], line)
        return len(data)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        if self._buf:
            tail = bytes(self._buf).decode("utf-8", errors="ignore").strip()
            self._buf.clear()
            if tail:
                log.warning("FFmpeg [guild=%s | %s]: %s", self.guild_id, self.title[:40], tail)


class _MonitoredPCMSource(discord.AudioSource):
    def __init__(self, inner: discord.PCMVolumeTransformer, guild_id: int, title: str):
        self.inner = inner
        self.guild_id = guild_id
        self.title = title
        self.frames_read = 0
        self.nonzero_logged = False
        self.silence_warned = False

    @property
    def volume(self) -> float:
        return self.inner.volume

    @volume.setter
    def volume(self, value: float) -> None:
        self.inner.volume = value

    def read(self) -> bytes:
        data = self.inner.read()
        if data:
            self.frames_read += 1
            if not self.nonzero_logged:
                if any(data):
                    self.nonzero_logged = True
                    sample = struct.unpack_from("<h", data, 0)[0] if len(data) >= 2 else 0
                    log.info(
                        "[AUDIO_FLOW] guild=%s title=%r frame=%d bytes=%d first_sample=%d vol=%.2f",
                        self.guild_id,
                        self.title[:40],
                        self.frames_read,
                        len(data),
                        sample,
                        self.inner.volume,
                    )
                elif self.frames_read >= 75 and not self.silence_warned:
                    self.silence_warned = True
                    log.warning(
                        "[AUDIO_SILENT] guild=%s title=%r membaca %d frame (1.5s) PCM bernilai nol (vol=%.2f)",
                        self.guild_id,
                        self.title[:40],
                        self.frames_read,
                        self.inner.volume,
                    )
        return data

    def is_opus(self) -> bool:
        return self.inner.is_opus()

    def cleanup(self) -> None:
        self.inner.cleanup()


class MusicCog(commands.Cog, name="Music"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.settings = MusicSettingsStore(bot)
        self.playlists = PlaylistStore(bot)
        self.queues: dict[int, deque[TrackInfo]] = {}
        self.now_playing: dict[int, TrackInfo] = {}
        self.text_channels: dict[int, int] = {}
        self.player_messages: dict[int, tuple[int, int]] = {}
        self.is_muted: dict[int, bool] = {}
        self._idle_tasks: dict[int, asyncio.Task] = {}
        self._stop_leaving: set[int] = set()
        self._play_timers: dict[int, dict] = {}
        self._restarting: set[int] = set()
        self._skipping: set[int] = set()
        self._audio_locks: dict[int, asyncio.Lock] = {}
        self._stream_seq: dict[int, int] = {}
        self._active_stream_seq: dict[int, int] = {}
        self._recent_titles: dict[int, deque[str]] = {}
        self._last_played_track: dict[int, TrackInfo] = {}
        self._session_inviters: dict[int, int] = {}
        self._action_votes: dict[int, dict[str, set[int]]] = {}

        self.bot.add_view(MusicPlayerView(self))
        self.bot.add_view(EqualizerPanelView(self))
        self.bot.add_view(EffectsPanelView(self))

    def cog_unload(self):
        for task in list(self._idle_tasks.values()):
            task.cancel()
        self._idle_tasks.clear()

    def _get_queue(self, guild_id: int) -> deque[TrackInfo]:
        if guild_id not in self.queues:
            self.queues[guild_id] = deque()
        return self.queues[guild_id]

    def _get_audio_lock(self, guild_id: int) -> asyncio.Lock:
        if guild_id not in self._audio_locks:
            self._audio_locks[guild_id] = asyncio.Lock()
        return self._audio_locks[guild_id]

    def _cancel_idle_timer(self, guild_id: int) -> None:
        self._stop_leaving.discard(guild_id)
        task = self._idle_tasks.pop(guild_id, None)
        if task and not task.done():
            task.cancel()

    def is_stop_leaving(self, guild_id: int) -> bool:
        return guild_id in self._stop_leaving

    def _clear_action_votes(self, guild_id: int) -> None:
        self._action_votes.pop(guild_id, None)

    async def check_action_permission_or_vote(self, interaction_or_ctx, action: str, action_label: str) -> tuple[bool, Optional[str]]:
        if isinstance(interaction_or_ctx, discord.Interaction):
            user = interaction_or_ctx.user
            guild = interaction_or_ctx.guild
        else:
            user = getattr(interaction_or_ctx, "author", None) or getattr(interaction_or_ctx, "user", None)
            guild = interaction_or_ctx.guild

        if not guild:
            return False, "Perintah hanya dapat digunakan di dalam server."

        vc = guild.voice_client
        if not vc or not vc.channel:
            return True, None

        listeners = [m for m in vc.channel.members if not m.bot]
        if len(listeners) <= 1:
            return True, None

        is_owner = False
        if hasattr(self.bot, "is_owner"):
            try:
                is_owner = await self.bot.is_owner(user)
            except Exception:
                is_owner = False
        if not is_owner and getattr(self.bot, "owner_ids", None):
            is_owner = user.id in self.bot.owner_ids

        is_guild_owner = (user.id == guild.owner_id)
        perms = getattr(user, "guild_permissions", None)
        is_admin = bool(perms and (perms.administrator or perms.manage_guild))
        is_inviter = (user.id == self._session_inviters.get(guild.id))

        np_track = self.now_playing.get(guild.id)
        is_requester = False
        if action in ("skip", "pause") and np_track:
            if getattr(np_track, "requester_id", None) == user.id:
                is_requester = True

        if is_owner or is_guild_owner or is_admin or is_inviter or is_requester:
            return True, None

        needed = (len(listeners) // 2) + 1
        guild_votes = self._action_votes.setdefault(guild.id, {})
        votes = guild_votes.setdefault(action, set())

        active_ids = {m.id for m in listeners}
        votes.intersection_update(active_ids)

        if user.id in votes:
            return False, f"🗳️ Kamu sudah memberikan suara untuk **{action_label}**! ({len(votes)}/{needed} suara terdaftar)."

        votes.add(user.id)
        current = len(votes)
        if current >= needed:
            votes.clear()
            return True, f"🗳️ Vote **{action_label}** disetujui ({current}/{needed} suara dari pendengar di voice channel)!"

        return False, f"🗳️ Vote **{action_label}** tercatat: **{current}/{needed}** suara. Butuh **{needed - current}** suara lagi dari pendengar di voice channel."

    async def handle_add_song_modal(self, interaction: discord.Interaction, query: str) -> None:
        raw = (query or "").strip()
        if not raw:
            return await interaction.response.send_message("❌ Masukkan judul lagu atau link terlebih dahulu.", ephemeral=True)

        member = interaction.user
        if not getattr(member, "voice", None) or not member.voice.channel:
            return await interaction.response.send_message("❌ Kamu harus berada di Voice Channel terlebih dahulu.", ephemeral=True)

        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        target_ch = member.voice.channel

        vc = guild.voice_client
        if not vc or not vc.is_connected():
            vc, err = await safe_connect_voice(target_ch)
            if err or not vc:
                return await interaction.followup.send(f"❌ Gagal bergabung ke **{target_ch.name}**: {err}", ephemeral=True)
            self._session_inviters[guild.id] = member.id
            self.text_channels[guild.id] = interaction.channel_id

        self._cancel_idle_timer(guild.id)
        if not find_ffmpeg_executable():
            return await interaction.followup.send("❌ Layanan pemutar audio sedang mengalami gangguan di server.", ephemeral=True)

        tracks, errors = await resolve_play_input(
            raw,
            requester=member.display_name,
            requester_id=member.id,
            max_playlist=150,
        )
        if not tracks:
            reason = errors[-1] if errors else "Lagu tersebut tidak ditemukan atau sedang tidak tersedia."
            return await interaction.followup.send(f"❌ {reason}", ephemeral=True)

        queue = self._get_queue(guild.id)
        was_busy = vc.is_playing() or vc.is_paused()
        queue.extend(tracks)
        first_track = tracks[0]

        if len(tracks) > 1:
            await interaction.followup.send(
                f"📑 Playlist dimuat (**{len(tracks)} lagu**) dan dimasukkan ke antrean!",
                ephemeral=True,
            )
            if not was_busy:
                await self._play_next(guild.id)
            else:
                await self.refresh_player_card(guild.id)
            return

        if was_busy:
            pos = len(queue)
            await interaction.followup.send(
                f"✅ **{first_track.title}** berhasil ditambahkan ke antrean (Posisi #{pos})!",
                ephemeral=True,
            )
            await self.refresh_player_card(guild.id)
            return

        await interaction.followup.send(
            f"🎶 Memutar **{first_track.title}**...",
            ephemeral=True,
        )
        await self._play_next(guild.id)

    def _clear_action_votes(self, guild_id: int) -> None:
        self._action_votes.pop(guild_id, None)

    async def check_action_permission_or_vote(self, interaction_or_ctx, action: str, action_label: str) -> tuple[bool, Optional[str]]:
        if isinstance(interaction_or_ctx, discord.Interaction):
            user = interaction_or_ctx.user
            guild = interaction_or_ctx.guild
        else:
            user = getattr(interaction_or_ctx, "author", None) or getattr(interaction_or_ctx, "user", None)
            guild = interaction_or_ctx.guild

        if not guild:
            return False, "Perintah hanya dapat digunakan di dalam server."

        vc = guild.voice_client
        if not vc or not vc.channel:
            return True, None

        listeners = [m for m in vc.channel.members if not m.bot]
        if len(listeners) <= 1:
            return True, None

        is_owner = False
        if hasattr(self.bot, "is_owner"):
            try:
                is_owner = await self.bot.is_owner(user)
            except Exception:
                is_owner = False
        if not is_owner and getattr(self.bot, "owner_ids", None):
            is_owner = user.id in self.bot.owner_ids

        is_guild_owner = (user.id == guild.owner_id)
        perms = getattr(user, "guild_permissions", None)
        is_admin = bool(perms and (perms.administrator or perms.manage_guild))
        is_inviter = (user.id == self._session_inviters.get(guild.id))

        np_track = self.now_playing.get(guild.id)
        is_requester = False
        if action in ("skip", "pause") and np_track:
            if getattr(np_track, "requester_id", None) == user.id:
                is_requester = True

        if is_owner or is_guild_owner or is_admin or is_inviter or is_requester:
            return True, None

        needed = (len(listeners) // 2) + 1
        guild_votes = self._action_votes.setdefault(guild.id, {})
        votes = guild_votes.setdefault(action, set())

        active_ids = {m.id for m in listeners}
        votes.intersection_update(active_ids)

        if user.id in votes:
            return False, f"🗳️ Kamu sudah memberikan suara untuk **{action_label}**! ({len(votes)}/{needed} suara terdaftar)."

        votes.add(user.id)
        current = len(votes)
        if current >= needed:
            votes.clear()
            return True, f"🗳️ Vote **{action_label}** disetujui ({current}/{needed} suara dari pendengar di voice channel)!"

        return False, f"🗳️ Vote **{action_label}** tercatat: **{current}/{needed}** suara. Butuh **{needed - current}** suara lagi dari pendengar di voice channel."

    async def handle_add_song_modal(self, interaction: discord.Interaction, query: str) -> None:
        raw = (query or "").strip()
        if not raw:
            return await interaction.response.send_message("❌ Masukkan judul lagu atau link terlebih dahulu.", ephemeral=True)

        member = interaction.user
        if not getattr(member, "voice", None) or not member.voice.channel:
            return await interaction.response.send_message("❌ Kamu harus berada di Voice Channel terlebih dahulu.", ephemeral=True)

        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        target_ch = member.voice.channel

        vc = guild.voice_client
        if not vc or not vc.is_connected():
            vc, err = await safe_connect_voice(target_ch)
            if err or not vc:
                return await interaction.followup.send(f"❌ Gagal bergabung ke **{target_ch.name}**: {err}", ephemeral=True)
            self._session_inviters[guild.id] = member.id
            self.text_channels[guild.id] = interaction.channel_id

        self._cancel_idle_timer(guild.id)
        if not find_ffmpeg_executable():
            return await interaction.followup.send("❌ Layanan pemutar audio sedang mengalami gangguan di server.", ephemeral=True)

        tracks, errors = await resolve_play_input(
            raw,
            requester=member.display_name,
            requester_id=member.id,
            max_playlist=150,
        )
        if not tracks:
            reason = errors[-1] if errors else "Lagu tersebut tidak ditemukan atau sedang tidak tersedia."
            return await interaction.followup.send(f"❌ {reason}", ephemeral=True)

        queue = self._get_queue(guild.id)
        was_busy = vc.is_playing() or vc.is_paused()
        queue.extend(tracks)
        first_track = tracks[0]

        if len(tracks) > 1:
            await interaction.followup.send(
                f"📑 Playlist dimuat (**{len(tracks)} lagu**) dan dimasukkan ke antrean!",
                ephemeral=True,
            )
            if not was_busy:
                await self._play_next(guild.id)
            else:
                await self.refresh_player_card(guild.id)
            return

        if was_busy:
            pos = len(queue)
            await interaction.followup.send(
                f"✅ **{first_track.title}** berhasil ditambahkan ke antrean (Posisi #{pos})!",
                ephemeral=True,
            )
            await self.refresh_player_card(guild.id)
            return

        await interaction.followup.send(
            f"🎶 Memutar **{first_track.title}**...",
            ephemeral=True,
        )
        await self._play_next(guild.id)

    def _schedule_idle_disconnect(self, guild_id: int, delay: int = 120, reason: str = "idle") -> None:
        self._cancel_idle_timer(guild_id)
        if reason == "stop":
            self._stop_leaving.add(guild_id)

        async def _idle_wait():
            try:
                await asyncio.sleep(delay)
                self._stop_leaving.discard(guild_id)
                guild = self.bot.get_guild(guild_id)
                if not guild:
                    return
                vc = guild.voice_client
                if vc and (not vc.is_playing() and not vc.is_paused()) and not self.now_playing.get(guild_id):
                    self._get_queue(guild_id).clear()
                    self.now_playing.pop(guild_id, None)
                    self._play_timers.pop(guild_id, None)
                    await cleanup_voice_state(guild)
                    await self.refresh_player_card(guild_id)
                    ch_id = self.text_channels.get(guild_id)
                    ch = guild.get_channel(ch_id) if ch_id else None
                    if ch:
                        msg = (
                            "👋 Pemutaran dihentikan — bot keluar otomatis dari kanal suara."
                            if reason == "stop"
                            else "👋 Keluar otomatis karena tidak ada lagu yang diputar di kanal suara."
                        )
                        await ch.send(msg)
            except asyncio.CancelledError:
                self._stop_leaving.discard(guild_id)
            except Exception as exc:
                self._stop_leaving.discard(guild_id)
                log.debug("Idle timer error untuk guild %s: %s", guild_id, exc)

        self._idle_tasks[guild_id] = asyncio.create_task(_idle_wait())

    def _reset_play_timer(self, guild_id: int, offset_sec: float = 0.0, speed: float = 1.0) -> None:
        self._play_timers[guild_id] = {
            "started_at": time.monotonic(),
            "accumulated": float(offset_sec),
            "paused": False,
            "speed": clamp_float(speed, 0.5, 2.0, 1.0),
        }

    def mark_paused(self, guild_id: int) -> None:
        st = self._play_timers.get(guild_id)
        if not st or st.get("paused"):
            return
        spd = clamp_float(st.get("speed", 1.0), 0.5, 2.0, 1.0)
        st["accumulated"] += max(0.0, time.monotonic() - st["started_at"]) * spd
        st["paused"] = True

    def mark_resumed(self, guild_id: int) -> None:
        st = self._play_timers.get(guild_id)
        if not st or not st.get("paused"):
            return
        st["started_at"] = time.monotonic()
        st["paused"] = False

    def get_elapsed_seconds(self, guild_id: int) -> float:
        st = self._play_timers.get(guild_id)
        if not st:
            return 0.0
        total = float(st.get("accumulated", 0.0))
        if not st.get("paused"):
            spd = clamp_float(st.get("speed", 1.0), 0.5, 2.0, 1.0)
            total += max(0.0, time.monotonic() - st["started_at"]) * spd
        return total

    async def _send_channel_notice(self, guild_id: int, content: Optional[str] = None) -> None:
        ch_id = self.text_channels.get(guild_id)
        guild = self.bot.get_guild(guild_id)
        if not guild or not ch_id or not content:
            return
        ch = guild.get_channel(ch_id)
        if ch:
            try:
                await ch.send(content=content)
            except Exception:
                pass

    async def refresh_player_card(self, guild_id: int, force_new: bool = False) -> None:
        ch_id = self.text_channels.get(guild_id)
        if not ch_id:
            return
        card = build_music_player_card(self, guild_id)
        view = MusicPlayerView(self) if self.now_playing.get(guild_id) else None
        old_ref = self.player_messages.get(guild_id)

        if old_ref and not force_new:
            old_ch_id, old_msg_id = old_ref
            if old_ch_id == ch_id:
                res = await edit_v2_message(self.bot, old_ch_id, old_msg_id, [card], view=view)
                if not (isinstance(res, dict) and "error_msg" in res):
                    return

        if old_ref and force_new:
            old_ch_id, old_msg_id = old_ref
            guild = self.bot.get_guild(guild_id)
            old_ch = guild.get_channel(old_ch_id) if guild else None
            if old_ch:
                try:
                    old_msg = await old_ch.fetch_message(old_msg_id)
                    await old_msg.delete()
                except Exception:
                    pass

        resp = await send_v2_message(self.bot, ch_id, [card], view=view)
        if isinstance(resp, dict) and "id" in resp:
            self.player_messages[guild_id] = (ch_id, int(resp["id"]))
        elif hasattr(resp, "id"):
            self.player_messages[guild_id] = (ch_id, int(resp.id))

    async def _start_track_stream(self, guild_id: int, track: TrackInfo, seek_seconds: int = 0) -> bool:
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return False
        vc = guild.voice_client
        if not vc or not vc.is_connected():
            return False

        ffmpeg_exe = find_ffmpeg_executable()
        if not ffmpeg_exe:
            log.error("Audio binary tidak ditemukan di sistem atau virtualenv.")
            await self._send_channel_notice(guild_id, "❌ Layanan pemutar audio sedang tidak tersedia di server.")
            return False

        enc_info = await wait_until_voice_encryption_ready(vc, timeout=2.5)
        cfg = self.settings.get(guild_id)
        is_hls = ".m3u8" in (track.stream_url or "").lower()
        before_parts = []
        if seek_seconds > 0 and not is_hls:
            before_parts.append(f"-ss {int(seek_seconds)}")
        if not is_hls:
            before_parts.append("-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5")
        before_parts.append("-rw_timeout 15000000")
        if track.user_agent:
            safe_ua = track.user_agent.replace('"', "").replace("\r", "").replace("\n", "")
            before_parts.append(f'-user_agent "{safe_ua}"')
        else:
            before_parts.append('-user_agent "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"')
        if track.headers:
            headers_list = []
            for hk, hv in track.headers.items():
                if hk and hv and str(hk).lower() != "user-agent":
                    clean_k = str(hk).replace("\r", "").replace("\n", "").replace('"', "")
                    clean_v = str(hv).replace("\r", "").replace("\n", "").replace('"', "")
                    headers_list.append(f"{clean_k}: {clean_v}")
            if headers_list:
                hdr_str = "\r\n".join(headers_list) + "\r\n"
                before_parts.append(f'-headers "{hdr_str}"')
        before_parts.append("-nostdin")
        before_opts = " ".join(before_parts)

        af_chain = build_audio_filter(cfg)
        if seek_seconds > 0 and is_hls:
            trim_prefix = f"atrim=start={int(seek_seconds)},asetpts=PTS-STARTPTS"
            af_chain = f"{trim_prefix},{af_chain}" if af_chain else trim_prefix
        options_str = f'-vn -af "{af_chain}"' if af_chain else "-vn"

        vol = 0.0 if self.is_muted.get(guild_id) else clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7)
        stderr_sink = _FFmpegLogSink(guild_id, track.title)
        try:
            raw_source = discord.FFmpegPCMAudio(
                track.stream_url,
                executable=ffmpeg_exe,
                before_options=before_opts,
                options=options_str,
                stderr=stderr_sink,
            )
            vol_source = discord.PCMVolumeTransformer(raw_source, volume=vol)
            source = _MonitoredPCMSource(vol_source, guild_id, track.title)
        except Exception as exc:
            log.error("Gagal menyiapkan stream audio untuk '%s': %s", track.title, exc, exc_info=True)
            return False

        stream_seq = self._stream_seq.get(guild_id, 0) + 1
        self._stream_seq[guild_id] = stream_seq
        self._active_stream_seq[guild_id] = stream_seq
        speed_val = clamp_float(cfg.get("fx_speed", 1.0), 0.75, 1.50, 1.0)

        log.info(
            "[PLAYBACK] guild=%s seq=%d seek=%d title=%r source=%s hls=%s vol=%.2f af=%r ffmpeg=%s opus=%s dave_ver=%s can_encrypt=%s mode=%s",
            guild_id,
            stream_seq,
            int(seek_seconds),
            track.title[:50],
            track.source_name,
            is_hls,
            vol,
            af_chain or "none",
            ffmpeg_exe,
            ensure_opus_loaded(),
            enc_info.get("dave_ver"),
            enc_info.get("can_encrypt"),
            enc_info.get("mode"),
        )

        self.now_playing[guild_id] = track
        self._last_played_track[guild_id] = track
        self._clear_action_votes(guild_id)
        recent = self._recent_titles.setdefault(guild_id, deque(maxlen=25))
        if track.title and (not recent or recent[-1].lower() != track.title.lower()):
            recent.append(track.title)
        self._reset_play_timer(guild_id, offset_sec=seek_seconds, speed=speed_val)
        self._cancel_idle_timer(guild_id)
        loop = asyncio.get_running_loop()

        def _after_cb(err: Optional[Exception]):
            stderr_sink.close()
            fut = asyncio.run_coroutine_threadsafe(self._on_track_end(guild_id, err, stream_seq), loop)
            try:
                fut.result(timeout=5)
            except Exception:
                pass

        if vc.is_playing() or vc.is_paused():
            vc.stop()
            await asyncio.sleep(0.05)

        vc.play(source, after=_after_cb)
        return True

    async def apply_live_audio_changes(self, guild_id: int, restart_filter: bool = False) -> None:
        async with self._get_audio_lock(guild_id):
            guild = self.bot.get_guild(guild_id)
            if not guild or not guild.voice_client:
                return
            vc = guild.voice_client
            cfg = self.settings.get(guild_id)
            target_vol = 0.0 if self.is_muted.get(guild_id) else clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7)
            if vc.source and hasattr(vc.source, "volume"):
                vc.source.volume = target_vol

            if restart_filter:
                track = self.now_playing.get(guild_id)
                if not track or not track.stream_url or not vc.is_connected():
                    return
                if not (vc.is_playing() or vc.is_paused() or guild_id in self._restarting):
                    return
                was_paused = vc.is_paused()
                seek_sec = max(0, int(self.get_elapsed_seconds(guild_id)))
                if track.duration and seek_sec >= track.duration - 2:
                    seek_sec = max(0, track.duration - 3)
                self._restarting.add(guild_id)
                try:
                    pending_seq = self._stream_seq.get(guild_id, 0) + 1
                    self._active_stream_seq[guild_id] = pending_seq
                    if vc.is_playing() or vc.is_paused():
                        vc.stop()
                        await asyncio.sleep(0.12)
                    started = await self._start_track_stream(guild_id, track, seek_seconds=seek_sec)
                    if started and was_paused and guild.voice_client:
                        guild.voice_client.pause()
                        self.mark_paused(guild_id)
                finally:
                    self._restarting.discard(guild_id)

    async def stop_and_clear(self, guild_id: int) -> None:
        self._get_queue(guild_id).clear()
        self.now_playing.pop(guild_id, None)
        self._play_timers.pop(guild_id, None)
        self._active_stream_seq.pop(guild_id, None)
        self._clear_action_votes(guild_id)
        self._session_inviters.pop(guild_id, None)
        self._restarting.discard(guild_id)
        self._skipping.discard(guild_id)
        guild = self.bot.get_guild(guild_id)
        vc = guild.voice_client if guild else None
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
        self._schedule_idle_disconnect(guild_id, delay=5, reason="stop")

    async def _play_next(self, guild_id: int) -> None:
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
        vc = guild.voice_client
        if not vc or not vc.is_connected():
            self.now_playing.pop(guild_id, None)
            self._play_timers.pop(guild_id, None)
            self._clear_action_votes(guild_id)
            self._get_queue(guild_id).clear()
            await self.refresh_player_card(guild_id)
            return

        queue = self._get_queue(guild_id)
        if not queue:
            cfg = self.settings.get(guild_id)
            last_track = self._last_played_track.get(guild_id) or self.now_playing.get(guild_id)
            humans = [m for m in getattr(vc.channel, "members", []) if not m.bot] if vc.channel else []
            if cfg.get("auto_dj") and last_track is not None and humans and guild_id not in self._stop_leaving:
                auto_q = build_auto_dj_query(last_track, self._recent_titles.get(guild_id))
                random_dj = pick_random_dj_name()
                next_track, _ = await resolve_audio_track(auto_q, requester=random_dj)
                if next_track and vc.is_connected():
                    ok = await self._start_track_stream(guild_id, next_track, seek_seconds=0)
                    if ok:
                        await self.refresh_player_card(guild_id, force_new=True)
                        return
            self.now_playing.pop(guild_id, None)
            self._play_timers.pop(guild_id, None)
            self._clear_action_votes(guild_id)
            self._schedule_idle_disconnect(guild_id, delay=30)
            await self.refresh_player_card(guild_id)
            return

        track = queue.popleft()
        if not track.stream_url and track.pending_query:
            resolved, _ = await resolve_audio_track(
                track.pending_query,
                requester=track.requester,
                requester_id=track.requester_id,
            )
            if not resolved and ("youtube" in (track.source_name or "").lower() or "pytube" in (track.source_name or "").lower()):
                clean_title = (track.title or "").split("-")[0].strip() or track.title
                if clean_title:
                    resolved, _ = await resolve_audio_track(
                        f"scsearch5:{clean_title}",
                        requester=track.requester,
                        requester_id=track.requester_id,
                    )
            if not resolved:
                await self._send_channel_notice(guild_id, f"⚠️ Lagu **{track.title}** tidak tersedia, lanjut ke antrean berikutnya.")
                await self._play_next(guild_id)
                return
            track = resolved

        ok = await self._start_track_stream(guild_id, track, seek_seconds=0)
        if not ok:
            if "youtube" in (track.source_name or "").lower() or "pytube" in (track.source_name or "").lower():
                clean_title = (track.title or "").split("-")[0].strip() or track.title
                if clean_title:
                    sc_track, _ = await resolve_audio_track(
                        f"scsearch5:{clean_title}",
                        requester=track.requester,
                        requester_id=track.requester_id,
                    )
                    if sc_track:
                        ok = await self._start_track_stream(guild_id, sc_track, seek_seconds=0)
            if not ok:
                await self._send_channel_notice(guild_id, f"⚠️ Lagu **{track.title}** gagal diputar, lanjut ke berikutnya.")
                await self._play_next(guild_id)
                return

        await self.refresh_player_card(guild_id, force_new=True)

    async def _on_track_end(self, guild_id: int, error: Optional[Exception], stream_seq: int = 0) -> None:
        if stream_seq and self._active_stream_seq.get(guild_id) != stream_seq:
            return
        self._clear_action_votes(guild_id)
        finished_track = self.now_playing.get(guild_id)
        elapsed = self.get_elapsed_seconds(guild_id)
        log.info(
            "[PLAYBACK_END] guild=%s seq=%d title=%r elapsed=%.1fs error=%s",
            guild_id,
            stream_seq,
            finished_track.title[:50] if finished_track else "-",
            elapsed,
            error,
        )
        if error:
            log.error("Playback error di guild %s: %s", guild_id, error)
        if guild_id in self._restarting:
            self._restarting.discard(guild_id)
            return

        skipped = guild_id in self._skipping
        self._skipping.discard(guild_id)

        if not skipped and finished_track:
            cfg = self.settings.get(guild_id)
            loop_mode = cfg.get("loop_mode", "off")
            queue = self._get_queue(guild_id)
            if loop_mode == "track":
                queue.appendleft(finished_track)
            elif loop_mode == "queue":
                queue.append(finished_track)

        await self._play_next(guild_id)

    async def _ensure_voice_for_ctx(self, ctx: commands.Context) -> Optional[discord.VoiceClient]:
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("❌ Kamu harus berada di Voice Channel terlebih dahulu.")
            return None
        target_ch = ctx.author.voice.channel
        vc, err = await safe_connect_voice(target_ch)
        if err or not vc:
            await ctx.send(f"❌ Gagal bergabung ke **{target_ch.name}**: {err}")
            return None
        self._session_inviters[ctx.guild.id] = ctx.author.id
        self.text_channels[ctx.guild.id] = ctx.channel.id
        return vc

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if not member.guild:
            return
        guild_id = member.guild.id
        if member.id == self.bot.user.id:
            if before.channel is not None and after.channel is None:
                self._cancel_idle_timer(guild_id)
                self._session_inviters.pop(guild_id, None)
                self._clear_action_votes(guild_id)
                self._get_queue(guild_id).clear()
                self.now_playing.pop(guild_id, None)
                self._play_timers.pop(guild_id, None)
                await self.refresh_player_card(guild_id)
            return

        vc = member.guild.voice_client
        if not vc or not vc.channel:
            return
        humans = [m for m in vc.channel.members if not m.bot]
        if not humans:
            self._schedule_idle_disconnect(guild_id, delay=30)
        elif vc.is_playing() or vc.is_paused():
            self._cancel_idle_timer(guild_id)

    @commands.hybrid_command(name="vdiag", aliases=["mdiag"], description="Pemeriksaan internal sistem audio & koneksi suara (Khusus Owner)")
    @app_commands.describe(uji_suara="Putar nada uji 440Hz selama 1.5 detik di Voice Channel")
    @commands.is_owner()
    @commands.guild_only()
    async def vdiag_cmd(self, ctx: commands.Context, uji_suara: bool = False):
        await ctx.defer(ephemeral=True)
        diag = collect_voice_diagnostics(ctx.guild)
        cfg = self.settings.get(ctx.guild.id)
        enc = diag.get("enc_info", {})
        vol_pct = int(round(clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7) * 100))

        embed = discord.Embed(title="🩺 Diagnosa Internal Sistem Suara", color=discord.Color.blurple())
        embed.add_field(name="discord.py", value=f"`{diag['discord_py']}`", inline=True)
        embed.add_field(name="davey", value=f"{'✅' if diag['davey_ok'] else '❌'} `{diag['davey_info']}`", inline=True)
        embed.add_field(name="PyNaCl", value=f"{'✅' if diag['nacl_ok'] else '❌'} `{diag['nacl_info']}`", inline=True)
        embed.add_field(name="libopus", value="✅ Terload" if diag["opus_ok"] else "❌ Tidak terload", inline=True)
        embed.add_field(name="FFmpeg", value=f"✅ `{diag['ffmpeg_path']}`\n`{diag['ffmpeg_ver']}`" if diag["ffmpeg_path"] else "❌ Tidak ditemukan", inline=True)
        embed.add_field(name="Pipeline PCM->Opus", value=f"{'✅' if diag['pipeline_ok'] else '❌'} `{diag['pipeline_info']}`", inline=True)
        embed.add_field(name="Node.js", value=f"✅ `{diag['node_path']}`" if diag["node_path"] else "⚠️ Tidak ditemukan", inline=True)
        embed.add_field(name="Volume Guild", value=f"`{vol_pct}%` (Muted: `{bool(self.is_muted.get(ctx.guild.id))}`)", inline=True)
        embed.add_field(
            name="Voice & DAVE E2EE",
            value=(
                f"{diag['vc_status']} (`{diag['vc_latency']}`)\n"
                f"DAVE Ver: `{enc.get('dave_ver')}` | Can Encrypt: `{enc.get('can_encrypt')}` | Ready: `{enc.get('dave_ready')}`\n"
                f"Transport Mode: `{enc.get('mode')}`"
            ),
            inline=False,
        )

        if uji_suara:
            ffmpeg_exe = diag.get("ffmpeg_path")
            vc = ctx.guild.voice_client
            if (not vc or not vc.is_connected()) and ctx.author.voice and ctx.author.voice.channel:
                vc, err = await safe_connect_voice(ctx.author.voice.channel)
                if err:
                    embed.add_field(name="Uji Nada 440Hz", value=f"❌ Gagal join VC: {err}", inline=False)
            if vc and vc.is_connected() and ffmpeg_exe:
                if vc.is_playing() or vc.is_paused():
                    embed.add_field(name="Uji Nada 440Hz", value="⚠️ Hentikan musik aktif terlebih dahulu untuk uji nada.", inline=False)
                else:
                    test_enc = await wait_until_voice_encryption_ready(vc, timeout=2.5)
                    sink = _FFmpegLogSink(ctx.guild.id, "vdiag-tone")
                    tone_raw = discord.FFmpegPCMAudio(
                        "sine=frequency=440:duration=1.5",
                        executable=ffmpeg_exe,
                        before_options="-f lavfi",
                        options="-vn",
                        stderr=sink,
                    )
                    tone_src = _MonitoredPCMSource(discord.PCMVolumeTransformer(tone_raw, volume=0.5), ctx.guild.id, "vdiag-tone")
                    vc.play(tone_src, after=lambda e: sink.close())
                    embed.add_field(
                        name="Uji Nada 440Hz",
                        value=f"🔊 Memutar nada 440Hz (1.5s) | DAVE Ver=`{test_enc.get('dave_ver')}` CanEncrypt=`{test_enc.get('can_encrypt')}`",
                        inline=False,
                    )
            elif not vc or not vc.is_connected():
                embed.add_field(name="Uji Nada 440Hz", value="❌ Masuk ke Voice Channel terlebih dahulu.", inline=False)

        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="join", aliases=["j", "mjoin"], description="Masuk ke Voice Channel tempat kamu berada")
    @commands.guild_only()
    async def join_cmd(self, ctx: commands.Context):
        await ctx.defer()
        vc = await self._ensure_voice_for_ctx(ctx)
        if not vc:
            return
        self._cancel_idle_timer(ctx.guild.id)
        if not vc.is_playing() and not vc.is_paused():
            self._schedule_idle_disconnect(ctx.guild.id, delay=180)
        await ctx.send(f"✅ Berhasil bergabung ke kanal suara **{vc.channel.name}**.")

    @commands.hybrid_command(name="leave", aliases=["dc", "mleave"], description="Keluar dari Voice Channel dan bersihkan antrean")
    @commands.guild_only()
    async def leave_cmd(self, ctx: commands.Context):
        self._cancel_idle_timer(ctx.guild.id)
        self._session_inviters.pop(ctx.guild.id, None)
        self._clear_action_votes(ctx.guild.id)
        self._get_queue(ctx.guild.id).clear()
        self.now_playing.pop(ctx.guild.id, None)
        self._play_timers.pop(ctx.guild.id, None)
        if not ctx.guild.voice_client and not (ctx.guild.me and ctx.guild.me.voice):
            return await ctx.send("Bot sedang tidak berada di kanal suara.")
        await cleanup_voice_state(ctx.guild)
        await self.refresh_player_card(ctx.guild.id)
        await ctx.send("👋 Berhasil keluar dari kanal suara.")

    @commands.hybrid_command(name="play", aliases=["p"], description="Putar musik dari judul lagu atau tautan")
    @app_commands.describe(lagu="Judul lagu atau tautan musik / playlist")
    @commands.guild_only()
    async def play_cmd(self, ctx: commands.Context, *, lagu: str):
        vc_now = ctx.guild.voice_client
        already_busy = bool(vc_now and (vc_now.is_playing() or vc_now.is_paused()))
        if ctx.interaction:
            await ctx.interaction.response.defer(ephemeral=already_busy)
        else:
            await ctx.defer()
        vc = await self._ensure_voice_for_ctx(ctx)
        if not vc:
            return
        self._cancel_idle_timer(ctx.guild.id)

        if not find_ffmpeg_executable():
            log.error("Perintah /play gagal karena binary audio tidak ditemukan.")
            return await ctx.send("❌ Pemutar audio sedang mengalami gangguan. Silakan hubungi admin server.")

        tracks, errors = await resolve_play_input(
            lagu,
            requester=ctx.author.display_name,
            requester_id=ctx.author.id,
        )
        if not tracks:
            reason = errors[-1] if errors else "Lagu tersebut tidak ditemukan atau sedang tidak tersedia."
            return await ctx.send(f"❌ {reason}")

        guild_id = ctx.guild.id
        queue = self._get_queue(guild_id)
        was_busy = vc.is_playing() or vc.is_paused()
        queue.extend(tracks)
        first_track = tracks[0]

        if len(tracks) > 1:
            if was_busy and ctx.interaction:
                await ctx.send(f"📑 Playlist dimuat (**{len(tracks)} lagu**) dan ditambahkan ke antrean!", ephemeral=True)
            else:
                await ctx.send(f"📑 Playlist dimuat (**{len(tracks)} lagu**) dan ditambahkan ke antrean!", delete_after=6 if was_busy else None)
            if not was_busy:
                await self._play_next(guild_id)
            else:
                await self.refresh_player_card(guild_id)
            return

        if was_busy:
            await self.refresh_player_card(guild_id)
            if ctx.interaction:
                await ctx.send(f"✅ **{first_track.title}** ditambahkan ke antrean (Posisi #{len(queue)}).", ephemeral=True)
            else:
                await ctx.send(f"✅ **{first_track.title}** ditambahkan ke antrean (#{len(queue)}).", delete_after=6)
            return

        await ctx.send(f"🎶 Memutar **{first_track.title}**...", delete_after=5)
        await self._play_next(guild_id)

    @commands.hybrid_command(name="eq", aliases=["equalizer"], description="Buka pengaturan Equalizer 5-Band profesional")
    @commands.guild_only()
    async def eq_cmd(self, ctx: commands.Context):
        card = build_equalizer_card(self, ctx.guild.id)
        view = EqualizerPanelView(self)
        if ctx.interaction:
            await send_v2_interaction(self.bot, ctx.interaction, card, view=view, ephemeral=True)
        else:
            await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    @commands.hybrid_command(name="efek", aliases=["fx", "effect", "efeksuara"], description="Buka pengaturan Efek Audio & atmosfer suara")
    @commands.guild_only()
    async def efek_cmd(self, ctx: commands.Context):
        card = build_effects_card(self, ctx.guild.id)
        view = EffectsPanelView(self)
        if ctx.interaction:
            await send_v2_interaction(self.bot, ctx.interaction, card, view=view, ephemeral=True)
        else:
            await send_v2_message(self.bot, ctx.channel.id, [card], view=view)

    @commands.hybrid_command(name="skip", aliases=["s"], description="Lewati lagu yang sedang diputar")
    @commands.guild_only()
    async def skip_cmd(self, ctx: commands.Context):
        vc = ctx.guild.voice_client
        if not vc or (not vc.is_playing() and not vc.is_paused()):
            return await ctx.send("Tidak ada lagu yang sedang diputar.")
        allowed, msg = await self.check_action_permission_or_vote(ctx, "skip", "lewati lagu")
        if not allowed:
            return await ctx.send(msg)
        self._skipping.add(ctx.guild.id)
        vc.stop()
        if msg:
            await ctx.send(msg)
        else:
            await ctx.send("⏭️ Melewati lagu saat ini.")

    @commands.hybrid_command(name="stop", description="Hentikan pemutaran musik dan keluar otomatis dalam 5 detik")
    @commands.guild_only()
    async def stop_cmd(self, ctx: commands.Context):
        allowed, msg = await self.check_action_permission_or_vote(ctx, "stop", "menghentikan pemutaran")
        if not allowed:
            return await ctx.send(msg)
        await self.stop_and_clear(ctx.guild.id)
        await self.refresh_player_card(ctx.guild.id)
        if msg:
            await ctx.send(msg)
        else:
            await ctx.send("⏹️ Pemutaran dihentikan dan antrean dibersihkan. Bot akan keluar dalam **5 detik** jika tidak ada lagu baru.")

    @commands.hybrid_command(name="queue", aliases=["q"], description="Lihat daftar antrean lagu")
    @commands.guild_only()
    async def queue_cmd(self, ctx: commands.Context):
        current = self.now_playing.get(ctx.guild.id)
        queue = self._get_queue(ctx.guild.id)
        if not current and not queue:
            return await ctx.send("📜 Antrean musik saat ini kosong.")
        lines = []
        if current:
            clean_cur = strip_emojis(current.title)
            lines.append(f"**Sedang diputar:** [{clean_cur}]({current.webpage_url}) (`{format_duration(current.duration)}`)")
        if queue:
            lines.append("\n**Berikutnya:**")
            for idx, item in enumerate(list(queue)[:10], start=1):
                clean_item = strip_emojis(item.title)
                lines.append(f"{idx}. {clean_item} (`{format_duration(item.duration)}`)")
            if len(queue) > 10:
                lines.append(f"*...dan {len(queue) - 10} lagu lainnya.*")
        card = build_v2_card(title="📜 Daftar Antrean Lagu", description="\n".join(lines), color=0x5865F2)
        if ctx.interaction:
            await send_v2_interaction(self.bot, ctx.interaction, card, ephemeral=False)
        else:
            await send_v2_message(self.bot, ctx.channel.id, [card])

    async def _enqueue_lazy_entries(
        self,
        ctx: commands.Context,
        vc: discord.VoiceClient,
        entries: list,
        source_label: str,
    ) -> tuple[bool, int, Optional[str]]:
        first_track = None
        start_idx = 0
        last_errs: list[str] = []

        def _entry_fields(raw_item) -> tuple[str, str, str, int, str]:
            if isinstance(raw_item, dict):
                t_title = str(raw_item.get("title") or raw_item.get("query") or "Lagu")
                t_url = str(raw_item.get("webpage_url") or "")
                t_q = str(raw_item.get("query") or t_url or t_title)
                t_dur = int(raw_item.get("duration") or 0)
                t_up = str(raw_item.get("uploader") or "")
                return t_title, t_url, t_q, t_dur, t_up
            text = str(raw_item)
            return text, "", text, 0, ""

        for idx, item in enumerate(entries[:3]):
            _, t_url, t_q, _, _ = _entry_fields(item)
            lookup = t_url if t_url.startswith(("http://", "https://")) else t_q
            resolved, errs = await resolve_audio_track(lookup, requester=ctx.author.display_name)
            if not resolved and lookup != t_q:
                resolved, errs = await resolve_audio_track(t_q, requester=ctx.author.display_name)
            if resolved:
                first_track = resolved
                start_idx = idx
                break
            last_errs = errs

        if not first_track:
            err_msg = last_errs[-1] if last_errs else "Lagu tidak tersedia saat ini."
            return False, 0, err_msg

        guild_id = ctx.guild.id
        queue = self._get_queue(guild_id)
        was_busy = vc.is_playing() or vc.is_paused()
        queue.append(first_track)
        added = 1

        for item in entries[start_idx + 1 :]:
            t_title, t_url, t_q, t_dur, t_up = _entry_fields(item)
            queue.append(
                TrackInfo(
                    title=t_title,
                    webpage_url=t_url,
                    stream_url="",
                    source_name=source_label,
                    duration=t_dur,
                    uploader=t_up,
                    requester=ctx.author.display_name,
                    pending_query=t_url if t_url.startswith(("http://", "https://")) else t_q,
                )
            )
            added += 1

        if not was_busy:
            await self._play_next(guild_id)
        else:
            await self.refresh_player_card(guild_id)
        return True, added, first_track.title

    @commands.hybrid_group(
        name="playlist",
        aliases=["pl"],
        description="Kelola playlist musik pribadi dan putar lagu acak",
        invoke_without_command=True,
    )
    @commands.guild_only()
    async def playlist_group(self, ctx: commands.Context):
        playlists = self.playlists.list_playlists(ctx.author.id)
        card = build_playlist_v2_card(ctx.author.display_name, playlists)
        if ctx.interaction:
            await send_v2_interaction(self.bot, ctx.interaction, card, ephemeral=True)
        else:
            await send_v2_message(self.bot, ctx.channel.id, [card])

    @playlist_group.command(name="simpan", description="Simpan lagu yang sedang diputar atau judul/URL ke playlist pribadi")
    @app_commands.describe(
        nama="Nama playlist tujuan (default: Favorit)",
        lagu="Judul atau URL lagu/playlist (kosongkan untuk simpan lagu yang sedang diputar)",
    )
    @commands.guild_only()
    async def playlist_simpan(self, ctx: commands.Context, nama: str = "Favorit", *, lagu: Optional[str] = None):
        if not lagu:
            track = self.now_playing.get(ctx.guild.id)
            if not track:
                return await ctx.send(
                    "❌ Tidak ada lagu yang sedang diputar. Isi parameter `lagu` jika ingin menyimpan langsung.",
                    ephemeral=True,
                )
            ok, msg = self.playlists.add_track(ctx.author.id, nama, track)
            if not ok:
                return await ctx.send(f"ℹ️ {msg}", ephemeral=True)
            return await ctx.send(
                f"❤️ **{track.title}** disimpan ke playlist **{msg}**!",
                ephemeral=True,
            )

        await ctx.defer(ephemeral=True)
        tracks, errors = await resolve_play_input(lagu, requester=ctx.author.display_name, max_playlist=100)
        if not tracks:
            reason = errors[-1] if errors else "Lagu tidak ditemukan."
            return await ctx.send(f"❌ {reason}", ephemeral=True)

        saved_count = 0
        last_msg = ""
        target_name = nama
        for tr in tracks:
            ok, res_msg = self.playlists.add_track(ctx.author.id, nama, tr)
            if ok:
                saved_count += 1
                target_name = res_msg
            else:
                last_msg = res_msg

        if saved_count == 0:
            return await ctx.send(f"ℹ️ {last_msg or 'Tidak ada lagu baru yang disimpan.'}", ephemeral=True)
        if saved_count == 1 and len(tracks) == 1:
            return await ctx.send(f"❤️ **{tracks[0].title}** disimpan ke playlist **{target_name}**!", ephemeral=True)
        return await ctx.send(f"❤️ **{saved_count} lagu** berhasil disimpan ke playlist **{target_name}**!", ephemeral=True)

    @playlist_group.command(name="lihat", description="Lihat koleksi playlist pribadimu atau detail isi satu playlist")
    @app_commands.describe(nama="Nama playlist yang ingin dibuka (kosongkan untuk melihat semua playlist)")
    @commands.guild_only()
    async def playlist_lihat(self, ctx: commands.Context, *, nama: Optional[str] = None):
        playlists = self.playlists.list_playlists(ctx.author.id)
        selected = None
        if nama:
            selected = self.playlists.get_playlist(ctx.author.id, nama)
            if not selected:
                return await ctx.send(f"❌ Playlist **{nama}** tidak ditemukan di koleksimu.", ephemeral=True)
        card = build_playlist_v2_card(ctx.author.display_name, playlists, selected_playlist=selected)
        if ctx.interaction:
            await send_v2_interaction(self.bot, ctx.interaction, card, ephemeral=True)
        else:
            await send_v2_message(self.bot, ctx.channel.id, [card])

    @playlist_group.command(name="putar", description="Putar lagu dari playlist pribadimu ke voice channel")
    @app_commands.describe(
        nama="Nama playlist yang ingin diputar (default: Favorit)",
        acak="Acak urutan lagu sebelum dimasukkan ke antrean",
    )
    @commands.guild_only()
    async def playlist_putar(self, ctx: commands.Context, nama: str = "Favorit", acak: bool = False):
        await ctx.defer()
        pl = self.playlists.get_playlist(ctx.author.id, nama)
        if not pl or not pl["tracks"]:
            return await ctx.send(f"❌ Playlist **{nama}** kosong atau belum dibuat.")

        vc = await self._ensure_voice_for_ctx(ctx)
        if not vc:
            return
        self._cancel_idle_timer(ctx.guild.id)

        if not find_ffmpeg_executable():
            return await ctx.send("❌ Layanan pemutar audio sedang mengalami gangguan.")

        tracks = list(pl["tracks"])
        if acak:
            random.shuffle(tracks)

        ok, count, first_title = await self._enqueue_lazy_entries(ctx, vc, tracks, f"Playlist:{pl['name']}")
        if not ok:
            return await ctx.send(f"❌ Gagal memutar playlist **{pl['name']}**: {first_title}")
        mode_txt = "secara acak" if acak else "berurutan"
        await ctx.send(f"💿 Memuat **{count} lagu** dari playlist **{pl['name']}** ({mode_txt}). Memulai: **{first_title}**!")

    @playlist_group.command(name="random", description="Putar kumpulan lagu acak dari koleksi tersimpan atau pilihan mood")
    @app_commands.describe(mood="Pilih sumber acakan lagu atau suasana")
    @app_commands.choices(
        mood=[
            app_commands.Choice(name="Koleksi Tersimpan", value="koleksi"),
            app_commands.Choice(name="Campuran Populer", value="bebas"),
            app_commands.Choice(name="Lo-Fi & Santai", value="lofi"),
            app_commands.Choice(name="Pop Indonesia", value="pop_indo"),
            app_commands.Choice(name="Semangat & Upbeat", value="upbeat"),
            app_commands.Choice(name="Akustik & Tenang", value="acoustic"),
            app_commands.Choice(name="Anime & J-Pop", value="anime"),
        ]
    )
    @commands.guild_only()
    async def playlist_random(self, ctx: commands.Context, mood: str = "koleksi"):
        await ctx.defer()
        vc = await self._ensure_voice_for_ctx(ctx)
        if not vc:
            return
        self._cancel_idle_timer(ctx.guild.id)

        if not find_ffmpeg_executable():
            return await ctx.send("❌ Layanan pemutar audio sedang mengalami gangguan.")

        label = "Koleksi Tersimpan"
        entries: list = []
        note = ""
        if mood == "koleksi":
            src_name, saved_sample = self.playlists.sample_tracks(ctx.author.id, count=12)
            if saved_sample:
                label = src_name or "Koleksi Tersimpan"
                entries = saved_sample
            else:
                label, entries = pick_mood_queries("bebas", count=10)
                note = " *(Belum ada lagu tersimpan, memutar pilihan populer)*"
        else:
            label, entries = pick_mood_queries(mood, count=10)

        ok, count, first_title = await self._enqueue_lazy_entries(ctx, vc, entries, f"Random:{label}")
        if not ok:
            return await ctx.send(f"❌ Gagal memutar mode acak: {first_title}")
        await ctx.send(f"🎲 Mode Acak **{label}** dimuat (**{count} lagu**)! Memutar: **{first_title}**{note}")

    @playlist_group.command(name="hapus", description="Hapus 1 lagu dari playlist atau hapus seluruh playlist")
    @app_commands.describe(
        nama="Nama playlist (default: Favorit)",
        nomor="Nomor urut lagu yang ingin dihapus (kosongkan untuk hapus seluruh playlist)",
    )
    @commands.guild_only()
    async def playlist_hapus(self, ctx: commands.Context, nama: str = "Favorit", nomor: Optional[int] = None):
        if nomor is not None:
            ok, msg = self.playlists.remove_track(ctx.author.id, nama, nomor)
        else:
            ok, msg = self.playlists.delete_playlist(ctx.author.id, nama)
        prefix = "🗑️" if ok else "❌"
        await ctx.send(f"{prefix} {msg}", ephemeral=True)
