import discord

from discord.ext import commands

from discord import app_commands

import os
import logging

import json

import asyncio

import uuid

from datetime import datetime, timezone, timedelta

from typing import Optional, Tuple, Dict, Any, List

from cogs.v2_layout import build_v2_card, send_v2_message, send_v2_interaction

DATA_DIR = "data"

LICENSE_DATA_PATH = os.path.join(DATA_DIR, "license_data.json")

PRICING_CONFIG_PATH = os.path.join(DATA_DIR, "pricing_config.json")

MANAGERS_DATA_PATH = os.path.join(DATA_DIR, "server_managers.json")

DONATION_BUTTONS_PATH = os.path.join(DATA_DIR, "donation_buttons.json")
log = logging.getLogger(__name__)

def atomic_save_json(path: str, data: Any):
    tmp_path = f"{path}.tmp_{uuid.uuid4().hex[:8]}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, path)

def is_bot_owner(bot: commands.Bot, user: discord.abc.User) -> bool:
    if not user:
        return False
    owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
    if str(user.id) == str(owner_env):
        return True
    app_owner = getattr(bot, "owner_id", None)
    if app_owner and user.id == app_owner:
        return True
    app_owners = getattr(bot, "owner_ids", None)
    if app_owners and user.id in app_owners:
        return True
    return False

def format_rupiah(amount: int) -> str:
    return f"Rp {amount:,.0f}".replace(",", ".")

def get_bot_display_name(bot: commands.Bot) -> str:
    user = getattr(bot, "user", None)
    if user:
        return user.display_name or user.name
    return "Bot Discord"
