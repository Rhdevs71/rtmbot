from discord.ext import commands
from .core import RadarCoreMixin
from .config import RadarConfigMixin
from .detection import RadarDetectionMixin
from .publishing import RadarPublishingMixin
from .actions import RadarActionsMixin


class ContentRadar(RadarCoreMixin, RadarConfigMixin, RadarDetectionMixin, RadarPublishingMixin, RadarActionsMixin, commands.Cog, name="Content Radar & Feed"):
    pass
