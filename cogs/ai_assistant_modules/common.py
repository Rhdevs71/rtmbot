import discord

from discord.ext import commands, tasks

from discord import app_commands

import json

import random

import asyncio

import copy

import os

import time

from datetime import datetime, timedelta, timezone

import google.generativeai as genai

from google.generativeai.types import HarmCategory, HarmBlockThreshold

from google.api_core import exceptions as google_exceptions

from google import genai as new_genai

from google.genai import types as genai_types

import logging

import re

import aiohttp

import io

import urllib.parse

from typing import Optional, Union, List

from PIL import Image

from collections import deque

from cogs import webhook_registry

from pymongo import MongoClient

import difflib

import ipaddress

import socket

logging.basicConfig(level=logging.INFO, format='%(asctime)s:%(levelname)s:%(name)s: %(message)s')

log = logging.getLogger('AIAssistant')

logging.getLogger('google.genai').setLevel(logging.ERROR)

GEMINI_MODELS = [
    'gemini-2.5-flash',
    'gemini-2.0-flash',
    'gemini-1.5-flash',
    'gemini-2.5-flash-lite',
    'gemini-3-flash-preview',
    'gemini-3.1-flash-lite-preview'
]

DISCORD_MSG_LIMIT = 2000

RIDDLE_ROUND_SECONDS = 300

MAX_IMAGE_DOWNLOAD_BYTES = 8 * 1024 * 1024

WIB = timezone(timedelta(hours=7))

CACHE_FILE_PATH = 'data/gemini_cache.json'

BRAIN_FILE_PATH = 'data/jarkasih_brain.json'

LEARNED_FILE_PATH = 'data/jarkasih_learned.json'

LEARN_CONFIG_PATH = 'data/learn_config.json'

AUTO_CONFIG_PATH = 'data/jarkasih_auto.json'

SCHEDULE_FILE_PATH = 'data/jarkasih_schedules.json'

PERSONAS_FILE_PATH = 'data/personas.json'

PENDING_ACTIONS_FILE = 'data/pending_actions.json'

SETTINGS_FILE = 'data/settings.json'

FILTERS_FILE = 'data/filters.json'

CYBER_CONFIG_FILE = 'data/cyber_config.json'

CYBER_LEARNED_FILE = 'data/cyber_learned.json'

RIDDLE_BANK_PATH = 'data/raka_riddle_bank.json'

RIDDLE_STATE_PATH = 'data/raka_riddle_state.json'

URL_REGEX = re.compile(r'https?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*(),]|%[0-9a-fA-F][0-9a-fA-F])+', re.IGNORECASE)

IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp')

KNOWN_IMAGE_DOMAINS = (
    'cdn.discordapp.com',
    'media.discordapp.net',
    'images-ext-1.discordapp.net',
    'images-ext-2.discordapp.net',
    'i.imgur.com',
    'tenor.com'
)

mongo_client = None

mongo_db = None

mongo_col = None

from core.gemini_keys import (
    GeminiKeyRing,
    is_invalid_api_key_error,
    is_rate_limit_error,
    load_gemini_api_keys,
)

API_KEYS = load_gemini_api_keys()
_KEY_RING = GeminiKeyRing(API_KEYS, configure_cb=lambda k: genai.configure(api_key=k))
current_key_idx = _KEY_RING.current_idx

def configure_genai():
    global current_key_idx
    _KEY_RING.configure_current()
    current_key_idx = _KEY_RING.current_idx

def rotate_api_key(mark_invalid: bool = False):
    global current_key_idx
    rotated = _KEY_RING.rotate(mark_invalid=mark_invalid)
    current_key_idx = _KEY_RING.current_idx
    return rotated

def get_genai_client():
    global current_key_idx
    key_to_use = _KEY_RING.current_key()
    current_key_idx = _KEY_RING.current_idx
    if key_to_use:
        return new_genai.Client(api_key=key_to_use)
    return new_genai.Client()

