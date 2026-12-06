import discord

from discord.ext import commands, tasks

from discord import app_commands

from typing import Optional, Literal

import json

import re

import os

import asyncio

import urllib.parse

import functools

import uuid

import aiohttp

import datetime

from functools import partial

import google.generativeai as genai

from google.api_core import exceptions as google_exceptions

from dotenv import load_dotenv

import base64

import tempfile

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

WIB_TZ = datetime.timezone(datetime.timedelta(hours=7))


def is_same_wib_day(ts, now_dt=None) -> bool:
    if not ts:
        return False
    try:
        val = float(ts)
    except (TypeError, ValueError):
        return False
    if val <= 0:
        return False
    ref_dt = now_dt or datetime.datetime.now(WIB_TZ)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=WIB_TZ)
    else:
        ref_dt = ref_dt.astimezone(WIB_TZ)
    return datetime.datetime.fromtimestamp(val, tz=WIB_TZ).date() == ref_dt.date()


def _extract_tiktok_timestamp(url: str) -> int:
    if not url:
        return 0
    clean_url = url.replace('\\', '').strip()
    m_vid = re.search(r'tiktok\.com/(?:@[\w.-]+/)?video/(\d{15,})', clean_url, re.IGNORECASE)
    if m_vid:
        try:
            return int(m_vid.group(1)) >> 32
        except Exception:
            pass
    try:
        import requests
        encoded_url = urllib.parse.quote(clean_url, safe="")
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        r = requests.get(f"https://www.tikwm.com/api/?url={encoded_url}", headers=headers, timeout=6)
        if r.status_code == 200:
            res_json = r.json()
            if res_json.get("code") == 0 and res_json.get("data"):
                d = res_json["data"]
                ct = int(d.get("create_time") or 0)
                if ct > 0:
                    return ct
                vid_str = str(d.get("id") or "")
                if vid_str.isdigit() and len(vid_str) >= 15:
                    return int(vid_str) >> 32
    except Exception:
        pass
    return 0


def _extract_instagram_timestamp(url: str) -> int:
    if not url:
        return 0
    clean_url = url.replace('\\', '').strip()
    try:
        import yt_dlp
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': True,
            'socket_timeout': 6,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=False)
            if info and info.get("timestamp"):
                return int(info.get("timestamp") or 0)
    except Exception:
        pass
    return 0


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

def _get_youtube_video_id(url):
    if not url: return None
    url = url.replace('\\', '')
    youtube_regex = r'(?:https?:\/\/)?(?:[a-zA-Z0-9-]+\.)?(?:youtube(?:-nocookie)?\.com\/(?:[^\/\n\s]+\/\S+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=|watch\?.*&v=|live\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})'
    match = re.search(youtube_regex, url)
    return match.group(1) if match else None

import emoji

