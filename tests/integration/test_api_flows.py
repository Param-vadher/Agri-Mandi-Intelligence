"""Integration tests for REST APIs, pages, analytics, reports, and admin workflows."""

import io
import uuid

import pandas as pd

from tests.conftest import create_test_user, csrf_headers, login_client


def test_health_ready_and_landing_page(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Transform Agricultural Data into" in resp.text


def test_registration_login_dashboard_prices_and_reports(client):
    uid = uuid.uuid4().hex[:8]
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": f"farmer_{uid}",
            "email": f"farmer_{uid}@example.com",
            "full_name": "Integration Farmer",
            "password": f"AgriFarm@{uid}",
            "role": "farmer",
            "state_preference": "Gujarat",
        },
        headers=csrf_headers(client),
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["primary_role"] == "farmer"

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == f"farmer_{uid}"

    # Dashboard HTML + API summary + forecast preview
    assert client.get("/dashboard").status_code == 200
    dash = client.get("/api/v1/dashboard/summary?commodity=Onion")
    assert dash.status_code == 200
    assert dash.json()["kpis"]["total_records"] > 50000
    assert dash.json()["charts"]["forecast_preview"]["available"] is True

    # Prices pagination, filter options, & daily change
    filters = client.get("/api/v1/prices/filters")
    assert filters.status_code == 200
    assert len(filters.json()["districts"]) >= 10
    prices = client.get("/api/v1/prices?commodity=Onion&page=1&page_size=10")
    assert prices.status_code == 200
    assert len(prices.json()["items"]) == 10
    assert "daily_change_pct" in prices.json()["items"][0]

    # Transport & Arbitrage
    tr = client.post(
        "/api/v1/transport/calculate",
        json={"distance_km": 300, "rate_per_km_inr": 38, "quantity_quintals": 50, "tolls_inr": 1100},
        headers=csrf_headers(client),
    )
    assert tr.status_code == 200
    assert tr.json()["freight_per_quintal_inr"] == 250.0

    arb = client.post(
        "/api/v1/arbitrage/calculate",
        json={"source_modal_price": 2000, "destination_modal_price": 2700, "freight_per_quintal": 250, "quantity_quintals": 50},
        headers=csrf_headers(client),
    )
    assert arb.status_code == 200
    assert arb.json()["net_margin_pct"] == 22.5

    # Volatility, Seasonality, Recommendations, Forecast, Evaluation
    assert client.get("/api/v1/volatility?commodity=Onion&window=7").status_code == 200
    assert client.get("/api/v1/seasonality?commodity=Onion").status_code == 200
    assert client.get("/api/v1/recommendations?commodity=Onion&source_market=Lasalgaon%20APMC").status_code == 200
    assert client.get("/api/v1/forecast?commodity=Onion&market=Lasalgaon%20APMC&model=naive&horizon=7").status_code == 200
    ev = client.get("/api/v1/evaluation?commodity=Onion&save_snapshot=false")
    assert ev.status_code == 200
    assert "net_arbitrage_margin" in ev.json()["metrics"]
    assert "model_comparison" in ev.json()

    std_prev = client.post(
        "/api/v1/tools/standardize-preview",
        json={"commodity": "Ground-Nut", "grade": "F.A.Q.", "price": "₹500 per 20 kg", "quantity": "4.5 tonnes", "reporting_date": "06/12/2026"},
        headers=csrf_headers(client),
    )
    assert std_prev.status_code == 200
    assert std_prev.json()["commodity_standardized"] == "Groundnut"
    assert std_prev.json()["price_per_quintal_inr"] == 2500.0
    assert std_prev.json()["quantity_quintals"] == 45.0

    # Reports CSV, XLSX, PDF across multiple report types
    for fmt in ("csv", "xlsx", "pdf"):
        r = client.get(f"/api/v1/reports/export?report_type=mandi_prices&fmt={fmt}&commodity=Onion")
        assert r.status_code == 200
        assert len(r.content) > 100
    for rtype in ("arbitrage", "volatility", "arrivals", "forecasting", "transportation", "evaluation", "market_comparison"):
        rr = client.get(f"/api/v1/reports/export?report_type={rtype}&fmt=csv&commodity=Onion")
        assert rr.status_code == 200
        assert len(rr.content) > 20

    # Clean up self-registered test user
    from app.database import SessionLocal
    from app.models.auth import User
    db = SessionLocal()
    try:
        db.query(User).filter(User.username == f"farmer_{uid}").delete()
        db.commit()
    finally:
        db.close()


