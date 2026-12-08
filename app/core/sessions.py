"""Server-side session lifecycle management with rotation, expiration, and revocation."""

from datetime import timedelta, timezone
from typing import Optional

from fastapi import Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import generate_secure_token, hash_token, utcnow
from app.models.auth import User, UserSession


def _ensure_utc(dt):
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def create_user_session(
    db: Session,
    user: User,
    request: Request,
    response: Response,
    remember_me: bool = False,
) -> str:
    """Create a fresh server-side session and set an HttpOnly cookie."""
    settings = get_settings()

    # Invalidate existing session cookie if user is re-authenticating (session ID rotation)
    old_raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if old_raw_token:
        revoke_session_by_token(db, old_raw_token)

    raw_token = generate_secure_token(32)
    token_hash = hash_token(raw_token)

    ttl_seconds = settings.SESSION_MAX_AGE_SECONDS
    if remember_me:
        ttl_seconds = max(ttl_seconds, 7 * 24 * 3600)

    now = utcnow()
    expires_at = now + timedelta(seconds=ttl_seconds)

    client_ip = request.client.host if request.client else None
    user_agent = (request.headers.get("user-agent") or "")[:250]

    sess = UserSession(
        session_token_hash=token_hash,
        user_id=user.id,
        ip_address=client_ip,
        user_agent=user_agent,
        remember_me=remember_me,
        is_revoked=False,
        created_at=now,
        expires_at=expires_at,
        last_seen_at=now,
    )
    db.add(sess)
    db.commit()

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    is_https = request.url.scheme == "https" or forwarded_proto == "https"
    cookie_secure = settings.SESSION_COOKIE_SECURE or is_https

    cookie_kwargs = {
        "key": settings.SESSION_COOKIE_NAME,
        "value": raw_token,
        "httponly": True,
        "samesite": settings.SESSION_COOKIE_SAMESITE,
        "secure": cookie_secure,
        "path": "/",
    }
    if remember_me:
        cookie_kwargs["max_age"] = ttl_seconds

    response.set_cookie(**cookie_kwargs)
    return raw_token


def get_session_user(db: Session, raw_token: Optional[str]) -> Optional[User]:
    """Resolve active, non-expired user from a session cookie token."""
    if not raw_token:
        return None
    token_hash = hash_token(raw_token)
    sess = (
        db.query(UserSession)
        .filter(
            UserSession.session_token_hash == token_hash,
            UserSession.is_revoked.is_(False),
        )
        .first()
    )
    if not sess:
        return None

    now = utcnow()
    if _ensure_utc(sess.expires_at) <= now:
        sess.is_revoked = True
        db.commit()
        return None

    user = db.query(User).filter(User.id == sess.user_id).first()
    if not user or not user.is_active:
        sess.is_revoked = True
        db.commit()
        return None

    sess.last_seen_at = now
    db.commit()
    return user


def revoke_session_by_token(db: Session, raw_token: Optional[str]) -> None:
    if not raw_token:
        return
    token_hash = hash_token(raw_token)
    sess = db.query(UserSession).filter(UserSession.session_token_hash == token_hash).first()
    if sess and not sess.is_revoked:
        sess.is_revoked = True
        db.commit()


def revoke_all_user_sessions(db: Session, user_id: int) -> None:
    """Revoke every active session for a user (used on password reset/change)."""
    db.query(UserSession).filter(
        UserSession.user_id == user_id,
        UserSession.is_revoked.is_(False),
    ).update({"is_revoked": True})
    db.commit()


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