def _extract_youtube_info(url, cookiefile_path=None):
    clean_url = url.replace('\\', '').strip()
    video_id = _get_youtube_video_id(clean_url)
    default_thumb = f"https://img.youtube.com/vi/{video_id}/maxresdefault.jpg" if video_id else None

    title = None
    description = ""
    thumbnail_url = default_thumb
    channel_name = None

    import requests
    import json
    import re

    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        r_html = requests.get(clean_url, headers=headers, timeout=6)
        if r_html.status_code == 200:
            html = r_html.text
            match = re.search(r'ytInitialPlayerResponse\s*=\s*({.+?});', html)
            if not match:
                match = re.search(r'var ytInitialPlayerResponse\s*=\s*({.+?});(?:var|</script>)', html)
            if match:
                try:
                    data = json.loads(match.group(1))
                    details = data.get('videoDetails', {})
                    raw_title = details.get('title')
                    if raw_title:
                        title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
                    desc = details.get('shortDescription')
                    if desc:
                        description = desc
                    if details.get('author'):
                        channel_name = details.get('author')
                    thumbs = details.get('thumbnail', {}).get('thumbnails', [])
                    if thumbs:
                        thumbnail_url = thumbs[-1].get('url', thumbnail_url)
                except Exception:
                    pass
    except Exception:
        pass

    if not title or not channel_name:
        try:
            r = requests.get(f"https://www.youtube.com/oembed?url={clean_url}&format=json", timeout=5)
            if r.status_code == 200:
                data = r.json()
                raw_title = data.get('title', '')
                if not raw_title and "html" in data:
                    t_match = re.search(r'title=["\'](.*?)["\']', data["html"])
                    if t_match:
                        raw_title = t_match.group(1)
                if raw_title and not title:
                    title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
                if data.get('author_name') and not channel_name:
                    channel_name = data.get('author_name')
                if data.get('thumbnail_url') and not thumbnail_url:
                    thumbnail_url = data.get('thumbnail_url')
        except Exception:
            pass

    if not title:
        try:
            import pytubefix
            yt = pytubefix.YouTube(clean_url, client='WEB')
            raw_title = yt.title if yt.title else ""
            if raw_title:
                title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
            if yt.description and not description:
                description = yt.description
            if yt.thumbnail_url and not thumbnail_url:
                thumbnail_url = yt.thumbnail_url
            if yt.author and not channel_name:
                channel_name = yt.author
        except Exception:
            pass

    if not title:
        try:
            import yt_dlp
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': True,
                'cachedir': '.yt-dlp-cache',
                'cookiefile': 'cookies.txt' if os.path.exists('cookies.txt') else None,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(clean_url, download=False)
                raw_title = info.get('title', '')
                if raw_title:
                    title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
                if info.get('description') and not description:
                    description = info.get('description')
                if info.get('uploader') and not channel_name:
                    channel_name = info.get('uploader')
                if info.get('thumbnail') and not thumbnail_url:
                    thumbnail_url = info.get('thumbnail')
        except Exception:
            pass

    return title, description, thumbnail_url, clean_url, channel_name

def _extract_tiktok_info(url):
    clean_url = url.replace('\\', '').strip()
    title = None
    description = ""
    thumbnail_url = None
    creator = None
    video_id = None

    import requests

    try:
        encoded_url = urllib.parse.quote(clean_url, safe="")
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        r = requests.get(f"https://www.tikwm.com/api/?url={encoded_url}", headers=headers, timeout=8)
        if r.status_code == 200:
            res_json = r.json()
            if res_json.get("code") == 0 and res_json.get("data"):
                d = res_json["data"]
                video_id = str(d.get("id") or "")
                raw_title = d.get("title") or ""
                if raw_title:
                    title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
                    description = title
                creator = d.get("author", {}).get("unique_id") or d.get("author", {}).get("nickname") or ""
                thumbnail_url = d.get("cover") or d.get("origin_cover")
    except Exception:
        pass

    if not title or not thumbnail_url:
        try:
            import yt_dlp
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': True,
                'socket_timeout': 8,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(clean_url, download=False)
                if info:
                    if not title:
                        raw_title = info.get("title") or ""
                        if raw_title:
                            title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
                            description = title
                    if not creator:
                        creator = info.get("uploader") or info.get("creator") or ""
                    if not thumbnail_url:
                        thumbnail_url = info.get("thumbnail")
                    if not video_id:
                        video_id = str(info.get("id") or "")
        except Exception:
            pass

    return title, description, thumbnail_url, clean_url, creator

def _extract_instagram_info(url):
    clean_url = url.replace('\\', '').strip()
    title = None
    description = ""
    thumbnail_url = None
    creator = None
    try:
        import yt_dlp
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': True,
            'socket_timeout': 8,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=False)
            if info:
                raw_title = info.get("title") or info.get("description") or ""
                if raw_title:
                    title = " ".join(emoji.replace_emoji(raw_title, replace='').split())
                    description = title
                creator = info.get("uploader") or info.get("channel") or ""
                thumbnail_url = info.get("thumbnail")
    except Exception:
        pass
    return title, description, thumbnail_url, clean_url, creator

TYPE_LABELS = {
    "live": "Live Streaming YouTube",
    "upload": "Video Baru YouTube",
    "premier": "Premiere YouTube",
    "shorts": "YouTube Shorts",
    "tiktok": "Video TikTok",
    "tiktok_live": "TikTok Live",
    "instagram": "Post atau Reels Instagram",
    "instagram_live": "Instagram Live",
}
