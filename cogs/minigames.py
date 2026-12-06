from cogs.minigames_modules import ArcadeMinigames, setup
from cogs.minigames_modules import common as _common
from cogs.minigames_modules import views as _views

for _module in (_common, _views):
    globals().update({name: value for name, value in vars(_module).items() if not name.startswith("__")})
