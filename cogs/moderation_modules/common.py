import discord

from discord.ext import commands, tasks

import json

import os

import re

import asyncio

from typing import Optional, Literal

from datetime import datetime, timedelta

import time

import aiohttp

import sys

import emoji as emoji_utils

from discord import app_commands

from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFont

import io

import unicodedata

import imagehash

import urllib.parse

try:
    from cogs.card_generator import generate_official_member_card, generate_torn_farewell_card, get_or_create_member_serial_id, clean_display_text
except ImportError:
    generate_official_member_card = None
    generate_torn_farewell_card = None
    get_or_create_member_serial_id = None
    clean_display_text = lambda x: x

import logging

from cogs.v2_layout import build_v2_card, send_v2_message, send_v2_interaction, register_view, edit_v2_message
from cogs import secret_store
from cogs import webhook_registry

log = logging.getLogger(__name__)

CYBER_CONFIG_FILE = 'data/cyber_config.json'

URL_REGEX = re.compile(r'https?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*(),]|%[0-9a-fA-F][0-9a-fA-F])+', re.IGNORECASE)

INVITE_REGEX = re.compile(r'(?:https?://)?(?:www\.)?(?:discord\.(?:gg|io|me|li)|discordapp\.com/invite)/[a-zA-Z0-9]+', re.IGNORECASE)

def webhook_id_from_url(url):
    if not isinstance(url, str):
        return None
    match = re.search(r"/api/webhooks/(\d+)", url)
    return match.group(1) if match else None

INFRA_FILE = "data/system_webhooks.json"

INFRA_SERVICES = ("log", "join", "backup", "action_log")

def env_webhook_ids():
    ids = set()
    for key, value in os.environ.items():
        if "WEBHOOK" not in key.upper() or not isinstance(value, str):
            continue
        webhook_id = webhook_id_from_url(value)
        if webhook_id:
            ids.add(webhook_id)
    return ids

def _normalize_infra(raw):
    if not isinstance(raw, dict):
        raw = {}
    config = {"channel_id": raw.get("channel_id"), "services": {}, "updated_at": float(raw.get("updated_at") or 0)}
    for name, entry in (raw.get("services") or {}).items():
        if not isinstance(entry, dict):
            continue
        url = entry.get("url")
        if isinstance(url, str) and secret_store.is_encrypted(url):
            try:
                url = secret_store.decrypt_secret(url, "infra:" + str(name))
            except Exception:
                url = ""
        config["services"][name] = {
            "url": url or "",
            "webhook_id": str(entry.get("webhook_id") or ""),
            "channel_id": entry.get("channel_id")
        }
    return config

def load_infra_config(collection=None):
    candidates = [load_data(INFRA_FILE)]
    if collection is not None:
        try:
            doc = collection.find_one({"_id": INFRA_FILE})
            if doc and isinstance(doc.get("data"), dict):
                candidates.append(doc["data"])
        except Exception:
            pass
    best = None
    for raw in candidates:
        config = _normalize_infra(raw)
        if best is None or config["updated_at"] >= best["updated_at"]:
            best = config
    return best if best is not None else _normalize_infra({})

def save_infra_config(config, collection=None):
    payload = {
        "channel_id": config.get("channel_id"),
        "services": {},
        "updated_at": time.time()
    }
    for name, entry in (config.get("services") or {}).items():
        url = entry.get("url") or ""
        if url and secret_store.is_key_configured() and not secret_store.is_encrypted(url):
            url = secret_store.encrypt_secret(url, "infra:" + str(name))
        payload["services"][name] = {
            "url": url,
            "webhook_id": str(entry.get("webhook_id") or ""),
            "channel_id": entry.get("channel_id")
        }
    save_data(INFRA_FILE, payload)
    if collection is not None:
        try:
            collection.update_one(
                {"_id": INFRA_FILE},
                {"$set": {"data": payload, "updated_at": payload["updated_at"]}},
                upsert=True
            )
        except Exception:
            pass

