from .common import *
from .common import _memory_cache
from .views import *


class ProgressionCoreMixin:
    def _is_active_leader(self) -> bool:
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return False
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return False
        return True

    def __init__(self, bot):
        self.bot = bot
        self.giveaways = {}
        self._voice_panel_locks = {}
        self._voice_active_sessions = {}
        self._channel_voice_sessions = {}
        self.voice_task = self.create_voice_task()
        self.last_reset = datetime.utcnow()
        self._dirty_level = False
        self._dirty_bank = False
        self._dirty_config = False
        self.load_data_from_mongo()
        self.daily_quest_task.start()
        self.voice_task.start()
        self.flush_buffer_task.start()
        self.shop_data = load_json(SHOP_FILE)
        self.collage_url = load_json(COLLAGE_FILE).get("collage_url")

    def load_data_from_mongo(self):
        """Memuat data konfigurasi panel voice, rekor voice, level, dan bank dari MongoDB ke cache/file lokal saat startup."""
        mongo_client = getattr(self.bot, 'mongo_client', None)
        if not mongo_client:
            return
        try:
            db = mongo_client.get_database("rtmbot")
            cfg_doc = db["config_data"].find_one({"_id": "global_configs"})
            if cfg_doc and "data" in cfg_doc and isinstance(cfg_doc["data"], dict):
                local_configs = load_json(CONFIG_FILE)
                if not isinstance(local_configs, dict):
                    logging.warning("Ignoring malformed local config data during Mongo restore")
                    local_configs = {}
                for g_id, g_cfg in cfg_doc["data"].items():
                    if not str(g_id).isdigit():
                        continue
                    if not isinstance(g_cfg, dict):
                        logging.warning("Skipping malformed Mongo config for guild %s", g_id)
                        continue
                    if g_id not in local_configs:
                        local_configs[g_id] = g_cfg
                    elif not isinstance(local_configs[g_id], dict):
                        logging.warning("Replacing malformed local config for guild %s", g_id)
                        local_configs[g_id] = g_cfg
                    else:
                        for k, v in g_cfg.items():
                            if k in ("voice_panel_channel_id", "voice_panel_message_id", "voice_records") and v:
                                local_configs[g_id][k] = v
                            elif k not in local_configs[g_id]:
                                local_configs[g_id][k] = v
                save_json(CONFIG_FILE, local_configs)

            all_cfg = load_json(CONFIG_FILE)
            if not isinstance(all_cfg, dict):
                logging.warning("Ignoring malformed config data while restoring active voice sessions")
                all_cfg = {}
            for g_id, g_cfg in all_cfg.items():
                if not str(g_id).isdigit():
                    continue
                if not isinstance(g_cfg, dict):
                    logging.warning("Skipping malformed local config for guild %s", g_id)
                    continue
                voice_records = g_cfg.get("voice_records")
                if not isinstance(voice_records, dict):
                    continue
                longest = voice_records.get("longest_session", {})
                if not isinstance(longest, dict):
                    continue
                if longest.get("is_active_now", False) and longest.get("channel_id"):
                    self._channel_voice_sessions[(g_id, longest["channel_id"])] = longest.get("duration_seconds", 0)

            lvl_doc = db["level_data"].find_one({"_id": "global_levels"})
            if lvl_doc and "data" in lvl_doc and isinstance(lvl_doc["data"], dict):
                mongo_levels = lvl_doc["data"]
                local_levels = load_json(LEVEL_FILE)
                if not isinstance(local_levels, dict):
                    logging.warning("Ignoring malformed local level data during Mongo restore")
                    local_levels = {}
                for g_id, g_users in mongo_levels.items():
                    if not isinstance(g_users, dict):
                        logging.warning("Skipping malformed Mongo level data for guild %s", g_id)
                        continue
                    if g_id not in local_levels:
                        local_levels[g_id] = {}
                    elif not isinstance(local_levels[g_id], dict):
                        logging.warning("Replacing malformed local level data for guild %s", g_id)
                        local_levels[g_id] = {}
                    for u_id, u_data in g_users.items():
                        if not isinstance(u_data, dict):
                            logging.warning("Skipping malformed Mongo level data for guild %s user %s", g_id, u_id)
                            continue
                        curr = local_levels[g_id].get(u_id)
                        if not isinstance(curr, dict):
                            if curr is not None:
                                logging.warning("Replacing malformed local level data for guild %s user %s", g_id, u_id)
                            local_levels[g_id][u_id] = u_data
                            continue
                        for field in ("voice_time", "weekly_voice_time", "longest_single_session", "exp", "level"):
                            if u_data.get(field, 0) > curr.get(field, 0):
                                curr[field] = u_data[field]
                save_json(LEVEL_FILE, local_levels)

            bank_doc = db["bank_data"].find_one({"_id": "global_banks"})
            if bank_doc and "data" in bank_doc and isinstance(bank_doc["data"], dict):
                mongo_banks = bank_doc["data"]
                local_banks = load_json(BANK_FILE)
                if not isinstance(local_banks, dict):
                    logging.warning("Ignoring malformed local bank data during Mongo restore")
                    local_banks = {}
                for u_id, u_bank in mongo_banks.items():
                    if not isinstance(u_bank, dict):
                        logging.warning("Skipping malformed Mongo bank data for user %s", u_id)
                        continue
                    if u_id not in local_banks:
                        local_banks[u_id] = u_bank
                    else:
                        if not isinstance(local_banks[u_id], dict):
                            logging.warning("Replacing malformed local bank data for user %s", u_id)
                            local_banks[u_id] = u_bank
                            continue
                        if u_bank.get("balance", 0) > local_banks[u_id].get("balance", 0):
                            local_banks[u_id]["balance"] = u_bank["balance"]
                save_json(BANK_FILE, local_banks)

            for col_name, doc_id, file_path in (
                ("shop_items", "global_shop_items", SHOP_FILE),
                ("shop_status", "global_shop_status", SHOP_STATUS_FILE),
                ("shop_collage", "global_shop_collage", COLLAGE_FILE),
                ("inventories", "global_inventories", INVENTORY_FILE),
            ):
                s_doc = db[col_name].find_one({"_id": doc_id})
                if s_doc and isinstance(s_doc.get("data"), dict):
                    save_json(file_path, s_doc["data"])
        except Exception as e:
            logging.error(f"[PROGRESSION MONGO RESTORE ERROR] {e}")

    def save_config_data(self, all_configs):
        """Menyimpan konfigurasi bot (termasuk panel voice) ke lokal JSON dan menyinkronkannya ke MongoDB."""
        save_json(CONFIG_FILE, all_configs)
        self._dirty_config = True
        mongo_client = getattr(self.bot, 'mongo_client', None)
        if mongo_client:
            try:
                def _sync_cfg():
                    mongo_client.get_database("rtmbot")["config_data"].replace_one(
                        {"_id": "global_configs"},
                        {"_id": "global_configs", "data": all_configs, "updated_at": time.time()},
                        upsert=True
                    )
                threading.Thread(target=_sync_cfg, daemon=True).start()
            except Exception:
                pass

    def save_level_data(self, all_level_data):
        """Menyimpan level data & voice time ke lokal JSON dan menyinkronkannya ke MongoDB secara instan."""
        save_json(LEVEL_FILE, all_level_data)
        self._dirty_level = True
        mongo_client = getattr(self.bot, 'mongo_client', None)
        if mongo_client:
            try:
                def _sync_lvl():
                    mongo_client.get_database("rtmbot")["level_data"].replace_one(
                        {"_id": "global_levels"},
                        {"_id": "global_levels", "data": all_level_data, "updated_at": time.time()},
                        upsert=True
                    )
                threading.Thread(target=_sync_lvl, daemon=True).start()
            except Exception:
                pass

    def cog_unload(self):
        self.daily_quest_task.cancel()
        self.voice_task.cancel()
        self.flush_buffer_task.cancel()
        if getattr(self, '_dirty_level', False):
            level_data = _memory_cache.get(LEVEL_FILE)
            if level_data:
                save_json(LEVEL_FILE, level_data)
        if getattr(self, '_dirty_bank', False):
            bank_data = _memory_cache.get(BANK_FILE)
            if bank_data:
                save_json(BANK_FILE, bank_data)
        if getattr(self, '_dirty_config', False):
            config_data = _memory_cache.get(CONFIG_FILE)
            if config_data:
                save_json(CONFIG_FILE, config_data)

    @tasks.loop(seconds=30)
    async def flush_buffer_task(self):
        if not self._is_active_leader():
            return
        mongo_client = getattr(self.bot, 'mongo_client', None)
        if getattr(self, '_dirty_level', False):
            level_data = _memory_cache.get(LEVEL_FILE)
            if level_data:
                save_json(LEVEL_FILE, level_data)
                if mongo_client:
                    try:
                        def _sync_level():
                            mongo_client.get_database("rtmbot")["level_data"].replace_one(
                                {"_id": "global_levels"},
                                {"_id": "global_levels", "data": level_data, "updated_at": time.time()},
                                upsert=True
                            )
                        await asyncio.to_thread(_sync_level)
                    except Exception:
                        pass
            self._dirty_level = False
        if getattr(self, '_dirty_bank', False):
            bank_data = _memory_cache.get(BANK_FILE)
            if bank_data:
                save_json(BANK_FILE, bank_data)
                if mongo_client:
                    try:
                        def _sync_bank():
                            mongo_client.get_database("rtmbot")["bank_data"].replace_one(
                                {"_id": "global_banks"},
                                {"_id": "global_banks", "data": bank_data, "updated_at": time.time()},
                                upsert=True
                            )
                        await asyncio.to_thread(_sync_bank)
                    except Exception:
                        pass
            self._dirty_bank = False
        if getattr(self, '_dirty_config', False):
            config_data = _memory_cache.get(CONFIG_FILE)
            if config_data:
                save_json(CONFIG_FILE, config_data)
                if mongo_client:
                    try:
                        def _sync_config():
                            mongo_client.get_database("rtmbot")["config_data"].replace_one(
                                {"_id": "global_configs"},
                                {"_id": "global_configs", "data": config_data, "updated_at": time.time()},
                                upsert=True
                            )
                        await asyncio.to_thread(_sync_config)
                    except Exception:
                        pass
            self._dirty_config = False

    def add_user_rewards(self, guild_id: int, user_id: int, exp_amount: int = 0, rswn_amount: int = 0):
        guild_id_str = str(guild_id)
        user_id_str = str(user_id)

        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.setdefault(guild_id_str, {})
        user_data = data.setdefault(user_id_str, {"exp": 0, "weekly_exp": 0, "level": 0, "badges": [], "last_active": None, "booster": {}, "msg_count": 0, "last_msg_time": None, "last_daily": None})
        if exp_amount > 0:
            user_data["exp"] = user_data.get("exp", 0) + exp_amount
            user_data["weekly_exp"] = user_data.get("weekly_exp", 0) + exp_amount
        save_json(LEVEL_FILE, all_level_data)
        self._dirty_level = True

        if rswn_amount > 0:
            bank_data = load_json(BANK_FILE)
            user_bank = bank_data.setdefault(user_id_str, {"balance": 0, "debt": 0})
            user_bank["balance"] = user_bank.get("balance", 0) + rswn_amount
            save_json(BANK_FILE, bank_data)
            self._dirty_bank = True

    def get_anomaly_multiplier(self):
        try:
            dunia_cog = self.bot.get_cog('DuniaHidup')
            if dunia_cog and hasattr(dunia_cog, 'active_anomaly') and isinstance(dunia_cog.active_anomaly, dict):
                if dunia_cog.active_anomaly.get('type') == 'exp_boost':
                    return dunia_cog.active_anomaly.get('effect', {}).get('multiplier', 1)
        except Exception:
            pass
        return 1

    async def create_rank_image(self, target, level, exp, balance, guild, rank_pos=None, badges=None, custom_title=None):
        if generate_official_member_card:
            all_lvl = load_json(LEVEL_FILE)
            g_data = all_lvl.get(str(guild.id), {}) if guild else {}
            lvl_data = g_data.get(str(target.id), {}) if target else {}
            display_badges = None
            if isinstance(lvl_data, dict):
                if custom_title is None:
                    custom_title = lvl_data.get("custom_title")
                if evaluate_user_badges and select_display_badges:
                    before_u = list(lvl_data.get("unlocked_badges") or [])
                    sync_user_badges_in_memory(target, guild, lvl_data, balance=balance, guild_data=g_data)
                    if lvl_data.get("unlocked_badges") != before_u and guild:
                        save_json(LEVEL_FILE, all_lvl)
                        self._dirty_level = True
                    display_badges = select_display_badges(lvl_data, max_badges=6)
            card_buffer = await generate_official_member_card(
                bot=self.bot,
                target=target,
                guild=guild,
                exp=exp,
                level=level,
                balance=balance,
                rank_pos=rank_pos,
                custom_title=custom_title,
                badges_data=display_badges,
            )
            return discord.File(card_buffer, filename=f"license_{target.name}.png")

        buffer = BytesIO()
        img = Image.new("RGBA", (800, 300), (30, 30, 35, 255))
        draw = ImageDraw.Draw(img)
        draw.text((50, 50), f"{target.display_name} - Level {level} - Rank #{rank_pos}", fill=(255, 255, 255, 255))
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return discord.File(buffer, filename=f"rank_{target.name}.png")

    def create_voice_task(self):
        @tasks.loop(minutes=1)
        async def voice_task():
            try:
                if not self._is_active_leader():
                    return
                now = datetime.utcnow()
                anomaly_multiplier = self.get_anomaly_multiplier()

                for guild in self.bot.guilds:
                    guild_id = str(guild.id)
                    all_level_data = load_json(LEVEL_FILE)
                    data = all_level_data.setdefault(guild_id, {})
                    bank_data = load_json(BANK_FILE)

                    all_configs = load_json(CONFIG_FILE)
                    guild_config = all_configs.setdefault(guild_id, {})
                    base_exp_vc = guild_config.get("exp_per_vc_min", 5)
                    base_rswn_vc = guild_config.get("rswn_per_vc_min", 10)
                    exp_per_level = guild_config.get("exp_per_level", 3500)
                    max_level = guild_config.get("max_level", 0)

                    records = guild_config.setdefault("voice_records", {})
                    longest = records.setdefault("longest_session", {
                        "channel_id": None,
                        "channel_name": None,
                        "duration_seconds": 0,
                        "is_active_now": False
                    })
                    cfg_dirty = False

                    for vc in guild.voice_channels:
                        if guild.afk_channel and vc.id == guild.afk_channel.id:
                            continue

                        active_vc_members = [m for m in vc.members if not m.bot]
                        ch_key = (guild_id, vc.id)

                        if active_vc_members:
                            current_sess = self._channel_voice_sessions.get(ch_key, 0) + 60
                            self._channel_voice_sessions[ch_key] = current_sess

                            if current_sess >= longest.get("duration_seconds", 0):
                                longest["channel_id"] = vc.id
                                longest["channel_name"] = vc.name
                                longest["duration_seconds"] = current_sess
                                longest["is_active_now"] = True
                                longest["updated_at"] = datetime.utcnow().isoformat()
                                cfg_dirty = True
                        else:
                            if longest.get("channel_id") == vc.id and longest.get("is_active_now", False):
                                longest["is_active_now"] = False
                                cfg_dirty = True
                            self._channel_voice_sessions.pop(ch_key, None)

                        for member in vc.members:
                            if member.bot:
                                continue

                            user_id = str(member.id)
                            if user_id not in data:
                                data[user_id] = {"exp": 0, "weekly_exp": 0, "level": 0, "badges": []}
                            data[user_id]["display_name"] = member.display_name

                            if member.id not in self._voice_active_sessions or not self._is_valid_session_start(self._voice_active_sessions[member.id]):
                                self._voice_active_sessions[member.id] = time.time()

                            cur_session_sec = int(time.time() - self._voice_active_sessions[member.id])
                            data[user_id].setdefault("longest_single_session", 0)
                            if cur_session_sec > data[user_id]["longest_single_session"]:
                                data[user_id]["longest_single_session"] = cur_session_sec

                            data[user_id].setdefault("voice_time", 0)
                            data[user_id]["voice_time"] += 60
                            data[user_id].setdefault("weekly_voice_time", 0)
                            data[user_id]["weekly_voice_time"] += 60

                            if not (member.voice and (member.voice.self_deaf or member.voice.deaf)):
                                boost_channels = guild_config.get("voice_boost_channels", {})
                                ch_boost = float(boost_channels.get(str(vc.id), 1.0))
                                personal_mult, _ = get_active_booster(data[user_id], now)
                                exp_gain_vc = int(base_exp_vc * anomaly_multiplier * ch_boost * personal_mult)
                                rswn_gain_vc = int(base_rswn_vc * anomaly_multiplier * ch_boost * personal_mult)

                                data[user_id]["exp"] += exp_gain_vc
                                data[user_id].setdefault("weekly_exp", 0)
                                data[user_id]["weekly_exp"] += exp_gain_vc

                                if user_id not in bank_data:
                                    bank_data[user_id] = {"balance": 0, "debt": 0}
                                bank_data[user_id]["balance"] += rswn_gain_vc
                                data[user_id]["peak_balance"] = max(int(data[user_id].get("peak_balance", 0) or 0), int(bank_data[user_id]["balance"] or 0))
                                wib_hour_vc = (now + timedelta(hours=7)).hour
                                if 0 <= wib_hour_vc < 5:
                                    data[user_id]["night_owl_active"] = True

                            v_roles = guild_config.get("voice_roles", {})
                            if v_roles:
                                total_hours = data[user_id]["voice_time"] // 3600
                                for hrs_str, r_id in v_roles.items():
                                    try:
                                        if int(hrs_str) <= total_hours:
                                            target_role = guild.get_role(int(r_id))
                                            if target_role and target_role not in member.roles:
                                                await member.add_roles(target_role, reason=f"Pencapaian Voice Milestone {hrs_str} Jam")
                                    except Exception:
                                        pass

                            new_level = calculate_new_level(data[user_id]["exp"], exp_per_level, max_level)
                            if new_level > data[user_id].get("level", 0):
                                data[user_id]["level"] = new_level
                                await self.level_up(member, guild, None, new_level, data)

                    for uid_t, udata_t in list(data.items()):
                        if not isinstance(udata_t, dict):
                            continue
                        timed_roles = udata_t.get("active_timed_roles")
                        if not isinstance(timed_roles, list) or not timed_roles:
                            continue
                        kept_roles = []
                        member_obj = guild.get_member(int(uid_t)) if str(uid_t).isdigit() else None
                        for tr in timed_roles:
                            if not isinstance(tr, dict):
                                continue
                            exp_iso = tr.get("expires_at")
                            expired = False
                            if exp_iso:
                                try:
                                    expired = now >= datetime.fromisoformat(exp_iso)
                                except Exception:
                                    expired = True
                            if expired:
                                r_id = tr.get("role_id")
                                r_name = tr.get("name")
                                if member_obj and r_id:
                                    try:
                                        role_obj = guild.get_role(int(r_id))
                                        if role_obj and role_obj in member_obj.roles:
                                            await member_obj.remove_roles(role_obj, reason="Durasi item role shop berakhir")
                                    except Exception:
                                        pass
                                if r_name and r_name in udata_t.get("purchased_roles", []):
                                    udata_t["purchased_roles"] = [rn for rn in udata_t["purchased_roles"] if rn != r_name]
                            else:
                                kept_roles.append(tr)
                        if len(kept_roles) != len(timed_roles):
                            udata_t["active_timed_roles"] = kept_roles

                    if cfg_dirty:
                        self.save_config_data(all_configs)

                    all_level_data[guild_id] = data
                    self._dirty_level = True
                    self._dirty_bank = True

                    try:
                        await self.update_voice_panel(guild)
                    except Exception:
                        pass

                    if now.weekday() == WEEKLY_RESET_DAY and now.date() != self.last_reset.date():
                        for user_data in data.values():
                            user_data["weekly_exp"] = 0
                            user_data["weekly_voice_time"] = 0
                        self.last_reset = now
                        save_json(LEVEL_FILE, all_level_data)
            except Exception:
                pass
        return voice_task

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        if not self._is_active_leader():
            return
        if message.content.startswith(self.bot.command_prefix):
            return

        user_id = str(message.author.id)
        guild_id = str(message.guild.id)
        all_level_data = load_json(LEVEL_FILE)
        data = all_level_data.setdefault(guild_id, {})
        bank_data = load_json(BANK_FILE)

        all_configs = load_json(CONFIG_FILE)
        guild_config = all_configs.get(guild_id, {})

        try:
            v_channel_id = guild_config.get("voice_panel_channel_id")
            if v_channel_id and message.channel.id == v_channel_id:
                asyncio.create_task(self.reposition_voice_panel_bottom(message.guild, message.channel))
        except Exception:
            pass

        base_exp_msg = guild_config.get("exp_per_msg", 10)
        base_rswn_msg = guild_config.get("rswn_per_msg", 1)
        exp_per_level = guild_config.get("exp_per_level", 3500)
        max_level = guild_config.get("max_level", 0)

        if user_id not in data:
            data[user_id] = {"exp": 0, "weekly_exp": 0, "level": 0, "badges": [], "last_active": None, "booster": {}, "msg_count": 0, "last_msg_time": None, "last_daily": None}
        data[user_id]["display_name"] = message.author.display_name
        if user_id not in bank_data:
            bank_data[user_id] = {"balance": 0, "debt": 0}

        user_level_data = data[user_id]
        now = datetime.utcnow()

        last_msg_time_str = user_level_data.get("last_msg_time")
        if last_msg_time_str:
            last_msg_time = datetime.fromisoformat(last_msg_time_str)
            if (now - last_msg_time).total_seconds() > 5:
                user_level_data["msg_count"] = user_level_data.get("msg_count", 0) + 1
                user_level_data["last_msg_time"] = now.isoformat()
        else:
            user_level_data["msg_count"] = user_level_data.get("msg_count", 0) + 1
            user_level_data["last_msg_time"] = now.isoformat()

        last_daily_str = user_level_data.get("last_daily")
        if last_daily_str:
            last_daily = datetime.fromisoformat(last_daily_str)
            if (now - last_daily).total_seconds() >= 86400:
                reward_exp = random.randint(100, 300)
                reward_rswn = random.randint(20, 100)
                user_level_data["exp"] += reward_exp
                bank_data[user_id]["balance"] += reward_rswn
                day_gap = (now.date() - last_daily.date()).days
                if day_gap <= 1:
                    user_level_data["daily_streak"] = int(user_level_data.get("daily_streak", 0) or 0) + 1
                else:
                    user_level_data["daily_streak"] = 1
                user_level_data["best_streak"] = max(int(user_level_data.get("best_streak", 0) or 0), user_level_data["daily_streak"])
                user_level_data["daily_count"] = int(user_level_data.get("daily_count", 0) or 0) + 1
                user_level_data["last_daily"] = now.isoformat()
        else:
            user_level_data["daily_streak"] = max(1, int(user_level_data.get("daily_streak", 0) or 0))
            user_level_data["best_streak"] = max(1, int(user_level_data.get("best_streak", 0) or 0))
            user_level_data["daily_count"] = max(1, int(user_level_data.get("daily_count", 0) or 0))
            user_level_data["last_daily"] = now.isoformat()

        wib_hour = (now + timedelta(hours=7)).hour
        if 0 <= wib_hour < 5:
            user_level_data["night_owl_active"] = True

        personal_multiplier, _ = get_active_booster(user_level_data, now)

        anomaly_multiplier = self.get_anomaly_multiplier()
        final_multiplier = personal_multiplier * anomaly_multiplier
        exp_gain = int(base_exp_msg * final_multiplier)
        rswn_gain = int(base_rswn_msg * final_multiplier)

        bank_data[user_id]["balance"] += rswn_gain
        user_level_data["peak_balance"] = max(int(user_level_data.get("peak_balance", 0) or 0), int(bank_data[user_id]["balance"] or 0))
        user_level_data["exp"] += exp_gain
        user_level_data.setdefault("weekly_exp", 0)
        user_level_data["weekly_exp"] += exp_gain
        user_level_data["last_active"] = now.isoformat()

        new_level = calculate_new_level(user_level_data["exp"], exp_per_level, max_level)
        if new_level > user_level_data.get("level", 0):
            user_level_data["level"] = new_level
            await self.level_up(message.author, message.guild, message.channel, new_level, data)
            save_json(LEVEL_FILE, all_level_data)

        all_level_data[guild_id] = data
        self._dirty_level = True
        self._dirty_bank = True

    @tasks.loop(hours=24)
    async def daily_quest_task(self):
        await self.bot.wait_until_ready()
        if not self._is_active_leader():
            return
        for guild in self.bot.guilds:
            guild_id = str(guild.id)
            all_configs = load_json(CONFIG_FILE)
            config = all_configs.get(guild_id, {})
            announce_channel_id = config.get("announce_channel")
            if not announce_channel_id:
                continue

            announce_channel = guild.get_channel(announce_channel_id)
            if not announce_channel:
                continue

            quests_data = load_json(QUESTS_FILE)
            if not quests_data or "quests" not in quests_data: continue

            quests = list(quests_data.get("quests", {}).values())
            if quests:
                random_quest = random.choice(quests)
                with open(f"data/daily_quest_{guild.id}.json", "w") as f:
                    json.dump(random_quest, f)
                await announce_channel.send(f"🎉 Quest Harian Baru! {random_quest['description']} (Reward: {random_quest['reward_exp']} EXP, {random_quest['reward_coins']} 🪙RSWN)")

    async def level_up(self, member, guild, channel, new_level, data):
        try:
            guild_id = str(guild.id)
            all_configs = load_json(CONFIG_FILE)
            config = all_configs.get(guild_id, {})
            level_roles = config.get("level_roles", {})
            level_badges = config.get("level_badges", {"5": "🥉", "10": "🥈", "15": "🥇"})

            role_id_str = level_roles.get(str(new_level))
            if role_id_str:
                role_id = int(role_id_str)
                role = guild.get_role(role_id)
                if role:
                    for lvl_str, r_id_str in level_roles.items():
                        lvl = int(lvl_str)
                        r_id = int(r_id_str)
                        if lvl < new_level and lvl != new_level:
                            prev_role = guild.get_role(r_id)
                            if prev_role and prev_role in member.roles:
                                await member.remove_roles(prev_role)
                    await member.add_roles(role)

            badge = level_badges.get(str(new_level))
            user_badges = data.get(str(member.id), {}).setdefault("badges", [])
            if badge and badge not in user_badges:
                user_badges.append(badge)
                all_level_data = load_json(LEVEL_FILE)
                all_level_data[guild_id] = data
                save_json(LEVEL_FILE, all_level_data)

            announce_channel_id = config.get("announce_channel")
            if announce_channel_id:
                announce_channel = guild.get_channel(announce_channel_id)
                if announce_channel:
                    custom_msg = config.get("levelup_message", "🎉 Selamat {mention}, kamu telah mencapai **Level {level}**!")
                    formatted_msg = custom_msg.replace("{mention}", member.mention).replace("{level}", str(new_level))

                    user_id = str(member.id)
                    bank_data = load_json(BANK_FILE)
                    user_bank = bank_data.get(user_id, {"balance": 0})
                    balance = user_bank.get("balance", 0)
                    exp = data.get(user_id, {}).get("exp", 0)

                    rank_image_file = await self.create_rank_image(
                        member,
                        new_level,
                        exp,
                        balance,
                        guild,
                        None,
                        user_badges,
                        data.get(user_id, {}).get("custom_title"),
                    )
                    await announce_channel.send(content=formatted_msg, file=rank_image_file)
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_ready(self):
        """Sinkronisasi data dari MongoDB dan verifikasi panel voice di semua server saat bot ready."""
        self.load_data_from_mongo()
        if not self._is_active_leader():
            return
        self.restore_voice_sessions()
        for guild in self.bot.guilds:
            try:
                await self.update_voice_panel(guild)
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if not self._is_active_leader():
            return
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = interaction.data.get("custom_id", "")
        if custom_id == "voicepanel_check_self":
            guild = interaction.guild
            if not guild:
                return
            all_level_data = load_json(LEVEL_FILE)
            data = all_level_data.get(str(guild.id), {})
            user_data = data.get(str(interaction.user.id), {})
            v_time = user_data.get("voice_time", 0)
            max_session = user_data.get("longest_single_session", 0)
            cur_vc = interaction.user.voice.channel if interaction.user.voice else None
            status_str = f"Sedang aktif di #{cur_vc.name}" if cur_vc else "Tidak sedang berada di Voice Channel"

            resp_text = (
                f"🎙️ **Statistik Voice Kamu di {guild.name}**:\n"
                f"• **Total Voice Akumulasi:** `{format_voice_duration(v_time)}`\n"
                f"• **Rekor Sesi Voice Terlama:** `{format_voice_duration(max_session)}`\n"
                f"• **Status Sekarang:** {status_str}"
            )
            await interaction.response.send_message(resp_text, ephemeral=True)
        elif custom_id == "voicepanel_top20_alltime":
            guild = interaction.guild
            if not guild:
                return
            all_level_data = load_json(LEVEL_FILE)
            data = all_level_data.get(str(guild.id), {})
            users_with_voice = [
                (uid, udata) for uid, udata in data.items()
                if str(uid).isdigit() and len(str(uid)) >= 17 and isinstance(udata, dict) and udata.get("voice_time", 0) > 0
                and not (guild.get_member(int(uid)) and guild.get_member(int(uid)).bot)
            ]
            sorted_voice_all = sorted(users_with_voice, key=lambda x: x[1].get("voice_time", 0), reverse=True)[:20]
            if not sorted_voice_all:
                await interaction.response.send_message("Belum ada catatan durasi voice di server ini.", ephemeral=True)
                return

            await interaction.response.defer(ephemeral=True)
            await self._resolve_panel_member_names(guild, [str(uid) for uid, _ in sorted_voice_all])
            medals = ["🥇", "🥈", "🥉"] + [f"`#{i}`" for i in range(4, 21)]
            lines = []
            for idx, (uid, udata) in enumerate(sorted_voice_all, start=1):
                m_icon = medals[idx - 1]
                name = self._format_panel_member_name(guild, str(uid), udata)
                dur = format_voice_duration(udata.get("voice_time", 0))
                lines.append(f"{m_icon} **{name}** : `{dur}`")

            resp_text = (
                f"👑 **Top 20 Voice Akumulasi | {guild.name}**\n\n"
                + "\n".join(lines)
                + "\n\n*Peringkat 1 hingga 10 juga ditampilkan pada panel publik server.*"
            )
            await interaction.followup.send(resp_text, ephemeral=True)
        elif custom_id == "voicepanel_top20_session":
            guild = interaction.guild
            if not guild:
                return
            all_level_data = load_json(LEVEL_FILE)
            data = all_level_data.get(str(guild.id), {})
            users_with_session = [
                (uid, udata) for uid, udata in data.items()
                if str(uid).isdigit() and len(str(uid)) >= 17 and isinstance(udata, dict) and udata.get("longest_single_session", 0) > 0
                and not (guild.get_member(int(uid)) and guild.get_member(int(uid)).bot)
            ]
            sorted_voice_session = sorted(users_with_session, key=lambda x: x[1].get("longest_single_session", 0), reverse=True)[:20]
            if not sorted_voice_session:
                await interaction.response.send_message("Belum ada catatan rekor sesi voice di server ini.", ephemeral=True)
                return

            await interaction.response.defer(ephemeral=True)
            await self._resolve_panel_member_names(guild, [str(uid) for uid, _ in sorted_voice_session])
            medals = ["🥇", "🥈", "🥉"] + [f"`#{i}`" for i in range(4, 21)]
            lines = []
            for idx, (uid, udata) in enumerate(sorted_voice_session, start=1):
                u_int = int(uid)
                m_icon = medals[idx - 1]
                name = self._format_panel_member_name(guild, str(uid), udata)
                dur_peak = format_digital_clock(udata.get("longest_single_session", 0))
                if u_int in self._voice_active_sessions and self._is_valid_session_start(self._voice_active_sessions[u_int]):
                    cur_act = format_digital_clock(int(time.time() - self._voice_active_sessions[u_int]))
                    extra_str = f" *(🔥 Aktif: `{cur_act}`)*"
                elif udata.get("last_single_session", 0) > 0:
                    last_dur = format_digital_clock(udata.get("last_single_session", 0))
                    extra_str = f" *(Terakhir: `{last_dur}`)*"
                else:
                    extra_str = ""
                lines.append(f"{m_icon} **{name}** : `{dur_peak}`{extra_str}")

            resp_text = (
                f"⚡ **Top 20 Rekor Sesi Voice Terlama | {guild.name}**\n\n"
                + "\n".join(lines)
                + "\n\n*Rekor nonstop (HH:MM:SS) & durasi sesi terakhir sebelum disconnect.*"
            )
            await interaction.followup.send(resp_text, ephemeral=True)
        elif custom_id == "voicepanel_refresh":
            guild = interaction.guild
            if not guild:
                return
            await self.update_voice_panel(guild)
            await interaction.response.send_message("✅ Panel Voice berhasil diperbarui ke data terbaru!", ephemeral=True)
