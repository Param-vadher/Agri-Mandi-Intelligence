"""HMAC-signed CSRF token generation and verification."""

import hashlib
import hmac
import secrets
from typing import Optional

from fastapi import Request

from app.config import get_settings


def generate_csrf_token() -> str:
    """Generate a signed double-submit CSRF token."""
    settings = get_settings()
    nonce = secrets.token_urlsafe(24)
    sig = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{sig}"


def verify_csrf_token(token: Optional[str]) -> bool:
    """Verify HMAC signature on a CSRF token."""
    if not token or "." not in token:
        return False
    nonce, sig = token.rsplit(".", 1)
    if not nonce or not sig:
        return False
    settings = get_settings()
    expected = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(sig, expected)


def validate_request_csrf(request: Request, submitted_token: Optional[str]) -> bool:
    """Validate CSRF token matches cookie and signature."""
    settings = get_settings()
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if not cookie_token or not submitted_token:
        return False
    if not hmac.compare_digest(cookie_token, submitted_token):
        return False
    return verify_csrf_token(submitted_token)
