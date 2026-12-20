"""Configuration loader reading environment variables and secrets from .env."""

from dataclasses import dataclass
import os
from pathlib import Path
import secrets

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_secret_key: str
    app_env: str
    host: str
    port: int
    database_path: Path
    session_cookie_name: str
    session_ttl_hours: int
    device_cookie_name: str
    device_ttl_days: int
    firebase_api_key: str
    firebase_auth_domain: str
    firebase_project_id: str
    firebase_app_id: str
    gemini_api_key: str
    gemini_model: str
    gemini_tts_model: str
    gemini_tts_voice: str
    base_dir: Path
    frontend_dir: Path
    audio_dir: Path

    @property
    def has_gemini_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key) and key != "your-gemini-api-key-here"

    @property
    def has_firebase_config(self) -> bool:
        vals = (
            self.firebase_api_key.strip(),
            self.firebase_auth_domain.strip(),
            self.firebase_project_id.strip(),
            self.firebase_app_id.strip(),
        )
        return all(
            v and not v.startswith("your-firebase") and not v.startswith("your-project")
            for v in vals
        )


def get_settings() -> Settings:
    raw_db = os.getenv("DATABASE_PATH", "./thunai.db")
    db_path = Path(raw_db)
    if not db_path.is_absolute():
        db_path = (BASE_DIR / db_path).resolve()

    audio_dir = (BASE_DIR / "data" / "audio").resolve()
    audio_dir.mkdir(parents=True, exist_ok=True)

    secret = os.getenv("APP_SECRET_KEY", "").strip()
    if not secret:
        secret = secrets.token_hex(32)

    return Settings(
        app_secret_key=secret,
        app_env=os.getenv("APP_ENV", "development"),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        database_path=db_path,
        session_cookie_name=os.getenv("SESSION_COOKIE_NAME", "thunai_session"),
        session_ttl_hours=int(os.getenv("SESSION_TTL_HOURS", "24")),
        device_cookie_name=os.getenv("DEVICE_COOKIE_NAME", "thunai_device"),
        device_ttl_days=int(os.getenv("DEVICE_TTL_DAYS", "30")),
        firebase_api_key=os.getenv("FIREBASE_API_KEY", ""),
        firebase_auth_domain=os.getenv("FIREBASE_AUTH_DOMAIN", ""),
        firebase_project_id=os.getenv("FIREBASE_PROJECT_ID", ""),
        firebase_app_id=os.getenv("FIREBASE_APP_ID", ""),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
        gemini_tts_model=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
        gemini_tts_voice=os.getenv("GEMINI_TTS_VOICE", "Kore"),
        base_dir=BASE_DIR,
        frontend_dir=(BASE_DIR / "frontend").resolve(),
        audio_dir=audio_dir,
    )
