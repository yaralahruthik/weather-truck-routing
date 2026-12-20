"""Prove that a corridor came from one of our own plans.

Without this, anyone could have us ask for live weather at places of their choice, and use up
the weather quota that every visitor shares.
"""

import hashlib
import hmac
from datetime import UTC, datetime


def sign_corridor(key: bytes, points: str, departure: datetime) -> str:
    message = f"{departure.astimezone(UTC).isoformat(timespec='seconds')}|{points}"
    return hmac.new(key, message.encode(), hashlib.sha256).hexdigest()


def is_signed(key: bytes, points: str, departure: datetime, signature: str | None) -> bool:
    expected = sign_corridor(key, points, departure)
    return hmac.compare_digest(expected.encode(), (signature or "").encode())
