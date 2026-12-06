from discord.ext import commands
from .core import InsightCoreMixin
from .writing import InsightWritingMixin
from .profiles import InsightProfilesMixin
from .community import InsightCommunityMixin


class InsightHub(InsightCoreMixin, InsightWritingMixin, InsightProfilesMixin, InsightCommunityMixin, commands.Cog, name='Community Insights & Utility'):
    pass
