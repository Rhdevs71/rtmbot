import asyncio

import html as html_lib

from html.parser import HTMLParser

import json

import os

import re

import urllib.parse

import uuid

import xml.etree.ElementTree as ET

from datetime import datetime, timezone, timedelta

import aiohttp

import discord

from discord import app_commands

from discord.ext import commands, tasks

from typing import Optional, Literal

import google.generativeai as genai

from google.api_core import exceptions as google_exceptions

from dotenv import load_dotenv

from cogs.v2_layout import build_v2_card, send_v2_message

load_dotenv()

API_KEYS = []

default_key = os.getenv("GOOGLE_API_KEY")

if default_key:
    API_KEYS.append(default_key)

for i in range(1, 10):
    extra_key = os.getenv(f"GOOGLE_API_KEY_{i}")
    if extra_key and extra_key not in API_KEYS:
        API_KEYS.append(extra_key)

current_key_idx = 0

def configure_genai():
    global current_key_idx
    if API_KEYS:
        genai.configure(api_key=API_KEYS[current_key_idx])

def rotate_api_key():
    global current_key_idx
    if len(API_KEYS) > 1:
        current_key_idx = (current_key_idx + 1) % len(API_KEYS)
        configure_genai()
        return True
    return False

configure_genai()

def clean_ai_hype_text(text: str) -> str:
    if not text:
        return ""
    text = text.strip().strip('"\'`')
    preamble_patterns = [
        r'^(?:[\*_~`\s]*(?:siap|tentu|oke|baik|halo|berikut(?:\sadalah)?|ini(?:\sdia)?|teks|pengumuman|notifikasi)[^\n:]*:[ \t\r\f\v\*_~`]*\n*)+',
    ]
    for pattern in preamble_patterns:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE).strip()
    if '\n' in text:
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        if len(lines) > 1:
            first_line_clean = lines[0].strip().strip('*_~`')
            first_line_lower = first_line_clean.lower()
            is_filler = (
                ':' in lines[0] or
                'teks pengumuman' in first_line_lower or
                'ini dia' in first_line_lower or
                first_line_lower in ['siap!', 'tentu!', 'oke!', 'baik!']
            )
            if is_filler and any(w in first_line_lower for w in ['siap', 'tentu', 'oke', 'baik', 'berikut', 'ini dia', 'pengumuman', 'notifikasi']):
                text = '\n\n'.join(lines[1:]).strip()
    return text.strip('"\'`').strip()