def match_infra_candidate(webhooks, bot_id, bot_name, label):
    expected = (bot_name + " " + label).strip().lower()
    fallback = []
    for webhook in webhooks:
        creator = getattr(webhook, "user", None)
        if creator is None or bot_id is None or creator.id != bot_id:
            continue
        name = (getattr(webhook, "name", "") or "").lower()
        if name == expected:
            return webhook
        if name.endswith(" " + label.lower()):
            fallback.append(webhook)
    if label == "log":
        fallback = [webhook for webhook in fallback if "action" not in (getattr(webhook, "name", "") or "").lower()]
    return fallback[0] if fallback else None

IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp')

KNOWN_IMAGE_DOMAINS = (
    'cdn.discordapp.com',
    'media.discordapp.net',
    'images-ext-1.discordapp.net',
    'images-ext-2.discordapp.net',
    'i.imgur.com',
    'tenor.com'
)

def calculate_dhash(image):
    return str(imagehash.phash(image))

def hamming_distance(h1, h2):
    try:
        return imagehash.hex_to_hash(h1) - imagehash.hex_to_hash(h2)
    except Exception:
        return 100

def extract_candidate_image_urls(text: str):
    urls = URL_REGEX.findall(text)
    candidates = []
    for u in urls:
        u_lower = u.lower()
        parsed = urllib.parse.urlparse(u_lower)
        if parsed.netloc in KNOWN_IMAGE_DOMAINS:
            candidates.append(u)
        elif any(parsed.path.endswith(ext) for ext in IMAGE_EXTENSIONS):
            candidates.append(u)
    return candidates

def normalize_optional_component_emoji(value: Optional[str]) -> Optional[str]:
    normalized = (value or "").strip()
    if not normalized:
        return None

    emoji = discord.PartialEmoji.from_str(normalized)
    if not (emoji.is_custom_emoji() or emoji_utils.is_emoji(normalized)):
        raise ValueError("Gunakan satu emoji Unicode atau custom emoji Discord yang valid.")
    return str(emoji) if emoji.is_custom_emoji() else normalized

async def fetch_image_from_url(url: str, session: aiohttp.ClientSession = None) -> Optional[Image.Image]:
    close_session = False
    if session is None:
        timeout = aiohttp.ClientTimeout(total=3.5, connect=2.0)
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        session = aiohttp.ClientSession(timeout=timeout, headers=headers)
        close_session = True
    try:
        async with session.get(url) as resp:
            if resp.status != 200:
                return None
            content_type = resp.headers.get("Content-Type", "").lower()
            parsed_path = urllib.parse.urlparse(url).path.lower()
            has_img_ext = any(parsed_path.endswith(ext) for ext in IMAGE_EXTENSIONS)
            is_image_mime = content_type.startswith("image/")
            if not is_image_mime and not has_img_ext:
                return None
            data = await resp.read()
            if len(data) > 8 * 1024 * 1024:
                return None
            def _proc_img(raw_bytes):
                im = Image.open(io.BytesIO(raw_bytes))
                if im.mode in ('RGBA', 'P'):
                    im = im.convert('RGB')
                im.thumbnail((800, 800))
                return im
            return await asyncio.to_thread(_proc_img, data)
    except Exception:
        return None
    finally:
        if close_session:
            await session.close()

WIB = timezone(timedelta(hours=7))

def load_data(file_path):
    try:
        if not os.path.exists(file_path):
            if not os.path.exists(os.path.dirname(file_path)):
                os.makedirs(os.path.dirname(file_path))
            return {}
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            if not content:
                return {}
            data = json.loads(content)
            return secret_store.open_settings(data)
    except (json.JSONDecodeError, IOError) as e:
        return {}

def save_data(file_path, data):
    try:
        if str(file_path).replace("\\", "/").endswith("data/settings.json"):
            data, _ = secret_store.seal_settings(data)
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        pass

def parse_duration(duration_str: str) -> Optional[timedelta]:
    match = re.match(r"(\d+)([smhd])", duration_str.lower())
    if not match:
        return None
    value, unit = int(match.group(1)), match.group(2)
    if unit == 's': return timedelta(seconds=value)
    if unit == 'm': return timedelta(minutes=value)
    if unit == 'h': return timedelta(hours=value)
    if unit == 'd': return timedelta(days=value)
    return None

