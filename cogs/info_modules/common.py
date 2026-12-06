import discord

from discord.ext import commands, tasks

from discord import ui, app_commands

from PIL import Image, ImageDraw, ImageFont

import aiohttp

import asyncio

import uuid

import time

import io

import os

import json

from datetime import datetime

from cogs.v2_layout import build_v2_card, send_v2_message, send_v2_interaction, update_v2_interaction, register_view

from cogs.licensing import is_bot_owner, build_license_reject_card

FONT_URL = "https://github.com/MFarelS/RajinNulis-BOT/raw/master/font/Zahraaa.ttf"

IMAGE_URL = "https://github.com/MFarelS/RajinNulis-BOT/raw/master/MFarelSZ/Farelll/magernulis1.jpg"

UKURAN_FONT_NAMA = 22

UKURAN_FONT_TEKS = 18

FAQ_CHANNEL_ID = int(os.getenv("FAQ_CHANNEL_ID", 765140300145360896))

ROLE_CHANNEL_ID = int(os.getenv("ROLE_CHANNEL_ID", 1255221263811743836))

async def download_asset(url, session, is_font=False):
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as response:
            if response.status == 200:
                content = await response.read()
                if is_font:
                    return content
                else:
                    return io.BytesIO(content)
            print(f"Gagal mengunduh aset dari {url}: status {response.status}")
            return None
    except Exception as e:
        print(f"Error saat mengunduh aset: {e}")
        return None

def wrap_text(draw, text, font, max_width):
    lines = []
    if not text:
        return lines

    words = text.split(' ')
    current_line = ""
    for word in words:
        if draw.textlength(current_line + " " + word, font=font) < max_width:
            if current_line == "":
                current_line = word
            else:
                current_line += " " + word
        else:
            lines.append(current_line)
            current_line = word
    lines.append(current_line)
    return lines

