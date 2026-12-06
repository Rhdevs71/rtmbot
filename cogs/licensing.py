from cogs.licensing_modules import *
from cogs.licensing_modules import access as _access
from cogs.licensing_modules import cards as _cards
from cogs.licensing_modules import common as _common
from cogs.licensing_modules import engine as _engine
from cogs.licensing_modules import views as _views

for _module in (_common, _engine, _views, _cards, _access):
    globals().update({name: value for name, value in vars(_module).items() if not name.startswith("__")})
