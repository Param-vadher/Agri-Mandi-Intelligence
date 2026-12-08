<div align="center">
  <img src="app/static/images/branding/logo-main.svg" alt="AgriMandi Intelligence Logo" width="96" />
  <h1>AgriMandi Intelligence</h1>
  <p><strong>Agricultural Mandi Price Volatility &amp; Arbitrage Analyzer</strong></p>
  <p><em>Smarter Markets. Better Decisions.</em></p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Apache_Parquet-PyArrow-2E8B57?style=for-the-badge&logo=apache&logoColor=white" alt="Apache Parquet" />
    <img src="https://img.shields.io/badge/SQLite-SQLAlchemy_2.0-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
    <img src="https://img.shields.io/badge/Bootstrap_5-Plotly.js-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white" alt="Bootstrap 5" />
    <img src="https://img.shields.io/badge/Security-Argon2id_%2B_CSRF-15803D?style=for-the-badge" alt="Security" />
  </p>
</div>

---

**AgriMandi Intelligence** is a full-stack agricultural market intelligence web application that standardizes wholesale mandi records, tracks historical prices in append-only partitioned **Apache Parquet**, models **7-day rolling price volatility** and **arrival-price elasticity**, evaluates **walk-forward ML price forecasts**, and calculates **transportation-adjusted inter-mandi arbitrage** across Indian APMC markets.

> **Transparency Notice:** Demonstration mode uses a reproducible synthetic dataset (`seed=42`) covering **71,221 records**, **20 commodities**, **25 APMC markets**, and **8 states** (`2025-12-07` to `2026-12-06`). Statistical forecasts, freight estimates, and net arbitrage margins are analytical outputs—not guaranteed market outcomes.

---

## Core Capabilities

| Domain | Implemented Modules & Highlights |
| :--- | :--- |
| **Arbitrage & Freight Modeling** | `ArbitrageCalculator` + `TransportCostModel` factoring freight per quintal, loading/unloading, packaging, tolls, commissions, spoilage risk, and optional OSRM/cached pairwise road distances. |
| **Inter-Mandi Profit Matrix** | Vectorized NumPy broadcasting (`Net Advantage(i, j) = P(j) - P(i) - Freight(i, j)`) with interactive Plotly profit heatmaps (Trader & Admin RBAC). |
| **Volatility & Market Dynamics** | Rolling volatility (`7d`, `14d`, `30d`, `90d` log-return `StdDev * sqrt(W)`), OLS/log-log arrival-price elasticity, seasonal indexing, and Z-score / IQR anomaly flagging. |
| **Walk-Forward ML Forecasting** | Chronological backtesting (zero future leakage) across **Naive**, **7-Day Moving Average**, **L2 Linear Regression**, **Random Forest**, and **Statsmodels ARIMA** with MAE, RMSE, MAPE & Directional Accuracy. |
| **Regex ETL & Crawlers** | `AgriRegexCleaner` (`re`), `UnitConverter`, `DataValidator`, `DuplicateHandler`, and `MandiPortalCrawler` adapters (`AgmarknetCrawler`, `DataGovCrawler`, `CedaClient`, `APMCCrawler`, `CSVImporter`). |
| **Partitioned Parquet Store** | `MandiHistoryStore` writing Hive-style `year=YYYY/month=MM/` Parquet partitions with file locking, duplicate prevention, DuckDB/PyArrow queries, and `mandi_prices.parquet` export. |
| **Security & RBAC** | `Farmer`, `Trader`, and `Admin` roles enforced in FastAPI dependencies; **Argon2id** password hashing; `HttpOnly`, `SameSite=Lax` sessions; HMAC-signed CSRF; SSRF host allowlist; formula-safe exports. |
| **Interactive UI & i18n** | Server-rendered **Jinja2 + Bootstrap 5**, **Plotly.js** charts, **Leaflet** geo-map, **Light & Dark** themes, hover-expand/auto-minimize sidebar, and **English / Hindi / Gujarati** localization. |

---

## Visual Preview

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/01_landing_light.png" alt="Landing Page Light Mode" /><br />
      <sub><strong>Landing Page (Light Theme)</strong></sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/02_landing_dark.png" alt="Landing Page Dark Mode" /><br />
      <sub><strong>Landing Page (Dark Theme)</strong></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/03_dashboard.png" alt="Market Intelligence Dashboard" /><br />
      <sub><strong>Market Intelligence Dashboard</strong></sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/05_arbitrage.png" alt="Transportation-Adjusted Arbitrage Analyzer" /><br />
      <sub><strong>Arbitrage Analyzer &amp; Freight Breakdown</strong></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/06_arbitrage_matrix.png" alt="NumPy Inter-Mandi Profit Matrix" /><br />
      <sub><strong>NumPy Inter-Mandi Profit Matrix</strong></sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/07_forecasting.png" alt="Walk-Forward Price Forecasting" /><br />
      <sub><strong>Walk-Forward Price Forecasting</strong></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/08_evaluation_metrics.png" alt="Academic Evaluation Metrics" /><br />
      <sub><strong>Six Academic Evaluation Metrics</strong></sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/09_admin_panel.png" alt="Admin Operations Console" /><br />
      <sub><strong>Admin ETL, Model Training &amp; Audit Console</strong></sub>
    </td>
  </tr>
</table>

---

## Measured Demo Evaluation Results (`data/sample/evaluation_metrics.json`)