def clean_hyperlink_title(raw_title: str) -> str:
    if not raw_title:
        return ""
    try:
        import emoji
        cleaned = emoji.replace_emoji(str(raw_title), replace='')
    except Exception:
        cleaned = str(raw_title)
    cleaned = re.sub(r'[\[\]]', '', cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned

def normalize_tiktok_username(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).strip()
    if "?" in text:
        text = text.split("?")[0]
    m = re.search(r'@([a-zA-Z0-9_.-]+)', text)
    if m:
        return m.group(1).lower().rstrip("/")
    if "tiktok.com" in text:
        parts = [p for p in text.rstrip("/").split("/") if p]
        if parts:
            candidate = parts[-1].lstrip("@")
            if candidate and not candidate.startswith("http") and "tiktok.com" not in candidate:
                return candidate.lower()
    clean = text.lstrip("@").strip().lower()
    clean = clean.split("/")[0]
    return clean

async def async_resolve_tiktok_username(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).strip()
    clean = normalize_tiktok_username(text)
    if clean and ("tiktok.com" not in clean and not clean.startswith("http")):
        return clean
    if "tiktok.com" in text:
        try:
            from curl_cffi import requests as cffi_requests
            def _resolve_url(target_url: str):
                with cffi_requests.Session(impersonate="chrome") as s:
                    resp = s.head(target_url, allow_redirects=True, timeout=8)
                    return resp.url
            final_url = await asyncio.to_thread(_resolve_url, text)
            resolved_clean = normalize_tiktok_username(final_url)
            if resolved_clean:
                return resolved_clean
        except Exception:
            pass
    return clean

def _get_proxy_for_platform(platform: str) -> Optional[str]:
    if platform == "instagram":
        return os.getenv("IG_PROXY") or os.getenv("SOCIAL_PROXY") or os.getenv("HTTPS_PROXY")
    elif platform == "tiktok":
        return os.getenv("TT_PROXY") or os.getenv("SOCIAL_PROXY") or os.getenv("HTTPS_PROXY")
    elif platform == "youtube":
        return os.getenv("YT_PROXY") or os.getenv("SOCIAL_PROXY") or os.getenv("HTTPS_PROXY")
    return os.getenv("SOCIAL_PROXY") or os.getenv("HTTPS_PROXY")

def _ig_pk_to_shortcode(pk_val) -> str:
    try:
        pk = int(str(pk_val).replace("POLARIS_", "").strip())
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        shortcode = ""
        while pk > 0:
            pk, rem = divmod(pk, 64)
            shortcode = alphabet[rem] + shortcode
        return shortcode
    except Exception:
        return str(pk_val)

def normalize_instagram_username(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).strip()
    if "?" in text:
        text = text.split("?")[0]
    m = re.search(r'@([a-zA-Z0-9_.-]+)', text)
    if m:
        return m.group(1).lower().rstrip("/")
    if "instagram.com" in text:
        clean_url = text.rstrip("/")
        parts = [p for p in clean_url.split("/") if p]
        if parts:
            cand = parts[-1].lstrip("@")
            if cand and not cand.startswith("http") and "instagram.com" not in cand and cand not in ("p", "reel", "reels", "tv", "stories"):
                return cand.lower()
    clean = text.lstrip("@").strip().lower()
    clean = clean.split("/")[0]
    return clean

async def async_resolve_instagram_username(raw: str) -> str:
    if not raw:
        return ""
    text = str(raw).strip()
    norm = normalize_instagram_username(text)
    if norm and ("instagram.com" not in norm and not norm.startswith("http")):
        return norm
    if "instagram.com" in text:
        m_post = re.search(r'instagram\.com\/(?:p|reel|reels|tv)\/([A-Za-z0-9_-]+)', text)
        if m_post:
            shortcode = m_post.group(1)
            try:
                import instaloader
                def _get_owner(sc: str):
                    L = instaloader.Instaloader(quiet=True)
                    post = instaloader.Post.from_shortcode(L.context, sc)
                    return post.owner_username
                owner = await asyncio.to_thread(_get_owner, shortcode)
                if owner:
                    return owner.lower()
            except Exception:
                pass
        try:
            from curl_cffi import requests as cffi_requests
            def _resolve_ig_url(target_url: str):
                with cffi_requests.Session(impersonate="chrome") as s:
                    resp = s.head(target_url, allow_redirects=True, timeout=8)
                    return resp.url
            final_url = await asyncio.to_thread(_resolve_ig_url, text)
            resolved_clean = normalize_instagram_username(final_url)
            if resolved_clean:
                return resolved_clean
        except Exception:
            pass
    return norm


class _MetaTagExtractor(HTMLParser):
    def __init__(self, targets: set):
        super().__init__(convert_charrefs=True)
        self.targets = targets
        self.values = {}
        self.done = False

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        t_low = tag.lower()
        if t_low == "body":
            self.done = True
            return
        if t_low != "meta":
            return
        prop = ""
        name = ""
        content = ""
        for k, v in attrs:
            if not k or v is None:
                continue
            kl = k.lower()
            if kl == "property":
                prop = v.strip().lower()
            elif kl == "name":
                name = v.strip().lower()
            elif kl == "content":
                content = v.strip()
        if not content:
            return
        for key in (prop, name):
            if key and key in self.targets and key not in self.values:
                self.values[key] = html_lib.unescape(content)
        if len(self.values) >= len(self.targets):
            self.done = True


def extract_meta_content(html_text: str, *prop_names: str) -> str:
    if not html_text or not prop_names:
        return ""
    head_idx = html_text.find("</head>")
    if head_idx == -1:
        head_idx = html_text.find("</HEAD>")
    snippet = html_text[:head_idx + 7] if head_idx != -1 else html_text[:131072]
    if len(snippet) > 131072:
        snippet = snippet[:131072]
    ordered = [p.strip().lower() for p in prop_names if p]
    if not ordered:
        return ""
    parser = _MetaTagExtractor(set(ordered))
    try:
        parser.feed(snippet)
        parser.close()
    except Exception:
        pass
    for key in ordered:
        val = parser.values.get(key)
        if val:
            return val
    return ""


WIB_TZ = timezone(timedelta(hours=7))


def is_same_wib_day(ts, now_dt=None) -> bool:
    if not ts:
        return False
    try:
        val = float(ts)
    except (TypeError, ValueError):
        return False
    if val <= 0:
        return False
    ref_dt = now_dt or datetime.now(WIB_TZ)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=WIB_TZ)
    else:
        ref_dt = ref_dt.astimezone(WIB_TZ)
    return datetime.fromtimestamp(val, tz=WIB_TZ).date() == ref_dt.date()


def parse_relative_wib_timestamp(text: str, now_dt=None) -> int:
    if not text:
        return 0
    ref_dt = now_dt or datetime.now(WIB_TZ)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=WIB_TZ)
    else:
        ref_dt = ref_dt.astimezone(WIB_TZ)
    low = str(text).strip().lower()
    if any(tok in low for tok in ("baru saja", "just now", "moments ago")):
        return int(ref_dt.timestamp())
    m = re.search(
        r"(\d+)\s*(detik|second|sec|menit|minute|min|jam|hour|hr|hari|day|minggu|week|bulan|month|tahun|year)",
        low,
    )
    if not m:
        return 0
    num = int(m.group(1))
    unit = m.group(2)
    if unit in ("detik", "second", "sec"):
        delta = timedelta(seconds=num)
    elif unit in ("menit", "minute", "min"):
        delta = timedelta(minutes=num)
    elif unit in ("jam", "hour", "hr"):
        delta = timedelta(hours=num)
    elif unit in ("hari", "day"):
        delta = timedelta(days=num)
    elif unit in ("minggu", "week"):
        delta = timedelta(weeks=num)
    elif unit in ("bulan", "month"):
        delta = timedelta(days=num * 30)
    else:
        delta = timedelta(days=num * 365)
    return int((ref_dt - delta).timestamp())


async def run_in_cog_pool(cog, func, *args):
    runner = getattr(cog, "_run_blocking", None)
    if runner:
        return await runner(func, *args)
    return await asyncio.to_thread(func, *args)


class _SilentYDLLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass
