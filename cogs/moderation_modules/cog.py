from discord.ext import commands
from .common import *
from .views import *
from .core import ModerationCoreMixin
from .member_events import MemberEventsMixin
from .message_filters import MessageFilterMixin
from .moderation_actions import ModerationActionsMixin
from .role_panels import RolePanelsMixin
from .mod_panel import ModerationPanelMixin
from .webhook_panel import WebhookPanelMixin
from .voice_moderation import VoiceModerationMixin


class SentinelGuard(
    ModerationCoreMixin,
    MemberEventsMixin,
    MessageFilterMixin,
    WebhookPanelMixin,
    ModerationActionsMixin,
    VoiceModerationMixin,
    RolePanelsMixin,
    ModerationPanelMixin,
    commands.Cog,
):
    ModPanelModal = ModPanelModal
    WarnModal = WarnModal
    TimeoutModal = TimeoutModal
    KickModal = KickModal
    BanModal = BanModal
    ClearModal = ClearModal
    UnbanModal = UnbanModal
    UnwarnModal = UnwarnModal
    RemoveTimeoutModal = RemoveTimeoutModal
    LockModal = LockModal
    UnlockModal = UnlockModal
    RealtimeModPanelView = RealtimeModPanelView
