"""Authentication, bcrypt hashing, signed session cookies, and rate limiting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import hmac
import re
import secrets
import sqlite3

import bcrypt
from fastapi import HTTPException, Request, Response

from .config import Settings

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60


@dataclass(frozen=True)
class AuthContext:
    role: str  # "senior" | "family"
    user_id: int
    senior_id: int
    user_name: str
    senior_name_en: str
    senior_name_ta: str
    link_code: str
    session_hash: str
    phone_verified: bool = False
    verified_phone: str = ""


def mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) <= 4:
        return digits
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def normalize_phone(raw: str) -> str:
    """Normalize phone numbers so '98400 12345', '+91 9840012345', etc. match."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def hash_secret(plain: str) -> str:
    """Hash a PIN or password using bcrypt."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_secret(plain: str, hashed: str) -> bool:
    """Verify a PIN or password against its bcrypt hash."""
    if not plain or not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def _sign_token(raw_token: str, secret_key: str) -> str:
    sig = hmac.new(
        secret_key.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{raw_token}.{sig}"


def _verify_signed_token(cookie_val: str, secret_key: str) -> str | None:
    if not cookie_val or "." not in cookie_val:
        return None
    raw_token, sig = cookie_val.rsplit(".", 1)
    expected = hmac.new(
        secret_key.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return raw_token


def _hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def check_rate_limit(conn: sqlite3.Connection, attempt_key: str) -> None:
    """Raise 429 Too Many Requests if the account is currently locked."""
    row = conn.execute(
        "SELECT failed_count, locked_until FROM login_attempts WHERE attempt_key = ?",
        (attempt_key,),
    ).fetchone()
    if not row or not row["locked_until"]:
        return

    locked_until = datetime.fromisoformat(row["locked_until"])
    now = datetime.now()
    if locked_until > now:
        remaining = max(1, int((locked_until - now).total_seconds()) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong attempts. Locked for {remaining} seconds.",
        )


def record_failed_attempt(conn: sqlite3.Connection, attempt_key: str) -> tuple[int, bool]:
    """Increment failure count; lock for 1 minute after 5 failures."""
    now = datetime.now()
    row = conn.execute(
        "SELECT failed_count, locked_until FROM login_attempts WHERE attempt_key = ?",
        (attempt_key,),
    ).fetchone()

    count = 0
    if row:
        if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) <= now:
            count = 0
        else:
            count = int(row["failed_count"])

    count += 1
    locked_until_str: str | None = None
    locked_now = False
    if count >= MAX_FAILED_ATTEMPTS:
        locked_until_str = (now + timedelta(seconds=LOCKOUT_SECONDS)).isoformat(
            timespec="seconds"
        )
        locked_now = True

    conn.execute(
        """
        INSERT INTO login_attempts (attempt_key, failed_count, locked_until)
        VALUES (?, ?, ?)
        ON CONFLICT(attempt_key) DO UPDATE SET
            failed_count = excluded.failed_count,
            locked_until = excluded.locked_until
        """,
        (attempt_key, count, locked_until_str),
    )
    conn.commit()
    return count, locked_now


def clear_failed_attempts(conn: sqlite3.Connection, attempt_key: str) -> None:
    conn.execute("DELETE FROM login_attempts WHERE attempt_key = ?", (attempt_key,))


def create_session(
    conn: sqlite3.Connection,
    *,
    role: str,
    user_id: int,
    senior_id: int,
    settings: Settings,
) -> str:
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_session_token(raw_token)
    now = datetime.now()
    expires_at = (now + timedelta(hours=settings.session_ttl_hours)).isoformat(
        timespec="seconds"
    )
    conn.execute(
        """
        INSERT INTO sessions (id, role, user_id, senior_id, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (token_hash, role, user_id, senior_id, expires_at, now.isoformat(timespec="seconds")),
    )
    return _sign_token(raw_token, settings.app_secret_key)


