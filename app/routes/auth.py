"""Authentication, profile, and password-management REST API routes."""

from datetime import timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.logger import get_logger
from app.core.permissions import get_current_user, record_audit_log, verify_csrf
from app.core.rate_limiter import rate_limiter
from app.core.security import (
    generate_secure_token,
    hash_password,
    hash_token,
    needs_rehash,
    utcnow,
    validate_password_strength,
    verify_password,
)
from app.core.sessions import (
    clear_session_cookie,
    create_user_session,
    revoke_all_user_sessions,
    revoke_session_by_token,
)
from app.database import get_db
from app.models.auth import PasswordResetToken, Role, User, UserRole
from app.models.workspace import Watchlist
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
sec_logger = get_logger("agrimandi.security")


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        preferred_language=user.preferred_language,
        preferred_theme=user.preferred_theme,
        state_preference=user.state_preference,
        roles=user.role_names,
        primary_role=user.primary_role,
        is_active=user.is_active,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Public registration for Farmer and Trader roles only (Admin registration is forbidden)."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check_and_record(
        f"register:{client_ip}", max_attempts=10, window_seconds=300
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many registration attempts. Retry after {retry_after} seconds.",
        )

    ok, msg = validate_password_strength(payload.password, settings.PASSWORD_MIN_LENGTH)
    if not ok:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=msg)

    normalized_email = payload.email.strip().lower()
    existing = (
        db.query(User)
        .filter((User.username == payload.username) | (User.email == normalized_email))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that username or email already exists.",
        )

    # Strictly enforce only non-admin public registration roles
    requested_role = payload.role if payload.role in ("farmer", "trader") else "farmer"
    role_obj = db.query(Role).filter(Role.name == requested_role).first()
    if not role_obj:
        role_obj = Role(name=requested_role, description=f"{requested_role.title()} role")
        db.add(role_obj)
        db.flush()

    user = User(
        username=payload.username,
        email=normalized_email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        phone=payload.phone,
        state_preference=payload.state_preference,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role_obj.id))
    db.add(Watchlist(user_id=user.id, name="My AgriMandi Watchlist"))
    db.commit()
    db.refresh(user)

    create_user_session(db, user, request, response, remember_me=False)
    record_audit_log(
        db,
        action="user_registered",
        resource=f"user:{user.username}",
        user=user,
        ip_address=client_ip,
        details=f"Registered with role={requested_role}",
    )
    return _to_user_response(user)


@router.post("/login", response_model=UserResponse)
def login_user(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Authenticate user with Argon2id and rotate session token."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    identifier = payload.identifier.strip()
    rate_key = f"login:{client_ip}:{identifier.lower()}"

    allowed, retry_after = rate_limiter.check_and_record(
        rate_key,
        max_attempts=settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        sec_logger.warning("Rate-limited login attempt ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many login attempts. Please wait {retry_after} seconds.",
        )

    user = (
        db.query(User)
        .filter((User.username == identifier) | (User.email == identifier.lower()))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_login_attempts += 1
            db.commit()
        record_audit_log(
            db,
            action="login_failed",
            resource=f"identifier:{identifier[:40]}",
            status_str="failure",
            ip_address=client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    if not user.is_active:
        record_audit_log(
            db,
            action="login_blocked_inactive",
            resource=f"user:{user.username}",
            status_str="failure",
            user=user,
            ip_address=client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.failed_login_attempts = 0
    user.last_login_at = utcnow()
    db.commit()

    rate_limiter.reset(rate_key)
    create_user_session(db, user, request, response, remember_me=payload.remember_me)
    record_audit_log(
        db,
        action="login_success",
        resource=f"user:{user.username}",
        user=user,
        ip_address=client_ip,
    )
    return _to_user_response(user)


@router.post("/logout")
def logout_user(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Invalidate server-side session and clear cookie."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if raw_token:
        revoke_session_by_token(db, raw_token)
    clear_session_cookie(response)
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return currently authenticated user profile."""
    return _to_user_response(current_user)


@router.put("/profile", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Update authenticated user's profile and UI preferences."""
    current_user.full_name = payload.full_name.strip()
    current_user.phone = payload.phone.strip() if payload.phone else None
    current_user.state_preference = payload.state_preference
    current_user.preferred_language = payload.preferred_language
    current_user.preferred_theme = payload.preferred_theme
    db.commit()
    db.refresh(current_user)

    client_ip = request.client.host if request.client else "unknown"
    record_audit_log(
        db,
        action="profile_updated",
        resource=f"user:{current_user.username}",
        user=current_user,
        ip_address=client_ip,
    )
    return _to_user_response(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Change password, invalidate all existing sessions, and issue a rotated session."""
    settings = get_settings()
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    ok, msg = validate_password_strength(payload.new_password, settings.PASSWORD_MIN_LENGTH)
    if not ok:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=msg)

    current_user.password_hash = hash_password(payload.new_password)
    db.commit()

    revoke_all_user_sessions(db, current_user.id)
    create_user_session(db, current_user, request, response, remember_me=False)

    client_ip = request.client.host if request.client else "unknown"
    record_audit_log(
        db,
        action="password_changed",
        resource=f"user:{current_user.username}",
        user=current_user,
        ip_address=client_ip,
    )
    return {"message": "Password changed successfully. Other sessions have been signed out."}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Prepare a single-use expiring password reset token without revealing email existence."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check_and_record(
        f"forgot:{client_ip}", max_attempts=5, window_seconds=300
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many requests. Retry after {retry_after} seconds.",
        )

    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email, User.is_active.is_(True)).first()
    if user:
        raw_token = generate_secure_token(32)
        token_hash = hash_token(raw_token)
        expires_at = utcnow() + timedelta(seconds=settings.PASSWORD_RESET_TTL_SECONDS)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                is_used=False,
                expires_at=expires_at,
                requested_ip=client_ip,
            )
        )
        db.commit()

        # In local development without SMTP, write reset link to a local-only file (never HTTP response)
        if not settings.SMTP_HOST:
            dev_reset_log = Path(settings.logs_dir) / "local_password_reset_links.txt"
            with dev_reset_log.open("a", encoding="utf-8") as fh:
                fh.write(
                    f"[{utcnow().isoformat()}] username={user.username} "
                    f"reset_url=/reset-password?token={raw_token}\n"
                )

        record_audit_log(
            db,
            action="password_reset_requested",
            resource=f"user:{user.username}",
            user=user,
            ip_address=client_ip,
        )

    return {
        "message": "If an account matches that email address, password reset instructions have been prepared."
    }


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    _csrf: None = Depends(verify_csrf),
):
    """Reset password using an unexpired, single-use token."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check_and_record(
        f"reset:{client_ip}", max_attempts=5, window_seconds=300
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many password reset attempts. Retry after {retry_after} seconds.",
        )

    ok, msg = validate_password_strength(payload.new_password, settings.PASSWORD_MIN_LENGTH)
    if not ok:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=msg)

    token_hash = hash_token(payload.token.strip())
    record = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    now = utcnow()
    if not record or record.is_used:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")

    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token.")

    user.password_hash = hash_password(payload.new_password)
    record.is_used = True
    record.used_at = now
    db.commit()

    revoke_all_user_sessions(db, user.id)
    client_ip = request.client.host if request.client else "unknown"
    record_audit_log(
        db,
        action="password_reset_completed",
        resource=f"user:{user.username}",
        user=user,
        ip_address=client_ip,
    )
    return {"message": "Password reset successfully. Please sign in with your new password."}
