from .common import *
from .views import *


class FilterCommandsMixin:
    @commands.hybrid_group(name="aifilter", invoke_without_command=True, description="Panel Kontrol Filter Keamanan & Blokir AI")
    async def aifilter(self, ctx: commands.Context):
        await ctx.send("Gunakan subcommand. Ketik `/aifilter` untuk melihat opsi.", ephemeral=True)

    @aifilter.command(name="tambah_kata", description="Tambahkan kata ke trigger filter SPAM/URL")
    @app_commands.describe(kata="Daftar kata, pisahkan dengan spasi")
    @commands.is_owner()
    async def add_kw(self, ctx: commands.Context, kata: str):
        k_list = kata.split()
        self.data['sensitive_keywords'].extend([x for x in k_list if x not in self.data['sensitive_keywords']])
        save_json_file(CACHE_FILE_PATH, self.data)
        await ctx.send("Ok.")

    @aifilter.command(name="hapus_kata", description="Hapus kata dari trigger filter")
    @app_commands.describe(kata="Daftar kata, pisahkan dengan spasi")
    @commands.is_owner()
    async def rm_kw(self, ctx: commands.Context, kata: str):
        k_list = kata.split()
        self.data['sensitive_keywords'] = [x for x in self.data['sensitive_keywords'] if x not in k_list]
        save_json_file(CACHE_FILE_PATH, self.data)
        await ctx.send("Ok.")

    @aifilter.command(name="tambah_tld", description="Tambah akhiran domain mencurigakan (Contoh: .xyz)")
    @app_commands.describe(tld="TLD List, pisahkan dengan spasi")
    @commands.is_owner()
    async def add_tld(self, ctx: commands.Context, tld: str):
        t_list = tld.split()
        self.data['suspicious_tlds'].extend([x if x.startswith('.') else f".{x}" for x in t_list if (x if x.startswith('.') else f".{x}") not in self.data['suspicious_tlds']])
        save_json_file(CACHE_FILE_PATH, self.data)
        await ctx.send("Ok.")

    @aifilter.command(name="hapus_tld", description="Hapus akhiran domain dari daftar hitam")
    @app_commands.describe(tld="TLD list, pisahkan dengan spasi")
    @commands.is_owner()
    async def rm_tld(self, ctx: commands.Context, tld: str):
        t_list = tld.split()
        self.data['suspicious_tlds'] = [x for x in self.data['suspicious_tlds'] if x not in [y if y.startswith('.') else f".{y}" for y in t_list]]
        save_json_file(CACHE_FILE_PATH, self.data)
        await ctx.send("Ok.")

    @aifilter.command(name="tambah_whitelist", description="Tambahkan domain website aman")
    @app_commands.describe(domain="Domain URL, misal discord.com google.com")
    @commands.is_owner()
    async def add_wl(self, ctx: commands.Context, domain: str):
        d_list = domain.split()
        self.data['domain_whitelist'].extend([x.split('//')[-1].split('/')[0].replace('www.', '') for x in d_list if x not in self.data['domain_whitelist']])
        save_json_file(CACHE_FILE_PATH, self.data)
        await ctx.send("Ok.")

    @aifilter.command(name="hapus_whitelist", description="Hapus domain website dari daftar aman")
    @app_commands.describe(domain="Domain URL, pisahkan dengan spasi")
    @commands.is_owner()
    async def rm_wl(self, ctx: commands.Context, domain: str):
        d_list = domain.split()
        rm = [x.split('//')[-1].split('/')[0].replace('www.', '') for x in d_list]
        self.data['domain_whitelist'] = [x for x in self.data['domain_whitelist'] if x not in rm]
        save_json_file(CACHE_FILE_PATH, self.data)
        await ctx.send("Ok.")

    @aifilter.command(name="blokir_gambar", description="Tambahkan konsep gambar yang dilarang secara manual (Khusus Owner)")
    @app_commands.describe(deskripsi_gambar="Deskripsikan konten gambar phising/spam, cth: 'QR code hadiah Discord nitro'")
    @commands.is_owner()
    async def tambah_blokir_gambar(self, ctx: commands.Context, *, deskripsi_gambar: str):
        if deskripsi_gambar not in self.cyber_config.setdefault("blocked_image_descriptions", []):
            self.cyber_config["blocked_image_descriptions"].append(deskripsi_gambar)
            save_json_file(CYBER_CONFIG_FILE, self.cyber_config)
            await ctx.send(f"✅ Konsep gambar terlarang `{deskripsi_gambar}` berhasil ditambahkan ke database filter AI.")
        else:
            await ctx.send("⚠️ Deskripsi tersebut sudah ada di daftar blokir.")

    @aifilter.command(name="hapus_gambar", aliases=["hapus_blokir_gambar"], description="Hapus deskripsi konsep gambar yang sebelumnya dilarang (Khusus Owner)")
    @app_commands.describe(deskripsi_gambar="Deskripsi konten yang akan dihapus dari blacklist")
    @commands.is_owner()
    async def hapus_blokir_gambar(self, ctx: commands.Context, *, deskripsi_gambar: str):
        if deskripsi_gambar in self.cyber_config.get("blocked_image_descriptions", []):
            self.cyber_config["blocked_image_descriptions"].remove(deskripsi_gambar)
            save_json_file(CYBER_CONFIG_FILE, self.cyber_config)
            await ctx.send(f"🗑️ Konsep gambar `{deskripsi_gambar}` berhasil dihapus. AI tidak lagi memblokir gambar terkait konsep ini.")
        else:
            await ctx.send("⚠️ Konsep gambar tidak ditemukan.")

    @aifilter.command(name="channel_gambar", aliases=["set_channel_blokir_gambar"], description="Set channel tempat menaruh gambar yang dilarang (Blacklist)")
    @app_commands.describe(channel="Channel target tempat kamu mengupload gambar phising/spam")
    @commands.is_owner()
    async def set_channel_blokir_gambar(self, ctx: commands.Context, channel: discord.TextChannel):
        self.cyber_config["image_block_channel_id"] = channel.id
        save_json_file(CYBER_CONFIG_FILE, self.cyber_config)
        await ctx.send(f"✅ Channel gambar blacklist diatur ke {channel.mention}. Sistem akan otomatis mengekstrak Hash dari gambar di channel ini.")
