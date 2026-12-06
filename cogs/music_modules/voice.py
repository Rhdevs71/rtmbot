import asyncio
import logging
import os
import shutil
import subprocess
import time
from typing import Optional

import discord

log = logging.getLogger("MusicVoice")

_COMMON_FFMPEG_PATHS = (
    "/usr/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
    r"C:\ffmpeg\bin\ffmpeg.exe",
    r"C:\ffmpeg\ffmpeg.exe",
    r"D:\ffmpeg\bin\ffmpeg.exe",
)


def find_ffmpeg_executable() -> Optional[str]:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in _COMMON_FFMPEG_PATHS:
        if os.path.isfile(candidate):
            return candidate
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return None


def ensure_opus_loaded() -> bool:
    if discord.opus.is_loaded():
        return True
    try:
        discord.opus._load_default()
        if discord.opus.is_loaded():
            return True
    except Exception:
        pass
    for lib_name in ("libopus.so.0", "libopus.so", "opus", "libopus-0.dll"):
        try:
            discord.opus.load_opus(lib_name)
            if discord.opus.is_loaded():
                return True
        except Exception:
            continue
    return discord.opus.is_loaded()


def _probe_module(mod_name: str) -> tuple[bool, str]:
    try:
        mod = __import__(mod_name)
        ver = getattr(mod, "__version__", "terpasang")
        return True, str(ver)
    except Exception as exc:
        return False, f"tidak tersedia ({exc.__class__.__name__})"


def get_ffmpeg_version(executable: Optional[str]) -> str:
    if not executable:
        return "-"
    try:
        out = subprocess.check_output([executable, "-version"], stderr=subprocess.STDOUT, timeout=4)
        first = out.decode("utf-8", errors="ignore").splitlines()
        return first[0][:90] if first else "unknown"
    except Exception as exc:
        return f"error ({exc.__class__.__name__})"


def test_opus_pipeline(executable: Optional[str]) -> tuple[bool, str]:
    if not executable:
        return False, "ffmpeg tidak ditemukan"
    if not ensure_opus_loaded():
        return False, "libopus tidak terload"
    try:
        pcm = subprocess.check_output(
            [
                executable,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=0.1",
                "-f",
                "s16le",
                "-ar",
                "48000",
                "-ac",
                "2",
                "pipe:1",
            ],
            timeout=5,
        )
        frame_bytes = discord.opus.Encoder.FRAME_SIZE
        if len(pcm) < frame_bytes:
            return False, f"PCM terlalu pendek ({len(pcm)} byte)"
        frame = pcm[:frame_bytes]
        if not any(frame):
            return False, "PCM bernilai nol"
        enc = discord.opus.Encoder()
        pkt = enc.encode(frame, enc.SAMPLES_PER_FRAME)
        if not pkt:
            return False, "hasil encode Opus kosong"
        return True, f"PCM {len(pcm)}B -> Opus {len(pkt)}B"
    except Exception as exc:
        return False, f"gagal ({exc.__class__.__name__}: {exc})"


def get_voice_encryption_info(vc: Optional[discord.VoiceClient]) -> dict:
    if not vc:
        return {"dave_ver": None, "can_encrypt": None, "dave_ready": None, "mode": "-"}
    conn = getattr(vc, "_connection", None)
    if not conn:
        return {"dave_ver": None, "can_encrypt": None, "dave_ready": None, "mode": "-"}
    dave_sess = getattr(conn, "dave_session", None)
    return {
        "dave_ver": getattr(conn, "dave_protocol_version", None),
        "can_encrypt": getattr(conn, "can_encrypt", None),
        "dave_ready": getattr(dave_sess, "ready", None) if dave_sess is not None else None,
        "mode": str(getattr(conn, "mode", "-") or "-"),
    }


async def wait_until_voice_encryption_ready(vc: Optional[discord.VoiceClient], timeout: float = 3.0) -> dict:
    info = get_voice_encryption_info(vc)
    if not vc or not vc.is_connected():
        return info
    deadline = time.monotonic() + max(0.2, float(timeout))
    while time.monotonic() < deadline:
        info = get_voice_encryption_info(vc)
        dave_ver = info.get("dave_ver")
        if dave_ver == 0 or info.get("can_encrypt"):
            return info
        await asyncio.sleep(0.1)
    info = get_voice_encryption_info(vc)
    if info.get("dave_ver") and not info.get("can_encrypt"):
        log.warning(
            "DAVE E2EE belum ready dalam %.1fs (dave_ver=%s, dave_ready=%s, mode=%s)",
            timeout,
            info.get("dave_ver"),
            info.get("dave_ready"),
            info.get("mode"),
        )
    return info


