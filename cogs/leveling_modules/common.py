import discord

from discord.ext import commands, tasks

from discord import app_commands

import json

import os

import random

import logging

from pilmoji import Pilmoji

import asyncio

from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFont

import time

from io import BytesIO

import io

import aiohttp

import unicodedata

import threading

from typing import Optional

try:
    from cogs.card_generator import generate_official_member_card
    from cogs.card_generator_modules.badges import (
        badge_id_from_shop_item,
        evaluate_user_badges,
        get_badge_catalog,
        get_badge_map,
        get_badge_short_label,
        select_display_badges,
    )
except ImportError:
    generate_official_member_card = None
    badge_id_from_shop_item = None
    evaluate_user_badges = None
    get_badge_catalog = None
    get_badge_map = None
    get_badge_short_label = None
    select_display_badges = None

try:
    from cogs.v2_layout import build_v2_card, send_v2_message, edit_v2_message, send_v2_interaction, update_v2_interaction
except ImportError:
    build_v2_card = None
    send_v2_message = None
    edit_v2_message = None
    send_v2_interaction = None
    update_v2_interaction = None

LEVEL_FILE = "data/level_data.json"

BANK_FILE = "data/bank_data.json"

SHOP_FILE = "data/shop_items.json"

QUESTS_FILE = "data/quests.json"

CONFIG_FILE = "data/config.json"

SHOP_STATUS_FILE = "data/shop_status.json"

COLLAGE_FILE = "data/shop_collage.json"

INVENTORY_FILE = "data/inventory.json"

WEEKLY_RESET_DAY = 0

EXP_PRICE_PER_UNIT = 10

DAILY_EXP_LIMIT = 1500

_memory_cache = {}

_cache_mtimes = {}

_font_bold_bytes = None

_font_reg_bytes = None

def invalidate_cache(path=None):
    if path:
        _memory_cache.pop(path, None)
        _cache_mtimes.pop(path, None)
    else:
        _memory_cache.clear()
        _cache_mtimes.clear()

def load_json(path):
    if os.path.exists(path):
        try:
            mtime = os.path.getmtime(path)
            if path in _memory_cache and _cache_mtimes.get(path) == mtime:
                return _memory_cache[path]
        except Exception:
            pass
    elif path in _memory_cache:
        return _memory_cache[path]

    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        default_data = {}
        if path in [INVENTORY_FILE, CONFIG_FILE, BANK_FILE, LEVEL_FILE]:
            default_data = {}
        elif path == SHOP_FILE:
            default_data = {"badges": [], "exp": [], "roles": [], "special_items": []}
        elif path == QUESTS_FILE:
             default_data = {"quests": {}}
        elif path == SHOP_STATUS_FILE:
            default_data = {"is_open": True, "exp_shop_open": True}
        elif path == COLLAGE_FILE:
            default_data = {"collage_url": None}

        temp_path = f"{path}.tmp"
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(default_data, f, indent=4)
        os.replace(temp_path, path)
        _memory_cache[path] = default_data
        try:
            _cache_mtimes[path] = os.path.getmtime(path)
        except Exception:
            pass
        return default_data

    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            _memory_cache[path] = data
            try:
                _cache_mtimes[path] = os.path.getmtime(path)
            except Exception:
                pass
            return data
    except (json.JSONDecodeError, FileNotFoundError):
        _memory_cache[path] = {}
        return {}

