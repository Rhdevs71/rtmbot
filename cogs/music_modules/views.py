import json
import logging
import os
import random
from typing import Optional

import discord

from cogs.v2_layout import (
    build_v2_card,
    send_v2_interaction,
    update_v2_interaction,
)
from .equalizer import (
    EQ_BANDS,
    EQ_PRESETS,
    FX_PRESETS,
    apply_eq_preset,
    apply_fx_preset,
    clamp_float,
    format_eq_summary,
    format_fx_summary,
)
from .extractor import strip_emojis
from .lyrics import fetch_song_lyrics

log = logging.getLogger("MusicViews")


def format_duration(seconds: int) -> str:
    if not seconds or seconds <= 0:
        return "Langsung"
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _loop_label(loop_mode: str) -> str:
    if loop_mode == "track":
        return "Ulangi Lagu"
    if loop_mode == "queue":
        return "Ulangi Antrean"
    return "Ulangi"


def _load_donation_buttons() -> list[dict]:
    path = "data/donation_buttons.json"
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            items = json.load(handle)
        if not isinstance(items, list):
            return []
        out = []
        for entry in items:
            if isinstance(entry, dict) and entry.get("label") and entry.get("url"):
                out.append({"label": str(entry["label"]), "style": 5, "url": str(entry["url"])})
        return out
    except Exception:
        return []


def build_music_player_card(cog, guild_id: int) -> dict:
    guild = cog.bot.get_guild(guild_id)
    vc = guild.voice_client if guild else None
    track = cog.now_playing.get(guild_id)
    queue = cog._get_queue(guild_id)
    cfg = cog.settings.get(guild_id)

    is_paused = bool(vc and vc.is_paused())
    is_muted = bool(cog.is_muted.get(guild_id, False))
    vol_pct = 0 if is_muted else int(round(clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7) * 100))
    loop_mode = str(cfg.get("loop_mode", "off"))
    eq_label = format_eq_summary(cfg)
    fx_label = format_fx_summary(cfg)

    if not track or not vc or not vc.is_connected():
        if hasattr(cog, "is_stop_leaving") and cog.is_stop_leaving(guild_id):
            idle_desc = "⏹️ Pemutaran dihentikan.\nBot akan keluar otomatis dari kanal suara dalam **5 detik** jika tidak ada lagu baru."
        else:
            idle_desc = "Tidak ada lagu yang sedang diputar.\nGunakan `/play <judul atau link>` untuk memulai musik."
        return build_v2_card(
            title="🎵 Pemutar Musik",
            description=idle_desc,
            color=0x5865F2,
            footer=f"EQ: {eq_label} • Efek: {fx_label} • Volume: {vol_pct}%",
        )

    status_badge = "⏸️ Dijeda" if is_paused else "🎶 Sedang Memutar"
    clean_title = strip_emojis(track.title)
    desc_lines = [f"**[{clean_title}]({track.webpage_url})**"]
    if track.uploader:
        desc_lines.append(f"Artis / Kanal: **{track.uploader}**")

    loop_text = {"off": "Mati", "track": "Satu Lagu", "queue": "Semua Antrean"}.get(loop_mode, "Mati")
    auto_dj = bool(cfg.get("auto_dj", False))
    fields = [
        {"name": "⏱️ Durasi", "value": format_duration(track.duration), "inline": True},
        {"name": "🔊 Volume", "value": f"{vol_pct}%{' (Bisu)' if is_muted else ''}", "inline": True},
        {"name": "🔁 Pengulangan", "value": loop_text, "inline": True},
        {"name": "🎚️ Equalizer", "value": eq_label, "inline": True},
        {"name": "🎛️ Efek Audio", "value": fx_label, "inline": True},
        {"name": "📜 Antrean", "value": f"{len(queue)} lagu menunggu", "inline": True},
        {"name": "📻 Putar Otomatis", "value": "🟢 Aktif" if auto_dj else "⚪ Mati", "inline": True},
    ]
    if track.requester:
        fields.append({"name": "👤 Diminta oleh", "value": track.requester, "inline": True})

    buttons = [
        {"emoji": "▶️" if is_paused else "⏸️", "label": "Lanjut" if is_paused else "Jeda", "style": 3 if is_paused else 1, "custom_id": "music:play_pause"},
        {"emoji": "⏭️", "label": "Lewati", "style": 2, "custom_id": "music:skip"},
        {"emoji": "⏹️", "label": "Berhenti", "style": 4, "custom_id": "music:stop"},
        {"emoji": "🔁", "label": _loop_label(loop_mode), "style": 3 if loop_mode != "off" else 2, "custom_id": "music:loop"},
        {"emoji": "🔀", "label": "Acak", "style": 2, "custom_id": "music:shuffle"},
        {"emoji": "🔉", "label": "-10%", "style": 2, "custom_id": "music:vol_down"},
        {"emoji": "🔊", "label": "+10%", "style": 2, "custom_id": "music:vol_up"},
        {"emoji": "🔊" if is_muted else "🔇", "label": "Bunyikan" if is_muted else "Bisu", "style": 4 if is_muted else 2, "custom_id": "music:mute"},
        {"emoji": "🎚️", "label": "Equalizer", "style": 1, "custom_id": "music:eq"},
        {"emoji": "🎛️", "label": "Efek", "style": 1, "custom_id": "music:fx"},
        {"emoji": "📜", "label": f"Antrean ({len(queue)})", "style": 2, "custom_id": "music:queue"},
        {"emoji": "📖", "label": "Lirik", "style": 2, "custom_id": "music:lyrics"},
        {"emoji": "ℹ️", "label": "Info", "style": 2, "custom_id": "music:np_info"},
        {"emoji": "🗑️", "label": "Kosongkan", "style": 4, "custom_id": "music:clear_queue"},
        {"emoji": "❤️", "label": "Simpan", "style": 3, "custom_id": "music:save_track"},
        {"emoji": "➕", "label": "Tambah Lagu", "style": 3, "custom_id": "music:add_song"},
        {"emoji": "📻", "label": "Putar Otomatis: Aktif" if auto_dj else "Putar Otomatis", "style": 3 if auto_dj else 2, "custom_id": "music:autodj"},
    ]

    for extra_btn in _load_donation_buttons():
        if len(buttons) < 25:
            buttons.append(extra_btn)

    return build_v2_card(
        title=status_badge,
        description="\n".join(desc_lines),
        fields=fields,
        color=0x1DB954 if not is_paused else 0xF1C40F,
        media_url=track.thumbnail,
        media_position="top",
        buttons=buttons,
        footer="Gunakan tombol di bawah untuk mengontrol pemutaran, Equalizer 5-Band, & Efek Audio.",
    )


