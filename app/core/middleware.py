"""Security headers, CSRF cookie setup, and request-size limiting middleware."""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import get_settings
from app.core.csrf import generate_csrf_token, verify_csrf_token


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach defensive HTTP security headers and ensure CSRF cookie availability."""

    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()

        # Enforce maximum request content length on non-upload or oversized payloads
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.MAX_UPLOAD_SIZE + 1024 * 1024:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request payload exceeds maximum allowed size."},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

        response = await call_next(request)

        # Ensure CSRF cookie exists on GET responses for forms/AJAX
        existing_csrf = request.cookies.get(settings.CSRF_COOKIE_NAME)
        if not verify_csrf_token(existing_csrf):
            csrf_token = generate_csrf_token()
            request.state.csrf_token = csrf_token
            response.set_cookie(
                key=settings.CSRF_COOKIE_NAME,
                value=csrf_token,
                httponly=False,  # Readable by same-origin JS to send in X-CSRF-Token header
                samesite=settings.SESSION_COOKIE_SAMESITE,
                secure=settings.SESSION_COOKIE_SECURE,
                path="/",
            )
        else:
            request.state.csrf_token = existing_csrf

        # Content Security Policy compatible with local vendor libs and Plotly/Leaflet inline styles
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://tile.openstreetmap.org; "
            "font-src 'self' data:; "
            "connect-src 'self' https://router.project-osrm.org; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        response.headers["Content-Security-Policy"] = csp
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if settings.is_production and settings.SESSION_COOKIE_SECURE:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
