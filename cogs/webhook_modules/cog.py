from discord.ext import commands
from .core import BroadcastCoreMixin
from .publishing import BroadcastPublishingMixin
from .scheduling import BroadcastSchedulingMixin
from .configuration import BroadcastConfigurationMixin


class BroadcastNexus(BroadcastCoreMixin, BroadcastPublishingMixin, BroadcastSchedulingMixin, BroadcastConfigurationMixin, commands.Cog, name='BroadcastNexus'):
    pass