def extract_candidate_image_urls(text: str) -> list:
    """
    Ekstrak URL dari teks pesan yang berpotensi merupakan direct media/gambar.
    Dukungan:
    - URL dengan path berakhiran ekstensi gambar (.jpg, .png, dll) meski ada query string (?ex=...&hm=...)
    - URL dari CDN media populer (Discord CDN, Imgur, Tenor, dll)
    - URL dengan kata kunci path gambar (/attachments/, /images/, /photos/, /media/, dll)
    - Format query parameter (?format=jpg, dll)
    """
    if not text:
        return []
    raw_urls = re.findall(r'https?://[^\s<>"]+', text)
    candidates = []
    seen = set()
    for raw_url in raw_urls:
        clean_url = raw_url.rstrip('.,);!?\'"')
        if clean_url in seen:
            continue
        seen.add(clean_url)
        try:
            parsed = urllib.parse.urlparse(clean_url)
            path = parsed.path.lower()
            netloc = parsed.netloc.lower()

            if any(path.endswith(ext) for ext in IMAGE_EXTENSIONS):
                candidates.append(clean_url)
                continue

            if any(domain in netloc for domain in KNOWN_IMAGE_DOMAINS):
                candidates.append(clean_url)
                continue

            if any(hint in path for hint in ('/attachments/', '/images/', '/img/', '/photos/', '/media/')):
                candidates.append(clean_url)
                continue

            query = parsed.query.lower()
            if any(f"format={ext[1:]}" in query for ext in IMAGE_EXTENSIONS):
                candidates.append(clean_url)
                continue
        except Exception:
            continue
    return candidates[:3]

