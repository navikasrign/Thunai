"""FastAPI application for Thunai Elderly Companion with role-based authentication."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
import html
import io
from pathlib import Path
import re
import struct
import uuid
import wave

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .auth import (
    AuthContext,
    check_rate_limit,
    clear_device_cookie,
    clear_failed_attempts,
    clear_session_cookie,
    create_session,
    create_trusted_device,
    forget_trusted_device,
    generate_pin,
    generate_unique_link_code,
    hash_secret,
    normalize_phone,
    record_failed_attempt,
    resolve_session,
    resolve_trusted_device,
    set_device_cookie,
    set_session_cookie,
    verify_secret,
)
from .config import get_settings
from .database import db_session, init_db, reset_demo_data, seed_new_senior_defaults
from .family_logic import (
    compute_weekly_interactions,
    evaluate_dependency_guard,
    generate_nudges,
)
from .firebase_verify import FirebaseTokenError, verify_firebase_id_token
from .gemini_service import (
    SAFE_FAMILY_ALERT_MESSAGE,
    SAFE_FAMILY_ALERT_TITLE,
    SAFE_FAMILY_HELPLINE,
    SAFE_URGENT_TAMIL_FALLBACK,
    GeminiCompanionService,
    contains_self_harm_signal,
    detect_consent_decision,
    offline_fallback_text_turn,
    offline_fallback_voice_turn,
)
from .pdf_book import build_keepsake_pdf
from .screening_rule import DailySignal, evaluate_screening

settings = get_settings()
gemini_service = GeminiCompanionService(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db(settings.database_path)
    yield


app = FastAPI(title="Thunai Elderly Companion API", lifespan=lifespan)


@app.middleware("http")
async def add_cache_control_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    else:
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response


# --- Request Schemas ---


class SeniorLoginRequest(BaseModel):
    phone: str = Field(default="", max_length=25)
    pin: str = Field(pattern=r"^\d{4}$")


class OtpTokenRequest(BaseModel):
    id_token: str = Field(min_length=10, max_length=8192)


class FamilyLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=150)
    password: str = Field(min_length=1, max_length=128)


class FamilySignupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    relationship: str = Field(default="son", max_length=40)
    email: str = Field(min_length=3, max_length=150)
    password: str = Field(min_length=6, max_length=128)
    senior_name: str = Field(default="", max_length=100)
    senior_phone: str = Field(default="", max_length=25)
    link_code: str = Field(default="", max_length=6)


class TextTurnRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class InteractionCreateRequest(BaseModel):
    interaction_type: str = Field(
        default="family_call",
        pattern=r"^(family_call|video_call|neighbor_visit)$",
    )
    label: str = Field(default="", max_length=120)


# --- Auth Dependencies ---


def get_optional_auth(request: Request) -> AuthContext | None:
    with db_session(settings.database_path) as conn:
        return resolve_session(conn, request, settings)


def require_auth(auth: AuthContext | None = Depends(get_optional_auth)) -> AuthContext:
    if not auth:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return auth


def require_senior(auth: AuthContext = Depends(require_auth)) -> AuthContext:
    if auth.role != "senior":
        raise HTTPException(status_code=403, detail="Access restricted to senior accounts.")
    return auth


def require_family(auth: AuthContext = Depends(require_auth)) -> AuthContext:
    if auth.role != "family":
        raise HTTPException(status_code=403, detail="Access restricted to family accounts.")
    return auth


def _allowed_tabs_for(role: str) -> list[str]:
    if role == "senior":
        return ["talk", "memory-keeper"]
    return ["family", "memory-keeper", "circles"]


def _auth_payload(auth: AuthContext) -> dict:
    return {
        "authenticated": True,
        "role": auth.role,
        "firebase_configured": settings.has_firebase_config,
        "user": {
            "id": auth.user_id,
            "name": auth.user_name,
            "phone_verified": auth.phone_verified,
            "verified_phone": auth.verified_phone if auth.role == "family" else None,
        },
        "senior": {
            "id": auth.senior_id,
            "name_en": auth.senior_name_en,
            "name_ta": auth.senior_name_ta,
            "link_code": auth.link_code if auth.role == "family" else None,
        },
        "allowed_tabs": _allowed_tabs_for(auth.role),
    }


# --- Helpers ---


def _is_dependency_guard_active(conn, senior_id: int) -> bool:
    signal_rows = conn.execute(
        "SELECT * FROM daily_voice_signals WHERE senior_id = ? ORDER BY day_index ASC",
        (senior_id,),
    ).fetchall()
    if not signal_rows:
        return False
    interactions = compute_weekly_interactions(conn, senior_id)
    guard = evaluate_dependency_guard(
        signal_rows,
        interactions["weekly_total"],
        interactions["prev_week_total"],
    )
    return bool(guard["active"])


def _record_talk_activity(
    conn,
    senior_id: int,
    chat_minutes_delta: float,
    topic_tag: str = "",
    voice_metrics: tuple[float, float, float, float] | None = None,
    text_mood_score: float | None = None,
) -> None:
    """Update Day 14 AI chat minutes, live voice/mood signals, and non-transcript topic tags."""
    conn.execute(
        """
        UPDATE daily_voice_signals
        SET ai_chat_minutes = ROUND(ai_chat_minutes + ?, 2)
        WHERE senior_id = ? AND day_index = 14
        """,
        (max(0.25, chat_minutes_delta), senior_id),
    )

    if voice_metrics is not None:
        wpm, silence_share, avg_loudness, mood_score = voice_metrics
        today_prefix = datetime.now().date().isoformat()
        rows = conn.execute(
            """
            SELECT wpm, silence_share, avg_loudness, mood_score
            FROM talk_messages
            WHERE senior_id = ? AND sender = 'user' AND message_type = 'voice'
              AND wpm IS NOT NULL AND created_at LIKE ?
            """,
            (senior_id, f"{today_prefix}%"),
        ).fetchall()
        if rows:
            avg_wpm = round(sum(float(r["wpm"]) for r in rows) / len(rows), 1)
            avg_sil = round(sum(float(r["silence_share"]) for r in rows) / len(rows), 3)
            avg_loud = round(sum(float(r["avg_loudness"]) for r in rows) / len(rows), 3)
            avg_mood = round(sum(float(r["mood_score"]) for r in rows) / len(rows), 2)
        else:
            avg_wpm, avg_sil, avg_loud, avg_mood = wpm, silence_share, avg_loudness, mood_score
        conn.execute(
            """
            UPDATE daily_voice_signals
            SET wpm = ?, silence_share = ?, avg_loudness = ?, mood_score = ?, is_demo = 0
            WHERE senior_id = ? AND day_index = 14
            """,
            (avg_wpm, avg_sil, avg_loud, avg_mood, senior_id),
        )
    elif text_mood_score is not None:
        day14 = conn.execute(
            "SELECT mood_score FROM daily_voice_signals WHERE senior_id = ? AND day_index = 14",
            (senior_id,),
        ).fetchone()
        if day14:
            blended_mood = round((float(day14["mood_score"]) + float(text_mood_score)) / 2.0, 2)
            conn.execute(
                """
                UPDATE daily_voice_signals
                SET mood_score = ?, is_demo = 0
                WHERE senior_id = ? AND day_index = 14
                """,
                (blended_mood, senior_id),
            )

    clean_topic = topic_tag.strip()
    if clean_topic:
        now_iso = datetime.now().isoformat(timespec="seconds")
        existing = conn.execute(
            "SELECT id FROM enjoyed_topics WHERE senior_id = ? AND LOWER(topic_name) = LOWER(?)",
            (senior_id, clean_topic),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE enjoyed_topics
                SET mention_count = mention_count + 1, last_seen_at = ?
                WHERE id = ?
                """,
                (now_iso, existing["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO enjoyed_topics (
                    senior_id, topic_name, nudge_prompt, default_interaction_type, mention_count, last_seen_at
                ) VALUES (?, ?, ?, 'family_call', 1, ?)
                """,
                (
                    senior_id,
                    clean_topic,
                    f"Call and ask about {clean_topic}",
                    now_iso,
                ),
            )


def _current_time_label() -> str:
    return datetime.now().strftime("%I:%M %p")


def _format_duration(seconds: int) -> str:
    secs = max(1, int(seconds))
    mins, rem = divmod(secs, 60)
    return f"{mins}:{rem:02d}"


def _estimate_tamil_duration(text: str) -> str:
    words = max(4, len(text.split()))
    secs = max(5, min(45, round(words * 0.7)))
    return _format_duration(secs)


def _raise_urgent_family_alert(conn, senior_id: int) -> dict:
    """Create an urgent family alert in SQLite without quoting the elder's words."""
    now = datetime.now().isoformat(timespec="seconds")
    cur = conn.execute(
        """
        INSERT INTO family_alerts (senior_id, severity, title, message, helpline, status, created_at)
        VALUES (?, ?, ?, ?, ?, 'active', ?)
        """,
        (
            senior_id,
            "urgent",
            SAFE_FAMILY_ALERT_TITLE,
            SAFE_FAMILY_ALERT_MESSAGE,
            SAFE_FAMILY_HELPLINE,
            now,
        ),
    )
    conn.execute(
        """
        UPDATE seniors
        SET status_badge = ?, status_summary = ?
        WHERE id = ?
        """,
        (
            "Needs attention",
            "Urgent wellbeing alert active. Please call right away.",
            senior_id,
        ),
    )
    row = conn.execute(
        "SELECT * FROM family_alerts WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return dict(row)


def _row_to_message(row, pending_map: dict[int, dict] | None = None) -> dict:
    p_id = row["pending_story_id"] if "pending_story_id" in row.keys() else None
    pending_story = pending_map.get(p_id) if (p_id and pending_map) else None
    return {
        "id": row["id"],
        "sender": row["sender"],
        "sender_label": row["sender_label"],
        "time_label": row["time_label"],
        "message_type": row["message_type"],
        "duration_label": row["duration_label"],
        "audio_url": row["audio_url"],
        "text_ta": row["text_ta"],
        "is_urgent": bool(row["is_urgent"]),
        "wpm": row["wpm"],
        "silence_share": row["silence_share"],
        "avg_loudness": row["avg_loudness"],
        "mood_score": row["mood_score"],
        "pending_story_id": p_id,
        "pending_story": pending_story,
        "is_offline_demo": bool(row["is_offline_demo"]) if "is_offline_demo" in row.keys() else False,
        "created_at": row["created_at"],
    }


def _get_pending_story(conn, senior_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM pending_memories WHERE senior_id = ? AND status = 'pending' ORDER BY id DESC LIMIT 1",
        (senior_id,),
    ).fetchone()
    return dict(row) if row else None


def _get_pending_map(conn, senior_id: int) -> dict[int, dict]:
    rows = conn.execute(
        "SELECT * FROM pending_memories WHERE senior_id = ?", (senior_id,)
    ).fetchall()
    return {r["id"]: dict(r) for r in rows}


def _save_pending_memory(conn, senior_id: int, pending_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM pending_memories WHERE id = ? AND senior_id = ?",
        (pending_id, senior_id),
    ).fetchone()
    if not row:
        return None
    if row["status"] != "saved":
        conn.execute(
            "UPDATE pending_memories SET status = 'saved' WHERE id = ? AND senior_id = ?",
            (pending_id, senior_id),
        )
        max_order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM memories WHERE senior_id = ?",
            (senior_id,),
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO memories (senior_id, date_label, title_ta, body_ta, sort_order)
            VALUES (?, ?, ?, ?, ?)
            """,
            (senior_id, row["date_label"], row["title_ta"], row["body_ta"], max_order + 1),
        )
    return dict(
        conn.execute(
            "SELECT * FROM pending_memories WHERE id = ?", (pending_id,)
        ).fetchone()
    )


def _create_pending_memory(conn, senior_id: int, title_ta: str, body_ta: str) -> int:
    date_label = datetime.now().strftime("%d %b %Y")
    now_iso = datetime.now().isoformat(timespec="seconds")
    cur = conn.execute(
        """
        INSERT INTO pending_memories (senior_id, date_label, title_ta, body_ta, status, created_at)
        VALUES (?, ?, ?, ?, 'pending', ?)
        """,
        (senior_id, date_label, title_ta, body_ta, now_iso),
    )
    return int(cur.lastrowid)


def _compute_wav_acoustics(wav_bytes: bytes) -> tuple[float, float] | None:
    """Compute (silence_share, avg_loudness) from 16-bit PCM WAV bytes if available."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            if wf.getsampwidth() != 2 or wf.getframerate() <= 0:
                return None
            n_channels = wf.getnchannels()
            frame_rate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return None

    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    if not samples:
        return None
    if n_channels > 1:
        samples = samples[::n_channels]

    chunk_size = max(1, int(frame_rate * 0.05))
    window_rms: list[float] = []
    for idx in range(0, len(samples), chunk_size):
        chunk = samples[idx : idx + chunk_size]
        if not chunk:
            continue
        rms = (sum((s / 32768.0) ** 2 for s in chunk) / len(chunk)) ** 0.5
        window_rms.append(rms)

    if not window_rms:
        return None
    silence_share = round(
        sum(1 for val in window_rms if val < 0.015) / len(window_rms), 3
    )
    avg_loudness = round(sum(window_rms) / len(window_rms), 3)
    return silence_share, avg_loudness


def _signal_to_chart_y(sig: DailySignal, baseline) -> float:
    wpm_ratio = sig.wpm / max(baseline.wpm, 1.0)
    loud_ratio = sig.avg_loudness / max(baseline.avg_loudness, 0.01)
    silence_delta = sig.silence_share - baseline.silence_share
    mood_delta = sig.mood_score - baseline.mood_score

    health = (
        0.35 * min(1.15, wpm_ratio)
        + 0.25 * min(1.15, loud_ratio)
        + 0.20 * (1.0 - silence_delta * 2.0)
        + 0.20 * (1.0 + mood_delta * 0.8)
    )
    clamped = max(0.45, min(1.05, health))
    y = 24.0 + (1.05 - clamped) / (1.05 - 0.45) * (88.0 - 24.0)
    return round(y, 1)


# --- Public & Auth Endpoints ---


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "gemini_configured": settings.has_gemini_key,
        "gemini_model": settings.gemini_model,
        "gemini_tts_model": settings.gemini_tts_model,
    }


@app.get("/api/auth/firebase-config")
def firebase_config():
    """Return public Firebase Web SDK configuration when set in .env."""
    if not settings.has_firebase_config:
        return {"configured": False, "config": None}
    return {
        "configured": True,
        "config": {
            "apiKey": settings.firebase_api_key.strip(),
            "authDomain": settings.firebase_auth_domain.strip(),
            "projectId": settings.firebase_project_id.strip(),
            "appId": settings.firebase_app_id.strip(),
        },
    }


@app.get("/api/auth/me")
def auth_me(request: Request, auth: AuthContext | None = Depends(get_optional_auth)):
    if not auth:
        with db_session(settings.database_path) as conn:
            remembered = resolve_trusted_device(conn, request, settings)
        remembered_public = (
            {
                "phone_masked": remembered["phone_masked"],
                "name_ta": remembered["name_ta"],
                "name_en": remembered["name_en"],
            }
            if remembered
            else None
        )
        return {
            "authenticated": False,
            "firebase_configured": settings.has_firebase_config,
            "remembered_senior": remembered_public,
        }
    return _auth_payload(auth)


@app.post("/api/auth/otp/senior")
def login_senior_otp(payload: OtpTokenRequest, request: Request, response: Response):
    """Verify Firebase Phone ID token on backend, look up senior by verified token phone, and remember device."""
    try:
        claims = verify_firebase_id_token(
            payload.id_token, settings.firebase_project_id
        )
    except FirebaseTokenError as exc:
        status = 503 if exc.code == "not_configured" else 401
        raise HTTPException(status_code=status, detail=exc.message) from exc

    norm_phone = normalize_phone(claims.phone_number)
    if len(norm_phone) < 6:
        raise HTTPException(
            status_code=401,
            detail="சரியான தொலைபேசி எண் OTP சான்றில் இல்லை.",
        )

    with db_session(settings.database_path) as conn:
        senior = conn.execute(
            "SELECT * FROM seniors WHERE phone = ?", (norm_phone,)
        ).fetchone()
        if not senior:
            raise HTTPException(
                status_code=404,
                detail="இந்த தொலைபேசி எண்ணிற்கு கணக்கு இல்லை. முதலில் குடும்பத்தினர் மூலம் பதிவு செய்யவும்.",
            )

        clear_failed_attempts(conn, f"senior:{norm_phone}")
        session_cookie = create_session(
            conn,
            role="senior",
            user_id=senior["id"],
            senior_id=senior["id"],
            settings=settings,
        )
        device_cookie = create_trusted_device(conn, senior["id"], settings)
        auth = AuthContext(
            role="senior",
            user_id=senior["id"],
            senior_id=senior["id"],
            user_name=senior["name_ta"],
            senior_name_en=senior["name_en"],
            senior_name_ta=senior["name_ta"],
            link_code=senior["link_code"],
            session_hash="",
            phone_verified=True,
        )

    set_session_cookie(response, session_cookie, request, settings)
    set_device_cookie(response, device_cookie, request, settings)
    return {**_auth_payload(auth), "device_remembered": True}


@app.post("/api/auth/otp/family/verify")
def verify_family_phone_otp(
    payload: OtpTokenRequest, auth: AuthContext = Depends(require_family)
):
    """Verify Firebase Phone ID token and mark the signed-in family member's phone verified."""
    try:
        claims = verify_firebase_id_token(
            payload.id_token, settings.firebase_project_id
        )
    except FirebaseTokenError as exc:
        status = 503 if exc.code == "not_configured" else 401
        raise HTTPException(status_code=status, detail=exc.message) from exc

    norm_phone = normalize_phone(claims.phone_number)
    with db_session(settings.database_path) as conn:
        conn.execute(
            "UPDATE family_users SET phone = ?, phone_verified = 1 WHERE id = ?",
            (norm_phone, auth.user_id),
        )
    return {"phone_verified": True, "verified_phone": norm_phone}


@app.post("/api/auth/forget-device")
def forget_device(request: Request, response: Response):
    with db_session(settings.database_path) as conn:
        forget_trusted_device(conn, request, settings)
    clear_device_cookie(response, settings)
    return {"status": "forgotten"}


@app.post("/api/auth/login/senior")
def login_senior(payload: SeniorLoginRequest, request: Request, response: Response):
    with db_session(settings.database_path) as conn:
        norm_phone = normalize_phone(payload.phone)
        if len(norm_phone) < 6:
            remembered = resolve_trusted_device(conn, request, settings)
            if remembered:
                norm_phone = remembered["phone"]

        if len(norm_phone) < 6:
            raise HTTPException(status_code=400, detail="Enter a valid phone number.")

        attempt_key = f"senior:{norm_phone}"
        check_rate_limit(conn, attempt_key)

        senior = conn.execute(
            "SELECT * FROM seniors WHERE phone = ?", (norm_phone,)
        ).fetchone()

        if not senior or not verify_secret(payload.pin, senior["pin_hash"]):
            count, locked_now = record_failed_attempt(conn, attempt_key)
            if locked_now:
                raise HTTPException(
                    status_code=429,
                    detail="Too many wrong PIN attempts. Locked for 60 seconds.",
                )
            remaining = max(0, 5 - count)
            raise HTTPException(
                status_code=401,
                detail=f"Wrong phone number or PIN. {remaining} attempts remaining before 1-minute lock.",
            )

        clear_failed_attempts(conn, attempt_key)
        cookie_val = create_session(
            conn,
            role="senior",
            user_id=senior["id"],
            senior_id=senior["id"],
            settings=settings,
        )
        device_cookie = create_trusted_device(conn, senior["id"], settings)
        auth = AuthContext(
            role="senior",
            user_id=senior["id"],
            senior_id=senior["id"],
            user_name=senior["name_ta"],
            senior_name_en=senior["name_en"],
            senior_name_ta=senior["name_ta"],
            link_code=senior["link_code"],
            session_hash="",
        )

    set_session_cookie(response, cookie_val, request, settings)
    set_device_cookie(response, device_cookie, request, settings)
    return _auth_payload(auth)


@app.post("/api/auth/login/family")
def login_family(payload: FamilyLoginRequest, request: Request, response: Response):
    clean_email = payload.email.strip().lower()
    attempt_key = f"family:{clean_email}"

    with db_session(settings.database_path) as conn:
        check_rate_limit(conn, attempt_key)

        fam = conn.execute(
            "SELECT * FROM family_users WHERE email = ?", (clean_email,)
        ).fetchone()

        if not fam or not verify_secret(payload.password, fam["password_hash"]):
            count, locked_now = record_failed_attempt(conn, attempt_key)
            if locked_now:
                raise HTTPException(
                    status_code=429,
                    detail="Too many wrong login attempts. Locked for 60 seconds.",
                )
            remaining = max(0, 5 - count)
            raise HTTPException(
                status_code=401,
                detail=f"Invalid email or password. {remaining} attempts remaining before 1-minute lock.",
            )

        senior = conn.execute(
            "SELECT * FROM seniors WHERE id = ?", (fam["linked_senior_id"],)
        ).fetchone()
        if not senior:
            raise HTTPException(status_code=404, detail="Linked senior account not found.")

        clear_failed_attempts(conn, attempt_key)
        cookie_val = create_session(
            conn,
            role="family",
            user_id=fam["id"],
            senior_id=senior["id"],
            settings=settings,
        )
        auth = AuthContext(
            role="family",
            user_id=fam["id"],
            senior_id=senior["id"],
            user_name=fam["name"],
            senior_name_en=senior["name_en"],
            senior_name_ta=senior["name_ta"],
            link_code=senior["link_code"],
            session_hash="",
        )

    set_session_cookie(response, cookie_val, request, settings)
    return _auth_payload(auth)


@app.post("/api/auth/signup/family")
def signup_family(payload: FamilySignupRequest, request: Request, response: Response):
    clean_email = payload.email.strip().lower()
    clean_name = payload.name.strip()
    clean_rel = payload.relationship.strip() or "family"
    clean_code = payload.link_code.strip()
    now_iso = datetime.now().isoformat(timespec="seconds")

    generated_pin: str | None = None
    generated_link_code: str | None = None

    with db_session(settings.database_path) as conn:
        if conn.execute(
            "SELECT 1 FROM family_users WHERE email = ?", (clean_email,)
        ).fetchone():
            raise HTTPException(status_code=409, detail="Email is already registered.")

        if clean_code:
            senior = conn.execute(
                "SELECT * FROM seniors WHERE link_code = ?", (clean_code,)
            ).fetchone()
            if not senior:
                raise HTTPException(
                    status_code=404, detail="No senior account found with that 6-digit link code."
                )
            already_linked = conn.execute(
                "SELECT 1 FROM family_users WHERE linked_senior_id = ?", (senior["id"],)
            ).fetchone()
            if already_linked:
                raise HTTPException(
                    status_code=409,
                    detail="This senior is already linked to a family account (one family per senior).",
                )
            senior_id = senior["id"]
            senior_name_en = senior["name_en"]
            senior_name_ta = senior["name_ta"]
            link_code = senior["link_code"]
        else:
            senior_name = payload.senior_name.strip()
            norm_phone = normalize_phone(payload.senior_phone)
            if not senior_name or len(norm_phone) < 6:
                raise HTTPException(
                    status_code=400,
                    detail="Provide senior name and phone number to create the senior account.",
                )
            if conn.execute(
                "SELECT 1 FROM seniors WHERE phone = ?", (norm_phone,)
            ).fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="A senior account with that phone number already exists.",
                )

            link_code = generate_unique_link_code(conn)
            pin = generate_pin()
            generated_link_code = link_code
            generated_pin = pin

            cur_senior = conn.execute(
                """
                INSERT INTO seniors (
                    name_ta, name_en, age, phone, pin_hash, link_code,
                    greeting_ta, ai_disclosure_ta, location_en, status_badge, status_summary, created_at
                ) VALUES (?, ?, 72, ?, ?, ?, ?, 'இது ஒரு AI துணை', 'Family view', 'Doing well', ?, ?)
                """,
                (
                    senior_name,
                    senior_name,
                    norm_phone,
                    hash_secret(pin),
                    link_code,
                    f"வணக்கம் {senior_name}",
                    "New senior account ready.",
                    now_iso,
                ),
            )
            senior_id = int(cur_senior.lastrowid)
            senior_name_en = senior_name
            senior_name_ta = senior_name
            seed_new_senior_defaults(conn, senior_id, senior_name)

        cur_fam = conn.execute(
            """
            INSERT INTO family_users (
                name, relationship, email, password_hash, linked_senior_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                clean_name,
                clean_rel,
                clean_email,
                hash_secret(payload.password),
                senior_id,
                now_iso,
            ),
        )
        fam_id = int(cur_fam.lastrowid)
        cookie_val = create_session(
            conn,
            role="family",
            user_id=fam_id,
            senior_id=senior_id,
            settings=settings,
        )
        auth = AuthContext(
            role="family",
            user_id=fam_id,
            senior_id=senior_id,
            user_name=clean_name,
            senior_name_en=senior_name_en,
            senior_name_ta=senior_name_ta,
            link_code=link_code,
            session_hash="",
        )

    set_session_cookie(response, cookie_val, request, settings)
    return {
        **_auth_payload(auth),
        "generated_link_code": generated_link_code,
        "generated_pin": generated_pin,
    }


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    with db_session(settings.database_path) as conn:
        auth = resolve_session(conn, request, settings)
        if auth:
            conn.execute("DELETE FROM sessions WHERE id = ?", (auth.session_hash,))
    clear_session_cookie(response, settings)
    return {"status": "logged_out"}


# --- Senior-Only Endpoints (Talk + Pending Story Consent) ---


@app.get("/api/talk")
def get_talk(auth: AuthContext = Depends(require_senior)):
    with db_session(settings.database_path) as conn:
        senior = dict(
            conn.execute(
                "SELECT id, name_ta, name_en, greeting_ta, ai_disclosure_ta FROM seniors WHERE id = ?",
                (auth.senior_id,),
            ).fetchone()
        )
        rows = conn.execute(
            "SELECT * FROM talk_messages WHERE senior_id = ? ORDER BY id ASC",
            (auth.senior_id,),
        ).fetchall()
        pending_map = _get_pending_map(conn, auth.senior_id)
        active_alerts = conn.execute(
            "SELECT COUNT(*) FROM family_alerts WHERE senior_id = ? AND status = 'active'",
            (auth.senior_id,),
        ).fetchone()[0]
        guard_active = _is_dependency_guard_active(conn, auth.senior_id)
    return {
        "profile": senior,
        "messages": [_row_to_message(r, pending_map) for r in rows],
        "gemini_configured": settings.has_gemini_key,
        "active_alerts_count": active_alerts,
        "dependency_guard_active": guard_active,
    }


@app.post("/api/talk/voice")
async def post_talk_voice(
    audio: UploadFile = File(...),
    duration_seconds: float = Form(default=4.0),
    silence_share: float | None = Form(default=None),
    avg_loudness: float | None = Form(default=None),
    auth: AuthContext = Depends(require_senior),
):
    raw_bytes = await audio.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty audio recording.")

    raw_mime = (audio.content_type or "audio/webm").split(";")[0].strip().lower()
    ext_map = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/mp4": ".m4a",
        "audio/mpeg": ".mp3",
        "audio/wav": ".wav",
    }
    ext = ext_map.get(raw_mime, ".webm")
    filename = f"voice_{auth.senior_id}_{uuid.uuid4().hex}{ext}"
    (settings.audio_dir / filename).write_bytes(raw_bytes)
    audio_url = f"/api/audio/{filename}"

    if silence_share is None or avg_loudness is None:
        wav_stats = _compute_wav_acoustics(raw_bytes)
        if wav_stats is not None:
            silence_share = wav_stats[0] if silence_share is None else silence_share
            avg_loudness = wav_stats[1] if avg_loudness is None else avg_loudness

    clean_silence = round(max(0.0, min(1.0, float(silence_share or 0.0))), 3)
    clean_loudness = round(max(0.0, min(1.0, float(avg_loudness or 0.0))), 3)

    with db_session(settings.database_path) as conn:
        history = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM talk_messages WHERE senior_id = ? ORDER BY id ASC",
                (auth.senior_id,),
            ).fetchall()
        ]
        guard_active = _is_dependency_guard_active(conn, auth.senior_id)
        pending_story = _get_pending_story(conn, auth.senior_id)

    offline_demo = False
    if settings.has_gemini_key:
        try:
            turn = gemini_service.process_voice_turn(
                raw_bytes,
                raw_mime,
                history,
                dependency_guard_active=guard_active,
                pending_story=pending_story,
            )
        except Exception:
            offline_demo = True
            turn = offline_fallback_voice_turn(
                dependency_guard_active=guard_active,
                pending_story=pending_story,
            )
    else:
        offline_demo = True
        turn = offline_fallback_voice_turn(
            dependency_guard_active=guard_active,
            pending_story=pending_story,
        )

    now_iso = datetime.now().isoformat(timespec="seconds")
    time_label = _current_time_label()
    safe_duration = max(1.0, float(duration_seconds))
    word_count = len(turn.transcript.split())
    wpm = round(word_count / (safe_duration / 60.0), 1)
    user_dur = _format_duration(round(safe_duration))

    reply_text = turn.reply_text
    new_pending_id: int | None = None
    saved_story = None

    with db_session(settings.database_path) as conn:
        if pending_story and not turn.self_harm_detected:
            decision = turn.consent_decision
            if decision == "none":
                decision = detect_consent_decision(turn.transcript)
            if decision == "confirm":
                saved_story = _save_pending_memory(conn, auth.senior_id, pending_story["id"])
                if "சேமி" not in reply_text and "பத்திர" not in reply_text:
                    reply_text = "நன்றி அம்மா! இந்த அழகான நினைவை உங்கள் நினைவுப் புத்தகத்தில் பத்திரப்படுத்திவிட்டேன்."
            elif decision == "decline":
                conn.execute(
                    "UPDATE pending_memories SET status = 'declined' WHERE id = ? AND senior_id = ?",
                    (pending_story["id"], auth.senior_id),
                )
        elif turn.life_story_detected and not turn.self_harm_detected:
            title_ta = turn.story_title_ta or "அழகான நினைவு"
            body_ta = turn.story_body_ta or turn.transcript
            new_pending_id = _create_pending_memory(conn, auth.senior_id, title_ta, body_ta)
            if "?" not in reply_text and "சேமிக்கட்டுமா" not in reply_text:
                reply_text = f"{reply_text} இந்த நினைவை உங்கள் நினைவுப் புத்தகத்தில் சேமிக்கட்டுமா அம்மா?"

        reply_dur = _estimate_tamil_duration(reply_text)

        cur_user = conn.execute(
            """
            INSERT INTO talk_messages (
                senior_id, sender, sender_label, time_label, message_type,
                duration_label, audio_url, text_ta, is_urgent,
                wpm, silence_share, avg_loudness, mood_score, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                auth.senior_id,
                "user",
                "நீங்கள்",
                time_label,
                "voice",
                user_dur,
                audio_url,
                turn.transcript,
                1 if turn.self_harm_detected else 0,
                wpm,
                clean_silence,
                clean_loudness,
                turn.mood_score,
                now_iso,
            ),
        )
        cur_reply = conn.execute(
            """
            INSERT INTO talk_messages (
                senior_id, sender, sender_label, time_label, message_type,
                duration_label, audio_url, text_ta, is_urgent, pending_story_id,
                is_offline_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                auth.senior_id,
                "thunai",
                "துணை",
                time_label,
                "voice",
                reply_dur,
                None,
                reply_text,
                1 if turn.self_harm_detected else 0,
                new_pending_id,
                1 if offline_demo else 0,
                now_iso,
            ),
        )
        urgent_alert = None
        if turn.self_harm_detected:
            urgent_alert = _raise_urgent_family_alert(conn, auth.senior_id)

        _record_talk_activity(
            conn,
            auth.senior_id,
            chat_minutes_delta=max(0.5, safe_duration / 60.0),
            topic_tag=turn.topic_tag,
            voice_metrics=(wpm, clean_silence, clean_loudness, turn.mood_score),
        )

        pending_map = _get_pending_map(conn, auth.senior_id)
        user_msg = _row_to_message(
            conn.execute(
                "SELECT * FROM talk_messages WHERE id = ?", (cur_user.lastrowid,)
            ).fetchone(),
            pending_map,
        )
        reply_msg = _row_to_message(
            conn.execute(
                "SELECT * FROM talk_messages WHERE id = ?", (cur_reply.lastrowid,)
            ).fetchone(),
            pending_map,
        )

    return {
        "user_message": user_msg,
        "reply_message": reply_msg,
        "urgent_alert_raised": turn.self_harm_detected,
        "urgent_alert": urgent_alert,
        "saved_story": saved_story,
        "offline_demo": offline_demo,
    }


@app.post("/api/talk/text")
def post_talk_text(payload: TextTurnRequest, auth: AuthContext = Depends(require_senior)):
    user_text = payload.text.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    local_urgent = contains_self_harm_signal(user_text)

    with db_session(settings.database_path) as conn:
        history = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM talk_messages WHERE senior_id = ? ORDER BY id ASC",
                (auth.senior_id,),
            ).fetchall()
        ]
        guard_active = _is_dependency_guard_active(conn, auth.senior_id)
        pending_story = _get_pending_story(conn, auth.senior_id)

    offline_demo = False
    if settings.has_gemini_key:
        try:
            turn = gemini_service.process_text_turn(
                user_text,
                history,
                dependency_guard_active=guard_active,
                pending_story=pending_story,
            )
        except Exception:
            offline_demo = True
            turn = offline_fallback_text_turn(
                user_text,
                dependency_guard_active=guard_active,
                pending_story=pending_story,
            )
    else:
        offline_demo = True
        turn = offline_fallback_text_turn(
            user_text,
            dependency_guard_active=guard_active,
            pending_story=pending_story,
        )

    reply_text = turn.reply_text
    topic_tag = turn.topic_tag
    is_urgent = turn.self_harm_detected or local_urgent
    if is_urgent and "14416" not in reply_text:
        reply_text = SAFE_URGENT_TAMIL_FALLBACK
    life_story_detected = turn.life_story_detected and not is_urgent
    story_title_ta = turn.story_title_ta
    story_body_ta = turn.story_body_ta
    consent_decision = turn.consent_decision
    text_mood_score = -0.9 if is_urgent else turn.mood_score

    now_iso = datetime.now().isoformat(timespec="seconds")
    time_label = _current_time_label()
    new_pending_id: int | None = None
    saved_story = None

    with db_session(settings.database_path) as conn:
        if pending_story and not is_urgent:
            decision = (
                consent_decision
                if consent_decision in ("confirm", "decline")
                else detect_consent_decision(user_text)
            )
            if decision == "confirm":
                saved_story = _save_pending_memory(conn, auth.senior_id, pending_story["id"])
                if "சேமி" not in reply_text and "பத்திர" not in reply_text:
                    reply_text = "நன்றி அம்மா! இந்த அழகான நினைவை உங்கள் நினைவுப் புத்தகத்தில் பத்திரப்படுத்திவிட்டேன்."
            elif decision == "decline":
                conn.execute(
                    "UPDATE pending_memories SET status = 'declined' WHERE id = ? AND senior_id = ?",
                    (pending_story["id"], auth.senior_id),
                )
        elif life_story_detected and not is_urgent:
            new_pending_id = _create_pending_memory(
                conn,
                auth.senior_id,
                story_title_ta or "அழகான நினைவு",
                story_body_ta or user_text,
            )
            if "?" not in reply_text and "சேமிக்கட்டுமா" not in reply_text:
                reply_text = f"{reply_text} இந்த நினைவை உங்கள் நினைவுப் புத்தகத்தில் சேமிக்கட்டுமா அம்மா?"

        reply_dur = _estimate_tamil_duration(reply_text)

        cur_user = conn.execute(
            """
            INSERT INTO talk_messages (
                senior_id, sender, sender_label, time_label, message_type,
                duration_label, audio_url, text_ta, is_urgent, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                auth.senior_id,
                "user",
                "நீங்கள்",
                time_label,
                "text",
                None,
                None,
                user_text,
                1 if is_urgent else 0,
                now_iso,
            ),
        )
        cur_reply = conn.execute(
            """
            INSERT INTO talk_messages (
                senior_id, sender, sender_label, time_label, message_type,
                duration_label, audio_url, text_ta, is_urgent, pending_story_id,
                is_offline_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                auth.senior_id,
                "thunai",
                "துணை",
                time_label,
                "voice",
                reply_dur,
                None,
                reply_text,
                1 if is_urgent else 0,
                new_pending_id,
                1 if offline_demo else 0,
                now_iso,
            ),
        )
        urgent_alert = None
        if is_urgent:
            urgent_alert = _raise_urgent_family_alert(conn, auth.senior_id)

        _record_talk_activity(
            conn,
            auth.senior_id,
            chat_minutes_delta=0.75,
            topic_tag=topic_tag,
            voice_metrics=None,
            text_mood_score=text_mood_score,
        )

        pending_map = _get_pending_map(conn, auth.senior_id)
        user_msg = _row_to_message(
            conn.execute(
                "SELECT * FROM talk_messages WHERE id = ?", (cur_user.lastrowid,)
            ).fetchone(),
            pending_map,
        )
        reply_msg = _row_to_message(
            conn.execute(
                "SELECT * FROM talk_messages WHERE id = ?", (cur_reply.lastrowid,)
            ).fetchone(),
            pending_map,
        )

    return {
        "user_message": user_msg,
        "reply_message": reply_msg,
        "urgent_alert_raised": is_urgent,
        "urgent_alert": urgent_alert,
        "saved_story": saved_story,
        "offline_demo": offline_demo,
    }


@app.post("/api/talk/tts")
def post_talk_tts(payload: TtsRequest, auth: AuthContext = Depends(require_senior)):
    if not settings.has_gemini_key:
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY is not configured in .env for Gemini TTS.",
        )
    try:
        wav_bytes = gemini_service.synthesize_tamil_speech(payload.text.strip())
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Gemini TTS failed: {exc}"
        ) from exc

    return Response(content=wav_bytes, media_type="audio/wav")


@app.get("/api/audio/{filename}")
def get_audio(filename: str, auth: AuthContext = Depends(require_senior)):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", filename):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    with db_session(settings.database_path) as conn:
        owned = conn.execute(
            "SELECT 1 FROM talk_messages WHERE senior_id = ? AND audio_url = ?",
            (auth.senior_id, f"/api/audio/{filename}"),
        ).fetchone()
    if not owned:
        raise HTTPException(status_code=403, detail="Not authorized to access this audio.")
    target = (settings.audio_dir / filename).resolve()
    if not target.is_file() or target.parent != settings.audio_dir:
        raise HTTPException(status_code=404, detail="Audio file not found.")
    return FileResponse(target)


@app.post("/api/memories/pending/{pending_id}/confirm")
def confirm_pending_memory(pending_id: int, auth: AuthContext = Depends(require_senior)):
    now_iso = datetime.now().isoformat(timespec="seconds")
    time_label = _current_time_label()
    confirm_text = "நன்றி அம்மா! இந்த அழகான நினைவை உங்கள் நினைவுப் புத்தகத்தில் சேமித்துவிட்டேன்."

    with db_session(settings.database_path) as conn:
        saved = _save_pending_memory(conn, auth.senior_id, pending_id)
        if not saved:
            raise HTTPException(status_code=404, detail="Pending story not found.")

        cur_reply = conn.execute(
            """
            INSERT INTO talk_messages (
                senior_id, sender, sender_label, time_label, message_type,
                duration_label, audio_url, text_ta, is_urgent, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                auth.senior_id,
                "thunai",
                "துணை",
                time_label,
                "voice",
                _estimate_tamil_duration(confirm_text),
                None,
                confirm_text,
                now_iso,
            ),
        )
        reply_msg = _row_to_message(
            conn.execute(
                "SELECT * FROM talk_messages WHERE id = ?", (cur_reply.lastrowid,)
            ).fetchone()
        )
    return {"status": "saved", "story": saved, "reply_message": reply_msg}


