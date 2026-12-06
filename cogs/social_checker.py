from cogs.social_checker_modules import SocialChecker, setup
from cogs.social_checker_modules import common as _common
from cogs.social_checker_modules import views as _views

for _module in (_common, _views):
    globals().update({name: value for name, value in vars(_module).items() if not name.startswith("__")})
