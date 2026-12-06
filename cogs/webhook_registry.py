"""Registry pesan webhook yang dikirim bot.

Sebelum bot mengirim lewat webhook, ia mencatat "ekspektasi" untuk webhook itu.
Guard memakai catatan ini untuk membedakan pesan bot sendiri dengan pesan pihak
lain yang memakai URL webhook bot (indikasi kredensial bocor).
"""

import threading
import time

EXPECT_SECONDS = 90

_lock = threading.Lock()

_expect = {}


def _prune_locked(now):
    stale = [key for key, value in _expect.items() if now > value[1]]
    for key in stale:
        _expect.pop(key, None)


def expect_message(webhook_id, seconds=EXPECT_SECONDS):
    if not webhook_id:
        return
    now = time.time()
    with _lock:
        _prune_locked(now)
        entry = _expect.get(str(webhook_id))
        count = entry[0] if entry else 0
        _expect[str(webhook_id)] = (count + 1, now + seconds)


def register_message(webhook_id, message_id):
    if webhook_id:
        expect_message(webhook_id)


def is_bot_message(webhook_id, message_id=None):
    if not webhook_id:
        return False
    now = time.time()
    with _lock:
        _prune_locked(now)
        entry = _expect.get(str(webhook_id))
        if not entry:
            return False
        count, expiry = entry
        if now > expiry or count <= 0:
            _expect.pop(str(webhook_id), None)
            return False
        if count == 1:
            _expect.pop(str(webhook_id), None)
        else:
            _expect[str(webhook_id)] = (count - 1, expiry)
        return True


def pending(webhook_id):
    with _lock:
        entry = _expect.get(str(webhook_id))
        return entry[0] if entry else 0
