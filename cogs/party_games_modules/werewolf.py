from .werewolf_commands import WerewolfCommandsMixin
from .werewolf_flow import WerewolfFlowMixin
from .werewolf_round import WerewolfRoundMixin
from .werewolf_media import WerewolfMediaMixin


class WerewolfMixin(WerewolfCommandsMixin, WerewolfFlowMixin, WerewolfRoundMixin, WerewolfMediaMixin):
    pass
