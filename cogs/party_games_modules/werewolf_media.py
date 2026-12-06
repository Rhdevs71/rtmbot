from .common import *
from .views import *


class WerewolfMediaMixin:
    async def _send_werewolf_visual(self, channel: discord.TextChannel, phase: str):
        print(f"[{datetime.now()}] [DEBUG WW] Mengirim visual Werewolf untuk fase: {phase} di channel {channel.name}.")
        global_config = self.global_werewolf_config.get('default_config', {})
        image_urls = global_config.get('image_urls', {})

        visual_url = None
        title = ""
        description = ""
        color = discord.Color.dark_purple()

        if phase == "game_start":
            visual_url = image_urls.get('game_start_image_url', "https://i.imgur.com/Gj3H2a4.gif")
            title = "🐺 Game Werewolf Dimulai! 🐺"
            description = "Selamat datang di desa yang diserang Werewolf. Setiap pemain telah menerima peran mereka di DM."
            color = discord.Color.blue()
        elif phase == "night_phase":
            visual_url = image_urls.get('night_phase_image_url', "https://raw.githubusercontent.com/Abogoboga04/OpenAI/main/W2.gif")
            title = "🌙 Malam Telah Tiba! 🌙"
            description = "Para penduduk desa tertidur. Peran-peran malam, saatnya beraksi di DM kalian!"
            color = discord.Color.dark_blue()
        elif phase == "day_phase":
            visual_url = image_urls.get('day_phase_image_url', "https://raw.githubusercontent.com/Abogoboga04/OpenAI/main/W3.gif")
            title = "☀️ Pagi Telah Datang! ☀️"
            description = "Teror semalam telah berakhir. Waktunya berdiskusi dan mencari tahu siapa pembunuhnya!"
            color = discord.Color.orange()
        elif phase == "night_resolution":
            visual_url = image_urls.get('night_resolution_image_url', "https://raw.githubusercontent.com/Abogoboga04/OpenAI/main/W4.gif")
            title = "💔 Korban Ditemukan!💔"
            description = "Keheningan pagi dipecah oleh penemuan jasad. Siapa yang menjadi korban tak berdosa ini?"
            color = discord.Color.dark_red()

        embed = discord.Embed(
            title=title,
            description=description,
            color=color
        )

        if visual_url and visual_url.lower().endswith(('.gif', '.png', '.jpg', '.jpeg')):
            embed.set_image(url=visual_url)
            await channel.send(embed=embed)
            print(f"[{datetime.now()}] [DEBUG WW] Visual Werewolf dengan URL {visual_url} dikirim.")
        else:
            await channel.send(embed=embed)
            if visual_url:
                await channel.send("ℹ️ URL gambar yang diberikan tidak valid atau bukan format gambar/GIF yang didukung untuk fase ini. Mengirim pesan tanpa gambar.")
                print(f"[{datetime.now()}] [DEBUG WW] URL visual Werewolf tidak valid: {visual_url}.")
            else:
                await channel.send("ℹ️ URL gambar untuk fase ini belum diatur.")
                print(f"[{datetime.now()}] [DEBUG WW] URL visual Werewolf tidak diatur untuk fase {phase}.")

    async def _play_werewolf_audio(self, game_state, audio_type: str):
        print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Mencoba memutar audio Werewolf: {audio_type}.")
        voice_client = game_state.get('voice_client')
        if not voice_client:
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Tidak ada voice client aktif untuk audio Werewolf.")
            return

        global_config = self.global_werewolf_config.get('default_config', {})
        audio_urls = global_config.get('audio_urls', {})
        audio_url = audio_urls.get(audio_type)

        if audio_url:
            try:
                if voice_client.is_playing() or voice_client.is_paused():
                    voice_client.stop()

                source = discord.FFmpegOpusAudio(audio_url, before_options="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5", options="-vn")

                voice_client.play(source, after=lambda e: print(f'[{datetime.now()}] [DEBUG GLOBAL EVENTS] Player error in Werewolf audio: {e}') if e else None)
                print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Audio Werewolf '{audio_type}' berhasil diputar.")
            except Exception as e:
                print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] Gagal memutar audio Werewolf '{audio_type}': {e}.", file=sys.stderr)
                await game_state['main_channel'].send(f"⚠️ Maaf, gagal memutar audio untuk fase ini: `{e}`. Pastikan FFmpeg terinstal dan berfungsi serta URL audio valid.")
        else:
            print(f"[{datetime.now()}] [DEBUG GLOBAL EVENTS] URL audio untuk '{audio_type}' tidak diatur.")

    def _get_current_bets_text(self, bets: dict, horses: list) -> str:
        if not bets:
            return "- Belum ada taruhan.\n"
        horse_map = {h['id']: h['name'] for h in horses}
        lines = []
        for user_id_str, bet_info in bets.items():
            h_name = horse_map.get(bet_info['horse_id'], f"Kuda #{bet_info['horse_id']}")
            lines.append(f"• <@{user_id_str}>: **{bet_info['amount']:,} RSWN** pada **{h_name}** (#{bet_info['horse_id']})")
        return "\n".join(lines) + "\n"
