from cogs.card_generator_modules import *
from cogs.card_generator_modules import badges as _badges
from cogs.card_generator_modules import booster as _booster
from cogs.card_generator_modules import common as _common
from cogs.card_generator_modules import leaderboard as _leaderboard
from cogs.card_generator_modules import member as _member
from cogs.card_generator_modules import serial as _serial
from cogs.card_generator_modules import typography as _typography

for _module in (_common, _serial, _typography, _badges, _member, _leaderboard, _booster):
    globals().update({name: value for name, value in vars(_module).items() if not name.startswith("__")})
