from discord.ext import commands
from .common import *
from .views import *
from .core import CoreMixin
from .conversation_context import ConversationContextMixin
from .conversation_flow import ConversationFlowMixin
from .filter_commands import FilterCommandsMixin
from .chat_commands import ChatCommandsMixin
from .commands import CommandsMixin
from .conversation import ConversationMixin
from .riddles import RiddlesMixin
from .learning import LearningMixin


class AIAssistant(
    ChatCommandsMixin,
    CoreMixin,
    ConversationContextMixin,
    ConversationFlowMixin,
    FilterCommandsMixin,
    CommandsMixin,
    ConversationMixin,
    RiddlesMixin,
    LearningMixin,
    commands.Cog,
):
    pass
