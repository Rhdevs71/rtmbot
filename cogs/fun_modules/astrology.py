from .common import *
from .views import *


class AstrologyCommandsMixin:
    def get_zodiac_sign(self, day: int, month: int) -> str:
        if (month == 12 and day >= 22) or (month == 1 and day <= 19):
            return "Capricorn"
        elif (month == 1 and day >= 20) or (month == 2 and day <= 18):
            return "Aquarius"
        elif (month == 2 and day >= 19) or (month == 3 and day <= 20):
            return "Pisces"
        elif (month == 3 and day >= 21) or (month == 4 and day <= 19):
            return "Aries"
        elif (month == 4 and day >= 20) or (month == 5 and day <= 20):
            return "Taurus"
        elif (month == 5 and day >= 21) or (month == 6 and day <= 20):
            return "Gemini"
        elif (month == 6 and day >= 21) or (month == 7 and day <= 22):
            return "Cancer"
        elif (month == 7 and day >= 23) or (month == 8 and day <= 22):
            return "Leo"
        elif (month == 8 and day >= 23) or (month == 9 and day <= 22):
            return "Virgo"
        elif (month == 9 and day >= 23) or (month == 10 and day <= 22):
            return "Libra"
        elif (month == 10 and day >= 23) or (month == 11 and day <= 21):
            return "Scorpio"
        elif (month == 11 and day >= 22) or (month == 12 and day <= 21):
            return "Sagittarius"
        return None

    @commands.hybrid_command(name="zodiak", description="Lihat ramalan zodiak harian ala Raka berdasarkan nama zodiak atau tanggal lahir (contoh: 25-10).")
    async def zodiak(self, ctx, *, zodiak_atau_tanggal: str):
        await ctx.defer()

        sign = zodiak_atau_tanggal.strip().capitalize()
        match = re.match(r"(\d{1,2})[-/.](\d{1,2})", zodiak_atau_tanggal)
        if match:
            day = int(match.group(1))
            month = int(match.group(2))
            calculated_sign = self.get_zodiac_sign(day, month)
            if calculated_sign:
                sign = calculated_sign
            else:
                await ctx.send("❌ Tanggal lahir tidak valid!")
                return

        valid_signs = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
        if sign not in valid_signs:
            await ctx.send(f"❌ Zodiak '{zodiak_atau_tanggal}' tidak valid. Gunakan nama zodiak (misal: Scorpio) atau tanggal lahir (misal: 25-10).")
            return

        prompt = (
            f"Lu adalah Raka, teman dekat sekaligus psikolog/astrolog yang jujur. Berikan ramalan zodiak harian untuk bintang **{sign}**. "
            "Ramalan tidak boleh bersifat mistis/takhayul berlebihan (jangan halu), tapi berikan analisis psikologis realistis mengenai karir/keuangan, cinta, dan kesehatan mereka hari ini. "
            "Berikan semangat layaknya sahabat karib, tapi jangan sungkan memberikan kritik tajam jika ada kelemahan mendasar dari zodiak ini yang harus diperbaiki. "
            "Gunakan bahasa gaul Indonesia santai (lu/gue) namun peduli."
        )

        try:
            response = await generate_smart_response(prompt)
            result_text = response.text
        except Exception as e:
            result_text = f"Gagal memanggil Raka AI: {e}"

        embed = discord.Embed(
            title=f"✨ Ramalan Zodiak {sign} - Raka AI",
            description=result_text,
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        embed.set_footer(text=f"Zodiak oleh {ctx.author.display_name}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="lifepath", description="Hitung Angka Lifepath (Numerologi) kamu berdasarkan tanggal lahir (format: DD-MM-YYYY).")
    async def lifepath(self, ctx, *, tanggal_lahir: str):
        await ctx.defer()

        digits = [int(char) for char in tanggal_lahir if char.isdigit()]
        parts = re.split(r'[-/.]', tanggal_lahir)
        day, month, year = None, None, None
        if len(parts) != 3:
            clean = "".join(str(d) for d in digits)
            if len(clean) == 8:
                day = int(clean[:2])
                month = int(clean[2:4])
                year = int(clean[4:])
            else:
                await ctx.send("❌ Format tanggal salah! Gunakan format: DD-MM-YYYY (contoh: 25-10-1999).")
                return
        else:
            try:
                day = int(parts[0])
                month = int(parts[1])
                year = int(parts[2])
            except ValueError:
                await ctx.send("❌ Tanggal lahir harus berupa angka!")
                return

        if day < 1 or day > 31 or month < 1 or month > 12 or year < 1900 or year > 2030:
            await ctx.send("❌ Tanggal lahir tidak logis!")
            return

        def reduce_num(n):
            while n > 9:
                if n in [11, 22, 33]:
                    return n
                n = sum(int(d) for d in str(n))
            return n

        r_day = reduce_num(day)
        r_month = reduce_num(month)
        r_year = reduce_num(year)

        total = r_day + r_month + r_year
        lifepath_num = reduce_num(total)

        prompt = (
            f"Lu adalah Raka, teman dan psikolog AI yang memahami ilmu numerologi. Jelaskan arti Angka Lifepath **{lifepath_num}** (dari tanggal lahir {day}-{month}-{year}). "
            "Jelaskan karakteristik kepribadian mereka secara realistis and logis (tidak halu/takhayul ekstrem). "
            "Berikan nasihat psikologis, tunjukkan sisi kekuatan dan kelemahan terbesar mereka, "
            "serta beri kritik keras/tegas terhadap kecenderungan buruk lifepath tersebut (misalnya keras kepala, egois, atau peragu). "
            "Gunakan bahasa gaul Indonesia santai (lu/gue) tapi mendalam."
        )

        try:
            response = await generate_smart_response(prompt)
            result_text = response.text
        except Exception as e:
            result_text = f"Gagal memanggil Raka AI: {e}"

        embed = discord.Embed(
            title=f"🔢 Lifepath Number {lifepath_num} - Numerologi Raka",
            description=f"📅 **Tanggal Lahir:** {day:02d}-{month:02d}-{year}\n\n{result_text}",
            color=discord.Color.green(),
            timestamp=datetime.now()
        )
        embed.set_footer(text=f"Lifepath oleh {ctx.author.display_name}")
        await ctx.send(embed=embed)
