"""Authentication, PBKDF2 password hashing, and HMAC-signed session cookies."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import Any

from app.database import CompatConnection, get_database_url, get_db_path

SESSION_COOKIE_NAME = "lt_session"
USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,40}$")
PBKDF2_ITERATIONS = 200_000
_SECRET_CACHE: dict[str, str] = {}
_USER_CACHE: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
_USER_CACHE_TTL = 600.0


def _active_db_key() -> str:
    return get_database_url() or str(get_db_path())


def get_cached_user(user_id: int) -> dict[str, Any] | None:
    """Return cached user record if still within TTL."""
    key = (_active_db_key(), int(user_id))
    entry = _USER_CACHE.get(key)
    if entry and entry[0] > time.time():
        return entry[1]
    return None


def set_cached_user(user: dict[str, Any]) -> None:
    """Cache authenticated user record briefly to avoid redundant DB lookups per API call."""
    key = (_active_db_key(), int(user["id"]))
    _USER_CACHE[key] = (time.time() + _USER_CACHE_TTL, user)


def invalidate_user_cache(user_id: int | None = None) -> None:
    """Clear user cache on logout or password change."""
    db_key = _active_db_key()
    if user_id is None:
        for k in [k for k in _USER_CACHE if k[0] == db_key]:
            _USER_CACHE.pop(k, None)
    else:
        _USER_CACHE.pop((db_key, int(user_id)), None)


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify plaintext password against stored PBKDF2 hash in constant time."""
    try:
        algo, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(dk, expected)


def get_or_create_secret_key(conn: CompatConnection | None = None) -> str:
    """Return APP_SECRET_KEY env var or persist/cache a durable random secret inside DB settings."""
    env_secret = (os.environ.get("APP_SECRET_KEY") or "").strip()
    if env_secret:
        return env_secret

    db_key = _active_db_key()
    cached = _SECRET_CACHE.get(db_key)
    if cached:
        return cached

    if conn is None:
        return ""

    row = conn.execute("SELECT value FROM settings WHERE key = 'auth_secret_key'").fetchone()
    if row and row["value"]:
        secret = str(row["value"])
        _SECRET_CACHE[db_key] = secret
        return secret

    generated = secrets.token_hex(32)
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('auth_secret_key', ?) ON CONFLICT (key) DO NOTHING",
        (generated,),
    )
    row_after = conn.execute("SELECT value FROM settings WHERE key = 'auth_secret_key'").fetchone()
    secret = str(row_after["value"]) if row_after else generated
    _SECRET_CACHE[db_key] = secret
    return secret


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def create_session_token(user_id: int, username: str, secret: str, ttl_days: int = 30) -> str:
    """Create a tamper-proof HMAC-SHA256 signed session cookie token."""
    payload = {"uid": int(user_id), "u": username, "exp": int(time.time()) + ttl_days * 86400}
    raw_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(secret.encode("utf-8"), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw_b64}.{sig}"


def verify_session_token(token: str | None, secret: str) -> dict[str, Any] | None:
    """Validate signature and expiration of a session token; return payload or None."""
    if not token or "." not in token:
        return None
    raw_b64, sig = token.rsplit(".", 1)
    expected_sig = hmac.new(secret.encode("utf-8"), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(raw_b64).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict) or int(payload.get("exp", 0)) <= int(time.time()):
        return None
    return payload
