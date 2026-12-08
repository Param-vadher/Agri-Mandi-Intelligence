# Security Architecture & Threat Controls (`SECURITY.md`)

AgriMandi Intelligence applies defense-in-depth protections across authentication, session handling, role-based access control, file uploads, outbound requests, and data exports.

---

## Implemented Protections

### 1. Authentication & Passwords
- **Argon2id Hashing:** `argon2-cffi` (`time_cost=3`, `memory_cost=65536`, `parallelism=2`, `Type.ID`). Plaintext passwords are never stored or logged.
- **Password Policy:** Minimum 8 characters with complexity checks, plus explicit support for long passphrases (`>= 14` characters).
- **Generic Failure Messages:** Login errors never disclose whether username/email exists; password reset requests return identical responses for existing and unknown emails.
- **Role-Based Access Control:** Backend FastAPI dependencies (`get_current_user`, `require_trader_or_admin`, `require_admin`) protect every `/api/v1/` data endpoint, workspace route, and page route independently of UI visibility (`farmer`/`trader` blocked from `/admin`, `/data-sources`, and `/data-quality`).
- **Rate Limiting:** Sliding-window in-memory rate limiter enforced on login (`5` failed attempts / `300s`), registration (`10` / `300s`), forgot-password (`5` / `300s`), password reset verification (`5` / `300s`), and contact form (`5` / `300s`).
- **Response & Cache Hardening:** `Cache-Control: no-store, no-cache, must-revalidate, private`, `Pragma: no-cache`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `X-Permitted-Cross-Domain-Policies: none`, automatic `Secure` cookies over HTTPS / `X-Forwarded-Proto: https`, and disabled `/docs`, `/redoc`, and `/openapi.json` when `APP_ENV=production`.
- **Password Reset Tokens:** Cryptographically random (`secrets.token_urlsafe(32)`), stored as SHA-256 digests, single-use (`is_used`), and short-lived (`30` minutes).

### 2. Sessions, Cookies & CSRF
- **Opaque Server-Side Sessions:** Raw tokens exist only in `HttpOnly`, `SameSite=Lax` cookies; SQLite stores SHA-256 hashes with server-side `expires_at` and `is_revoked`.
- **Session Rotation & Revocation:** Sessions rotate upon login and all active sessions for a user are revoked upon logout, password change, password reset, or account deactivation.
- **CSRF Protection:** Double-submit HMAC-signed CSRF token (`agrimandi_csrf` cookie matched against `X-CSRF-Token` header or form field) enforced on all state-changing endpoints.

### 3. Role-Based Access Control (RBAC)
- Backend FastAPI dependencies (`get_current_user`, `require_trader_or_admin`, `require_admin`) enforce permissions independently of UI visibility.
- Public registration is strictly restricted to `farmer` and `trader` roles (`Literal["farmer", "trader"]`). Administrators can only be created via `scripts/create_admin.py`.
- Ownership verification prevents users from reading, modifying, or deleting another user's watchlist items, alerts, or notifications.
- Removal or deactivation of the last active administrator is blocked.

### 4. Input, Upload, Export & Outbound Protections
- **SQL Injection Prevention:** Parameterized SQLAlchemy ORM queries throughout.
- **XSS Prevention:** Jinja2 auto-escaping plus `AgriAPI.escapeHtml` for dynamic DOM inserts.
- **File Upload Security:** `CSVImporter` enforces `.csv` / `.xlsx` extensions, 10 MB size cap, 50,000 row / 40 column caps, binary magic-byte header rejection (`MZ`, `\x7fELF`), `.xlsx` `vbaProject.bin` macro rejection, safe UUID temp filenames outside `static/`, and immediate temp cleanup.
- **Spreadsheet Formula Injection:** CSV and Excel exports escape leading `=`, `+`, `-`, `@`, `\t`, `\r` characters with a leading `'`.
- **SSRF Prevention:** `validate_outbound_url` enforces `http/https`, blocks loopback/private/link-local/reserved IPs, checks DNS resolution, and restricts crawlers to an explicit `APPROVED_DATA_SOURCE_HOSTS` allowlist.
- **Security Headers:** `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` (plus HSTS in HTTPS production).

---

## Deployment Assumptions & Known Limitations

1. **Local HTTP Development Mode:** `SESSION_COOKIE_SECURE=false` is configured for local `http://127.0.0.1:8000` demonstration. Production deployments behind TLS **must** set `APP_ENV=production` and `SESSION_COOKIE_SECURE=true`.
2. **In-Memory Rate Limiter:** Rate-limiting state lives in process memory; multi-worker deployments should place rate limiting in Redis or an upstream reverse proxy (Nginx/Caddy).
3. **Local Password Reset Delivery:** When SMTP is unconfigured (`SMTP_HOST` empty), password reset links are written strictly to `logs/local_password_reset_links.txt` on the local host and never returned in HTTP responses.
4. **CSP Compatibility:** `script-src 'self' 'unsafe-inline'` and `style-src 'self' 'unsafe-inline'` are used to accommodate Plotly.js and Jinja inline page initialization scripts; moving inline page scripts to external `.js` files with nonces would further tighten CSP.
5. **Testing Disclaimer:** Passing automated defensive security tests verifies the tested controls against local fixtures and does not certify absolute security in all deployment environments.