HELP_CATEGORIES = {
    "overview": {
        "title": "📋 Panduan Fitur Bot",
        "desc": "Halo! Seluruh 230 perintah aktif bot kini dapat kamu jelajahi langsung pada katalog web interaktif dengan fitur pencarian cepat dan salin syntax 1-klik.\n\n"
                "• **Katalog Web Resmi**: [rtmbot.biz.id/commands](https://rtmbot.biz.id/commands)\n"
                "• **Slash Command (`/`)**: Ketik garis miring `/` di kolom chat untuk opsi otomatis.\n"
                "• **Prefix Command (`!`)**: Gunakan tanda seru `!` untuk perintah teks klasik.",
        "color": 0x3498DB,
        "fields": [
            {"name": "🛡️ Moderasi & Keamanan", "value": "Kelola member, bersihkan chat, kunci channel, peringatan, dan log aktivitas."},
            {"name": "⭐ Level & Toko Server", "value": "Kartu profil rank, hitungan jam voice, quest harian, dan toko item server."},
            {"name": "🎮 Game & Werewolf", "value": "Main Werewolf bersama teman, taruhan balap kuda, tebak kata, dan aneka kuis seru."},
            {"name": "📡 Notifikasi Media Sosial", "value": "Kabar otomatis setiap ada video baru atau live streaming YouTube dan TikTok."},
            {"name": "🤖 Asisten AI & Filter Link", "value": "Tanya jawab santai seputar bot, teman ngobrol, dan pengamanan link berbahaya."},
            {"name": "🔮 Hiburan & Curhat", "value": "Kartu tarot, ramalan zodiak, cek kecocokan, dan ruang curhat rahasia."},
            {"name": "🎙️ Voice Room & Info", "value": "Bikin kamar voice privat otomatis, cek foto avatar jernih, dan kutipan harian."},
            {"name": "🪝 Pesan Siaran & Jadwal", "value": "Kirim pengumuman resmi server, jadwal kirim pesan, dan integrasi webhook."}
        ]
    },
    "moderation": {
        "title": "🛡️ Moderasi & Pengaturan Server",
        "desc": "Kumpulan perintah staf untuk menjaga ketertiban dan keamanan server:",
        "color": 0xE74C3C,
        "fields": [
            {"name": "⚙️ /setup (alias !settings)", "value": "Menu utama pengaturan server: role otomatis, log aktivitas, booster, dan tiket."},
            {"name": "🎭 /panelrole", "value": "Studio panel role mandiri: buat, edit role, dan atur seleksi ketat atau bebas."},
            {"name": "🎫 /ticket (alias !tiket)", "value": "Pasang tombol pembuatan tiket bantuan untuk member yang butuh bantuan staf."},
            {"name": "🛡️ /modpanel & /toggle_status", "value": "Pantau status keamanan server dan daftar member yang sedang kena timeout."},
            {"name": "🔨 /ban <member> & /unban <user_id>", "value": "Blokir atau buka kembali akses member ke server."},
            {"name": "👢 /kick <member> & /softban <member>", "value": "Keluarkan member atau bersihkan riwayat chat member bermasalah."},
            {"name": "⏳ /timeout <member> <durasi> & /untimeout", "value": "Bungkam member sementara (misal: 10m, 1h, 1d) atau batalkan pembungkaman."},
            {"name": "⚠️ /warn <member>, /unwarn, /warnings", "value": "Beri surat peringatan atau periksa catatan pelanggaran member."},
            {"name": "🗑️ /clear <jumlah>", "value": "Hapus pesan sekaligus di channel teks, thread, atau voice text."},
            {"name": "🔒 /lock & /unlock", "value": "Kunci channel agar member biasa tidak bisa kirim pesan, atau buka kembali."},
            {"name": "⏱️ /slowmode <detik>", "value": "Pasang jeda waktu kirim chat di channel (isi 0 untuk matikan)."},
            {"name": "🍯 /trap", "value": "Pasang channel jebakan untuk membungkam akun bot spam atau phising otomatis."},
            {"name": "🔢 !addtrapcount & !settrapcount", "value": "Cek atau atur jumlah akun yang terjaring di channel jebakan."},
            {"name": "📜 /set_log_channel & /setspamlog", "value": "Tentukan channel untuk mencatat riwayat aktivitas moderasi dan keamanan."},
            {"name": "📜 !setwelcome & !setgoodbye", "value": "Tentukan channel ucapan selamat datang dan perpisahan member."},
            {"name": "📢 /announce <channel> <pesan>", "value": "Kirim pesan pengumuman resmi ke channel pilihan."},
            {"name": "🚨 /report", "value": "Kirim laporan kejadian mencurigakan ke tim moderator secara rahasia."},
            {"name": "🏷️ !addrole <member> <role> & !removerole", "value": "Beri atau lepas role dari member secara cepat."},
            {"name": "✏️ !nick <member> [nama]", "value": "Ganti nama panggilan member di server atau kembalikan ke nama asli."},
            {"name": "📋 !channelrules <channel>", "value": "Tampilkan aturan khusus yang berlaku di channel tertentu."}
        ]
    },
    "leveling": {
        "title": "⭐ Level, Aktivitas Voice & Toko",
        "desc": "Pantau perkembangan level obrolan, durasi nongkrong di voice, dan belanja item server:",
        "color": 0x9B59B6,
        "fields": [
            {"name": "🎖️ /rank [member] (alias !rank, !level)", "value": "Tampilkan kartu profil berisi level, progres EXP, jam voice, dan saldo koin."},
            {"name": "🏆 /leaderboard (alias /top)", "value": "Daftar 10 member dengan level obrolan tertinggi di server."},
            {"name": "📅 /weekly", "value": "Peringkat member paling aktif mengumpulkan EXP minggu ini."},
            {"name": "🎙️ !voicepanel & !removevoicepanel", "value": "Pasang atau copot papan live durasi voice dan rekor obrolan terlama."},
            {"name": "⏱️ /voicetime [member]", "value": "Cek total waktu aktif mengobrol di voice channel server."},
            {"name": "🏆 /voicerecord", "value": "Lihat rekor sesi nongkrong voice paling lama di server."},
            {"name": "⚙️ /setchannelrecord <channel> <jam> [menit]", "value": "Atur catatan rekor voice channel terlama (Staf)."},
            {"name": "➕ /addvoicetime & /setvoicetime", "value": "Tambah atau atur durasi jam voice member (Staf)."},
            {"name": "🎁 /giveaway & /reroll", "value": "Bikin acara bagi-bagi hadiah atau undi ulang pemenang."},
            {"name": "📜 /daily_quest & /complete_quest", "value": "Lihat misi harian dan klaim hadiah koin serta bonus EXP."},
            {"name": "➕ /addquest <nama> <target> <exp> <coins>", "value": "Tambah misi harian baru untuk member server (Staf)."},
            {"name": "🛒 /shop, /toggleshop, /toggleexpshop", "value": "Buka katalog toko server untuk beli barang atau badge profil."},
            {"name": "🏷️ /manageitems, /additem, /removeitem", "value": "Kelola daftar barang dagangan dan harga di toko (Staf)."},
            {"name": "💸 /transfercoins <member> <jumlah>", "value": "Kirim koin milikmu ke teman di server."},
            {"name": "💰 /givecoins & /giveexp", "value": "Beri bonus koin atau EXP gratis ke member (Staf)."},
            {"name": "🛠️ /setlevelconfig & /viewlevelconfig", "value": "Atur kecepatan perolehan EXP chat dan voice di server (Staf)."},
            {"name": "🎖️ /setlevelbadge & /removelevelbadge", "value": "Atur badge keren yang tampil di kartu profil member (Staf)."},
            {"name": "🎭 /setlevelrole, /setvoicerole, /setvoiceboost", "value": "Atur pemberian role otomatis saat mencapai level atau durasi voice tertentu (Staf)."}
        ]
    },
    "games": {
        "title": "🎮 Game Santai & Werewolf",
        "desc": "Pilihan game multiplayer seru yang bisa dimainkan bersama anggota server:",
        "color": 0xF1C40F,
        "fields": [
            {"name": "🎮 !games (alias !minigames)", "value": "Buka katalog lengkap semua game dan panduan bermainnya."},
            {"name": "🐺 /ww join (alias !ww join)", "value": "Ikut masuk ke lobi permainan Werewolf."},
            {"name": "🐺 /ww mulai (alias !ww mulai)", "value": "Mulai game Werewolf kalau pemain sudah kumpul (minimal 4 orang)."},
            {"name": "🐺 /ww keluar & /ww batal", "value": "Keluar dari antrean lobi atau batalkan game yang sedang disiapkan."},
            {"name": "🐺 /ww set & /ww status", "value": "Atur peran game dan lihat siapa saja yang sudah masuk lobi."},
            {"name": "🌙 Aksi Malam Werewolf", "value": "Perintah malam via DM/Thread: bunuh, lindungi, terawang, jaga, racun, atau intai."},
            {"name": "☀️ !vote <nomor_warga>", "value": "Pilih warga yang dicurigai serigala di siang hari untuk digantung."},
            {"name": "🏇 !balapan (alias !race)", "value": "Game balap kuda rame-rame dengan hadiah koin."},
            {"name": "🪙 !taruhan <jumlah> <nomor_kuda>", "value": "Pasang taruhan koin pada nomor kuda jagoanmu (1 sampai 5)."},
            {"name": "🛑 !stopbalapan & !stopwolfaudio", "value": "Hentikan sesi balapan kuda atau matikan suara latar Werewolf."},
            {"name": "🔗 !sambung (alias !sk)", "value": "Tantangan sambung suku kata berantai tanpa putus."},
            {"name": "🗳️ !siapapaling (alias !sipaling)", "value": "Tebak bareng siapa orang di server yang paling cocok dengan pertanyaan."},
            {"name": "🧩 !tebakemoji & !hintemoji", "value": "Tebak frasa kata dari susunan petunjuk emoji."},
            {"name": "🔤 !susunkata (alias !acak)", "value": "Susun kembali huruf yang diacak menjadi kata yang tepat."},
            {"name": "🔬 !kuisipa", "value": "Kuis tebak-tebakan sains dan pengetahuan umum berhadiah koin."},
            {"name": "🪢 !hangman", "value": "Tebak kata rahasia huruf demi huruf sebelum kesempatan habis."},
            {"name": "🕵️ !siapaaku", "value": "Tebak tokoh, barang, atau profesi dari petunjuk yang diberikan bertahap."},
            {"name": "⚡ !hitungcepat", "value": "Adu cepat menjawab soal matematika sederhana."},
            {"name": "🤔 !pernahgak", "value": "Game pengakuan seru pakai tombol interaktif."},
            {"name": "🎭 !matamata, !tuduh, !ungkap_lokasi", "value": "Cari tahu siapa mata-mata yang menyamar di antara pemain."},
            {"name": "🧹 !stopgame", "value": "Reset dan bersihkan status game jika terjadi kendala di channel."}
        ]
    },
    "social": {
        "title": "📡 Notifikasi YouTube & TikTok",
        "desc": "Pantau channel YouTube dan akun TikTok agar otomatis dapat pemberitahuan saat ada konten baru:",
        "color": 0xE67E22,
        "fields": [
            {"name": "📺 /yt add <channel_id> <channel_tujuan>", "value": "Daftarkan channel YouTube untuk dipantau video baru dan livenya."},
            {"name": "📺 /yt remove <channel_id> & /yt list", "value": "Hapus atau lihat daftar semua channel YouTube yang sedang dipantau."},
            {"name": "📺 /yt check", "value": "Periksa langsung apakah ada upload terbaru di channel YouTube yang didaftarkan."},
            {"name": "📺 /yt test <channel_id>", "value": "Kirim contoh tampilan kartu notifikasi YouTube ke channel tujuan."},
            {"name": "📺 /yt setchannel, /yt setmention, /yt toggle", "value": "Ganti channel tujuan, role yang dimention, atau matikan sementara notifikasi."},
            {"name": "🎵 /tt add <username> <channel_tujuan>", "value": "Daftarkan akun TikTok untuk dipantau video baru dan siaran langsungnya."},
            {"name": "🎵 /tt remove <username> & /tt list", "value": "Hapus atau lihat daftar semua akun TikTok yang sedang dipantau."},
            {"name": "🎵 /tt check", "value": "Periksa langsung pembaruan video dari akun TikTok yang didaftarkan."},
            {"name": "🎵 /tt test <username>", "value": "Kirim contoh tampilan kartu notifikasi TikTok ke channel tujuan."},
            {"name": "🎵 /tt setchannel, /tt setmention, /tt toggle", "value": "Ganti channel tujuan notifikasi TikTok atau atur role mention."},
            {"name": "⚙️ /checker list & /checker check", "value": "Lihat rangkuman semua target pantauan YouTube & TikTok serta jalankan pengecekan."},
            {"name": "⚙️ /checker interval <menit>", "value": "Atur seberapa sering bot mengecek konten baru secara otomatis."},
            {"name": "⚙️ /checker cache & /checker resetcache", "value": "Cek atau bersihkan catatan cache video terakhir yang sudah dikirim."},
            {"name": "📡 !config, !addpath, !removepath", "value": "Atur jalur pengiriman feed notifikasi (Owner)."},
            {"name": "📦 !checkcache & !resetcache", "value": "Cek atau bersihkan antrean feed notifikasi (Owner)."}
        ]
    },
    "ai": {
        "title": "🤖 Asisten AI & Keamanan Link",
        "desc": "Tanya jawab cerdas, panduan pemakaian bot, dan perlindungan otomatis dari link berbahaya:",
        "color": 0x1ABC9C,
        "fields": [
            {"name": "🧠 Tanya Jawab Bot", "value": "Tanya apa saja seputar cara pakai bot, izin admin, atau bantuan umum. Cukup tag bot, balas pesannya, atau gunakan awalan `!<pertanyaan>`."},
            {"name": "🛡️ /aifilter tambah_whitelist <domain>", "value": "Daftarkan website yang aman agar link-nya tidak terhapus bot (contoh: `/aifilter tambah_whitelist domain:example.com`)."},
            {"name": "🛡️ /aifilter hapus_whitelist <domain>", "value": "Hapus website dari daftar aman."},
            {"name": "🚫 /aifilter tambah_tld <tld>", "value": "Blokir ekstensi domain mencurigakan secara otomatis (contoh: `/aifilter tambah_tld tld:.xyz`)."},
            {"name": "🚫 /aifilter hapus_tld <tld>", "value": "Hapus ekstensi domain dari daftar pemblokiran."},
            {"name": "🛑 /aifilter tambah_kata & hapus_kata", "value": "Atur kata-kata terlarang yang tidak boleh dikirim di server."},
            {"name": "🖼️ /aifilter blokir_gambar <deskripsi>", "value": "Cegah kiriman gambar berbahaya atau phising secara otomatis."},
            {"name": "🤖 /ai ngobrol, /ai selesai, /ai reset", "value": "Mulai obrolan santai tanpa perlu tag bot berulang kali, atau akhiri sesi obrolan."},
            {"name": "🤖 /ai rangkum [jumlah]", "value": "Rangkum obrolan chat terbaru di channel ini secara singkat."},
            {"name": "🎭 /aisifat atur_sifat & /aisifat hapus_sifat", "value": "Atur gaya bicara atau karakter respons asisten."},
            {"name": "🎭 /aisifat ngambek & /aisifat patuh", "value": "Pilihan mode respon khusus untuk seru-seruan."},
            {"name": "📚 /aimemori pelajari, ingatan, lupakan", "value": "Simpan catatan penting atau bersihkan ingatan jangka panjang asisten di server."},
            {"name": "⚙️ /aiconfig set_channel & reset_memori", "value": "Tentukan channel tempat asisten belajar informasi server (Staf)."},
            {"name": "🧹 !cleardm (alias !clear)", "value": "Bersihkan riwayat chat bot di pesan pribadi (DM) dan mulai percakapan baru dari awal."}
        ]
    },
    "fun": {
        "title": "🔮 Hiburan, Zodiak & Curhat",
        "desc": "Menu seru-seruan bareng teman server, cek ramalan santai, dan kirim pesan rahasia:",
        "color": 0xE91E63,
        "fields": [
            {"name": "🔮 /tarot", "value": "Buka 3 kartu tarot untuk melihat gambaran masa lalu, sekarang, dan waktu yang akan datang."},
            {"name": "♈ /zodiak <nama/tanggal>", "value": "Cek peruntungan bintang, suasana hati, dan karier hari ini."},
            {"name": "🔢 /lifepath <tanggal_lahir>", "value": "Hitung angka kepribadian dan potensi diri berdasarkan tanggal lahir."},
            {"name": "🔥 /roast [user]", "value": "Kirim candaan sindiran lucu dan mengena ke teman."},
            {"name": "💘 /ship <user1> [user2]", "value": "Hitung tingkat kecocokan persentase jodoh antara dua orang."},
            {"name": "🎱 /8ball <pertanyaan>", "value": "Tanya ke bola ajaib untuk dapat jawaban acak yang tak terduga."},
            {"name": "🤫 /confess", "value": "Buka formulir rahasia untuk kirim curhatan anonim ke channel confess tanpa ketahuan."},
            {"name": "⚙️ /confess_setup & /setcurhat", "value": "Tentukan channel untuk menampung kiriman curhat rahasia (Admin)."},
            {"name": "🎭 !pranknama <member> <nama> & !resetnama", "value": "Ganti nama teman untuk iseng atau kembalikan ke nama aslinya."}
        ]
    },
    "voice_util": {
        "title": "🎙️ Voice Otomatis & Utilitas",
        "desc": "Kamar suara privat otomatis dan aneka info praktis seputar akun serta server:",
        "color": 0x34495E,
        "fields": [
            {"name": "🔊 Kamar Voice Otomatis", "value": "Cukup klik channel pemicu untuk dibuatkan kamar voice privat sendiri."},
            {"name": "🔒 /vc lock & /vc unlock", "value": "Kunci kamar suara agar orang lain tidak bisa masuk, atau buka kembali."},
            {"name": "👥 /vc limit <jumlah>", "value": "Batasi jumlah orang yang boleh bergabung di kamarmu (isi 0 untuk bebas)."},
            {"name": "✏️ /vc rename <nama_baru>", "value": "Ubah nama kamar suara pribadimu sesuka hati."},
            {"name": "👢 /vc kick <member>", "value": "Keluarkan orang tertentu dari kamar suara pribadimu."},
            {"name": "🔑 /vc grant & /vc revoke", "value": "Beri atau cabut izin masuk khusus untuk teman tertentu."},
            {"name": "👑 /vc transfer <member>", "value": "Serahkan kepemilikan kamar suara kepada teman yang ada di dalam kamar."},
            {"name": "🗑️ /vc delete", "value": "Tutup dan hapus langsung kamar suara pribadimu."},
            {"name": "🛠️ /vcadmin settrigger & setcat", "value": "Atur channel pemicu dan kategori untuk kamar suara otomatis (Admin)."},
            {"name": "📊 /act", "value": "Lihat rangkuman aktivitas voice, streaming, dan bermain game di server."},
            {"name": "📝 /tulis <nama> <teks>", "value": "Ubah teks kamu jadi gambar lembaran buku bergaris seperti tulisan tangan."},
            {"name": "👤 /user [user]", "value": "Lihat kartu profil akun, tanggal pembuatan akun, dan role yang dimiliki."},
            {"name": "🖼️ /avatar [user]", "value": "Ambil gambar foto profil akun dalam ukuran besar dan jernih."},
            {"name": "❓ /faq", "value": "Buka daftar pertanyaan yang sering ditanyakan seputar server."},
            {"name": "🏛️ /getserverasset", "value": "Download logo jernih dan gambar banner resmi server."},
            {"name": "🆔 /getroleid (alias !idrole, !roleid)", "value": "Pilih role dari menu dropdown untuk menyalin ID role tanpa perlu tag/mention."},
            {"name": "⚙️ /set_gender", "value": "Buka formulir pengaturan role gender otomatis (Admin)."}
        ]
    },
    "webhook": {
        "title": "🪝 Pesan Siaran & Jadwal",
        "desc": "Kirim pesan siaran pengumuman server, jadwal pengiriman, dan kelola webhook:",
        "color": 0x16A085,
        "fields": [
            {"name": "🪝 !send_webhook <target_url> (alias !swh)", "value": "Kirim pesan siaran berformat kartu rapi ke alamat webhook."},
            {"name": "✏️ !edit_broadcast <message_id> (alias !eb)", "value": "Edit pesan siaran yang sudah pernah dikirimkan."},
            {"name": "📢 !announcement <channel> <pesan>", "value": "Kirim siaran pengumuman resmi ke channel pilihan."},
            {"name": "🖼️ !send_media <target_url> <media_url>", "value": "Kirim lampiran media beresolusi jernih ke webhook."},
            {"name": "⏰ !schedule <waktu> <pesan>", "value": "Atur jadwal agar pesan terkirim otomatis di waktu tertentu."},
            {"name": "📋 !list_schedules", "value": "Lihat daftar jadwal kirim pesan yang sedang aktif."},
            {"name": "💾 !backup_config & !load_config", "value": "Simpan atau pulihkan cadangan pengaturan pesan server."},
            {"name": "🔗 !setwebhook & !delwebhook", "value": "Hubungkan atau lepas tautan cermin pesan otomatis antar channel."},
            {"name": "🧪 !teswebhook [pesan]", "value": "Kirim pesan uji coba untuk memastikan alamat webhook aktif."}
        ]
    }
}
