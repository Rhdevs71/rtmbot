import discord

from discord.ext import commands, tasks

import json

import random

import asyncio

import os

import logging

import uuid

import aiohttp

from io import BytesIO

from datetime import datetime, time, timedelta

import pytz

from cogs.v2_layout import (
    build_v2_card,
    send_v2_message,
    edit_v2_message,
    send_v2_interaction,
    update_v2_interaction,
    register_view
)

log = logging.getLogger(__name__)

def load_json_from_root(file_path):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    full_path = os.path.join(base_dir, file_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    try:
        with open(full_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        if 'config.json' in file_path:
            return {'last_spy_id': None}
        if any(key in file_path for key in ['bank_data.json', 'level_data.json', 'protected_users.json', 'sick_users_cooldown.json', 'game_channels.json']):
            return {}
        if any(key in file_path for key in ['monsters', 'anomalies', 'medicines', 'siapakah_aku', 'pernah_gak_pernah', 'hitung_cepat', 'mata_mata_locations', 'teka_teki_harian', 'siapa_paling']):
            return []
        if 'donation_buttons.json' in file_path:
            return []
        return {}

def save_json_to_root(data, file_path):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    full_path = os.path.join(base_dir, file_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    temp_path = f"{full_path}.tmp"
    with open(temp_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(temp_path, full_path)

def bilingual_text(indonesian, english):
    return f"{indonesian}\n{english}" if english else indonesian

def scramble_word(word):
    scrambled_tokens = []
    for token in word.split():
        letters = list(token.upper())
        scrambled = letters.copy()
        for _ in range(5):
            random.shuffle(scrambled)
            if "".join(scrambled) != token.upper():
                break
        scrambled_tokens.append(" ".join(scrambled))
    return " / ".join(scrambled_tokens)

def build_hangman_letter_hint(word, english=False):
    letters = [(position, char) for position, char in enumerate(
        (char for char in word if char.isalpha()), 1
    )]
    if not letters:
        return "There are no letters to reveal." if english else "Tidak ada huruf untuk dibuka."
    position, char = random.choice(letters)
    label = "Letter" if english else "Huruf"
    return f"{label} #{position}: **{char.upper()}**."

MINIGAME_BANK_FIELDS = {
    "emoji": ("emoji", "answer_id", "answer_en", "category_id", "category_en"),
    "science": ("word_id", "word_en", "category_id", "category_en", "clue_id", "clue_en"),
    "word_puzzles": ("word_id", "word_en", "category_id", "category_en", "clue_id", "clue_en"),
    "who_am_i": ("name_id", "name_en", "category_id", "category_en", "clues_id", "clues_en"),
    "never_have_i_ever": ("id", "en"),
    "most_likely": ("id", "en"),
    "spy_locations": ("id", "en"),
}

MINIGAME_BANK_ID_FIELDS = {
    "emoji": "emoji",
    "science": "word_id",
    "word_puzzles": "word_id",
    "who_am_i": "name_id",
    "never_have_i_ever": "id",
    "most_likely": "id",
    "spy_locations": "id",
}