def set_session_cookie(
    response: Response, cookie_value: str, request: Request, settings: Settings
) -> None:
    is_https = request.url.scheme == "https" or settings.app_env == "production"
    response.set_cookie(
        key=settings.session_cookie_name,
        value=cookie_value,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")


def resolve_session(
    conn: sqlite3.Connection, request: Request, settings: Settings
) -> AuthContext | None:
    cookie_val = request.cookies.get(settings.session_cookie_name)
    raw_token = _verify_signed_token(cookie_val or "", settings.app_secret_key)
    if not raw_token:
        return None

    token_hash = _hash_session_token(raw_token)
    sess = conn.execute(
        "SELECT * FROM sessions WHERE id = ?", (token_hash,)
    ).fetchone()
    if not sess:
        return None

    if datetime.fromisoformat(sess["expires_at"]) <= datetime.now():
        conn.execute("DELETE FROM sessions WHERE id = ?", (token_hash,))
        return None

    senior = conn.execute(
        "SELECT id, name_en, name_ta, link_code FROM seniors WHERE id = ?",
        (sess["senior_id"],),
    ).fetchone()
    if not senior:
        return None

    if sess["role"] == "senior":
        user_name = senior["name_ta"]
        phone_verified = True
        verified_phone = ""
    else:
        fam = conn.execute(
            "SELECT id, name, linked_senior_id, phone, phone_verified FROM family_users WHERE id = ?",
            (sess["user_id"],),
        ).fetchone()
        if not fam or fam["linked_senior_id"] != senior["id"]:
            return None
        user_name = fam["name"]
        phone_verified = bool(fam["phone_verified"])
        verified_phone = fam["phone"] or ""

    return AuthContext(
        role=sess["role"],
        user_id=sess["user_id"],
        senior_id=senior["id"],
        user_name=user_name,
        senior_name_en=senior["name_en"],
        senior_name_ta=senior["name_ta"],
        link_code=senior["link_code"],
        session_hash=token_hash,
        phone_verified=phone_verified,
        verified_phone=verified_phone,
    )


def create_trusted_device(
    conn: sqlite3.Connection, senior_id: int, settings: Settings
) -> str:
    """Remember this device for returning senior 4-digit PIN logins."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_session_token(raw_token)
    now = datetime.now()
    expires_at = (now + timedelta(days=settings.device_ttl_days)).isoformat(
        timespec="seconds"
    )
    conn.execute(
        """
        INSERT INTO trusted_devices (id, senior_id, expires_at, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (token_hash, senior_id, expires_at, now.isoformat(timespec="seconds")),
    )
    return _sign_token(raw_token, settings.app_secret_key)


def set_device_cookie(
    response: Response, cookie_value: str, request: Request, settings: Settings
) -> None:
    is_https = request.url.scheme == "https" or settings.app_env == "production"
    response.set_cookie(
        key=settings.device_cookie_name,
        value=cookie_value,
        max_age=settings.device_ttl_days * 86400,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )


def clear_device_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.device_cookie_name, path="/")


def resolve_trusted_device(
    conn: sqlite3.Connection, request: Request, settings: Settings
) -> dict | None:
    """Return remembered senior metadata if a valid device cookie is present."""
    cookie_val = request.cookies.get(settings.device_cookie_name)
    raw_token = _verify_signed_token(cookie_val or "", settings.app_secret_key)
    if not raw_token:
        return None
    token_hash = _hash_session_token(raw_token)
    dev = conn.execute(
        "SELECT * FROM trusted_devices WHERE id = ?", (token_hash,)
    ).fetchone()
    if not dev:
        return None
    if datetime.fromisoformat(dev["expires_at"]) <= datetime.now():
        conn.execute("DELETE FROM trusted_devices WHERE id = ?", (token_hash,))
        return None
    senior = conn.execute(
        "SELECT id, phone, name_ta, name_en FROM seniors WHERE id = ?",
        (dev["senior_id"],),
    ).fetchone()
    if not senior:
        return None
    return {
        "senior_id": senior["id"],
        "phone": senior["phone"],
        "phone_masked": mask_phone(senior["phone"]),
        "name_ta": senior["name_ta"],
        "name_en": senior["name_en"],
    }


def forget_trusted_device(
    conn: sqlite3.Connection, request: Request, settings: Settings
) -> None:
    cookie_val = request.cookies.get(settings.device_cookie_name)
    raw_token = _verify_signed_token(cookie_val or "", settings.app_secret_key)
    if raw_token:
        conn.execute(
            "DELETE FROM trusted_devices WHERE id = ?",
            (_hash_session_token(raw_token),),
        )


def generate_unique_link_code(conn: sqlite3.Connection) -> str:
    for _ in range(30):
        code = f"{secrets.randbelow(900000) + 100000}"
        exists = conn.execute(
            "SELECT 1 FROM seniors WHERE link_code = ?", (code,)
        ).fetchone()
        if not exists:
            return code
    raise RuntimeError("Could not generate unique 6-digit link code")


def generate_pin() -> str:
    return f"{secrets.randbelow(9000) + 1000}"
