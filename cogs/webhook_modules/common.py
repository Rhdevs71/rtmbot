import discord

from discord.ext import commands, tasks

import json

import uuid

import asyncio

import os

from datetime import datetime, timedelta

import logging

import pytz

import re

from cogs import webhook_registry

import google.generativeai as genai

logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s: %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

from core.gemini_keys import load_gemini_api_keys

_wh_keys = load_gemini_api_keys()
if _wh_keys:
    genai.configure(api_key=_wh_keys[0])

log = logging.getLogger(__name__)

def truncate_text(text, limit=1000):
    text_str = str(text) if text else "Belum diatur"
    return f"{text_str[:limit]}..." if len(text_str) > limit else text_str
