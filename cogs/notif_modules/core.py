from .common import *
from .views import *


class RadarCoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.config_file = "data/notif.json"

        self.mongo_client = getattr(bot, 'mongo_client', None)
        if self.mongo_client:
            self.db = self.mongo_client["reSwan"]
            self.collection = self.db["notif_config"]
        else:
            self.collection = None

        self.default_messages = self._get_default_messages()
        self.config = self._load_config()
        self._processing_ids = set()
        self._pending_live_watches = {}
        self.daily_reset_task.start()
        self.live_watch_task.start()

    def cog_unload(self):
        self.daily_reset_task.cancel()
        if hasattr(self, "live_watch_task"):
            self.live_watch_task.cancel()
