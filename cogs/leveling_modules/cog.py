from discord.ext import commands

from .core import ProgressionCoreMixin
from .economy import EconomyMixin
from .giveaway import GiveawayMixin
from .level_config import LevelConfigMixin
from .quests import QuestMixin
from .shop import ShopMixin
from .voice import VoiceMixin


class ProgressionSystem(
    ProgressionCoreMixin,
    GiveawayMixin,
    LevelConfigMixin,
    EconomyMixin,
    QuestMixin,
    VoiceMixin,
    ShopMixin,
    commands.Cog,
    name="Progression & Economy",
):
    pass