def is_safe_public_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ('http', 'https'):
            return False
        hostname = parsed.hostname
        if not hostname:
            return False
        low_host = hostname.lower()
        if low_host in ('localhost', '127.0.0.1', '::1', '0.0.0.0', '169.254.169.254'):
            return False
        if low_host.endswith('.local') or low_host.endswith('.internal'):
            return False
        addr_info = socket.getaddrinfo(hostname, None)
        for family, _, _, _, sockaddr in addr_info:
            ip_str = sockaddr[0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False
        return True
    except Exception:
        return False

async def async_is_safe_public_url(url: str) -> bool:
    return await asyncio.to_thread(is_safe_public_url, url)

async def fetch_image_from_url(url: str, session: aiohttp.ClientSession = None) -> Optional[Image.Image]:
    """
    Mengunduh gambar dari direct URL secara asinkron dan aman.
    Mendukung MIME sniffing (Content-Type: image/*), batasan buffer max 8MB,
    dan timeout 3.5 detik.
    """
    if not await async_is_safe_public_url(url):
        log.warning(f"[SSRF_BLOCK] Blocked unsafe image URL: {url}")
        return None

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
                log.info(f"[URL_IMG_READ] Status {resp.status} for {url}")
                return None

            content_type = resp.headers.get("Content-Type", "").lower()
            parsed_path = urllib.parse.urlparse(url).path.lower()
            has_img_ext = any(parsed_path.endswith(ext) for ext in IMAGE_EXTENSIONS)
            is_image_mime = content_type.startswith("image/")

            if not is_image_mime and not has_img_ext:
                log.info(f"[URL_IMG_READ] Skipped non-image Content-Type: '{content_type}' for {url}")
                return None

            content_length = resp.headers.get("Content-Length")
            if content_length and int(content_length) > MAX_IMAGE_DOWNLOAD_BYTES:
                log.warning(f"[URL_IMG_READ] Image too large ({content_length} bytes) for {url}")
                return None

            buffer = bytearray()
            async for chunk in resp.content.iter_chunked(64 * 1024):
                buffer.extend(chunk)
                if len(buffer) > MAX_IMAGE_DOWNLOAD_BYTES:
                    log.warning(f"[URL_IMG_READ] Stream exceeded 8MB for {url}")
                    return None

            if not buffer:
                return None

            def _process_image_bytes(b_data):
                img = Image.open(io.BytesIO(b_data))
                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')
                img.thumbnail((800, 800))
                return img

            img = await asyncio.to_thread(_process_image_bytes, bytes(buffer))
            log.info(f"[URL_IMG_READ] OK fetched image from {url} (size={len(buffer)} bytes, dims={img.size})")
            return img
    except asyncio.TimeoutError:
        log.warning(f"[URL_IMG_READ] Timeout downloading {url}")
        return None
    except Exception as e:
        log.error(f"[URL_IMG_READ] Error fetching {url}: {e}")
        return None
    finally:
        if close_session:
            await session.close()

async def fetch_url_metadata(url: str, session: aiohttp.ClientSession = None) -> Optional[dict]:
    if not await async_is_safe_public_url(url):
        log.warning(f"[SSRF_BLOCK] Blocked unsafe metadata URL: {url}")
        return None

    close_session = False
    if session is None:
        timeout = aiohttp.ClientTimeout(total=3.0, connect=1.5)
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        session = aiohttp.ClientSession(timeout=timeout, headers=headers)
        close_session = True

    try:
        parsed = urllib.parse.urlparse(url)
        netloc = parsed.netloc.lower()
        if "youtube.com" in netloc or "youtu.be" in netloc:
            encoded_u = urllib.parse.quote(url, safe='')
            oembed_url = f"https://www.youtube.com/oembed?url={encoded_u}&format=json"
            async with session.get(oembed_url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    title = data.get("title")
                    author = data.get("author_name")
                    if title:
                        return {
                            "type": "youtube",
                            "url": url,
                            "title": title,
                            "author": author or "YouTube Creator"
                        }
        async with session.get(url, allow_redirects=True) as resp:
            if resp.status == 200:
                html_text = await resp.text(errors="ignore")
                m_og_title = re.search(r'property=["\']og:title["\']\s+content=["\']([^"\']+)["\']', html_text, re.IGNORECASE) or re.search(r'content=["\']([^"\']+)["\']\s+property=["\']og:title["\']', html_text, re.IGNORECASE)
                m_title = re.search(r'<title[^>]*>(.*?)</title>', html_text, re.IGNORECASE | re.DOTALL)
                title = m_og_title.group(1).strip() if m_og_title else (m_title.group(1).strip() if m_title else None)
                if title:
                    title = " ".join(title.split())
                    return {
                        "type": "web",
                        "url": url,
                        "title": title[:200],
                        "author": None
                    }
        return None
    except Exception:
        return None
    finally:
        if close_session:
            await session.close()

async def resolve_url_preview_context(content: str) -> str:
    if not content:
        return ""
    urls = re.findall(r'https?://[^\s<>"\')]+', content)
    if not urls:
        return ""
    results = []
    timeout = aiohttp.ClientTimeout(total=3.5, connect=1.5)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        for u in urls[:2]:
            clean_u = u.rstrip(".,;!?")
            meta = await fetch_url_metadata(clean_u, session=session)
            if meta and meta.get("title"):
                t_str = f"- URL: {meta['url']}\n  Judul: \"{meta['title']}\""
                if meta.get("author"):
                    t_str += f"\n  Channel/Pembuat: \"{meta['author']}\""
                results.append(t_str)
    if results:
        joined = "\n".join(results)
        return f"\n[INFORMASI KONTEN LINK/YOUTUBE DALAM PESAN]:\n{joined}\n(Gunakan informasi judul/channel di atas untuk menjawab dan menjelaskan isi video secara akurat tanpa halusinasi action!)\n"
    return ""

def clean_ai_chat_response(text: str, bot_user: Optional[discord.User] = None) -> str:
    if not text:
        return ""
    cleaned = text.strip()
    if bot_user:
        b_uid = str(bot_user.id)
        b_disp = bot_user.display_name
        b_name = bot_user.name
        cleaned = re.sub(rf'<@!?{b_uid}>', '', cleaned)
        cleaned = re.sub(rf'@?{re.escape(b_disp)}\b', '', cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(rf'@?{re.escape(b_name)}\b', '', cleaned, flags=re.IGNORECASE)
    preamble_pattern = r'^(?:[\*_~`\s]*(?:siap|baik|tentu|oke)[,\s]+(?:tuan|bos|bang|admin|master)[^\n]*\n*)+'
    cleaned = re.sub(preamble_pattern, '', cleaned, flags=re.IGNORECASE).strip()

    if '\n' in cleaned:
        lines = [line.strip() for line in cleaned.split('\n') if line.strip()]
        if len(lines) > 1:
            first_lower = lines[0].lower().strip('*_~`')
            is_servant_preamble = (
                any(first_lower.startswith(w) for w in ['siap, tuan', 'siap tuan', 'siap, bos', 'siap bos', 'baik, tuan', 'baik tuan', 'baik, bos', 'baik bos']) or
                ('langsung gue gas' in first_lower) or
                ('langsung gw gas' in first_lower)
            )
            if is_servant_preamble:
                cleaned = '\n\n'.join(lines[1:]).strip()

    cleaned = re.sub(r'\$\$[A-Z0-9_]+:.*?\$\$', '', cleaned, flags=re.IGNORECASE | re.DOTALL).strip()
    cleaned = re.sub(r'\$\$.*?\$\$', '', cleaned, flags=re.DOTALL).strip()
    cleaned = re.sub(r'(?:^|\n)\s*ACTION_[A-Z0-9_]+:[^\n]*', '', cleaned, flags=re.IGNORECASE).strip()
    return cleaned

def get_learned_path(guild_id):
    return f'data/learned_{guild_id}.json'

def load_json_file(path, default):
    if mongo_col is not None:
        try:
            doc = mongo_col.find_one({"_id": path})
            if doc and "data" in doc:
                return doc["data"]
        except Exception:
            pass
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f: json.dump(default, f, indent=4)
        return default
    try:
        with open(path, 'r', encoding='utf-8') as f: return json.load(f)
    except:
        return default

def normalize_riddle_answer(value):
    return re.sub(r'[^a-z0-9]+', ' ', value.casefold()).strip()

def save_json_file(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f: json.dump(data, f, indent=4)
    except Exception:
        pass
    if mongo_col is not None:
        try:
            mongo_col.update_one(
                {"_id": path},
                {"$set": {"data": data, "updated_at": time.time()}},
                upsert=True
            )
        except Exception:
            pass

async def send_long_message(ctx_or_channel, text):
    for chunk in [text[i:i+DISCORD_MSG_LIMIT] for i in range(0, len(text), DISCORD_MSG_LIMIT)]:
        await ctx_or_channel.send(chunk)

async def generate_smart_response(content_payload, enable_search=True):
    safety_settings = {
        HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_ONLY_HIGH,
        HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
    }
    new_safety_settings = [
        genai_types.SafetySetting(
            category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            threshold=genai_types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
        ),
        genai_types.SafetySetting(
            category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
        genai_types.SafetySetting(
            category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
        genai_types.SafetySetting(
            category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
    ]
    last_err = None
    safety_errors = 0
    total_models = len(GEMINI_MODELS)
    for model_name in GEMINI_MODELS:
        attempts_per_model = max(1, len(API_KEYS))
        for _ in range(attempts_per_model):
            try:
                client = get_genai_client()
                config = None
                if enable_search and ('flash' in model_name.lower()):
                    config = genai_types.GenerateContentConfig(
                        tools=[genai_types.Tool(google_search=genai_types.GoogleSearch())],
                        temperature=0.7,
                        safety_settings=new_safety_settings,
                        automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(disable=True)
                    )
                else:
                    config = genai_types.GenerateContentConfig(
                        temperature=0.7,
                        safety_settings=new_safety_settings,
                        automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(disable=True)
                    )
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=content_payload,
                    config=config
                )
                try:
                    if not response.candidates:
                        raise Exception("SAFETY_BLOCK")
                    _ = response.text
                    return response
                except ValueError as ve:
                    if "candidates is empty" in str(ve).lower() or (response.candidates and response.candidates[0].finish_reason and response.candidates[0].finish_reason.name == 'SAFETY'):
                        raise Exception("SAFETY_BLOCK")
                    raise Exception(f"AI format error: {ve}")
            except Exception as e:
                err_str = str(e).lower()
                if "safety_block" in err_str:
                    last_err = e
                    safety_errors += 1
                    break

                if is_invalid_api_key_error(e):
                    last_err = e
                    if rotate_api_key(mark_invalid=True):
                        continue
                    break

                if is_rate_limit_error(e) or isinstance(e, google_exceptions.ResourceExhausted):
                    last_err = e
                    if rotate_api_key():
                        await asyncio.sleep(1)
                        continue
                    break

                try:
                    configure_genai()
                    model = genai.GenerativeModel(model_name)
                    legacy_res = await model.generate_content_async(content_payload, safety_settings=safety_settings)
                    if legacy_res.candidates and legacy_res.text:
                        return legacy_res
                except Exception as leg_err:
                    if is_invalid_api_key_error(leg_err):
                        last_err = leg_err
                        if rotate_api_key(mark_invalid=True):
                            continue
                    elif is_rate_limit_error(leg_err) or isinstance(leg_err, google_exceptions.ResourceExhausted):
                        last_err = leg_err
                        if rotate_api_key():
                            await asyncio.sleep(1)
                            continue

                last_err = e
                break
    if safety_errors >= total_models:
        raise Exception("SAFETY_BLOCK")
    raise Exception(f"API Error setelah rotasi: {last_err}")


async def generate_fast_response(prompt, models=None, temperature=0.85):
    """Ambil satu balasan teks memakai daftar model assistant + rotasi API key.

    Berbeda dari generate_smart_response: tanpa Google Search, tanpa SDK legacy,
    dan memutar API key pada setiap kegagalan sebelum pindah model.
    """
    model_list = list(models or GEMINI_MODELS)
    key_total = max(1, len(API_KEYS))
    last_error = None
    for model_name in model_list:
        for _ in range(key_total):
            try:
                client = get_genai_client()
                config = genai_types.GenerateContentConfig(
                    temperature=temperature,
                    automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(disable=True)
                )
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config
                )
                text = (response.text or "").strip()
                if text:
                    log.info("generate_fast_response: model=%s key_index=%s", model_name, current_key_idx)
                    return text
                raise RuntimeError("respons kosong")
            except Exception as error:
                last_error = error
                rotate_api_key(mark_invalid=is_invalid_api_key_error(error))
                continue
    raise RuntimeError(f"Semua model gagal: {last_error}")


class SafeFormatDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"