def build_equalizer_card(cog, guild_id: int) -> dict:
    cfg = cog.settings.get(guild_id)
    active_key = cfg.get("eq_preset", "flat")

    fields = [{"name": "Profil EQ Aktif", "value": format_eq_summary(cfg), "inline": False}]
    for band_key, _, band_label in EQ_BANDS:
        val = clamp_float(cfg.get(band_key, 0.0), -12.0, 12.0, 0.0)
        fields.append({"name": band_label, "value": f"`{val:+.1f} dB`", "inline": True})

    buttons = []
    for key, info in EQ_PRESETS.items():
        buttons.append({
            "emoji": info["emoji"],
            "label": info["label"],
            "style": 3 if active_key == key else 2,
            "custom_id": f"music:eq_preset:{key}",
        })
    buttons.append({
        "emoji": "⚙️",
        "label": "Custom 5-Band",
        "style": 3 if active_key == "custom" else 1,
        "custom_id": "music:eq_custom",
    })
    buttons.append({
        "emoji": "🔄",
        "label": "Reset EQ",
        "style": 4,
        "custom_id": "music:eq_reset",
    })

    return build_v2_card(
        title="🎚️ Equalizer 5-Band Profesional",
        description="Atur keseimbangan frekuensi suara tanpa mengubah tempo/pitch lagu. Efek suara tambahan diatur terpisah di menu **Efek**.",
        fields=fields,
        color=0x9B59B6,
        buttons=buttons,
        footer="Rentang aman tiap pita frekuensi: -12.0 s/d +12.0 dB.",
    )


