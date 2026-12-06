from .common import *
from .views import *


class InsightWritingMixin:
    async def buat_tulisan_tangan(self, teks, nama):
        session = getattr(self.bot, 'session', None)
        close_session = False
        if not session or session.closed:
            session = aiohttp.ClientSession()
            close_session = True
        try:
            gambar_data = await download_asset(IMAGE_URL, session)
            if not gambar_data:
                return None

            font_data = await download_asset(FONT_URL, session, is_font=True)
            if not font_data:
                return None

            file_id = uuid.uuid4().hex[:8]
            temp_font_path = f"temp_font_{file_id}.ttf"
            with open(temp_font_path, "wb") as f:
                f.write(font_data)

            def _render():
                try:
                    gambar_latar = Image.open(gambar_data)
                    font_tulisan = ImageFont.truetype(temp_font_path, UKURAN_FONT_TEKS)
                    font_nama = ImageFont.truetype(temp_font_path, UKURAN_FONT_NAMA)

                    start_x = 345
                    start_y = 130
                    line_spacing = 22
                    max_width = 500
                    nama_x = 500
                    nama_y = 70

                    draw = ImageDraw.Draw(gambar_latar)
                    draw.text((nama_x, nama_y), nama, font=font_nama, fill=(0, 0, 0))

                    x_pos, y_pos = start_x, start_y
                    paragraphs = teks.split('\n')

                    for paragraph in paragraphs:
                        lines_to_draw = wrap_text(draw, paragraph, font_tulisan, max_width)
                        for line in lines_to_draw:
                            draw.text((x_pos, y_pos), line, font=font_tulisan, fill=(0, 0, 0))
                            y_pos += line_spacing
                        y_pos += line_spacing * 0.5

                    nama_file_hasil = f"tulisan_tangan_{file_id}.png"
                    gambar_latar.save(nama_file_hasil)
                    return nama_file_hasil
                finally:
                    if os.path.exists(temp_font_path):
                        try:
                            os.remove(temp_font_path)
                        except Exception:
                            pass

            return await asyncio.to_thread(_render)
        except Exception as e:
            print(f"Error dalam memuat aset: {e}")
            return None
        finally:
            if close_session and not session.closed:
                await session.close()

    @commands.hybrid_command(name='tulis', description='Mengubah teks menjadi gambar tulisan tangan.')
    @app_commands.describe(nama="Nama pembuat tulisan", teks="Teks yang ingin diubah menjadi tulisan tangan")
    async def tulis_tangan(self, ctx, nama: str, *, teks: str):
        if not nama or not teks:
            await ctx.send("Mohon berikan nama dan teks yang ingin Anda ubah menjadi tulisan tangan.\nContoh: `!tulis Rhdevs Ini adalah teks`")
            return

        await ctx.send("Sedang menulis... Mohon tunggu sebentar.")

        nama_file_hasil = await self.buat_tulisan_tangan(teks, nama)

        if nama_file_hasil:
            try:
                await ctx.send(file=discord.File(nama_file_hasil))
            finally:
                if os.path.exists(nama_file_hasil):
                    try:
                        os.remove(nama_file_hasil)
                    except Exception:
                        pass
        else:
            await ctx.send("Terjadi kesalahan saat membuat gambar. Coba lagi nanti.")