@app.post("/api/memories/pending/{pending_id}/decline")
def decline_pending_memory(pending_id: int, auth: AuthContext = Depends(require_senior)):
    now_iso = datetime.now().isoformat(timespec="seconds")
    time_label = _current_time_label()
    decline_text = "சரி அம்மா, இதைச் சேமிக்கவில்லை. நாம் தொடர்ந்து பேசலாம்."

    with db_session(settings.database_path) as conn:
        row = conn.execute(
            "SELECT * FROM pending_memories WHERE id = ? AND senior_id = ?",
            (pending_id, auth.senior_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pending story not found.")
        conn.execute(
            "UPDATE pending_memories SET status = 'declined' WHERE id = ? AND senior_id = ?",
            (pending_id, auth.senior_id),
        )
        cur_reply = conn.execute(
            """
            INSERT INTO talk_messages (
                senior_id, sender, sender_label, time_label, message_type,
                duration_label, audio_url, text_ta, is_urgent, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                auth.senior_id,
                "thunai",
                "துணை",
                time_label,
                "voice",
                _estimate_tamil_duration(decline_text),
                None,
                decline_text,
                now_iso,
            ),
        )
        reply_msg = _row_to_message(
            conn.execute(
                "SELECT * FROM talk_messages WHERE id = ?", (cur_reply.lastrowid,)
            ).fetchone()
        )
    return {"status": "declined", "reply_message": reply_msg}


# --- Family-Only Endpoints (Aggregated Trends, Nudges, Circles; NEVER Raw Transcripts) ---


@app.get("/api/family")
def get_family(auth: AuthContext = Depends(require_family)):
    """Return aggregated family trends, screening flags, nudges, and alerts.

    Never returns raw transcripts or talk_messages text.
    """
    with db_session(settings.database_path) as conn:
        senior = dict(
            conn.execute(
                """
                SELECT id, name_en, age, location_en, status_badge, status_summary, link_code
                FROM seniors WHERE id = ?
                """,
                (auth.senior_id,),
            ).fetchone()
        )
        base_metrics = dict(conn.execute("SELECT * FROM family_metrics WHERE id = 1").fetchone())
        signal_rows = conn.execute(
            "SELECT * FROM daily_voice_signals WHERE senior_id = ? ORDER BY day_index ASC",
            (auth.senior_id,),
        ).fetchall()
        topic_rows = conn.execute(
            "SELECT * FROM enjoyed_topics WHERE senior_id = ? ORDER BY mention_count DESC, last_seen_at DESC",
            (auth.senior_id,),
        ).fetchall()
        alerts = [
            dict(r)
            for r in conn.execute(
                "SELECT id, severity, title, message, helpline, status, created_at FROM family_alerts WHERE senior_id = ? AND status = 'active' ORDER BY id DESC",
                (auth.senior_id,),
            ).fetchall()
        ]
        interactions = compute_weekly_interactions(conn, auth.senior_id)

    daily_signals = [
        DailySignal(
            day_index=r["day_index"],
            date_label=r["date_label"],
            wpm=r["wpm"],
            silence_share=r["silence_share"],
            avg_loudness=r["avg_loudness"],
            mood_score=r["mood_score"],
        )
        for r in signal_rows
    ]
    screening = evaluate_screening(daily_signals)
    dependency_guard = evaluate_dependency_guard(
        signal_rows,
        interactions["weekly_total"],
        interactions["prev_week_total"],
    )
    nudges = generate_nudges(screening, dependency_guard, topic_rows)

    n_days = max(1, len(daily_signals) - 1)
    wellbeing_points = [
        {
            "day_index": sig.day_index,
            "x": round(12.0 + (idx / n_days) * (308.0 - 12.0), 1),
            "y": _signal_to_chart_y(sig, screening.baseline),
            "label": sig.date_label,
        }
        for idx, sig in enumerate(daily_signals)
    ]

    effective_status = "Needs attention" if (alerts or screening.flagged) else screening.status
    if alerts:
        effective_summary = senior["status_summary"]
    elif screening.flagged:
        effective_summary = (
            f"{len(screening.reasons)} voice signals shifted from her baseline for 2+ days in a row."
        )
    else:
        effective_summary = "Voice signals are close to her personal 7-day baseline."

    is_demo_senior = auth.senior_id == 1
    demo_label = (
        "Demo data · Meenakshi, 72 (Days 1–7 baseline, Days 8–14 declining)"
        if is_demo_senior
        else f"{senior['name_en']}, {senior['age']} · Linked senior"
    )

    return {
        "profile": {
            "name_en": senior["name_en"],
            "age": senior["age"],
            "location_en": senior["location_en"],
            "link_code": senior["link_code"],
            "status_badge": effective_status,
            "status_summary": effective_summary,
        },
        "metrics": {
            **interactions,
            "wellbeing_trend_label": "Declining vs baseline"
            if screening.flagged
            else "Steady",
            "privacy_note": base_metrics["privacy_note"],
        },
        "wellbeing_points": wellbeing_points,
        "screening": {
            "demo_label": demo_label,
            "status": effective_status,
            "flagged": screening.flagged,
            "reasons": screening.reasons,
            "disclaimer": screening.disclaimer,
            "baseline": {
                "wpm": screening.baseline.wpm,
                "silence_share": screening.baseline.silence_share,
                "avg_loudness": screening.baseline.avg_loudness,
                "mood_score": screening.baseline.mood_score,
            },
            "latest": {
                "day_index": screening.latest_day.day_index,
                "date_label": screening.latest_day.date_label,
                "wpm": screening.latest_day.wpm,
                "silence_share": screening.latest_day.silence_share,
                "avg_loudness": screening.latest_day.avg_loudness,
                "mood_score": screening.latest_day.mood_score,
            },
            "days": [
                {
                    "day_index": r["day_index"],
                    "date_label": r["date_label"],
                    "phase": r["phase"],
                    "wpm": r["wpm"],
                    "silence_share": r["silence_share"],
                    "avg_loudness": r["avg_loudness"],
                    "mood_score": r["mood_score"],
                    "ai_chat_minutes": r["ai_chat_minutes"],
                    "is_demo": bool(r["is_demo"]),
                }
                for r in signal_rows
            ],
        },
        "dependency_guard": dependency_guard,
        "enjoyed_topics": [r["topic_name"] for r in topic_rows[:5]],
        "actions": nudges,
        "alerts": alerts,
    }


@app.post("/api/family/interactions")
def log_human_interaction(
    payload: InteractionCreateRequest, auth: AuthContext = Depends(require_family)
):
    default_labels = {
        "family_call": "Family phone call",
        "video_call": "Family video call",
        "neighbor_visit": "Neighbor visit",
    }
    label = payload.label.strip() or default_labels[payload.interaction_type]
    now_iso = datetime.now().isoformat(timespec="seconds")

    with db_session(settings.database_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO human_interactions (senior_id, interaction_type, label, occurred_at, is_demo)
            VALUES (?, ?, ?, ?, 0)
            """,
            (auth.senior_id, payload.interaction_type, label, now_iso),
        )
        interactions = compute_weekly_interactions(conn, auth.senior_id)
        signal_rows = conn.execute(
            "SELECT * FROM daily_voice_signals WHERE senior_id = ? ORDER BY day_index ASC",
            (auth.senior_id,),
        ).fetchall()
        dependency_guard = evaluate_dependency_guard(
            signal_rows,
            interactions["weekly_total"],
            interactions["prev_week_total"],
        )

    return {
        "id": cur.lastrowid,
        "interaction_type": payload.interaction_type,
        "label": label,
        "metrics": interactions,
        "dependency_guard": dependency_guard,
    }


@app.post("/api/family/alerts/{alert_id}/acknowledge")
def acknowledge_family_alert(alert_id: int, auth: AuthContext = Depends(require_family)):
    with db_session(settings.database_path) as conn:
        row = conn.execute(
            "SELECT * FROM family_alerts WHERE id = ? AND senior_id = ?",
            (alert_id, auth.senior_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found.")
        conn.execute(
            "UPDATE family_alerts SET status = 'acknowledged' WHERE id = ? AND senior_id = ?",
            (alert_id, auth.senior_id),
        )
        remaining = conn.execute(
            "SELECT COUNT(*) FROM family_alerts WHERE senior_id = ? AND status = 'active'",
            (auth.senior_id,),
        ).fetchone()[0]
        if remaining == 0:
            conn.execute(
                """
                UPDATE seniors
                SET status_badge = ?, status_summary = ?
                WHERE id = ?
                """,
                (
                    "Doing well",
                    "Calm morning routine and steady conversation energy.",
                    auth.senior_id,
                ),
            )
    return {"id": alert_id, "status": "acknowledged", "remaining_active": remaining}


@app.get("/api/circles")
def get_circles(_: AuthContext = Depends(require_family)):
    with db_session(settings.database_path) as conn:
        rows = conn.execute(
            "SELECT * FROM circles ORDER BY section ASC, sort_order ASC"
        ).fetchall()
    peer_groups = [dict(r) for r in rows if r["section"] == "peer_groups"]
    local_helpers = [dict(r) for r in rows if r["section"] == "local_helpers"]
    return {"peer_groups": peer_groups, "local_helpers": local_helpers}


# --- Shared Endpoints (Senior + Family, strictly scoped to auth.senior_id) ---


@app.get("/api/memories")
def get_memories(auth: AuthContext = Depends(require_auth)):
    with db_session(settings.database_path) as conn:
        senior = dict(
            conn.execute(
                "SELECT id, name_ta, name_en FROM seniors WHERE id = ?",
                (auth.senior_id,),
            ).fetchone()
        )
        stories = [
            dict(r)
            for r in conn.execute(
                "SELECT id, date_label, title_ta, body_ta FROM memories WHERE senior_id = ? ORDER BY sort_order ASC",
                (auth.senior_id,),
            ).fetchall()
        ]
    return {"profile": senior, "memories": stories}


@app.get("/api/memories/keepsake")
def download_keepsake(auth: AuthContext = Depends(require_auth)):
    with db_session(settings.database_path) as conn:
        senior = dict(
            conn.execute(
                "SELECT name_ta FROM seniors WHERE id = ?", (auth.senior_id,)
            ).fetchone()
        )
        stories = [
            dict(r)
            for r in conn.execute(
                "SELECT date_label, title_ta, body_ta FROM memories WHERE senior_id = ? ORDER BY sort_order ASC",
                (auth.senior_id,),
            ).fetchall()
        ]

    pdf_bytes = build_keepsake_pdf(stories, elder_name_ta=senior["name_ta"])
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="meenakshi-amma-keepsake.pdf"'
        },
    )


@app.post("/api/demo/reset")
def reset_demo():
    reset_demo_data(settings.database_path)
    return {"status": "reset"}


# --- Static Files & Role-Protected Page Routes ---


app.mount(
    "/static",
    StaticFiles(directory=str(settings.frontend_dir)),
    name="static",
)


def _forbidden_page(role: str, attempted_path: str) -> HTMLResponse:
    home_path = "/talk" if role == "senior" else "/family"
    home_label = "Go to Talk" if role == "senior" else "Go to Family"
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Access Restricted — Thunai</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body>
  <main class="screen" style="padding: 40px 20px; gap: 20px; justify-content: center;">
    <article class="card card-urgent-alert">
      <h1 class="text-headline-lg">Access Restricted (403)</h1>
      <p class="text-body-lg">
        Your signed-in role (<strong>{html.escape(role)}</strong>) does not have permission to open <code>{html.escape(attempted_path)}</code>.
      </p>
      <a href="{home_path}" class="btn btn-primary">{home_label}</a>
    </article>
  </main>
</body>
</html>"""
    return HTMLResponse(content=body, status_code=403)


@app.get("/")
@app.get("/login")
def serve_login_or_home():
    return FileResponse(settings.frontend_dir / "index.html")


@app.get("/talk")
def serve_talk_page(auth: AuthContext | None = Depends(get_optional_auth)):
    if not auth:
        return RedirectResponse(url="/login", status_code=302)
    if auth.role != "senior":
        return _forbidden_page(auth.role, "/talk")
    return FileResponse(settings.frontend_dir / "index.html")


@app.get("/family")
def serve_family_page(auth: AuthContext | None = Depends(get_optional_auth)):
    if not auth:
        return RedirectResponse(url="/login", status_code=302)
    if auth.role != "family":
        return _forbidden_page(auth.role, "/family")
    return FileResponse(settings.frontend_dir / "index.html")


@app.get("/circles")
def serve_circles_page(auth: AuthContext | None = Depends(get_optional_auth)):
    if not auth:
        return RedirectResponse(url="/login", status_code=302)
    if auth.role != "family":
        return _forbidden_page(auth.role, "/circles")
    return FileResponse(settings.frontend_dir / "index.html")


@app.get("/memory-keeper")
def serve_memories_page(auth: AuthContext | None = Depends(get_optional_auth)):
    if not auth:
        return RedirectResponse(url="/login", status_code=302)
    return FileResponse(settings.frontend_dir / "index.html")
