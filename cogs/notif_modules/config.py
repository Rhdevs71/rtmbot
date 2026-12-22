import copy
import threading
from .common import *
from .views import *


class RadarConfigMixin:
    def _load_config(self):
        default_config = {
            "notification_paths": {},
            "recent_video_ids": [],
            "next_daily_reset_timestamp": None
        }
        config = {}
        if self.collection is not None:
            try:
                doc = self.collection.find_one({"_id": "notif_config"})
                if doc and "data" in doc:
                    config = doc["data"]
            except Exception:
                pass

        if not config:
            try:
                with open(self.config_file, "r") as f:
                    config = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                pass

        final_config = {**default_config, **config}

        keys_to_remove = ["mirrored_users", "last_daily_reset_timestamp", "last_link_after_reset"]
        for key in keys_to_remove:
            if key in final_config:
                del final_config[key]

        for path_id, path_data in final_config["notification_paths"].items():
            if "custom_messages" in path_data:
                for message_type in self.default_messages.keys():
                    if message_type not in path_data["custom_messages"]:
                        path_data["custom_messages"][message_type] = self.default_messages[message_type].copy()
                    else:
                        m_cfg = path_data["custom_messages"][message_type]
                        if "title" in m_cfg and isinstance(m_cfg["title"], str):
                            clean_t = m_cfg["title"]
                            try:
                                if any(c in clean_t for c in ['\u00f0', '\u0178', '\u201d', '\u00b4']):
                                    clean_t = clean_t.encode('cp1252', errors='ignore').decode('utf-8', errors='ignore')
                            except Exception:
                                pass
                            clean_t = emoji.replace_emoji(clean_t, replace="").strip()
                            clean_t = re.sub(r"\[\s+", "[", clean_t)
                            clean_t = re.sub(r"\s+\]", "]", clean_t)
                            m_cfg["title"] = clean_t
                        if "use_embed" not in m_cfg:
                            m_cfg["use_embed"] = True
                        elif message_type in ["tiktok", "tiktok_live", "instagram", "instagram_live"] and not m_cfg.get("_format_explicitly_set", False):
                            m_cfg["use_embed"] = True
                        if message_type == "instagram" and not m_cfg.get("_format_explicitly_set", False):
                            if m_cfg.get("title") in ("[Instagram Post]({url})", "Instagram Post"):
                                m_cfg["title"] = "[{judul}]({url})"
                            if m_cfg.get("description") in ("Ada postingan atau Reels baru di Instagram!\n\n{url}", "Ada postingan atau Reels baru di Instagram!"):
                                m_cfg["description"] = "{deskripsi}"
                            if m_cfg.get("button_label") == "Buka Instagram":
                                m_cfg["button_label"] = "Lihat di Instagram"

        try:
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
            with open(self.config_file, "w") as f:
                json.dump(final_config, f, indent=4)
        except Exception:
            pass
        return final_config

    def _get_save_lock(self):
        if not hasattr(self, "_save_lock") or self._save_lock is None:
            self._save_lock = threading.Lock()
        return self._save_lock

    def save_config(self, snapshot: Optional[dict] = None):
        data_to_save = snapshot if snapshot is not None else copy.deepcopy(self.config)
        with self._get_save_lock():
            try:
                os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
                with open(self.config_file, "w") as f:
                    json.dump(data_to_save, f, indent=4)
            except Exception:
                pass

            if self.collection is not None:
                try:
                    self.collection.replace_one({"_id": "notif_config"}, {"_id": "notif_config", "data": data_to_save}, upsert=True)
                except Exception:
                    pass

    async def save_config_async(self):
        snapshot = copy.deepcopy(self.config)
        await asyncio.to_thread(self.save_config, snapshot)

    async def _perform_daily_reset(self):
        now = datetime.datetime.now(datetime.UTC)
        self.config["recent_video_ids"] = []

        next_reset_time = now + datetime.timedelta(hours=24)
        self.config["next_daily_reset_timestamp"] = next_reset_time.isoformat()

        await self.save_config_async()

    def _is_notif_maintenance_or_standby(self) -> bool:
        if getattr(self.bot, "is_bot_offline", lambda: False)():
            return True
        lm = getattr(self.bot, "leader_manager", None)
        if lm is not None and not getattr(lm, "is_leader", True):
            return True
        return False

    @tasks.loop(hours=24)
    async def daily_reset_task(self):
        if self._is_notif_maintenance_or_standby():
            return
        await self._perform_daily_reset()

    @daily_reset_task.before_loop
    async def before_daily_reset_task(self):
        await self.bot.wait_until_ready()
        if self._is_notif_maintenance_or_standby():
            return

        next_reset_ts = self.config.get("next_daily_reset_timestamp")

        if next_reset_ts:
            try:
                next_reset_time = datetime.datetime.fromisoformat(next_reset_ts)
                now = datetime.datetime.now(datetime.UTC)

                delay = (next_reset_time - now).total_seconds()

                if delay > 0:
                    await asyncio.sleep(delay)
                    if self._is_notif_maintenance_or_standby():
                        return
                else:
                    await self._perform_daily_reset()

            except Exception:
                if not self._is_notif_maintenance_or_standby():
                    await self._perform_daily_reset()
        else:
            await self._perform_daily_reset()
