from discord.ext import commands
from .common import *
from .views import *
from .core import CoreMixin
from .werewolf import WerewolfMixin
from .horse_racing import HorseRacingMixin


class TavernPartyGames(
    CoreMixin,
    WerewolfMixin,
    HorseRacingMixin,
    commands.Cog,
):
    pass
