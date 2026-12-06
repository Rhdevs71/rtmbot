from discord.ext import commands
from .commands.core import LicensingCoreMixin
from .commands.public import PublicLicenseCommandsMixin
from .commands.admin import AdminLicenseCommandsMixin


class LicensingCog(PublicLicenseCommandsMixin, AdminLicenseCommandsMixin, LicensingCoreMixin, commands.Cog, name="Licensing & Monetization Engine"):
    pass