def save_json(path, data):
    _memory_cache[path] = data
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_path = f"{path}.tmp"
    with open(temp_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(temp_path, path)
    try:
        _cache_mtimes[path] = os.path.getmtime(path)
    except Exception:
        pass


def sync_mongo_doc(bot, collection_name: str, doc_id: str, data):
    mongo_client = getattr(bot, "mongo_client", None)
    if not mongo_client:
        return
    snapshot = json.loads(json.dumps(data, ensure_ascii=False))

    def _worker():
        try:
            mongo_client.get_database("rtmbot")[collection_name].replace_one(
                {"_id": doc_id},
                {"_id": doc_id, "data": snapshot, "updated_at": time.time()},
                upsert=True,
            )
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def mark_economy_dirty(bot, level: bool = False, bank: bool = False):
    cog = getattr(bot, "get_cog", lambda _: None)("Progression & Economy")
    if cog:
        if level:
            cog._dirty_level = True
        if bank:
            cog._dirty_bank = True


def sync_user_badges_in_memory(
    member_or_user,
    guild: Optional[discord.Guild],
    user_data: dict,
    balance: int = 0,
    guild_data: Optional[dict] = None,
) -> list:
    if not evaluate_user_badges or not isinstance(user_data, dict):
        return []
    weekly_top1_id = None
    top3_ids = set()
    if isinstance(guild_data, dict):
        sorted_exp = sorted(
            ((uid, d) for uid, d in guild_data.items() if isinstance(d, dict)),
            key=lambda x: x[1].get("exp", 0),
            reverse=True,
        )
        top3_ids = {str(uid) for uid, _ in sorted_exp[:3]}
        sorted_wk = sorted(
            ((uid, d) for uid, d in guild_data.items() if isinstance(d, dict) and d.get("weekly_exp", 0) > 0),
            key=lambda x: x[1].get("weekly_exp", 0),
            reverse=True,
        )
        if sorted_wk:
            weekly_top1_id = str(sorted_wk[0][0])
    return evaluate_user_badges(
        member_or_user=member_or_user,
        guild=guild,
        user_data=user_data,
        balance=balance,
        weekly_top1_id=weekly_top1_id,
        top3_ids=top3_ids,
    )


async def send_v2_context(bot, ctx: commands.Context, card: dict, view: discord.ui.View = None, ephemeral: bool = False):
    if getattr(ctx, "interaction", None) and send_v2_interaction:
        return await send_v2_interaction(bot, ctx.interaction, card, view=view, ephemeral=ephemeral)
    if send_v2_message:
        return await send_v2_message(bot, ctx.channel.id, [card], view=view)
    return None


def get_active_booster(user_data: dict, now: Optional[datetime] = None) -> tuple:
    if not isinstance(user_data, dict):
        return 1, None
    booster = user_data.get("booster")
    if not isinstance(booster, dict):
        return 1, None
    expires = booster.get("expires_at")
    if not expires:
        return 1, None
    ref_now = now or datetime.utcnow()
    try:
        exp_dt = datetime.fromisoformat(expires)
        if ref_now < exp_dt:
            return booster.get("exp_multiplier", 1), expires
        user_data["booster"] = {}
    except Exception:
        user_data["booster"] = {}
    return 1, None

def calculate_new_level(exp, exp_per_level, max_level):
    lvl = exp // exp_per_level
    if max_level > 0 and lvl > max_level:
        return max_level
    return lvl

def format_voice_duration(seconds: int) -> str:
    """Format durasi detik ke format teks manusia (Hari, Jam, Menit, Detik)."""
    if seconds <= 0:
        return "0 Menit"
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)

    parts = []
    if days > 0:
        parts.append(f"{days} Hari")
    if hours > 0:
        parts.append(f"{hours} Jam")
    if minutes > 0:
        parts.append(f"{minutes} Menit")
    if not parts:
        parts.append(f"{secs} Detik")
    return " ".join(parts)

def format_card_voice_duration(seconds: int) -> str:
    if seconds < 60:
        return ""
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)
    parts = []
    if days > 0:
        parts.append(f"{days}h")
    if hours > 0:
        parts.append(f"{hours}j")
    if minutes > 0:
        parts.append(f"{minutes}m")
    return f"Voice: {' '.join(parts)}" if parts else ""

def format_weekly_card_duration(seconds: int) -> str:
    if seconds < 60:
        return "Voice: 0m"
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)
    parts = []
    if days > 0:
        parts.append(f"{days}h")
    if hours > 0:
        parts.append(f"{hours}j")
    if minutes > 0:
        parts.append(f"{minutes}m")
    return f"Voice: {' '.join(parts)}" if parts else "Voice: 0m"

def format_digital_clock(seconds: int) -> str:
    """Format durasi detik ke format jam digital (Hari jika >= 24 jam + HH:MM:SS)."""
    if seconds <= 0:
        return "00:00:00"
    days, remainder = divmod(seconds, 86400)
    h, remainder = divmod(remainder, 3600)
    m, s = divmod(remainder, 60)
    if days > 0:
        return f"{days} Hari {h:02d}:{m:02d}:{s:02d}"
    return f"{h:02d}:{m:02d}:{s:02d}"

async def crop_avatar_to_circle(user: discord.User):
    async with aiohttp.ClientSession() as session:
        async with session.get(user.display_avatar.url) as resp:
            avatar_bytes = await resp.read()

    def _crop():
        with Image.open(BytesIO(avatar_bytes)).convert("RGBA") as img:
            size = (256, 256)
            img = img.resize(size)
            mask = Image.new("L", size, 0)
            draw = ImageDraw.Draw(mask)
            draw.ellipse((0, 0) + size, fill=255)
            output = Image.new("RGBA", size)
            output.paste(img, (0, 0), mask)
            buffer = BytesIO()
            output.save(buffer, format="PNG")
            buffer.seek(0)
            return buffer

    return await asyncio.to_thread(_crop)