async def process_and_send_announcement(cog, interaction, original_ctx, target_channel_obj, title, description_text, username, profile_url, image_url, ping_everyone, poll_obj=None, github_raw_url=None):
    full_description = (description_text or "").strip()
    if not full_description and github_raw_url:
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(github_raw_url) as resp:
                    if resp.status == 200:
                        full_description = (await resp.text()).strip()
        except Exception:
            pass

    if not full_description:
        await interaction.followup.send(embed=cog._create_embed(description="❌ Deskripsi atau isi pengumuman kosong. Mohon masukkan pesan pengumuman.", color=cog.color_error), ephemeral=True)
        return

    description_chunks = [full_description[i:i+4096] for i in range(0, len(full_description), 4096)]

    sent_any_embed = False
    try:
        from cogs.v2_layout import build_v2_card, send_v2_message

        webhook = None
        if hasattr(target_channel_obj, "create_webhook") and not isinstance(target_channel_obj, discord.Thread):
            try:
                webhook = await cog.get_or_create_announcement_webhook(target_channel_obj, username or "Pengumuman Resmi")
            except Exception:
                webhook = None

        if ping_everyone:
            try:
                if webhook:
                    webhook_registry.expect_message(webhook.id)
                    await webhook.send(content="@everyone", username=username or "Pengumuman Resmi", avatar_url=profile_url or (target_channel_obj.guild.icon.url if target_channel_obj.guild.icon else None))
                else:
                    await target_channel_obj.send("@everyone")
            except Exception:
                pass

        for i, chunk in enumerate(description_chunks):
            if not chunk.strip(): continue
            footer_text = f"Pengumuman dari: {username}" if i == 0 else f"Lanjutan Pengumuman ({i+1}/{len(description_chunks)})"

            if webhook:
                embed = discord.Embed(
                    title=title if i == 0 else None,
                    description=chunk,
                    color=cog.color_announce or 0xFFE000
                )
                if i == 0 and image_url:
                    embed.set_image(url=image_url)
                embed.set_footer(text=footer_text)
                webhook_registry.expect_message(webhook.id)
                await webhook.send(
                    embed=embed,
                    username=username or "Pengumuman Resmi",
                    avatar_url=profile_url or (target_channel_obj.guild.icon.url if target_channel_obj.guild.icon else None)
                )
                sent_any_embed = True
            else:
                card = build_v2_card(
                    title=title if i == 0 else None,
                    description=chunk,
                    color=None,
                    footer=footer_text,
                    media_url=image_url if i == 0 and image_url else None
                )
                result = await send_v2_message(
                    bot=cog.bot,
                    channel_id=target_channel_obj.id,
                    components=[card]
                )
                if not result or (isinstance(result, dict) and "error_msg" in result):
                    embed = discord.Embed(
                        title=title if i == 0 else None,
                        description=chunk,
                        color=cog.color_announce or 0xFFE000
                    )
                    if i == 0 and image_url:
                        embed.set_image(url=image_url)
                    embed.set_footer(text=footer_text)
                    await target_channel_obj.send(embed=embed)
                sent_any_embed = True

        if sent_any_embed and poll_obj:
            try:
                await target_channel_obj.send(poll=poll_obj)
            except Exception as e:
                await interaction.followup.send(embed=cog._create_embed(description=f"⚠️ Pengumuman terkirim, namun Polling gagal dikirim: {e}", color=cog.color_error), ephemeral=True)

    except Exception as e:
        if not sent_any_embed:
            await interaction.followup.send(embed=cog._create_embed(description=f"❌ Terjadi kesalahan saat mengirim pengumuman: {e}", color=cog.color_error), ephemeral=True)
        return

    if sent_any_embed:
        await interaction.followup.send(embed=cog._create_embed(description=f"✅ Pengumuman berhasil dikirim ke <#{target_channel_obj.id}>!", color=cog.color_success), ephemeral=True)
        await cog.log_action(original_ctx.guild, "📢 Pengumuman Baru Dibuat", {"Pengirim (Eksekutor)": original_ctx.author.mention, "Pengirim (Tampilan)": f"{username} ({profile_url if profile_url else 'Default'})", "Channel Target": f"<#{target_channel_obj.id}>", "Judul": title, "Panjang Pesan": f"{len(full_description)} karakter", "Fitur Tambahan": f"Ping Everyone: {'Ya' if ping_everyone else 'Tidak'} | Polling: {'Ya' if poll_obj else 'Tidak'}"}, cog.color_announce)