def build_effects_card(cog, guild_id: int) -> dict:
    cfg = cog.settings.get(guild_id)
    active_key = cfg.get("fx_preset", "normal")
    speed = clamp_float(cfg.get("fx_speed", 1.0), 0.75, 1.50, 1.0)
    reverb = clamp_float(cfg.get("fx_reverb", 0.0), 0.0, 100.0, 0.0)
    vol_pct = int(round(clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7) * 100))

    fields = [
        {"name": "Efek Aktif", "value": format_fx_summary(cfg), "inline": False},
        {"name": "Kecepatan & Pitch", "value": f"`{speed:.2f}x`", "inline": True},
        {"name": "Gema / Reverb", "value": f"`{reverb:.0f}%`", "inline": True},
        {"name": "Volume Default", "value": f"`{vol_pct}%`", "inline": True},
    ]

    buttons = []
    for key, info in FX_PRESETS.items():
        buttons.append({
            "emoji": info["emoji"],
            "label": info["label"],
            "style": 3 if active_key == key else 2,
            "custom_id": f"music:fx_preset:{key}",
        })
    buttons.append({
        "emoji": "⚙️",
        "label": "Custom Efek",
        "style": 3 if active_key == "custom" else 1,
        "custom_id": "music:fx_custom",
    })
    buttons.append({
        "emoji": "🔄",
        "label": "Matikan Efek",
        "style": 4,
        "custom_id": "music:fx_reset",
    })

    return build_v2_card(
        title="🎛️ Efek Audio & Atmosfer",
        description="Tambahkan efek suara seperti *Nightcore*, *Slowed & Reverb*, atau *8D Stereo* di atas setelan Equalizer aktif.",
        fields=fields,
        color=0xE67E22,
        buttons=buttons,
        footer="Mematikan efek tidak mengubah setelan Equalizer 5-Band.",
    )


async def _check_user_in_same_vc(interaction: discord.Interaction) -> bool:
    guild = interaction.guild
    if not guild or not guild.voice_client or not guild.voice_client.is_connected():
        await interaction.response.send_message("❌ Bot sedang tidak berada di kanal suara.", ephemeral=True)
        return False
    if not interaction.user.voice or not interaction.user.voice.channel:
        await interaction.response.send_message("❌ Kamu harus masuk ke kanal suara terlebih dahulu.", ephemeral=True)
        return False
    if interaction.user.voice.channel.id != guild.voice_client.channel.id:
        await interaction.response.send_message("❌ Kamu harus berada di kanal suara yang sama dengan bot.", ephemeral=True)
        return False
    return True


