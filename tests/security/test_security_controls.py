"""Defensive security tests covering auth, RBAC, CSRF, SSRF, uploads, headers, and formula injection."""

from datetime import timedelta
import uuid

import pytest

from app.core.exceptions import UnsafeOutboundURLError
from app.core.security import sanitize_spreadsheet_cell, utcnow, validate_outbound_url
from app.models.auth import PasswordResetToken
from tests.conftest import create_test_user, csrf_headers, login_client


def test_unauthenticated_access_blocked(client):
    for endpoint in (
        "/api/v1/auth/me",
        "/api/v1/admin/users",
        "/api/v1/commodities",
        "/api/v1/mandis",
        "/api/v1/prices",
        "/api/v1/prices/filters",
        "/api/v1/prices/latest",
        "/api/v1/prices/history?commodity=Onion",
        "/api/v1/transport/vehicles",
        "/api/v1/dashboard/summary",
        "/api/v1/volatility?commodity=Onion",
        "/api/v1/forecast?commodity=Onion&market=Lasalgaon%20APMC",
        "/api/v1/evaluation?commodity=Onion",
    ):
        assert client.get(endpoint).status_code == 401, f"Expected 401 for {endpoint}"

    page_resp = client.get("/dashboard", follow_redirects=False)
    assert page_resp.status_code == 302
    assert "/login" in page_resp.headers["location"]


def test_public_admin_registration_blocked(client):
    uid = uuid.uuid4().hex[:8]
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": f"evil_{uid}",
            "email": f"evil_{uid}@example.com",
            "full_name": "Evil Admin",
            "password": f"AgriPass@{uid}",
            "role": "admin",
        },
        headers=csrf_headers(client),
    )
    assert resp.status_code == 422


def test_rbac_enforcement_farmer_vs_trader_vs_admin(client, db_session):
    farmer, f_pwd = create_test_user(db_session, "farmer")
    login_client(client, farmer.username, f_pwd)

    # Farmer blocked from Trader-only & Admin-only endpoints and internal ETL pages
    assert client.get("/api/v1/arbitrage/matrix").status_code == 403
    assert client.get("/api/v1/elasticity").status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.get("/admin", follow_redirects=False).status_code == 403
    assert client.get("/data-sources", follow_redirects=False).status_code == 403
    assert client.get("/data-quality", follow_redirects=False).status_code == 403

    # Trader allowed on matrix/elasticity, blocked on Admin & internal ETL pages
    trader, t_pwd = create_test_user(db_session, "trader")
    login_client(client, trader.username, t_pwd)
    assert client.get("/api/v1/arbitrage/matrix?commodity=Onion").status_code == 200
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.get("/data-sources", follow_redirects=False).status_code == 403
    assert client.get("/data-quality", follow_redirects=False).status_code == 403


def test_object_ownership_isolation(client, db_session):
    user_a, pwd_a = create_test_user(db_session, "farmer")
    user_b, pwd_b = create_test_user(db_session, "farmer")

    login_client(client, user_a.username, pwd_a)
    wl = client.post(
        "/api/v1/watchlist",
        json={"commodity_name": "Cumin"},
        headers=csrf_headers(client),
    )
    assert wl.status_code == 201
    item_id = wl.json()["id"]

    # User B tries to delete User A's item -> 404 (not found for User B)
    login_client(client, user_b.username, pwd_b)
    del_resp = client.delete(f"/api/v1/watchlist/{item_id}", headers=csrf_headers(client))
    assert del_resp.status_code == 404


def test_csrf_protection_enforced(client, db_session):
    farmer, pwd = create_test_user(db_session, "farmer")
    login_client(client, farmer.username, pwd)
    # Missing X-CSRF-Token header -> 403
    resp = client.post("/api/v1/watchlist", json={"commodity_name": "Wheat"})
    assert resp.status_code == 403


def test_session_invalidation_after_logout_and_password_reset_expiry(client, db_session):
    user, pwd = create_test_user(db_session, "farmer")
    login_client(client, user.username, pwd)
    assert client.get("/api/v1/auth/me").status_code == 200

    # Logout invalidates server-side session
    assert client.post("/api/v1/auth/logout", headers=csrf_headers(client)).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # Forgot password never discloses whether email exists
    r1 = client.post("/api/v1/auth/forgot-password", json={"email": user.email}, headers=csrf_headers(client))
    r2 = client.post("/api/v1/auth/forgot-password", json={"email": "nonexistent@example.com"}, headers=csrf_headers(client))
    assert r1.status_code == 200
    assert r1.json() == r2.json()

    # Expired reset token rejected
    from app.core.security import generate_secure_token, hash_token

    raw_tok = generate_secure_token(32)
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_tok),
            is_used=False,
            expires_at=utcnow() - timedelta(minutes=5),
        )
    )
    db_session.commit()
    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_tok, "new_password": "NewStrongPassword@99"},
        headers=csrf_headers(client),
    )
    assert reset_resp.status_code == 400


def test_file_upload_rejections(client, db_session):
    admin, pwd = create_test_user(db_session, "admin")
    login_client(client, admin.username, pwd)

    # Disallow .exe / .xlsm / disguised MZ executable
    bad_ext = client.post(
        "/api/v1/admin/import-data",
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=csrf_headers(client),
    )
    assert bad_ext.status_code == 422

    fake_csv = client.post(
        "/api/v1/admin/import-data",
        files={"file": ("disguised.csv", b"MZ\x90\x00fake", "text/csv")},
        headers=csrf_headers(client),
    )
    assert fake_csv.status_code == 422


def test_outbound_ssrf_and_spreadsheet_formula_sanitization_and_headers(client):
    with pytest.raises(UnsafeOutboundURLError):
        validate_outbound_url("http://127.0.0.1:8000/admin")
    with pytest.raises(UnsafeOutboundURLError):
        validate_outbound_url("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(UnsafeOutboundURLError):
        validate_outbound_url("file:///C:/Windows/win.ini")
    with pytest.raises(UnsafeOutboundURLError):
        validate_outbound_url("https://unapproved-evil-host.example/data.json")

    assert validate_outbound_url("https://agmarknet.gov.in/").startswith("https://agmarknet.gov.in")

    # Formula injection protection
    assert sanitize_spreadsheet_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_spreadsheet_cell("+SUM(A1:A2)").startswith("'")
    assert sanitize_spreadsheet_cell("-1+1").startswith("'")
    assert sanitize_spreadsheet_cell("@SUM(1,2)").startswith("'")
    assert sanitize_spreadsheet_cell("Rajkot APMC") == "Rajkot APMC"

    # Security headers & no-store caching on API responses
    resp = client.get("/")
    assert "Content-Security-Policy" in resp.headers
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("Cross-Origin-Opener-Policy") == "same-origin"
    assert resp.headers.get("Cross-Origin-Resource-Policy") == "same-origin"
    assert resp.headers.get("X-Permitted-Cross-Domain-Policies") == "none"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    api_resp = client.get("/api/v1/commodities")
    assert api_resp.status_code == 401
    assert "no-store" in (api_resp.headers.get("Cache-Control") or "")


def test_password_reset_rate_limiting(client):
    headers = csrf_headers(client)
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/reset-password",
            json={"token": "invalid-token-attempt", "new_password": "ValidPassword@123"},
            headers=headers,
        )
        assert r.status_code == 400
    limited = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "invalid-token-attempt", "new_password": "ValidPassword@123"},
        headers=headers,
    )
    assert limited.status_code == 429
