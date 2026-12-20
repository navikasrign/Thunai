"""Server-side Firebase ID token verification using Google's public x509 keys."""

from __future__ import annotations

from dataclasses import dataclass
import re
import time

from cryptography.x509 import load_pem_x509_certificate
import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
import requests

GOOGLE_CERTS_URL = (
    "https://www.googleapis.com/robot/v1/metadata/x509/"
    "securetoken@system.gserviceaccount.com"
)

_cert_cache: dict[str, str] = {}
_cert_cache_expires_at: float = 0.0


class FirebaseTokenError(Exception):
    """Typed verification failure mapped cleanly to HTTP 401/503 responses."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class VerifiedPhoneClaims:
    uid: str
    phone_number: str


def _parse_max_age(cache_control: str) -> int:
    match = re.search(r"max-age=(\d+)", cache_control or "")
    return int(match.group(1)) if match else 3600


def fetch_firebase_certs() -> dict[str, str]:
    """Fetch and cache Google's Firebase public x509 certificates."""
    global _cert_cache, _cert_cache_expires_at
    now = time.time()
    if _cert_cache and now < _cert_cache_expires_at:
        return _cert_cache

    resp = requests.get(GOOGLE_CERTS_URL, timeout=10)
    resp.raise_for_status()
    certs = resp.json()
    max_age = _parse_max_age(resp.headers.get("Cache-Control", ""))
    _cert_cache = certs
    _cert_cache_expires_at = now + max(60, max_age)
    return _cert_cache


def verify_firebase_id_token(
    id_token: str, project_id: str
) -> VerifiedPhoneClaims:
    """Verify Firebase RS256 ID token claims and extract the trusted phone_number."""
    clean_project = (project_id or "").strip()
    if not clean_project or clean_project.startswith("your-project"):
        raise FirebaseTokenError(
            "not_configured",
            "Firebase Project ID is not configured in .env.",
        )

    if not id_token or id_token.count(".") != 2:
        raise FirebaseTokenError(
            "invalid_token",
            "தவறான OTP அடையாளச் சான்று. மீண்டும் முயற்சிக்கவும்.",
        )

    try:
        header = jwt.get_unverified_header(id_token)
    except InvalidTokenError as exc:
        raise FirebaseTokenError(
            "invalid_token",
            "தவறான OTP அடையாளச் சான்று. மீண்டும் முயற்சிக்கவும்.",
        ) from exc

    if header.get("alg") != "RS256" or not header.get("kid"):
        raise FirebaseTokenError(
            "invalid_token",
            "தவறான OTP அடையாளச் சான்று. மீண்டும் முயற்சிக்கவும்.",
        )

    certs = fetch_firebase_certs()
    pem = certs.get(header["kid"])
    if not pem:
        raise FirebaseTokenError(
            "invalid_token",
            "தவறான OTP அடையாளச் சான்று. மீண்டும் முயற்சிக்கவும்.",
        )

    public_key = load_pem_x509_certificate(pem.encode("utf-8")).public_key()
    expected_issuer = f"https://securetoken.google.com/{clean_project}"

    try:
        decoded = jwt.decode(
            id_token,
            key=public_key,
            algorithms=["RS256"],
            audience=clean_project,
            issuer=expected_issuer,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except ExpiredSignatureError as exc:
        raise FirebaseTokenError(
            "expired_token",
            "OTP காலாவதியாகிவிட்டது. புதிய OTP பெறவும்.",
        ) from exc
    except InvalidTokenError as exc:
        raise FirebaseTokenError(
            "invalid_token",
            "தவறான OTP குறியீடு அல்லது சான்று. மீண்டும் சரிபார்க்கவும்.",
        ) from exc

    uid = str(decoded.get("sub", "")).strip()
    phone = str(decoded.get("phone_number", "")).strip()
    if not uid:
        raise FirebaseTokenError(
            "invalid_token",
            "தவறான OTP அடையாளச் சான்று.",
        )
    if not phone:
        raise FirebaseTokenError(
            "missing_phone",
            "இந்த சான்றில் தொலைபேசி எண் இல்லை.",
        )

    return VerifiedPhoneClaims(uid=uid, phone_number=phone)
