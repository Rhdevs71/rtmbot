"""Penyimpanan rahasia terenkripsi untuk webhook.

Nilai webhook disegel dengan Fernet (AES-CBC + HMAC) sebelum ditulis ke JSON
maupun MongoDB, dan dibuka kembali hanya di memori saat bot memakainya.
Kunci diturunkan dari passphrase di environment sehingga isinya bebas.
"""

import base64
import copy
import json
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ENV_NAMES = ("WEBHOOK_KEY", "WH_KEY")

ENV_NAMES_OLD = ("WEBHOOK_KEY_OLD", "WH_KEY_OLD")

PREFIX = "enc:v1:"

PROJECT_SALT = b"rtmbot.webhook.secret.v1"

ITERATIONS = 200_000

WEBHOOK_FIELD = "announcement_webhooks"


class SecretKeyMissing(RuntimeError):
    pass


class SecretContextMismatch(RuntimeError):
    pass


class SecretDecryptError(RuntimeError):
    pass


def get_passphrase():
    for name in ENV_NAMES:
        candidate = os.getenv(name)
        if candidate and candidate.strip():
            return candidate.strip()
    return None


def is_key_configured():
    return get_passphrase() is not None


def get_passphrases():
    phrases = []
    current = get_passphrase()
    if current:
        phrases.append(current)
    for name in ENV_NAMES_OLD:
        candidate = os.getenv(name)
        if candidate and candidate.strip() and candidate.strip() not in phrases:
            phrases.append(candidate.strip())
    return phrases


def build_cipher(passphrase=None):
    phrase = passphrase or get_passphrase()
    if not phrase:
        raise SecretKeyMissing("WEBHOOK_KEY belum diatur di environment")
    derivation = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=PROJECT_SALT, iterations=ITERATIONS)
    return Fernet(base64.urlsafe_b64encode(derivation.derive(phrase.encode("utf-8"))))


def is_encrypted(value):
    return isinstance(value, str) and value.startswith(PREFIX)


def user_context(guild_id, channel_id):
    return str(guild_id) + ":" + str(channel_id)


def encrypt_secret(plaintext, context=""):
    if not isinstance(plaintext, str) or not plaintext.strip():
        raise ValueError("nilai yang dienkripsi harus berupa string tidak kosong")
    payload = json.dumps({"c": context, "v": plaintext}, separators=(",", ":"), ensure_ascii=False)
    return PREFIX + build_cipher().encrypt(payload.encode("utf-8")).decode("ascii")


def decrypt_secret(value, context=""):
    if not is_encrypted(value):
        return value
    token = value[len(PREFIX):].encode("ascii")
    raw = None
    for phrase in get_passphrases():
        try:
            raw = build_cipher(phrase).decrypt(token)
            break
        except InvalidToken:
            continue
    if raw is None:
        raise SecretDecryptError("kunci salah atau data rusak")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise SecretDecryptError("payload terenkripsi tidak valid") from error
    stored_context = payload.get("c", "")
    if context and stored_context and stored_context != context:
        raise SecretContextMismatch("ciphertext milik konteks lain")
    return payload.get("v", "")


def seal_settings(settings):
    if not isinstance(settings, dict):
        return settings, 0
    sealed = copy.deepcopy(settings)
    if not is_key_configured():
        return sealed, 0
    changed = 0
    for guild_id, guild_settings in sealed.items():
        if not isinstance(guild_settings, dict):
            continue
        hooks = guild_settings.get(WEBHOOK_FIELD)
        if not isinstance(hooks, dict):
            continue
        for channel_id, url in list(hooks.items()):
            if not isinstance(url, str) or not url.strip() or is_encrypted(url):
                continue
            hooks[channel_id] = encrypt_secret(url, user_context(guild_id, channel_id))
            changed += 1
    return sealed, changed


def open_settings(settings):
    if not isinstance(settings, dict):
        return settings
    if not is_key_configured():
        return settings
    for guild_id, guild_settings in settings.items():
        if not isinstance(guild_settings, dict):
            continue
        hooks = guild_settings.get(WEBHOOK_FIELD)
        if not isinstance(hooks, dict):
            continue
        for channel_id, url in list(hooks.items()):
            if not is_encrypted(url):
                continue
            try:
                hooks[channel_id] = decrypt_secret(url, user_context(guild_id, channel_id))
            except (SecretDecryptError, SecretContextMismatch):
                continue
    return settings


def count_plaintext_webhooks(settings):
    if not isinstance(settings, dict):
        return 0
    total = 0
    for guild_settings in settings.values():
        if not isinstance(guild_settings, dict):
            continue
        hooks = guild_settings.get(WEBHOOK_FIELD)
        if not isinstance(hooks, dict):
            continue
        total += sum(1 for url in hooks.values() if isinstance(url, str) and url.strip() and not is_encrypted(url))
    return total
