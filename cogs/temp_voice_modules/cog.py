from discord.ext import commands
from .core import DynamicVoiceCoreMixin
from .admin_commands import DynamicVoiceAdminCommandsMixin
from .room_commands import DynamicVoiceRoomCommandsMixin


class DynamicVoice(DynamicVoiceCoreMixin, DynamicVoiceAdminCommandsMixin, DynamicVoiceRoomCommandsMixin, commands.Cog, name='Dynamic Voice Hub'):
    pass