def test_trader_matrix_elasticity_and_watchlist_alerts(client, db_session):
    trader, pwd = create_test_user(db_session, "trader")
    login_client(client, trader.username, pwd)

    mx = client.get("/api/v1/arbitrage/matrix?commodity=Onion&quantity_quintals=50")
    assert mx.status_code == 200
    assert len(mx.json()["markets"]) >= 2

    el = client.get("/api/v1/elasticity?commodity=Onion")
    assert el.status_code == 200
    assert el.json()["available"] is True

    # Watchlist + Alert
    wl = client.post(
        "/api/v1/watchlist",
        json={"commodity_name": "Onion", "market_name": "Lasalgaon APMC"},
        headers=csrf_headers(client),
    )
    assert wl.status_code == 201
    wl_id = wl.json()["id"]
    assert client.delete(f"/api/v1/watchlist/{wl_id}", headers=csrf_headers(client)).status_code == 200

    al = client.post(
        "/api/v1/alerts",
        json={"alert_type": "price_above", "commodity_name": "Onion", "threshold_value": 100.0},
        headers=csrf_headers(client),
    )
    assert al.status_code == 201


def test_admin_collection_csv_upload_and_logs(client, db_session):
    admin, pwd = create_test_user(db_session, "admin")
    login_client(client, admin.username, pwd)

    assert client.get("/admin").status_code == 200
    assert client.get("/api/v1/admin/logs").status_code == 200
    assert client.get("/api/v1/admin/jobs").status_code == 200
    assert client.get("/api/v1/admin/commodities").status_code == 200
    assert client.get("/api/v1/admin/mandis").status_code == 200
    assert client.get("/api/v1/admin/models").status_code == 200
    assert client.get("/api/v1/admin/export-dataset?data_mode=demo").status_code == 200

    # Valid CSV preview + upload
    csv_buf = io.StringIO()
    pd.DataFrame(
        [
            {
                "reporting_date": "2026-12-06",
                "state": "Gujarat",
                "district": "Rajkot",
                "market_name": "Rajkot APMC",
                "commodity_name": "Ground Nut",
                "variety": "G-20",
                "grade": "F.A.Q.",
                "min_price": 5900,
                "modal_price": 6150,
                "max_price": 6400,
                "arrival_quantity": 550,
            }
        ]
    ).to_csv(csv_buf, index=False)

    prev = client.post(
        "/api/v1/admin/preview-import",
        files={"file": ("preview.csv", csv_buf.getvalue().encode("utf-8"), "text/csv")},
        headers=csrf_headers(client),
    )
    assert prev.status_code == 200, prev.text
    assert prev.json()["valid_count"] == 1

    up = client.post(
        "/api/v1/admin/import-data?data_mode=demo",
        files={"file": ("valid_upload.csv", csv_buf.getvalue().encode("utf-8"), "text/csv")},
        headers=csrf_headers(client),
    )
    assert up.status_code == 200, up.text
    assert up.json()["raw_count"] == 1

    # Admin user provisioning + DataSource toggle
    uid = uuid.uuid4().hex[:8]
    created_u = client.post(
        "/api/v1/admin/users",
        json={
            "username": f"prov_{uid}",
            "email": f"prov_{uid}@example.com",
            "full_name": "Provisioned Trader",
            "password": f"ProvPass@{uid}",
            "role": "trader",
        },
        headers=csrf_headers(client),
    )
    assert created_u.status_code == 201, created_u.text
    assert created_u.json()["primary_role"] == "trader"

    logs = client.get("/api/v1/admin/logs").json()
    first_src = logs["data_sources"][0]
    tog = client.patch(
        f"/api/v1/admin/data-sources/{first_src['id']}?is_enabled={str(first_src['is_enabled']).lower()}",
        headers=csrf_headers(client),
    )
    assert tog.status_code == 200

    from app.database import SessionLocal
    from app.models.auth import User
    db = SessionLocal()
    try:
        db.query(User).filter(User.username == f"prov_{uid}").delete()
        db.commit()
    finally:
        db.close()
