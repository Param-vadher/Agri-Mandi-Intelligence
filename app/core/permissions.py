"""Role-based access control (RBAC), CSRF enforcement, and audit logging."""

from typing import Callable, Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.csrf import validate_request_csrf
from app.core.logger import get_logger
from app.core.sessions import get_session_user
from app.database import get_db
from app.models.auth import User
from app.models.operations import AuditLog

sec_logger = get_logger("agrimandi.security")


def record_audit_log(
    db: Session,
    action: str,
    resource: str,
    status_str: str = "success",
    user: Optional[User] = None,
    ip_address: Optional[str] = None,
    details: Optional[str] = None,
) -> None:
    """Persist security/admin audit trail entry without sensitive secrets."""
    entry = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else None,
        action=action,
        resource=resource,
        status=status_str,
        ip_address=ip_address,
        details=details[:1000] if details else None,
    )
    db.add(entry)
    db.commit()


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    """Return authenticated user if session cookie is valid, else None."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    user = get_session_user(db, raw_token)
    request.state.user = user
    return user


def get_current_user(
    request: Request,
    user: Optional[User] = Depends(get_optional_user),
) -> User:
    """Require an authenticated active user."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable:
    """Enforce backend role authorization on API and page routes."""
    normalized = {r.lower() for r in allowed_roles}

    def _dependency(user: User = Depends(get_current_user)) -> User:
        user_roles = {r.lower() for r in user.role_names}
        if not (user_roles & normalized):
            sec_logger.warning(
                "Unauthorized role access attempt by user=%s roles=%s required=%s",
                user.username,
                list(user_roles),
                list(normalized),
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return user

    return _dependency


require_farmer_or_above = require_roles("farmer", "trader", "admin")
require_trader_or_admin = require_roles("trader", "admin")
require_admin = require_roles("admin")


async def verify_csrf(request: Request) -> None:
    """Verify CSRF token from X-CSRF-Token header or form field for state-changing requests."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return

    token = request.headers.get("X-CSRF-Token")
    if not token:
        content_type = (request.headers.get("content-type") or "").lower()
        if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
            form = await request.form()
            token = form.get("csrf_token")
    if not validate_request_csrf(request, token):
        sec_logger.warning("CSRF validation failed for path=%s", request.url.path)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
