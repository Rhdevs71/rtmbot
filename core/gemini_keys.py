import logging
import os
from typing import Callable, Optional

log = logging.getLogger(__name__)


def load_gemini_api_keys() -> list[str]:
    """Muat daftar API key Gemini dari environment secara bersih dan unik."""
    env_names = ["GOOGLE_API_KEY", "GEMINI_API_KEY"] + [f"GOOGLE_API_KEY_{i}" for i in range(1, 25)]
    keys: list[str] = []
    for name in env_names:
        raw = os.getenv(name)
        if not raw:
            continue
        cleaned = raw.strip().strip('"').strip("'").strip()
        if cleaned and cleaned not in keys:
            keys.append(cleaned)
    return keys


def is_invalid_api_key_error(err: Exception) -> bool:
    """Deteksi apakah error berasal dari API key tidak valid, kedaluwarsa, atau ditolak."""
    msg = str(err or "").lower()
    return any(
        tok in msg
        for tok in (
            "api_key_invalid",
            "api key not valid",
            "api key expired",
            "reported as leaked",
            "permission_denied",
            "unauthenticated",
        )
    )


def is_rate_limit_error(err: Exception) -> bool:
    """Deteksi error rate limit / overload sementara dari Gemini API."""
    msg = str(err or "").lower()
    if any(
        tok in msg
        for tok in (
            "429",
            "quota",
            "exhausted",
            "resourceexhausted",
            "too many requests",
            "overloaded",
            "unavailable",
            "503",
        )
    ):
        return True
    return type(err).__name__ == "ResourceExhausted"


class GeminiKeyRing:
    """Pengelola rotasi API key Gemini yang melewati key cacat secara permanen di sesi ini."""

    def __init__(self, keys: list[str], configure_cb: Optional[Callable[[str], None]] = None):
        self.keys = list(keys)
        self.current_idx = 0
        self.invalid_indices: set[int] = set()
        self._configure_cb = configure_cb
        self.configure_current()

    def current_key(self) -> Optional[str]:
        if not self.keys:
            return None
        if self.current_idx in self.invalid_indices:
            for idx in range(len(self.keys)):
                if idx not in self.invalid_indices:
                    self.current_idx = idx
                    break
        return self.keys[self.current_idx]

    def configure_current(self) -> Optional[str]:
        key = self.current_key()
        if key and callable(self._configure_cb):
            self._configure_cb(key)
        return key

    def rotate(self, mark_invalid: bool = False) -> bool:
        total = len(self.keys)
        if total == 0:
            return False
        if mark_invalid:
            self.invalid_indices.add(self.current_idx)
            log.warning("Gemini API key pada index #%s ditandai tidak valid dan dilewati.", self.current_idx)

        if total <= 1:
            return False

        for step in range(1, total):
            cand = (self.current_idx + step) % total
            if cand in self.invalid_indices:
                continue
            self.current_idx = cand
            self.configure_current()
            return True
        return False