class CustomEqualizerModal(discord.ui.Modal, title="Atur Equalizer 5-Band Custom"):
    def __init__(self, cog, guild_id: int):
        super().__init__()
        self.cog = cog
        self.guild_id = guild_id
        cfg = cog.settings.get(guild_id)
        self.band_inputs = {}

        for band_key, _, band_label in EQ_BANDS:
            curr_val = clamp_float(cfg.get(band_key, 0.0), -12.0, 12.0, 0.0)
            inp = discord.ui.TextInput(
                label=f"{band_label} (-12 s/d +12 dB)",
                default=f"{curr_val:.1f}",
                max_length=6,
                required=True,
            )
            self.band_inputs[band_key] = inp
            self.add_item(inp)

    async def on_submit(self, interaction: discord.Interaction):
        cfg = self.cog.settings.get(self.guild_id)
        parsed = {}
        try:
            for band_key, inp in self.band_inputs.items():
                parsed[band_key] = clamp_float(float(inp.value.replace(",", ".")), -12.0, 12.0, 0.0)
        except ValueError:
            return await interaction.response.send_message("❌ Pastikan seluruh nilai pita frekuensi berupa angka yang valid.", ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        cfg["eq_preset"] = "custom"
        cfg.update(parsed)
        self.cog.settings.save(self.guild_id)

        await self.cog.apply_live_audio_changes(self.guild_id, restart_filter=True)
        await self.cog.refresh_player_card(self.guild_id)
        await interaction.followup.send(f"✅ Equalizer custom diterapkan: **{format_eq_summary(cfg)}**.", ephemeral=True)


class CustomEffectModal(discord.ui.Modal, title="Atur Efek Audio Custom"):
    def __init__(self, cog, guild_id: int):
        super().__init__()
        self.cog = cog
        self.guild_id = guild_id
        cfg = cog.settings.get(guild_id)

        self.speed_input = discord.ui.TextInput(
            label="Kecepatan & Pitch (0.75 sampai 1.50)",
            default=f"{clamp_float(cfg.get('fx_speed', 1.0), 0.75, 1.50, 1.0):.2f}",
            max_length=5,
            required=True,
        )
        self.reverb_input = discord.ui.TextInput(
            label="Gema / Reverb (0 sampai 100%)",
            default=f"{clamp_float(cfg.get('fx_reverb', 0.0), 0.0, 100.0, 0.0):.0f}",
            max_length=4,
            required=True,
        )
        self.volume_input = discord.ui.TextInput(
            label="Volume Default (10 sampai 100%)",
            default=str(int(round(clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7) * 100))),
            max_length=3,
            required=True,
        )
        for item in (self.speed_input, self.reverb_input, self.volume_input):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        cfg = self.cog.settings.get(self.guild_id)
        try:
            speed = clamp_float(float(self.speed_input.value.replace(",", ".")), 0.75, 1.50, 1.0)
            reverb = clamp_float(float(self.reverb_input.value.replace("%", "")), 0.0, 100.0, 0.0)
            vol_pct = clamp_float(float(self.volume_input.value.replace("%", "")), 10.0, 100.0, 70.0)
        except ValueError:
            return await interaction.response.send_message("❌ Pastikan seluruh isian berupa angka yang valid.", ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        cfg["fx_preset"] = "custom"
        cfg["fx_speed"] = speed
        cfg["fx_reverb"] = reverb
        cfg["volume"] = vol_pct / 100.0
        self.cog.is_muted[self.guild_id] = False
        self.cog.settings.save(self.guild_id)

        await self.cog.apply_live_audio_changes(self.guild_id, restart_filter=True)
        await self.cog.refresh_player_card(self.guild_id)
        await interaction.followup.send(f"✅ Efek audio diterapkan: **{format_fx_summary(cfg)}**.", ephemeral=True)


class EqualizerPanelView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

        for idx, (key, info) in enumerate(EQ_PRESETS.items()):
            btn = discord.ui.Button(
                emoji=info["emoji"],
                label=info["label"],
                style=discord.ButtonStyle.secondary,
                custom_id=f"music:eq_preset:{key}",
                row=0 if idx < 5 else 1,
            )
            btn.callback = self._make_preset_callback(key)
            self.add_item(btn)

        custom_btn = discord.ui.Button(
            emoji="⚙️",
            label="Custom 5-Band",
            style=discord.ButtonStyle.primary,
            custom_id="music:eq_custom",
            row=1,
        )
        custom_btn.callback = self.custom_eq_callback
        self.add_item(custom_btn)

        reset_btn = discord.ui.Button(
            emoji="🔄",
            label="Reset EQ",
            style=discord.ButtonStyle.danger,
            custom_id="music:eq_reset",
            row=1,
        )
        reset_btn.callback = self._make_preset_callback("flat")
        self.add_item(reset_btn)

    def _make_preset_callback(self, preset_key: str):
        async def _callback(interaction: discord.Interaction):
            if not await _check_user_in_same_vc(interaction):
                return
            guild_id = interaction.guild.id
            cfg = self.cog.settings.get(guild_id)
            apply_eq_preset(cfg, preset_key)
            self.cog.settings.save(guild_id)
            await update_v2_interaction(
                self.cog.bot,
                interaction,
                build_equalizer_card(self.cog, guild_id),
                view=self,
            )
            await self.cog.apply_live_audio_changes(guild_id, restart_filter=True)
            await self.cog.refresh_player_card(guild_id)
        return _callback

    async def custom_eq_callback(self, interaction: discord.Interaction):
        if not await _check_user_in_same_vc(interaction):
            return
        await interaction.response.send_modal(CustomEqualizerModal(self.cog, interaction.guild.id))

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        log.error("Error pada interaksi equalizer %s: %s", getattr(item, "custom_id", item), error)
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ Terjadi kendala saat memproses equalizer.", ephemeral=True)
            else:
                await interaction.followup.send("❌ Terjadi kendala saat memproses equalizer.", ephemeral=True)
        except Exception:
            pass


class EffectsPanelView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

        for idx, (key, info) in enumerate(FX_PRESETS.items()):
            btn = discord.ui.Button(
                emoji=info["emoji"],
                label=info["label"],
                style=discord.ButtonStyle.secondary,
                custom_id=f"music:fx_preset:{key}",
                row=0 if idx < 5 else 1,
            )
            btn.callback = self._make_fx_callback(key)
            self.add_item(btn)

        custom_btn = discord.ui.Button(
            emoji="⚙️",
            label="Custom Efek",
            style=discord.ButtonStyle.primary,
            custom_id="music:fx_custom",
            row=1,
        )
        custom_btn.callback = self.custom_fx_callback
        self.add_item(custom_btn)

        reset_btn = discord.ui.Button(
            emoji="🔄",
            label="Matikan Efek",
            style=discord.ButtonStyle.danger,
            custom_id="music:fx_reset",
            row=1,
        )
        reset_btn.callback = self._make_fx_callback("normal")
        self.add_item(reset_btn)

    def _make_fx_callback(self, fx_key: str):
        async def _callback(interaction: discord.Interaction):
            if not await _check_user_in_same_vc(interaction):
                return
            guild_id = interaction.guild.id
            cfg = self.cog.settings.get(guild_id)
            apply_fx_preset(cfg, fx_key)
            self.cog.settings.save(guild_id)
            await update_v2_interaction(
                self.cog.bot,
                interaction,
                build_effects_card(self.cog, guild_id),
                view=self,
            )
            await self.cog.apply_live_audio_changes(guild_id, restart_filter=True)
            await self.cog.refresh_player_card(guild_id)
        return _callback

    async def custom_fx_callback(self, interaction: discord.Interaction):
        if not await _check_user_in_same_vc(interaction):
            return
        await interaction.response.send_modal(CustomEffectModal(self.cog, interaction.guild.id))

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        log.error("Error pada interaksi efek %s: %s", getattr(item, "custom_id", item), error)
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ Terjadi kendala saat memproses efek audio.", ephemeral=True)
            else:
                await interaction.followup.send("❌ Terjadi kendala saat memproses efek audio.", ephemeral=True)
        except Exception:
            pass


class AddSongModal(discord.ui.Modal, title="Tambah Lagu ke Antrean"):
    query_input = discord.ui.TextInput(
        label="Judul Lagu atau Tautan URL",
        placeholder="Contoh: Tulus - Monokrom atau link YouTube / Spotify...",
        style=discord.TextStyle.short,
        required=True,
        max_length=300,
    )

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        await self.cog.handle_add_song_modal(interaction, self.query_input.value)


class MusicPlayerView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        log.error("Error pada interaksi tombol pemutar musik %s: %s", getattr(item, "custom_id", item), error)
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ Terjadi kendala saat memproses kontrol musik.", ephemeral=True)
            else:
                await interaction.followup.send("❌ Terjadi kendala saat memproses kontrol musik.", ephemeral=True)
        except Exception:
            pass

    @discord.ui.button(emoji="⏸️", label="Jeda", style=discord.ButtonStyle.primary, custom_id="music:play_pause", row=0)
    async def play_pause_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        vc = interaction.guild.voice_client
        if not vc.is_playing() and not vc.is_paused():
            return await interaction.response.send_message("Tidak ada lagu yang sedang diputar.", ephemeral=True)
        action_name = "melanjutkan lagu" if vc.is_paused() else "menjeda lagu"
        allowed, msg = await self.cog.check_action_permission_or_vote(interaction, "pause", action_name)
        if not allowed:
            return await interaction.response.send_message(msg, ephemeral=True)
        if vc.is_paused():
            vc.resume()
            self.cog.mark_resumed(guild_id)
            self.cog._cancel_idle_timer(guild_id)
        else:
            vc.pause()
            self.cog.mark_paused(guild_id)
            self.cog._schedule_idle_disconnect(guild_id, delay=180)
        await update_v2_interaction(
            self.cog.bot,
            interaction,
            build_music_player_card(self.cog, guild_id),
            view=self,
        )
        if msg:
            await interaction.followup.send(msg)

    @discord.ui.button(emoji="⏭️", label="Lewati", style=discord.ButtonStyle.secondary, custom_id="music:skip", row=0)
    async def skip_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        vc = interaction.guild.voice_client
        if not vc.is_playing() and not vc.is_paused():
            return await interaction.response.send_message("Tidak ada lagu yang sedang diputar.", ephemeral=True)
        allowed, msg = await self.cog.check_action_permission_or_vote(interaction, "skip", "lewati lagu")
        if not allowed:
            return await interaction.response.send_message(msg, ephemeral=True)
        self.cog._skipping.add(interaction.guild.id)
        await interaction.response.send_message(msg or f"⏭️ Lagu dilewati oleh {interaction.user.mention}.", ephemeral=True)
        vc.stop()

    @discord.ui.button(emoji="⏹️", label="Berhenti", style=discord.ButtonStyle.danger, custom_id="music:stop", row=0)
    async def stop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        allowed, msg = await self.cog.check_action_permission_or_vote(interaction, "stop", "menghentikan pemutaran")
        if not allowed:
            return await interaction.response.send_message(msg, ephemeral=True)
        await self.cog.stop_and_clear(guild_id)
        await update_v2_interaction(
            self.cog.bot,
            interaction,
            build_music_player_card(self.cog, guild_id),
            view=self,
        )
        if msg:
            await interaction.followup.send(msg)

    @discord.ui.button(emoji="🔁", label="Ulangi", style=discord.ButtonStyle.secondary, custom_id="music:loop", row=0)
    async def loop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        cfg = self.cog.settings.get(guild_id)
        order = ("off", "track", "queue")
        curr = cfg.get("loop_mode", "off")
        next_mode = order[(order.index(curr) + 1) % len(order)] if curr in order else "track"
        cfg["loop_mode"] = next_mode
        self.cog.settings.save(guild_id)
        await update_v2_interaction(
            self.cog.bot,
            interaction,
            build_music_player_card(self.cog, guild_id),
            view=self,
        )

    @discord.ui.button(emoji="🔀", label="Acak", style=discord.ButtonStyle.secondary, custom_id="music:shuffle", row=0)
    async def shuffle_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        queue = self.cog._get_queue(guild_id)
        if len(queue) < 2:
            return await interaction.response.send_message("Antrean minimal berisi 2 lagu untuk diacak.", ephemeral=True)
        items = list(queue)
        random.shuffle(items)
        queue.clear()
        queue.extend(items)
        await interaction.response.send_message("🔀 Urutan antrean lagu berhasil diacak!", ephemeral=True)
        await self.cog.refresh_player_card(guild_id)

    @discord.ui.button(emoji="🔉", label="-10%", style=discord.ButtonStyle.secondary, custom_id="music:vol_down", row=1)
    async def vol_down_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        await self._adjust_volume(interaction, -0.10)

    @discord.ui.button(emoji="🔊", label="+10%", style=discord.ButtonStyle.secondary, custom_id="music:vol_up", row=1)
    async def vol_up_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        await self._adjust_volume(interaction, 0.10)

    async def _adjust_volume(self, interaction: discord.Interaction, delta: float):
        guild_id = interaction.guild.id
        cfg = self.cog.settings.get(guild_id)
        curr_vol = clamp_float(cfg.get("volume", 0.7), 0.0, 1.0, 0.7)
        new_vol = round(clamp_float(curr_vol + delta, 0.0, 1.0, 0.7), 2)
        cfg["volume"] = new_vol
        self.cog.is_muted[guild_id] = (new_vol <= 0.0)
        self.cog.settings.save(guild_id)
        await self.cog.apply_live_audio_changes(guild_id, restart_filter=False)
        await update_v2_interaction(
            self.cog.bot,
            interaction,
            build_music_player_card(self.cog, guild_id),
            view=self,
        )

    @discord.ui.button(emoji="🔇", label="Bisu", style=discord.ButtonStyle.secondary, custom_id="music:mute", row=1)
    async def mute_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        currently_muted = self.cog.is_muted.get(guild_id, False)
        self.cog.is_muted[guild_id] = not currently_muted
        await self.cog.apply_live_audio_changes(guild_id, restart_filter=False)
        await update_v2_interaction(
            self.cog.bot,
            interaction,
            build_music_player_card(self.cog, guild_id),
            view=self,
        )

    @discord.ui.button(emoji="🎚️", label="Equalizer", style=discord.ButtonStyle.primary, custom_id="music:eq", row=1)
    async def eq_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        eq_card = build_equalizer_card(self.cog, interaction.guild.id)
        await send_v2_interaction(
            self.cog.bot,
            interaction,
            eq_card,
            view=EqualizerPanelView(self.cog),
            ephemeral=True,
        )

    @discord.ui.button(emoji="🎛️", label="Efek", style=discord.ButtonStyle.primary, custom_id="music:fx", row=1)
    async def fx_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        fx_card = build_effects_card(self.cog, interaction.guild.id)
        await send_v2_interaction(
            self.cog.bot,
            interaction,
            fx_card,
            view=EffectsPanelView(self.cog),
            ephemeral=True,
        )

    @discord.ui.button(emoji="📜", label="Antrean", style=discord.ButtonStyle.secondary, custom_id="music:queue", row=2)
    async def queue_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild_id = interaction.guild.id
        current = self.cog.now_playing.get(guild_id)
        queue = self.cog._get_queue(guild_id)
        if not current and not queue:
            return await interaction.response.send_message("📜 Antrean musik saat ini kosong.", ephemeral=True)
        lines = []
        if current:
            clean_np = strip_emojis(current.title)
            lines.append(f"**Sedang diputar:** [{clean_np}]({current.webpage_url}) (`{format_duration(current.duration)}`)")
        if queue:
            lines.append("\n**Berikutnya:**")
            for idx, item in enumerate(list(queue)[:10], start=1):
                clean_item = strip_emojis(item.title)
                lines.append(f"{idx}. {clean_item} (`{format_duration(item.duration)}`)")
            if len(queue) > 10:
                lines.append(f"*...dan {len(queue) - 10} lagu lainnya.*")
        card = build_v2_card(title="📜 Daftar Antrean Lagu", description="\n".join(lines), color=0x5865F2)
        await send_v2_interaction(self.cog.bot, interaction, card, ephemeral=True)

    @discord.ui.button(emoji="📖", label="Lirik", style=discord.ButtonStyle.secondary, custom_id="music:lyrics", row=2)
    async def lyrics_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        track = self.cog.now_playing.get(interaction.guild.id)
        if not track:
            return await interaction.response.send_message("Tidak ada lagu yang sedang diputar.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        title, lyrics_text = await fetch_song_lyrics(track.title)
        if not lyrics_text:
            return await interaction.followup.send("📖 Maaf, lirik untuk lagu ini tidak ditemukan.", ephemeral=True)
        trimmed = lyrics_text[:3400] + ("\n\n*(Lirik terpotong agar sesuai batas pesan)*" if len(lyrics_text) > 3400 else "")
        card = build_v2_card(title=f"📖 Lirik: {title}", description=trimmed, color=0x3498DB)
        await send_v2_interaction(self.cog.bot, interaction, card, ephemeral=True)

    @discord.ui.button(emoji="ℹ️", label="Info", style=discord.ButtonStyle.secondary, custom_id="music:np_info", row=2)
    async def np_info_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild_id = interaction.guild.id
        track = self.cog.now_playing.get(guild_id)
        if not track:
            return await interaction.response.send_message("Tidak ada lagu yang sedang diputar.", ephemeral=True)
        elapsed = int(self.cog.get_elapsed_seconds(guild_id))
        progress = f"{format_duration(elapsed)} / {format_duration(track.duration)}" if track.duration else format_duration(elapsed)
        cfg = self.cog.settings.get(guild_id)
        fields = [
            {"name": "⏱️ Posisi", "value": progress, "inline": True},
            {"name": "👤 Diminta oleh", "value": track.requester or "-", "inline": True},
            {"name": "🎚️ Equalizer", "value": format_eq_summary(cfg), "inline": True},
            {"name": "🎛️ Efek Audio", "value": format_fx_summary(cfg), "inline": True},
        ]
        card = build_v2_card(
            title="ℹ️ Detail Lagu",
            description=f"**[{strip_emojis(track.title)}]({track.webpage_url})**",
            fields=fields,
            media_url=track.thumbnail,
            color=0x9B59B6,
        )
        await send_v2_interaction(self.cog.bot, interaction, card, ephemeral=True)

    @discord.ui.button(emoji="🗑️", label="Kosongkan", style=discord.ButtonStyle.danger, custom_id="music:clear_queue", row=2)
    async def clear_queue_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        queue = self.cog._get_queue(guild_id)
        if not queue:
            return await interaction.response.send_message("Antrean sudah kosong.", ephemeral=True)
        allowed, msg = await self.cog.check_action_permission_or_vote(interaction, "clear_queue", "mengosongkan antrean")
        if not allowed:
            return await interaction.response.send_message(msg, ephemeral=True)
        queue.clear()
        await interaction.response.send_message(msg or "🗑️ Antrean lagu dikosongkan.", ephemeral=True)
        await self.cog.refresh_player_card(guild_id)

    @discord.ui.button(emoji="❤️", label="Simpan", style=discord.ButtonStyle.success, custom_id="music:save_track", row=2)
    async def save_track_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        track = self.cog.now_playing.get(interaction.guild.id)
        if not track:
            return await interaction.response.send_message("Tidak ada lagu yang sedang diputar untuk disimpan.", ephemeral=True)
        ok, msg = self.cog.playlists.add_track(interaction.user.id, "Favorit", track)
        if not ok:
            return await interaction.response.send_message(f"ℹ️ {msg}", ephemeral=True)
        await interaction.response.send_message(
            f"❤️ **{track.title}** disimpan ke playlist **{msg}**! Gunakan `/playlist lihat` untuk membuka koleksimu.",
            ephemeral=True,
        )

    @discord.ui.button(emoji="➕", label="Tambah Lagu", style=discord.ButtonStyle.success, custom_id="music:add_song", row=3)
    async def add_song_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AddSongModal(self.cog))

    @discord.ui.button(emoji="📻", label="Putar Otomatis", style=discord.ButtonStyle.secondary, custom_id="music:autodj", row=3)
    async def autodj_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await _check_user_in_same_vc(interaction):
            return
        guild_id = interaction.guild.id
        cfg = self.cog.settings.get(guild_id)
        cfg["auto_dj"] = not bool(cfg.get("auto_dj", False))
        self.cog.settings.save(guild_id)
        await update_v2_interaction(
            self.cog.bot,
            interaction,
            build_music_player_card(self.cog, guild_id),
            view=self,
        )


def build_playlist_v2_card(user_display: str, playlists: list[dict], selected_playlist: Optional[dict] = None) -> dict:
    if selected_playlist is not None:
        tracks = selected_playlist.get("tracks") or []
        name = selected_playlist.get("name") or "Favorit"
        if not tracks:
            return build_v2_card(
                title=f"💿 Playlist: {name}",
                description=(
                    f"Playlist **{name}** milik {user_display} masih kosong.\n\n"
                    "Tekan tombol **❤️ Simpan** di pemutar lagu atau gunakan `/playlist simpan` saat lagu sedang diputar!"
                ),
                color=0xE91E63,
            )
        lines = []
        for idx, item in enumerate(tracks[:15], start=1):
            dur = format_duration(int(item.get("duration") or 0))
            title = strip_emojis(item.get("title") or "Lagu Tanpa Judul")
            url = item.get("webpage_url") or ""
            title_md = f"[{title}]({url})" if url.startswith(("http://", "https://")) else title
            lines.append(f"`{idx}.` {title_md} (`{dur}`)")
        if len(tracks) > 15:
            lines.append(f"\n*...dan {len(tracks) - 15} lagu lainnya (total {len(tracks)} lagu).*")
        return build_v2_card(
            title=f"💿 Playlist: {name} ({len(tracks)} Lagu)",
            description="\n".join(lines),
            fields=[
                {"name": "▶️ Putar Berurutan", "value": f"`/playlist putar {name}`", "inline": True},
                {"name": "🔀 Putar Acak", "value": "`/playlist random mood:Koleksi Tersimpan`", "inline": True},
                {"name": "🗑️ Hapus Lagu", "value": f"`/playlist hapus {name} <nomor>`", "inline": True},
            ],
            color=0xE91E63,
        )

    if not playlists:
        return build_v2_card(
            title=f"💿 Koleksi Playlist {user_display}",
            description=(
                "Kamu belum memiliki playlist pribadi tersimpan.\n\n"
                "• Tekan **❤️ Simpan** pada pemutar musik untuk menyimpan lagu ke **Favorit**\n"
                "• Gunakan `/playlist simpan [nama] [lagu]` untuk menyimpan ke playlist pilihan\n"
                "• Gunakan `/playlist random` untuk langsung memutar lagu acak!"
            ),
            color=0x5865F2,
        )

    lines = []
    for idx, pl in enumerate(playlists, start=1):
        tracks = pl.get("tracks") or []
        preview = ", ".join(str(t.get("title") or "")[:32] for t in tracks[:2])
        preview_txt = f" — *{preview}*" if preview else " — *(kosong)*"
        lines.append(f"`{idx}.` **{pl['name']}** ({pl['count']} lagu){preview_txt}")

    return build_v2_card(
        title=f"💿 Koleksi Playlist {user_display}",
        description="\n".join(lines),
        fields=[
            {"name": "👀 Lihat Isi", "value": "`/playlist lihat <nama>`", "inline": True},
            {"name": "▶️ Putar Playlist", "value": "`/playlist putar <nama>`", "inline": True},
            {"name": "🎲 Putar Acak", "value": "`/playlist random`", "inline": True},
        ],
        color=0x5865F2,
    )
