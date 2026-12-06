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

genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))

log = logging.getLogger(__name__)

def truncate_text(text, limit=1000):
    text_str = str(text) if text else "Belum diatur"
    return f"{text_str[:limit]}..." if len(text_str) > limit else text_str
