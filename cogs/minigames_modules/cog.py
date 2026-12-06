from discord.ext import commands
from .common import *
from .views import *
from .core import CoreMixin
from .sambung_kata import SambungKataMixin
from .siapa_paling import SiapaPalingMixin
from .emoji_quiz import EmojiQuizMixin
from .susunkata import SusunkataMixin
from .kuisipa import KuisipaMixin
from .hangman import HangmanMixin
from .siapa_aku import SiapaAkuMixin
from .hitung_cepat import HitungCepatMixin
from .pernah_gak import PernahGakMixin
from .mata_mata import MataMataMixin
from .riddles import RiddlesMixin
from .donations import DonationsMixin
from .new_games import NewMinigamesMixin


class ArcadeMinigames(
    CoreMixin,
    SambungKataMixin,
    SiapaPalingMixin,
    EmojiQuizMixin,
    SusunkataMixin,
    KuisipaMixin,
    HangmanMixin,
    SiapaAkuMixin,
    HitungCepatMixin,
    PernahGakMixin,
    MataMataMixin,
    RiddlesMixin,
    DonationsMixin,
    NewMinigamesMixin,
    commands.Cog,
):
    DONATION_BUTTONS_FILE = 'data/donation_buttons.json'