| # | Evaluation Metric | Formula | Measured Demo Result (`Onion` focus) |
| :-: | :--- | :--- | :--- |
| **1** | **Net Arbitrage Margin (%)** | `((Dest Modal - Src Modal - Freight/Qtl) / Src Modal) * 100` | Deterministic baseline: **22.5%** (`₹450/qtl`); Top demo pair: **114.87%** (`207` positive pairs, `130` > `12%`) |
| **2** | **7-Day Rolling Volatility (%)** | `StdDev(7 daily log returns) * sqrt(7) * 100` | **8.35%** average across **25** markets |
| **3** | **Arrival-Price Elasticity** | `Cov(Arrival Qty, Modal Price) / Var(Arrival Qty)` | Slope `0.137033` · Log-log `0.0476` · Corr `0.1288` (`7,889` obs) |
| **4** | **Commodity Standardization Rate** | `(Mapped Raw Names / Total Evaluated) * 100` | **100.0%** (`208 / 208` raw records mapped) |
| **5** | **Forecast Directional Accuracy** | `(Correct Directions / Evaluated Points) * 100` | Mean **36.42%** (`50` series); Best model (`arima`): **70.83%** |
| **6** | **Parquet Write Throughput** | `Appended Records / Elapsed Seconds (perf_counter)` | **45,969.83 rec/s** (`1,000` benchmark); `71,212` batch in `0.920s` |

---

## Architecture & Repository Layout

```text
AgriMandi_Intelligence/
├── app/
│   ├── analytics/       # Arbitrage, Transport Cost, Volatility, Elasticity, Anomalies, Evaluation
│   ├── core/            # Security (Argon2id, SSRF, Export Escaping), CSRF, Sessions, RBAC, Rate Limiter
│   ├── crawlers/        # MandiPortalCrawler hierarchy (AGMARKNET, data.gov.in, CEDA, APMC, CSV/XLSX)
│   ├── forecasting/     # Naive, Moving Average, L2 Linear Regression, Random Forest, ARIMA + Walk-Forward
│   ├── locales/         # en.json, hi.json, gu.json
│   ├── models/          # SQLAlchemy 2.0 ORM models (auth, market, operations, workspace)
│   ├── preprocessing/   # AgriRegexCleaner, UnitConverter, DataValidator, DuplicateHandler
│   ├── routes/          # FastAPI API routers (auth, market, analytics, workspace, admin) & Jinja pages
│   ├── services/        # ETL pipeline, PDF/CSV/Excel report exports, notifications, APScheduler
│   ├── static/          # Custom CSS themes/animations, ES6 modules, Chart/Leaflet vendor assets, SVGs
│   ├── storage/         # Append-only Hive-partitioned Parquet store (MandiHistoryStore)
│   ├── templates/       # Responsive Bootstrap 5 Jinja2 templates
│   ├── bootstrap.py     # Idempotent startup DB creation & reference seeding
│   ├── config.py        # Pydantic Settings + Render/env configuration
│   └── main.py          # FastAPI entrypoint, security middleware & lifespan hooks
├── data/
│   ├── processed/demo/  # Pre-seeded partitioned demo Parquet dataset
│   └── sample/          # CSV, JSON, Parquet & HTML sample exports + evaluation metrics
├── docs/                # Academic project documentation & Playwright screenshots
├── migrations/          # Alembic configuration & revision scripts
├── scripts/             # CLI setup, demo seeding, model training, scheduler & admin creation
├── tests/               # Unit, integration, defensive security & Playwright E2E browser tests
└── render.yaml          # Render Web Service deployment blueprint
```

---

## Quick Start

### Windows 10/11 (Automated)

```bat
setup.bat
.venv\Scripts\python.exe scripts\create_admin.py
run.bat
```

- **Web App:** `http://127.0.0.1:8000`
- **Swagger API Docs (development mode):** `http://127.0.0.1:8000/docs`
- **Optional demo Farmer/Trader accounts (random credentials printed once to stdout):**
  `.venv\Scripts\python.exe scripts\seed_demo_accounts.py`

### Linux / macOS / Manual Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/setup_database.py
python scripts/seed_demo_data.py
python scripts/train_models.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Automated Tests

```bat
run_tests.bat
```

Or directly via pytest:

```bash
.venv/bin/python -m pytest -q
```

---

## Deploying to Render

The repository includes [render.yaml](render.yaml) and automatic startup schema/reference bootstrapping ([app/bootstrap.py](app/bootstrap.py)) so SQLite tables and demonstration reference records initialize cleanly on first boot.

- **Build Command:** `pip install -r requirements.txt && python scripts/setup_database.py && python scripts/seed_demo_data.py`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`

> Note: Render's free tier uses an ephemeral disk across restarts/redeploys. Attach a persistent disk or set `DATABASE_URL` to an external PostgreSQL database if registered user accounts and uploads need to persist across redeploys.

---

## Documentation Index

- [Security Architecture & Controls](SECURITY.md)
- [Installation Guide](docs/INSTALLATION_GUIDE.md)
- [System Requirements Specification (SRS)](docs/SRS.md)
- [System Architecture & Diagrams](docs/SYSTEM_ARCHITECTURE.md)
- [Data Dictionary](docs/DATA_DICTIONARY.md)
- [REST API Documentation](docs/API_DOCUMENTATION.md)
- [User Manual](docs/USER_MANUAL.md)
- [Administrator Manual](docs/ADMIN_MANUAL.md)
- [Testing Report](docs/TESTING_REPORT.md)
- [Full Academic Project Report](docs/PROJECT_REPORT.md)
- [Viva Questions & Answers (55+)](docs/VIVA_QUESTIONS.md)
- [Development Progress](DEVELOPMENT_PROGRESS.md)
- [Final Project Audit](FINAL_PROJECT_AUDIT.md)
