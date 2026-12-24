"""Login with a PIN per athlete, and the secret that signs the browser session."""

import hmac
import json
import secrets
import time
from pathlib import Path

from src.config import settings

MAX_ATTEMPTS = 5
LOCK_SECONDS = 15 * 60
SECRET_FILE = Path(".nicegui/storage_secret")


def athlete_pins() -> dict[str, str]:
    """Athletes who can log in. An empty PIN never works."""
    try:
        pins = json.loads(settings.athlete_pins)
    except (json.JSONDecodeError, TypeError):
        return {}
    return {name: str(pin) for name, pin in pins.items() if name.strip() and str(pin).strip()}


class LoginGuard:
    """Counts wrong PINs per athlete on the server, so a new browser does not reset it."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.failures: dict[str, list[float]] = {}

    def try_pin(self, name: str, pin: str) -> str:
        """Empty string for a correct PIN, otherwise the message for the user."""
        expected = athlete_pins().get(name or "")
        if not expected:
            return "Wrong PIN."
        now = self.clock()
        recent = [t for t in self.failures.get(name, []) if now - t < LOCK_SECONDS]
        if len(recent) >= MAX_ATTEMPTS:
            return f"Too many wrong PINs. Try again in {LOCK_SECONDS // 60} minutes."
        if hmac.compare_digest(str(pin or "").encode(), expected.encode()):
            self.failures.pop(name, None)
            return ""
        self.failures[name] = [*recent, now]
        return "Wrong PIN."


def storage_secret() -> str:
    """Secret for the session cookie: from STORAGE_SECRET, or created once on this computer."""
    if settings.storage_secret:
        return settings.storage_secret
    if not SECRET_FILE.exists():
        SECRET_FILE.parent.mkdir(exist_ok=True)
        SECRET_FILE.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    return SECRET_FILE.read_text(encoding="utf-8").strip()
