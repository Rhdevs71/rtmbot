from .common import *
from .views import *


class ConversationMixin:
    @commands.hybrid_group(name="aisifat", invoke_without_command=True, description="Panel Kontrol Emosi & Persona AI")
    async def aisifat(self, ctx: commands.Context):
        await ctx.send("Gunakan subcommand. Ketik `/aisifat` untuk melihat opsi.", ephemeral=True)

    @aisifat.command(name="ngambek", description="Buat AI ngambek ke user tertentu (Khusus Owner)")
    @app_commands.describe(id_user="ID User yang dituju", menit="Durasi ngambek dalam menit")
    @commands.is_owner()
    async def ngambek_user(self, ctx: commands.Context, id_user: str, menit: int):
        uid_str = id_user.strip()
        if self.is_creator(uid_str): return await ctx.send("Gila lu nyuruh gue ngambek sama Pencipta sendiri?! Nggak berani gue.")
        self.auto_config.setdefault("sulking_users", {})[uid_str] = time.time() + (menit * 60)
        save_json_file(AUTO_CONFIG_PATH, self.auto_config)
        await ctx.send(f"Sip. Gue bakal ngambek dan nyuekin user ID `{uid_str}` selama {menit} menit.")

    @aisifat.command(name="hapus_ngambek", description="Hentikan bot ngambek ke user (Khusus Owner)")
    @app_commands.describe(id_user="ID User yang dimaafkan")
    @commands.is_owner()
    async def hapus_ngambek_user(self, ctx: commands.Context, id_user: str):
        uid_str = id_user.strip()
        if uid_str in self.auto_config.get("sulking_users", {}):
            del self.auto_config["sulking_users"][uid_str]
            save_json_file(AUTO_CONFIG_PATH, self.auto_config)
            await ctx.send(f"Gue udah gak ngambek lagi sama user ID `{uid_str}`.")
        else: await ctx.send("Gue emang lagi gak ngambek sama dia.")

    @aisifat.command(name="patuh", description="Atur bot agar sangat patuh pada user tertentu layaknya pembantu (Khusus Owner)")
    @app_commands.describe(id_user="ID User", menit="Durasi patuh (menit)")
    @commands.is_owner()
    async def patuh_user(self, ctx: commands.Context, id_user: str, menit: int):
        uid_str = id_user.strip()
        if self.is_creator(uid_str): return await ctx.send("Ga perlu disuruh, dia mah Pencipta gue.")
        self.auto_config.setdefault("obedient_users", {})[uid_str] = time.time() + (menit * 60)
        save_json_file(AUTO_CONFIG_PATH, self.auto_config)
        await ctx.send(f"Sip. Gue bakal patuh sama user ID `{uid_str}` selama {menit} menit.")

    @aisifat.command(name="hapus_patuh", description="Hapus status patuh ke user (Khusus Owner)")
    @app_commands.describe(id_user="ID User target")
    @commands.is_owner()
    async def hapus_patuh_user(self, ctx: commands.Context, id_user: str):
        uid_str = id_user.strip()
        if uid_str in self.auto_config.get("obedient_users", {}):
            del self.auto_config["obedient_users"][uid_str]
            save_json_file(AUTO_CONFIG_PATH, self.auto_config)
            await ctx.send(f"Status VIP/patuh untuk user ID `{uid_str}` udah gue cabut.")
        else: await ctx.send("Orang itu emang gak ada di daftar patuh gue.")

    @aisifat.command(name="atur_sifat", aliases=["as", "sifat"], description="Atur sifat khusus AI ke user tertentu (Khusus Owner)")
    @app_commands.describe(id_user="ID target user", menit="Durasi dalam menit", sifat="Penjelasan sifat/persona yang diminta")
    @commands.is_owner()
    async def atur_sifat_user(self, ctx: commands.Context, id_user: str, menit: int, *, sifat: str):
        uid_str = id_user.strip()
        self.auto_config.setdefault("custom_personas", {})[uid_str] = {"expiry": time.time() + (menit * 60), "persona": sifat}
        save_json_file(AUTO_CONFIG_PATH, self.auto_config)
        await ctx.send(f"Sifat khusus buat nanggepin user ID `{uid_str}` berhasil dipasang selama {menit} menit.")

    @aisifat.command(name="hapus_sifat", aliases=["hs"], description="Hapus sifat khusus pada user tersebut (Khusus Owner)")
    @app_commands.describe(id_user="ID User yang akan dikembalikan normal")
    @commands.is_owner()
    async def hapus_sifat_user(self, ctx: commands.Context, id_user: str):
        uid_str = id_user.strip()
        if uid_str in self.auto_config.get("custom_personas", {}):
            del self.auto_config["custom_personas"][uid_str]
            save_json_file(AUTO_CONFIG_PATH, self.auto_config)
            await ctx.send(f"Sifat khusus untuk user ID `{uid_str}` udah dihapus.")
        else: await ctx.send("Gak ada sifat khusus yang terpasang buat dia.")