def collect_voice_diagnostics(guild: Optional[discord.Guild] = None) -> dict:
    davey_ok, davey_info = _probe_module("davey")
    nacl_ok, nacl_info = _probe_module("nacl")
    opus_ok = ensure_opus_loaded()
    ffmpeg_path = find_ffmpeg_executable()
    ffmpeg_ver = get_ffmpeg_version(ffmpeg_path)
    pipeline_ok, pipeline_info = test_opus_pipeline(ffmpeg_path)
    node_path = shutil.which("node")

    vc_status = "Tidak terhubung"
    vc_latency = "-"
    enc_info = {"dave_ver": None, "can_encrypt": None, "dave_ready": None, "mode": "-"}
    if guild and guild.voice_client:
        vc = guild.voice_client
        ch_name = getattr(vc.channel, "name", "?")
        enc_info = get_voice_encryption_info(vc)
        if vc.is_connected():
            vc_status = f"Terhubung ke #{ch_name}"
            lat = getattr(vc, "latency", None)
            if isinstance(lat, (int, float)) and lat == lat:
                vc_latency = f"{lat * 1000:.0f} ms"
        else:
            vc_status = f"Sesi tidak aktif/menggantung di #{ch_name}"

    return {
        "discord_py": getattr(discord, "__version__", "?"),
        "davey_ok": davey_ok,
        "davey_info": davey_info,
        "nacl_ok": nacl_ok,
        "nacl_info": nacl_info,
        "opus_ok": opus_ok,
        "ffmpeg_path": ffmpeg_path,
        "ffmpeg_ver": ffmpeg_ver,
        "pipeline_ok": pipeline_ok,
        "pipeline_info": pipeline_info,
        "node_path": node_path,
        "vc_status": vc_status,
        "vc_latency": vc_latency,
        "enc_info": enc_info,
    }


def _describe_close_error(code: Optional[int], reason: Optional[str]) -> str:
    hints = {
        4006: "Sesi voice tidak valid/kedaluwarsa (4006).",
        4014: "Koneksi voice diputus oleh server Discord (4014).",
        4017: "Protokol E2EE DAVE dibutuhkan oleh Discord (4017). Pastikan discord.py>=2.7.1 dan davey terpasang.",
    }
    base = hints.get(code, f"Koneksi voice tertutup dengan kode {code}.")
    if reason:
        return f"{base} Detail: {reason}"
    return base


async def cleanup_voice_state(guild: discord.Guild) -> None:
    vc = guild.voice_client
    if vc is not None:
        try:
            if vc.is_playing() or vc.is_paused():
                vc.stop()
        except Exception:
            pass
        try:
            await vc.disconnect(force=True)
        except Exception:
            pass
    try:
        if guild.me and guild.me.voice and guild.me.voice.channel is not None:
            await guild.change_voice_state(channel=None)
    except Exception:
        pass
    await asyncio.sleep(0.4)


async def safe_connect_voice(
    channel: discord.VoiceChannel,
    max_attempts: int = 2,
) -> tuple[Optional[discord.VoiceClient], Optional[str]]:
    guild = channel.guild
    perms = channel.permissions_for(guild.me)
    missing = [
        label
        for attr, label in (
            ("view_channel", "View Channel"),
            ("connect", "Connect"),
            ("speak", "Speak"),
        )
        if not getattr(perms, attr, False)
    ]
    if missing:
        return None, f"Izin bot di kanal **{channel.name}** kurang: {', '.join(missing)}."

    ensure_opus_loaded()

    existing = guild.voice_client
    if existing is not None:
        try:
            if existing.is_connected():
                if existing.channel and existing.channel.id == channel.id:
                    return existing, None
                await existing.move_to(channel)
                if existing.is_connected() and existing.channel and existing.channel.id == channel.id:
                    return existing, None
        except Exception as exc:
            log.warning("Gagal move_to ke #%s, membersihkan sesi lama: %s", channel.name, exc)

    user_error = "Tidak dapat terhubung ke kanal suara saat ini. Silakan coba lagi sebentar."
    for attempt in range(1, max_attempts + 1):
        if attempt > 1 or guild.voice_client is not None or (guild.me and guild.me.voice):
            await cleanup_voice_state(guild)
        try:
            vc = await channel.connect(timeout=20.0, reconnect=False, self_deaf=True)
            if vc and vc.is_connected():
                await wait_until_voice_encryption_ready(vc, timeout=2.5)
                return vc, None
            log.warning("Voice connect attempt %d selesai tetapi is_connected=False pada #%s", attempt, channel.name)
        except discord.errors.ConnectionClosed as exc:
            tech_detail = _describe_close_error(getattr(exc, "code", None), getattr(exc, "reason", None))
            log.warning("Voice connect attempt %d gagal: %s", attempt, tech_detail)
            await cleanup_voice_state(guild)
        except asyncio.TimeoutError:
            log.warning("Voice connect attempt %d timeout pada kanal #%s", attempt, channel.name)
            await cleanup_voice_state(guild)
        except Exception as exc:
            log.warning("Voice connect attempt %d error: %s: %s", attempt, exc.__class__.__name__, exc)
            await cleanup_voice_state(guild)
        if attempt < max_attempts:
            await asyncio.sleep(0.8)

    return None, user_error
