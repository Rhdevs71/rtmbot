from .common import *
from .views import *


class ModerationCoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.settings_file = "data/settings.json"
        self.filters_file = "data/filters.json"
        self.warnings_file = "data/warnings.json"
        self.status_file = "data/status.json"
        self.mod_panel_message_id = None
        self.mod_panel_channel_id = None

        self.modpanel_buttons = [
            {"label": "Warn", "style": 2, "emoji": "⚠️", "custom_id": "modpanel_warn"},
            {"label": "Timeout", "style": 1, "emoji": "⏳", "custom_id": "modpanel_timeout"},
            {"label": "Kick", "style": 4, "emoji": "👢", "custom_id": "modpanel_kick"},
            {"label": "Ban", "style": 4, "emoji": "🔨", "custom_id": "modpanel_ban"},
            {"label": "Unwarn", "style": 3, "emoji": "🛡️", "custom_id": "modpanel_unwarn"},
            {"label": "Untimeout", "style": 3, "emoji": "⏱️", "custom_id": "modpanel_untimeout"},
            {"label": "Unban", "style": 3, "emoji": "🤝", "custom_id": "modpanel_unban"},
            {"label": "Clear Chat", "style": 4, "emoji": "🧹", "custom_id": "modpanel_clear"},
            {"label": "Lock", "style": 4, "emoji": "🔒", "custom_id": "modpanel_lock"},
            {"label": "Unlock", "style": 3, "emoji": "🔓", "custom_id": "modpanel_unlock"}
        ]
        self.spam_messages = {}
        self.spam_history = {}
        self.cross_channel_spam_history = {}
        self._recent_boosters = {}
        self.active_mass_role_tasks = {}

        self.reminder_channel_id = int(os.getenv("REMINDER_CHANNEL_ID", 1379762287149187162)) if os.getenv("REMINDER_CHANNEL_ID") else 1379762287149187162
        self.male_role_id = int(os.getenv("MALE_ROLE_ID", 1385246612288311326)) if os.getenv("MALE_ROLE_ID") else 1385246612288311326
        self.female_role_id = int(os.getenv("FEMALE_ROLE_ID", 1379461360873898017)) if os.getenv("FEMALE_ROLE_ID") else 1379461360873898017

        self.common_prefixes = ('!', '.', '?', '-', '$', '%', '&', '#', '+', '=')
        self.url_regex = re.compile(r'https?://[^\s/$.?#].[^\s]*')

        self.color_success = 0xFFE000
        self.color_error = 0xFFE000
        self.color_info = 0xFFE000
        self.color_warning = 0xF1C40F
        self.color_log = 0xFFE000
        self.sensitive_keywords = ['steampowered', 'steam', 'paypal', 'discord', 'nitro', 'login', 'bank', 'freefire', 'ff', 'mobilelegends', 'ml', 'pubg', 'dana', 'gopay', 'ovo', 'claim', 'diamond', 'voucher', 'giveaway']
        self.suspicious_tlds = ['.co', '.xyz', '.site', '.info', '.biz', '.club', '.online', '.link', '.gq', '.cf', '.tk', '.ml', '.top', '.icu', '.stream', '.live', '.ru']
        self.domain_whitelist = ['youtube.com', 'youtu.be', 'discord.com', 'discordapp.com', 'tenor.com', 'spotify.com', 'tiktok.com', 'instagram.com', 'github.com', 'google.com']
        self.color_welcome = 0xFFE000
        self.color_announce = 0xFFE000
        self.color_booster = 0xFFE000

        self.media_spam_cooldown = commands.CooldownMapping.from_cooldown(3, 30.0, commands.BucketType.user)
        self.media_spam_rapid_cooldown = commands.CooldownMapping.from_cooldown(5, 10.0, commands.BucketType.user)
        self.media_spam_heavy_cooldown = commands.CooldownMapping.from_cooldown(8, 60.0, commands.BucketType.user)
        self.link_spam_cooldown = commands.CooldownMapping.from_cooldown(2, 60.0, commands.BucketType.user)
        self.fast_spam_cooldown = commands.CooldownMapping.from_cooldown(5, 10.0, commands.BucketType.user)
        self.global_spam_cooldown = commands.CooldownMapping.from_cooldown(8, 15.0, commands.BucketType.user)
        self.multi_media_cooldown = commands.CooldownMapping.from_cooldown(1, 5.0, commands.BucketType.user)

        self.mongo_client = getattr(bot, 'mongo_client', None)
        if self.mongo_client:
            self.db = self.mongo_client["reSwan"]
            self.settings_col = self.db["moderation_settings"]
            self.filters_col = self.db["moderation_filters"]
            self.warnings_col = self.db["moderation_warnings"]
            self.status_col = self.db["moderation_status"]
        else:
            self.settings_col = None
            self.filters_col = None
            self.warnings_col = None
            self.status_col = None

        self.settings = self.load_data_from_mongo(self.settings_col, self.settings_file)
        self.filters = self.load_data_from_mongo(self.filters_col, self.filters_file)
        self.warnings = self.load_data_from_mongo(self.warnings_col, self.warnings_file)
        self.status = None
        mongo_status_loaded = False
        if self.status_col is not None:
            try:
                s_doc = self.status_col.find_one({"_id": self.status_file})
                if s_doc and "data" in s_doc:
                    self.status = secret_store.open_settings(s_doc["data"])
                    mongo_status_loaded = True
            except Exception:
                pass
        if self.status is None:
            self.status = load_data(self.status_file)
        if not isinstance(self.status, dict):
            self.status = {"status": "online"}
        parsed_offline = str(self.status.get("status", "online")).strip().lower() in ("dnd", "offline")
        if mongo_status_loaded or not getattr(bot, "_bot_offline_mode", False):
            bot._bot_offline_mode = parsed_offline

        for guild_id_str, g_settings in self.settings.items():
            if isinstance(g_settings, dict):
                if "announcement_webhooks" not in g_settings:
                    g_settings["announcement_webhooks"] = {}
                g_settings.setdefault("block_unknown_webhooks", True)
                g_settings.setdefault("trusted_webhook_ids", [])

        self.infra_webhooks = load_infra_config(self.settings_col)
        self._infra_ready = False

        pending_plaintext = secret_store.count_plaintext_webhooks(self.settings)
        if pending_plaintext and not secret_store.is_key_configured():
            log.warning("WEBHOOK_KEY belum diatur; %s webhook masih tersimpan plaintext", pending_plaintext)
        elif pending_plaintext:
            log.info("Mengenkripsi %s webhook lama sebelum disimpan", pending_plaintext)
        self.save_settings()

        if "status" not in self.status:
            self.status["status"] = "online"
            self.save_status()

        for guild_id_str, settings in self.settings.items():
            if isinstance(settings, dict):
                role_panels = settings.get("role_panels", {})
                for msg_id_str, pdata in role_panels.items():
                    try:
                        self.bot.add_view(DynamicRoleView(
                            pdata.get("mode", "select"),
                            pdata.get("roles") or pdata.get("roles_data") or {},
                            str(msg_id_str),
                            pdata.get("placeholder", "✨ Pilih role yang ingin kamu ambil"),
                            pdata.get("rule_type", "free")
                        ))
                    except Exception:
                        pass

        try:
            self.bot.add_view(GlobalTicketButtonView(self))
            self.bot.add_view(GlobalTicketCloseView(self))
            self.bot.add_view(RealtimeModPanelView(self))
            self.bot.add_view(BoosterInteractionView())
        except Exception as e:
            log.warning("Gagal mendaftarkan persistent views di ModerationCoreMixin: %s", e)

        self.update_panel_task.start()
        self.cleanup_spam_history.start()

    def cog_unload(self):
        self.update_panel_task.cancel()
        self.cleanup_spam_history.cancel()
        for task in list(self.active_mass_role_tasks.values()):
            if not task.done():
                task.cancel()

    async def _create_welcome_card(self, member: discord.Member, title: str) -> io.BytesIO:
        if generate_official_member_card:
            try:
                exp = 0
                level = 0
                balance = 0
                try:
                    lvl_path = "data/level_data.json"
                    bank_path = "data/bank_data.json"
                    if os.path.exists(lvl_path):
                        with open(lvl_path, 'r', encoding='utf-8') as f:
                            l_data = json.load(f)
                            u_lvl = l_data.get(str(member.guild.id), {}).get(str(member.id), {})
                            exp = u_lvl.get("exp", 0)
                            level = u_lvl.get("level", 0)
                    if os.path.exists(bank_path):
                        with open(bank_path, 'r', encoding='utf-8') as f:
                            b_data = json.load(f)
                            balance = b_data.get(str(member.id), {}).get("balance", 0)
                except Exception:
                    pass

                serial_id = get_or_create_member_serial_id(member.guild, member) if get_or_create_member_serial_id else member.guild.member_count
                card_buffer = await generate_official_member_card(
                    bot=self.bot,
                    target=member,
                    guild=member.guild,
                    exp=exp,
                    level=level,
                    balance=balance,
                    rank_pos=serial_id,
                    custom_title=clean_display_text(f"KARTU RESMI ANGGOTA • {member.guild.name.upper()}")
                )
                return card_buffer
            except Exception:
                pass

        width = 800
        height = 250
        background = Image.new('RGBA', (width, height), (20, 22, 26, 255))
        draw = ImageDraw.Draw(background)

        draw.ellipse((-150, -50, 320, 400), fill=(30, 34, 45, 255))
        draw.ellipse((-130, -30, 300, 380), outline=(88, 101, 242, 180), width=4)

        try:
            avatar_bytes = await member.display_avatar.replace(size=128, format="png").read()
            avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            avatar_img = avatar_img.resize((150, 150))
            mask = Image.new("L", (150, 150), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 150, 150), fill=255)
            background.paste(avatar_img, (60, 50), mask)
            draw.ellipse((56, 46, 214, 214), outline=(88, 101, 242, 255), width=6)
        except Exception:
            pass

        font_bold = font_title = font_sub = font_small = ImageFont.load_default()

        safe_guild = unicodedata.normalize('NFKC', member.guild.name)
        safe_name = unicodedata.normalize('NFKC', member.display_name)

        text_x = 360
        draw.text((text_x, 40), title, font=font_title, fill=(114, 137, 218, 255))
        draw.text((text_x, 70), safe_name, font=font_bold, fill=(255, 255, 255, 255))
        draw.line([(text_x, 135), (750, 135)], fill=(100, 100, 100, 80), width=2)
        draw.text((text_x, 150), f"Selamat datang di {safe_guild}!", font=font_sub, fill=(200, 200, 200, 255))
        draw.text((text_x, 185), "Semoga betah dan aktif terus ya!", font=font_sub, fill=(150, 255, 150, 255))

        badge_text = f"Member #{member.guild.member_count}"
        draw.rounded_rectangle([(630, 20), (760, 50)], radius=15, fill=(40, 44, 52, 255), outline=(88, 101, 242, 180), width=1)
        draw.text((650, 25), badge_text, font=font_small, fill=(200, 200, 200, 255))

        buffer = io.BytesIO()
        background.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer

    async def _create_goodbye_card(self, member: discord.abc.User, title: str, guild: Optional[discord.Guild] = None) -> io.BytesIO:
        target_guild = guild or getattr(member, "guild", None)
        guild_name = target_guild.name if target_guild else "Server"
        if generate_torn_farewell_card and target_guild:
            try:
                exp = 0
                level = 0
                balance = 0
                try:
                    lvl_path = "data/level_data.json"
                    bank_path = "data/bank_data.json"
                    if os.path.exists(lvl_path):
                        with open(lvl_path, 'r', encoding='utf-8') as f:
                            l_data = json.load(f)
                            u_lvl = l_data.get(str(target_guild.id), {}).get(str(member.id), {})
                            exp = u_lvl.get("exp", 0)
                            level = u_lvl.get("level", 0)
                    if os.path.exists(bank_path):
                        with open(bank_path, 'r', encoding='utf-8') as f:
                            b_data = json.load(f)
                            balance = b_data.get(str(member.id), {}).get("balance", 0)
                except Exception:
                    pass

                serial_id = get_or_create_member_serial_id(target_guild, member) if get_or_create_member_serial_id else target_guild.member_count
                card_buffer = await generate_torn_farewell_card(
                    bot=self.bot,
                    target=member,
                    guild=target_guild,
                    exp=exp,
                    level=level,
                    balance=balance,
                    rank_pos=serial_id,
                    custom_title=clean_display_text(f"KARTU RESMI ANGGOTA • {guild_name.upper()}")
                )
                if card_buffer:
                    return card_buffer
            except Exception as e:
                log.warning(f"[GOODBYE_CARD] generate_torn_farewell_card exception: {e}")

        width = 800
        height = 250
        background = Image.new('RGBA', (width, height), (26, 20, 20, 255))
        draw = ImageDraw.Draw(background)

        draw.ellipse((-150, -50, 320, 400), fill=(40, 25, 25, 255))
        draw.ellipse((-130, -30, 300, 380), outline=(242, 88, 88, 180), width=4)

        try:
            avatar_bytes = await member.display_avatar.replace(size=128, format="png").read()
            avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            avatar_img = avatar_img.resize((150, 150))
            mask = Image.new("L", (150, 150), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 150, 150), fill=255)

            grayscale = avatar_img.convert('L')
            grayscale_rgba = Image.new("RGBA", grayscale.size)
            grayscale_rgba.paste(grayscale, (0, 0), mask)

            background.paste(grayscale_rgba, (60, 50), mask)
            draw.ellipse((56, 46, 214, 214), outline=(242, 88, 88, 255), width=6)
        except Exception:
            pass

        try:
            url_bold = "https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-Bold.ttf"
            url_reg = "https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-Regular.ttf"
            async with aiohttp.ClientSession() as session:
                async with session.get(url_bold) as r1:
                    font_bold_bytes = await r1.read()
                    font_bold = ImageFont.truetype(io.BytesIO(font_bold_bytes), 42)
                    font_title = ImageFont.truetype(io.BytesIO(font_bold_bytes), 22)
                async with session.get(url_reg) as r2:
                    font_reg_bytes = await r2.read()
                    font_sub = ImageFont.truetype(io.BytesIO(font_reg_bytes), 20)
        except Exception:
            font_bold = ImageFont.load_default()
            font_title = ImageFont.load_default()
            font_sub = ImageFont.load_default()

        import unicodedata
        safe_guild = unicodedata.normalize('NFKC', guild_name)
        safe_name = unicodedata.normalize('NFKC', member.display_name)

        text_x = 360

        draw.text((text_x, 40), title, font=font_title, fill=(235, 100, 100, 255))
        draw.text((text_x, 70), safe_name, font=font_bold, fill=(255, 255, 255, 255))

        draw.line([(text_x, 135), (750, 135)], fill=(100, 100, 100, 80), width=2)

        draw.text((text_x, 150), f"Telah meninggalkan {safe_guild}...", font=font_sub, fill=(180, 180, 180, 255))
        draw.text((text_x, 185), "Yah, padahal lagi seru-serunya...", font=font_sub, fill=(255, 150, 150, 255))

        buffer = io.BytesIO()
        background.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer

    async def update_trap_display(self, current_channel_id: int = None):
        """Perbarui tampilan tombol Timeouts count pada seluruh pesan trap di server"""
        try:
            curr_count = self.settings.get("global_trap_count", 30)
            if not isinstance(curr_count, int):
                try:
                    curr_count = int(curr_count)
                except Exception:
                    curr_count = 30
            global_count = curr_count
            from cogs.v2_layout import build_v2_card, edit_v2_message, send_v2_message
            buttons = [
                {
                    "type": 2,
                    "style": 4,
                    "label": f"Timeouts count: {global_count}",
                    "custom_id": "disabled_trap_counter",
                    "disabled": True,
                    "emoji": {"name": "🔨"}
                }
            ]
            card = build_v2_card(
                title="🚨 PERINGATAN KERAS / WARNING 🚨",
                description="**JANGAN MENGIRIM PESAN DI CHANNEL INI**\n**DO NOT SEND MESSAGES IN THIS CHANNEL**\n\nChannel ini khusus untuk mendeteksi spam & phishing. Setiap pesan yang Anda kirim di sini akan mengakibatkan sanksi **Timeout Otomatis 28 Hari**.\n\n*This channel is strictly for spam & phishing detection, any messages sent here will result in an immediate 28-day timeout.*\n\nMohon patuhi peraturan server yang ada untuk menghindari sanksi dari sistem otomatis kami.",
                color=None,
                buttons=buttons
            )

            for g_id, g_settings in self.settings.items():
                if not isinstance(g_settings, dict): continue
                trigger_channels_g = g_settings.get("trigger_channels", [])
                for ch_id in trigger_channels_g:
                    trap_msg_id = g_settings.get(f"trap_msg_{ch_id}")
                    edited = False
                    if trap_msg_id:
                        try:
                            resp = await edit_v2_message(self.bot, int(ch_id), int(trap_msg_id), [card])
                            if resp and isinstance(resp, dict) and "id" in resp and "error_msg" not in resp:
                                edited = True
                        except Exception:
                            pass
                    if not edited:
                        try:
                            ch_obj = self.bot.get_channel(int(ch_id))
                            if not ch_obj:
                                try:
                                    ch_obj = await self.bot.fetch_channel(int(ch_id))
                                except Exception:
                                    ch_obj = None
                            if ch_obj and ch_obj.permissions_for(ch_obj.guild.me).send_messages:
                                msg_data = await send_v2_message(self.bot, int(ch_id), [card])
                                if msg_data and isinstance(msg_data, dict) and "id" in msg_data and "error_msg" not in msg_data:
                                    g_settings[f"trap_msg_{ch_id}"] = int(msg_data["id"])
                                    self.save_settings()
                        except Exception:
                            pass
        except Exception as e:
            print(f"Error in update_trap_display: {e}")

    async def increment_timeout_counter(self, current_channel_id: int = None, amount: int = 1, user_id: int = None, guild_id: int = None):
        """
        Menaikkan hitungan global timeout dan memperbarui tombol peringatan di seluruh trap channel.
        Dipicu otomatis oleh trigger trap channel, anti-spam, media spam, link phising, raid escalation, atau manual timeout.
        """
        try:
            if user_id and guild_id:
                if not hasattr(self, "_recent_auto_timeouts"):
                    self._recent_auto_timeouts = {}
                self._recent_auto_timeouts[(user_id, guild_id)] = time.time()
            curr_count = self.settings.get("global_trap_count", 30)
            if not isinstance(curr_count, int):
                try:
                    curr_count = int(curr_count)
                except Exception:
                    curr_count = 30
            global_count = curr_count + amount
            self.settings["global_trap_count"] = global_count
            self.save_settings()
            await self.update_trap_display(current_channel_id)
        except Exception as e:
            print(f"Error in increment_timeout_counter: {e}")

    @commands.command(name="addtrapcount", aliases=["addtimeoutcount"], help="Tambah hitungan timeout count secara manual pada kartu jebakan")
    @commands.has_permissions(administrator=True)
    async def add_trap_count(self, ctx: commands.Context, amount: int = 1):
        if amount <= 0:
            return await ctx.send("❌ Jumlah penambahan harus lebih besar dari 0.")
        await self.increment_timeout_counter(amount=amount)
        cur = self.settings.get("global_trap_count", 30)
        await ctx.send(f"✅ Hitungan timeout berhasil ditambahkan sebanyak **+{amount}**. Total saat ini: **{cur}**.")

    @commands.command(name="settrapcount", aliases=["settimeoutcount"], help="Atur angka timeout count kartu jebakan ke nilai tertentu")
    @commands.has_permissions(administrator=True)
    async def set_trap_count(self, ctx: commands.Context, new_count: int):
        if new_count < 0:
            return await ctx.send("❌ Angka hitungan timeout tidak boleh negatif.")
        self.settings["global_trap_count"] = new_count
        self.save_settings()
        await self.update_trap_display()
        await ctx.send(f"✅ Angka timeout count berhasil diatur menjadi **{new_count}**.")

    def get_guild_settings(self, guild_id: int):
        guild_id_str = str(guild_id)
        if guild_id_str not in self.settings:
            self.settings[guild_id_str] = {
                "auto_role_id": None,
                "welcome_channel_id": None,
                "welcome_message": "Selamat datang di **{guild_name}**, {user}! 🎉",
                "welcome_embed_title": "SELAMAT DATANG!",
                "welcome_sender_name": "Admin Server",
                "welcome_banner_url": None,
                "log_channel_id": None,
                "reaction_roles": {},
                "channel_rules": {},
                "boost_channel_id": None,
                "boost_message": "Terima kasih banyak, {user}, telah menjadi **Server Booster** kami di {guild_name}! Kami sangat menghargai dukunganmu! ❤️",
                "boost_embed_title": "TERIMA KASIH SERVER BOOSTER!",
                "boost_sender_name": "Tim Server",
                "boost_image_url": None,
                "mod_panel_message_id": None,
                "mod_panel_channel_id": None,
                "spam_whitelist_roles": [],
                "block_unknown_webhooks": True,
                "trusted_webhook_ids": [],
                "goodbye_message": "Selamat tinggal, **{user}**. Sampai jumpa lagi! 👋",
                "panel_role_stats": []

            }
            save_data(self.settings_file, self.settings)
        if "role_panels" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["role_panels"] = {}
        if "goodbye_message" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["goodbye_message"] = "Selamat tinggal, **{user}**. Sampai jumpa lagi! 👋"
        if "welcome_embed_title" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["welcome_embed_title"] = "SELAMAT DATANG!"
        if "welcome_sender_name" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["welcome_sender_name"] = "Admin Server"
        if "welcome_banner_url" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["welcome_banner_url"] = None
        if "channel_rules" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["channel_rules"] = {}
        if "boost_channel_id" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["boost_channel_id"] = None
        if "boost_message" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["boost_message"] = "Terima kasih banyak, {user}, telah menjadi **Server Booster** kami di {guild_name}! Kami sangat menghargai dukunganmu! ❤️"
        if "boost_embed_title" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["boost_embed_title"] = "TERIMA KASIH SERVER BOOSTER!"
        if "boost_sender_name" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["boost_sender_name"] = "Tim Server"
        if "boost_image_url" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["boost_image_url"] = None
        if "announcement_webhooks" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["announcement_webhooks"] = {}
        if "mod_panel_message_id" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["mod_panel_message_id"] = None
        if "mod_panel_channel_id" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["mod_panel_channel_id"] = None
        if "spam_whitelist_roles" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["spam_whitelist_roles"] = []
        if "panel_role_stats" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["panel_role_stats"] = []
        if "boost_enabled" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["boost_enabled"] = True
        if "ticket_category_id" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["ticket_category_id"] = None
        if "ticket_support_role_id" not in self.settings[guild_id_str]:
            self.settings[guild_id_str]["ticket_support_role_id"] = None

        self.save_settings()
        return self.settings[guild_id_str]

    def get_channel_rules(self, guild_id: int, channel_id: int) -> dict:
        guild_settings = self.get_guild_settings(guild_id)
        channel_id_str = str(channel_id)
        if channel_id_str not in guild_settings["channel_rules"]:
            guild_settings["channel_rules"][channel_id_str] = {
                "disallow_bots": False, "disallow_media": False, "disallow_prefix": False,
                "disallow_url": False, "auto_delete_seconds": 0
            }
            save_data(self.settings_file, self.settings)
        return guild_settings["channel_rules"][channel_id_str]

    async def _safe_delete_message(self, message: discord.Message, delay: int = 0):
        try:
            if delay > 0:
                await asyncio.sleep(delay)
            if not message.guild or not message.channel:
                return
            perms = message.channel.permissions_for(message.guild.me)
            if not perms.manage_messages and message.author.id != self.bot.user.id:
                log.warning(f"⚠️ [CHANNEL RULES] Tidak memiliki izin 'Manage Messages' di #{message.channel.name} ({message.channel.id}) untuk menghapus pesan.")
                return
            await message.delete()
        except discord.NotFound:
            pass
        except discord.Forbidden:
            log.warning(f"⚠️ [CHANNEL RULES] Izin ditolak (Forbidden) saat menghapus pesan di #{message.channel.name} ({message.channel.id})")
        except Exception as e:
            log.debug(f"[CHANNEL RULES] Gagal menghapus pesan {message.id}: {e}")

    def get_guild_filters(self, guild_id: int):
        guild_id_str = str(guild_id)
        if guild_id_str not in self.filters:
            self.filters[guild_id_str] = { "bad_words": [], "link_patterns": [] }
            save_data(self.filters_file, self.filters)
        return self.filters[guild_id_str]

    def load_data_from_mongo(self, collection, local_path):
        if collection is not None:
            try:
                doc = collection.find_one({"_id": local_path})
                if doc and "data" in doc:
                    return secret_store.open_settings(doc["data"])
            except Exception:
                pass
        return load_data(local_path)

    def save_settings(self):
        payload, _ = secret_store.seal_settings(self.settings)
        save_data(self.settings_file, payload)
        if self.settings_col is not None:
            try:
                self.settings_col.replace_one({"_id": self.settings_file}, {"_id": self.settings_file, "data": payload}, upsert=True)
            except Exception:
                pass

    def get_known_webhook_ids(self, guild_id):
        settings = self.get_guild_settings(guild_id)
        known = set()
        for url in (settings.get("announcement_webhooks") or {}).values():
            webhook_id = webhook_id_from_url(url)
            if webhook_id:
                known.add(webhook_id)
        for trusted in settings.get("trusted_webhook_ids") or []:
            trusted_id = str(trusted).strip()
            if trusted_id:
                known.add(trusted_id)
        known |= self.get_infra_webhook_ids()
        known |= env_webhook_ids()
        return known

    def get_infra_webhook_ids(self):
        services = (self.infra_webhooks or {}).get("services") or {}
        return {str(item.get("webhook_id")) for item in services.values() if item.get("webhook_id")}

    def get_announcement_webhook_ids(self, guild_id):
        hooks = self.get_guild_settings(guild_id).get("announcement_webhooks") or {}
        ids = set()
        for url in hooks.values():
            webhook_id = webhook_id_from_url(url)
            if webhook_id:
                ids.add(webhook_id)
        return ids

    def is_bot_owned_webhook(self, guild_id, webhook_id):
        webhook_id = str(webhook_id)
        return webhook_id in self.get_infra_webhook_ids() or webhook_id in self.get_announcement_webhook_ids(guild_id)

    async def ensure_infra_webhooks(self):
        config = load_infra_config(self.settings_col)
        channel_id = config.get("channel_id")
        if not channel_id:
            log.warning("Infrastruktur webhook belum diatur. Jalankan !setlogwebhook #channel")
            self.infra_webhooks = config
            return
        channel = self.bot.get_channel(int(channel_id))
        if channel is None:
            log.warning("Channel infrastruktur webhook tidak ditemukan: %s", channel_id)
            self.infra_webhooks = config
            return
        labels = {"log": "Log", "join": "Join", "backup": "Backup", "action_log": "Action Log"}
        bot_name = self.bot.user.display_name if self.bot.user else "Bot"
        bot_id = self.bot.user.id if self.bot.user else None
        services = config.setdefault("services", {})
        changed = False
        try:
            existing_hooks = await channel.webhooks()
        except Exception:
            existing_hooks = []
        for service in INFRA_SERVICES:
            entry = services.get(service) or {}
            label = labels.get(service, service)
            webhook = None
            if entry.get("url"):
                try:
                    webhook = discord.Webhook.from_url(entry["url"], client=self.bot)
                    await webhook.fetch()
                except Exception:
                    webhook = None
            if webhook is None:
                candidate = match_infra_candidate(existing_hooks, bot_id, bot_name, label)
                if candidate is not None:
                    try:
                        await candidate.fetch()
                        webhook = candidate
                        changed = True
                        log.info("Webhook infrastruktur diadopsi: %s", service)
                    except Exception:
                        webhook = None
            if webhook is None:
                try:
                    webhook = await channel.create_webhook(name=f"{bot_name} {label}", reason="Webhook infrastruktur bot")
                except Exception as error:
                    log.error("Gagal membuat webhook infrastruktur %s: %s", service, error)
                    continue
                changed = True
                log.info("Webhook infrastruktur dibuat: %s", service)
            elif webhook.channel_id and int(webhook.channel_id) != int(channel.id):
                try:
                    await webhook.delete(reason="Infrastruktur dipindahkan ke channel lain")
                except Exception:
                    pass
                try:
                    webhook = await channel.create_webhook(name=f"{bot_name} {label}", reason="Webhook infrastruktur bot")
                except Exception as error:
                    log.error("Gagal memindahkan webhook infrastruktur %s: %s", service, error)
                    continue
                changed = True
            services[service] = {"url": webhook.url, "webhook_id": str(webhook.id), "channel_id": int(channel.id)}
        if changed:
            config["services"] = services
            save_infra_config(config, self.settings_col)
        self.infra_webhooks = config
        log.info("Infrastruktur webhook siap: %s", ", ".join(sorted(services)))

    async def handle_webhook_message(self, message):
        webhook_id = str(message.webhook_id or "")
        if not webhook_id:
            return False
        guild_id = message.guild.id
        if not self.is_unknown_webhook_blocked(guild_id):
            return False
        webhook = None
        try:
            webhook = await self.bot.fetch_webhook(int(webhook_id))
        except discord.NotFound:
            return False
        except Exception:
            webhook = None
        kind = self.classify_webhook(guild_id, webhook_id, webhook)
        if kind == "trusted":
            return False
        if kind == "bot":
            if webhook_registry.is_bot_message(webhook_id, message.id):
                return False
            await self._revoke_webhook(message, "Kredensial webhook bot dipakai pihak lain", webhook=webhook, recreate=True)
            return True
        await self._revoke_webhook(message, "Webhook tidak terdaftar di bot", webhook=webhook)
        return True

    def classify_webhook(self, guild_id, webhook_id, webhook=None):
        webhook_id = str(webhook_id)
        if webhook is not None and webhook.user is not None and self.bot.user is not None:
            if webhook.user.id == self.bot.user.id:
                return "bot"
        if webhook_id in self.get_infra_webhook_ids():
            return "bot"
        if webhook_id in self.get_announcement_webhook_ids(guild_id):
            return "bot"
        settings = self.get_guild_settings(guild_id)
        trusted = {str(item).strip() for item in (settings.get("trusted_webhook_ids") or [])}
        if webhook_id in trusted:
            return "trusted"
        if webhook_id in env_webhook_ids():
            return "trusted"
        return "unknown"

    async def _revoke_webhook(self, message, reason, webhook=None, recreate=False):
        webhook_id = str(message.webhook_id)
        if webhook is None:
            try:
                webhook = await self.bot.fetch_webhook(int(webhook_id))
            except discord.NotFound:
                return False
            except Exception:
                webhook = None
        if webhook is not None:
            if webhook.guild_id and int(webhook.guild_id) != int(message.guild.id):
                log.warning("Guard batal hapus %s: guild webhook berbeda", webhook_id)
                return False
            if webhook.channel_id and int(webhook.channel_id) != int(message.channel.id):
                log.warning("Guard batal hapus %s: channel webhook berbeda", webhook_id)
                return False
        try:
            await message.delete()
        except Exception:
            pass
        revoked = False
        if webhook is not None:
            try:
                await webhook.delete(reason=reason)
                revoked = True
            except Exception:
                pass
        await self.send_spam_log_v2(
            message.guild, message.author, message.channel.mention,
            "🚨 Webhook Dicabut Guard",
            f"{reason}. Status webhook: {'dicabut' if revoked else 'gagal dicabut, cek izin Manage Webhooks'}.",
            str(message.id),
            message_content=(message.content or "")[:300],
            media_url=message.attachments[0].url if message.attachments else None,
            is_webhook=True
        )
        if revoked and recreate:
            self.infra_webhooks = load_infra_config(self.settings_col)
            await self.ensure_infra_webhooks()
        return True

    @commands.Cog.listener()
    async def on_ready(self):
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return
        if self._infra_ready:
            return
        try:
            await self.ensure_infra_webhooks()
        except Exception:
            log.exception("Gagal menyiapkan webhook infrastruktur")
        self._infra_ready = True

    def webhook_registry_ready(self, guild_id):
        hooks = self.get_guild_settings(guild_id).get("announcement_webhooks") or {}
        return not any(secret_store.is_encrypted(value) for value in hooks.values() if isinstance(value, str))

    def is_unknown_webhook_blocked(self, guild_id):
        settings = self.get_guild_settings(guild_id)
        if not settings.get("block_unknown_webhooks", True):
            return False
        return self.webhook_registry_ready(guild_id)

    def save_filters(self):
        save_data(self.filters_file, self.filters)
        if self.filters_col is not None:
            try:
                self.filters_col.replace_one({"_id": self.filters_file}, {"_id": self.filters_file, "data": self.filters}, upsert=True)
            except Exception:
                pass

    def save_warnings(self):
        save_data(self.warnings_file, self.warnings)
        if self.warnings_col is not None:
            try:
                self.warnings_col.replace_one({"_id": self.warnings_file}, {"_id": self.warnings_file, "data": self.warnings}, upsert=True)
            except Exception:
                pass

    def save_status(self):
        save_data(self.status_file, self.status)
        if self.status_col is not None:
            try:
                self.status_col.replace_one({"_id": self.status_file}, {"_id": self.status_file, "data": self.status}, upsert=True)
            except Exception:
                pass

    async def check_and_escalate_warnings(self, guild, member, moderator):
        guild_id_str = str(guild.id)
        member_id_str = str(member.id)
        user_warnings = self.warnings.get(guild_id_str, {}).get(member_id_str, [])
        warn_count = len(user_warnings)

        escalation_applied = None
        duration = None

        if warn_count == 3:
            duration = timedelta(hours=1)
            escalation_applied = "Auto-Timeout (1 Hour) due to 3 warnings"
        elif warn_count >= 5:
            duration = timedelta(days=1)
            escalation_applied = "Auto-Timeout (1 Day) due to 5+ warnings"

        if duration:
            try:
                await member.timeout(duration, reason=escalation_applied)
                await self.increment_timeout_counter()
                log_embed = self._create_embed(
                    title="🚨 Auto Escalation Triggered",
                    description=f"{member.mention} has been auto-timed out because they have reached **{warn_count} warnings**.",
                    color=self.color_error
                )
                log_embed.add_field(name="Member", value=f"{member} ({member.id})", inline=True)
                log_embed.add_field(name="Action", value=escalation_applied, inline=True)

                log_channel_id = self.get_guild_settings(guild.id).get("log_channel_id")
                if log_channel_id:
                    log_channel = self.bot.get_channel(log_channel_id)
                    if log_channel:
                        await log_channel.send(embed=log_embed)
                return escalation_applied
            except Exception:
                pass
        return None

    def _create_embed(self, title: str = "", description: str = "", color: int = 0, author_name: str = "", author_icon_url: str = ""):
        embed = discord.Embed(title=title, description=description, color=color, timestamp=datetime.now(WIB))
        if author_name: embed.set_author(name=author_name, icon_url=author_icon_url)
        bot_icon_url = self.bot.user.display_avatar.url if self.bot.user.display_avatar else None
        embed.set_footer(text=f"Dijalankan oleh {self.bot.user.name}", icon_url=bot_icon_url)
        return embed

    async def log_action(self, guild: discord.Guild, title: str, fields: dict, color: int):
        if not (log_channel_id := self.get_guild_settings(guild.id).get("log_channel_id")):
            return
        if (log_channel := guild.get_channel(log_channel_id)) and log_channel.permissions_for(guild.me).send_messages:
            embed = self._create_embed(title=title, color=color, timestamp=datetime.now(WIB))
            for name, value in fields.items():
                embed.add_field(name=name, value=value, inline=False)
            try:
                await log_channel.send(embed=embed)
            except discord.Forbidden:
                pass
        else:
            pass

    async def send_spam_log_v2(
        self,
        guild: discord.Guild,
        member,
        trigger_channels: str,
        reason: str,
        detailed_reason: str,
        message_id: str,
        message_content: str = None,
        media_url: str = None,
        is_webhook: bool = False,
        media_bytes: bytes = None,
        media_filename: str = None
    ):
        spam_log_channel_id = self.get_guild_settings(guild.id).get("spam_log_channel_id")
        if not spam_log_channel_id: return
        log_channel = guild.get_channel(spam_log_channel_id)
        if not log_channel or not log_channel.permissions_for(guild.me).send_messages: return

        from cogs.v2_layout import build_v2_card, send_v2_message
        import time
        import io

        actor_str = f"🚨 Compromised Webhook: `{getattr(member, 'name', 'Webhook')}` (ID: `{getattr(member, 'id', 'Unknown')}`)" if is_webhook else f"{getattr(member, 'mention', str(member))} (`{getattr(member, 'id', 'Unknown')}`)"

        v2_fields = [
            {"name": "👤 Pelaku / Sumber", "value": actor_str},
            {"name": "📝 Reason", "value": reason},
            {"name": "🔍 Detailed Reason", "value": detailed_reason},
            {"name": "📍 Channel", "value": trigger_channels},
            {"name": "🆔 Message ID", "value": f"`{message_id}`"},
            {"name": "⏰ Waktu Kejadian", "value": f"<t:{int(time.time())}:F>"}
        ]

        if message_content and message_content.strip():
            v2_fields.append({"name": "💬 Isi Pesan Pelanggar", "value": f"```{message_content[:900]}```"})
        elif media_bytes or media_url:
            v2_fields.append({"name": "💬 Isi Pesan Pelanggar", "value": "*[Pesan hanya berupa lampiran media/gambar tanpa teks]*"})

        att_name = media_filename or "evidence.png"
        evidence_file = None
        if media_bytes:
            evidence_file = discord.File(fp=io.BytesIO(media_bytes), filename=att_name)
            v2_fields.append({"name": "🖼️ Bukti Media", "value": f"*(File bukti tersimpan permanen di channel ini: `{att_name}`)*"})
        elif media_url:
            v2_fields.append({"name": "🖼️ Bukti Media / Foto", "value": f"[Klik untuk Buka Gambar]({media_url})"})

        card = build_v2_card(
            title="⚠️ SISTEM PERTAHANAN & KEAMANAN ⚠️",
            description="Tindakan keamanan otomatis telah diambil oleh sistem pertahanan server.",
            fields=v2_fields,
            color=0xFF0000,
            footer=f"Sistem Keamanan Otomatis • {guild.name}",
            attachment_filename=att_name if media_bytes else None,
            media_url=media_url if not media_bytes else None
        )

        sent = False
        try:
            files_to_send = [evidence_file] if evidence_file else None
            resp = await send_v2_message(self.bot, log_channel.id, [card], files=files_to_send)
            if resp and (not isinstance(resp, dict) or "error_msg" not in resp):
                sent = True
        except Exception:
            pass

        if not sent:
            embed = discord.Embed(
                title="⚠️ SISTEM PERTAHANAN & KEAMANAN ⚠️",
                description="Tindakan keamanan otomatis telah diambil oleh sistem pertahanan server.",
                color=0xFF0000,
                timestamp=datetime.now(timezone.utc)
            )
            for f in v2_fields:
                embed.add_field(name=f["name"], value=f["value"], inline=False)
            if media_bytes:
                embed.set_image(url=f"attachment://{att_name}")
            elif media_url:
                embed.set_image(url=media_url)
            embed.set_footer(text=f"Sistem Keamanan Otomatis • {guild.name}")
            try:
                if media_bytes:
                    f_obj = discord.File(fp=io.BytesIO(media_bytes), filename=att_name)
                    await log_channel.send(embed=embed, file=f_obj)
                else:
                    await log_channel.send(embed=embed)
            except Exception:
                pass

    async def get_or_create_announcement_webhook(self, channel: discord.TextChannel, custom_name: str):
        guild_settings = self.get_guild_settings(channel.guild.id)
        webhook_url = guild_settings.get("announcement_webhooks", {}).get(str(channel.id))

        if webhook_url and secret_store.is_encrypted(webhook_url):
            log.warning("Webhook channel %s masih terenkripsi dan tidak bisa dibuka; membuat webhook baru", channel.id)
            webhook_url = None

        if webhook_url:
            try:
                webhook = discord.Webhook.from_url(webhook_url, client=self.bot)
                await webhook.fetch()
                return webhook
            except (discord.NotFound, aiohttp.ClientError):
                pass

        try:
            webhook_name = f"{custom_name}" if custom_name else f"Pengumuman Server"
            avatar_url = channel.guild.icon.url if channel.guild.icon else None

            existing_webhooks = await channel.webhooks()
            for wh in existing_webhooks:
                if wh.user.id == self.bot.user.id:
                    webhook = wh
                    break
            else:
                webhook = await channel.create_webhook(name=webhook_name, avatar=await channel.guild.icon.read() if channel.guild.icon else None, reason="For automatic announcements.")

            guild_settings["announcement_webhooks"][str(channel.id)] = webhook.url
            self.save_settings()
            return webhook
        except discord.Forbidden:
            raise

    def detect_suspicious_links(self, content: str) -> bool:
        clean_text = re.sub(r'[\u200B-\u200D\uFEFF\u00AD]', '', content)
        try:
            normalized_text = unicodedata.normalize('NFKD', clean_text).encode('ascii', 'ignore').decode('utf-8')
        except Exception:
            normalized_text = clean_text

        content_lower = normalized_text.lower()

        trusted_domains = [
            r'^(?:https?:\/\/)?(?:www\.)?(?:discord\.com|discord\.gg|discord\.gift|discordapp\.com)(?:\/|$)',
            r'^(?:https?:\/\/)?(?:www\.)?(?:steamcommunity\.com|steampowered\.com)(?:\/|$)',
            r'^(?:https?:\/\/)?(?:www\.)?(?:youtube\.com|youtu\.be|instagram\.com|tiktok\.com|spotify\.com)(?:\/|$)'
        ]

        urls = self.url_regex.findall(normalized_text)
        for url in urls:
            u_clean = url.lower()
            if any(re.search(td, u_clean) for td in trusted_domains):
                continue
            typosquat_patterns = [
                r'(?:dlscord|discrod|disc0rd|disocrd|discord-nitro|nitro-gift|free-nitro|discordgift|discord-airdrop)',
                r'(?:steam-community|steamcommunlty|steamcomminuty|steamcommunty|steamcommuniti|steamgift|steam-trade)',
                r'(?:claim-nitro|gift-nitro|free-gift|claim-reward)'
            ]
            if any(re.search(pat, u_clean) for pat in typosquat_patterns):
                return True

        suspicious_general = [
            r'dlscord\.[\w.]+', r'discrod\.[\w.]+', r'disc0rd\.[\w.]+',
            r'steamcommunlty\.[\w.]+', r'steamcomminuty\.[\w.]+',
            r'free-nitro', r'discord-nitro', r'steam-community'
        ]
        for pattern in suspicious_general:
            if re.search(pattern, content_lower):
                return True

        return False

    def is_allowed_file_type(self, filename: str) -> bool:
        allowed_extensions = {
            '.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp',
            '.pdf', '.txt', '.doc', '.docx', '.xls', '.xlsx',
            '.zip', '.rar', '.7z',
            '.mp3', '.wav', '.ogg',
            '.mp4', '.mov', '.avi'
        }

        file_ext = os.path.splitext(filename.lower())[1]
        return file_ext in allowed_extensions

    @tasks.loop(minutes=5)
    async def cleanup_spam_history(self):
        current_time = time.time()

        for user_id in list(self.cross_channel_spam_history.keys()):
            self.cross_channel_spam_history[user_id] = [
                entry for entry in self.cross_channel_spam_history[user_id]
                if current_time - entry['timestamp'] <= 300
            ]

            if not self.cross_channel_spam_history[user_id]:
                del self.cross_channel_spam_history[user_id]

    def _build_role_panel_render(self, guild: discord.Guild, panel_data: dict, message_id_str: str):
        title = panel_data.get("title", "🎭 AMBIL ROLE MANDIRI")
        desc = panel_data.get("description", "Pilih role yang kamu inginkan untuk membuka akses channel dan notifikasi:")
        rule_type = panel_data.get("rule_type", "free")
        roles = panel_data.get("roles") or panel_data.get("roles_data") or {}
        mode = panel_data.get("mode", "select")
        placeholder = panel_data.get("placeholder", "✨ Pilih role yang ingin kamu ambil")

        role_lines = []
        for r_id_str, r_info in roles.items():
            emoji_str = f"{r_info.get('emoji')} " if r_info.get("emoji") else ""
            desc_str = f" — *{r_info.get('description')}*" if r_info.get("description") else ""
            role_lines.append(f"> • {emoji_str}<@&{r_id_str}>{desc_str}")

        role_list_text = "\n".join(role_lines) if role_lines else "> *(Belum ada role yang ditambahkan)*"

        body_text = f"{desc}\n\n**Pilihan Role Tersedia:**\n{role_list_text}"

        card = build_v2_card(
            title=title,
            description=body_text,
            color=None,
            footer=None
        )

        embed = discord.Embed(
            title=title,
            description=body_text
        )

        view = DynamicRoleView(mode, roles, message_id_str, placeholder, rule_type)
        return card, embed, view

    async def _sync_role_panel_message(self, guild: discord.Guild, panel_data: dict, message_id_str: str) -> bool:
        channel_id = panel_data.get("channel_id")
        channel = guild.get_channel(channel_id) if channel_id else None
        if not channel and channel_id:
            try:
                channel = await guild.fetch_channel(channel_id)
            except Exception:
                channel = None
        if not channel:
            return False
        card, embed, view = self._build_role_panel_render(guild, panel_data, message_id_str)
        components = [card, *view.to_components()]
        edit_resp = None
        try:
            edit_resp = await edit_v2_message(self.bot, channel.id, int(message_id_str), components)
        except Exception:
            edit_resp = None
        if not edit_resp:
            try:
                msg = await channel.fetch_message(int(message_id_str))
                await msg.edit(embed=embed, view=view)
            except Exception:
                pass
        register_view(self.bot, view, message_id=int(message_id_str))
        return True

    def _build_role_panel_embeds_and_view(
        self,
        guild: discord.Guild,
        panel_data: dict,
        message_id: str
    ) -> tuple[list[discord.Embed], DynamicRoleView]:
        _, embed, view = self._build_role_panel_render(guild, panel_data, message_id)
        return [embed], view

    send_security_log = send_spam_log_v2
