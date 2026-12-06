import time

from discord.ext import commands, tasks

from .common import (
    load_tarot_sessions,
    save_tarot_sessions,
    TAROT_SESSION_TTL,
    load_personality_sessions,
    save_personality_sessions,
    PERSONALITY_SESSION_TTL,
)
from .views import TarotPickView, PersonalityQuizView
from .core import EntertainmentCoreMixin
from .confession import ConfessionCommandsMixin
from .tarot import TarotCommandsMixin
from .astrology import AstrologyCommandsMixin
from .entertainment import EntertainmentCommandsMixin
from .personality import PersonalityCommandsMixin


class EntertainmentArcade(
    EntertainmentCoreMixin,
    ConfessionCommandsMixin,
    TarotCommandsMixin,
    AstrologyCommandsMixin,
    EntertainmentCommandsMixin,
    PersonalityCommandsMixin,
    commands.Cog,
    name='Entertainment & Social Fun',
):
    async def cog_load(self):
        try:
            self.bot.add_view(TarotPickView(self))
        except Exception:
            pass
        try:
            self.bot.add_view(PersonalityQuizView(self))
        except Exception:
            pass
        if not self.tarot_cleanup.is_running():
            self.tarot_cleanup.start()

    def cog_unload(self):
        self.tarot_cleanup.cancel()

    @tasks.loop(seconds=60)
    async def tarot_cleanup(self):
        now = time.time()
        sessions = load_tarot_sessions()
        if sessions:
            removed = False
            for message_id, session in list(sessions.items()):
                if now - float(session.get("created_at", 0) or 0) < TAROT_SESSION_TTL:
                    continue
                channel = self.bot.get_channel(int(session.get("channel_id", 0) or 0))
                if channel is not None:
                    try:
                        message = await channel.fetch_message(int(message_id))
                        await message.delete()
                    except Exception:
                        pass
                sessions.pop(message_id, None)
                removed = True
            if removed:
                save_tarot_sessions(sessions)

        p_sessions = load_personality_sessions()
        if p_sessions:
            p_removed = False
            for message_id, session in list(p_sessions.items()):
                if now - float(session.get("created_at", 0) or 0) < PERSONALITY_SESSION_TTL:
                    continue
                if session.get("stage") in ("language", "question", "reflection", "loading"):
                    channel = self.bot.get_channel(int(session.get("channel_id", 0) or 0))
                    if channel is not None:
                        try:
                            message = await channel.fetch_message(int(message_id))
                            await message.delete()
                        except Exception:
                            pass
                p_sessions.pop(message_id, None)
                p_removed = True
            if p_removed:
                save_personality_sessions(p_sessions)
