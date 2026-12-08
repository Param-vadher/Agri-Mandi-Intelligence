# AgriMandi Intelligence

**Full Title:** Agricultural Mandi Price Volatility & Arbitrage Analyzer  
**Tagline:** *Smarter Markets. Better Decisions.*

AgriMandi Intelligence is a full-stack agricultural market intelligence web application built with **FastAPI**, **SQLite + SQLAlchemy + Alembic**, **Apache Parquet + PyArrow**, **NumPy / Pandas / Scikit-learn / Statsmodels**, **Bootstrap 5**, and **Plotly.js / Leaflet.js**.

---

## Key Features

- **Role-Based Access Control (RBAC):** Farmer, Trader, and Administrator roles enforced on backend APIs and HTML routes with Argon2id password hashing, HttpOnly SameSite sessions, and HMAC-signed CSRF protection.
- **ETL & Regex Standardization:** `AgriRegexCleaner`, `UnitConverter`, `DataValidator`, `DuplicateHandler`, and `MandiPortalCrawler` adapters (`AgmarknetCrawler`, `DataGovCrawler`, `CedaClient`, `APMCCrawler`, `CSVImporter`).
- **Append-Only Partitioned Parquet Storage:** `MandiHistoryStore` stores time-series data in Hive-style `year=YYYY/month=MM/` partitions with file locking, atomic writes, and `time.perf_counter()` write-throughput benchmarks.
- **Core Analytics:**
  - Server-side **Transportation Cost Model** with cached/OSRM road distance lookup and vehicle capacity checks.
  - **Arbitrage Analyzer** implementing the academic Net Arbitrage Margin formula alongside optional enhanced marketing-cost estimates.
  - **NumPy Profit Matrix** using vectorized broadcasting (`Net Advantage(i, j) = P(j) - P(i) - Freight(i, j)`) with interactive Plotly heatmaps.
  - **Rolling Price Volatility** (`7d`, `14d`, `30d`, `90d` log-return standard deviation × `√W`).
  - **Arrival-Price Elasticity** (`Cov(Q, P) / Var(Q)` OLS slope + correlation + log-log elasticity).
  - **Seasonal Analysis**, **Z-Score / IQR Anomaly Flagging**, and **Scenario-Based Market Recommendations**.
- **Walk-Forward Machine Learning Forecasting:** Naive Baseline, 7-Day Moving Average, L2 Linear Regression, Random Forest Regressor, and Statsmodels ARIMA/ARI evaluated strictly chronologically without future leakage.
- **Academic Evaluation Dashboard:** Real-time calculation and reporting of all six compulsory project metrics.
- **Reports, Maps & Scheduler:** Formula-safe CSV, Excel (`.xlsx`), and branded PDF reports (`ReportLab`); interactive Leaflet/OpenStreetMap mandi map; APScheduler daily `18:00 Asia/Kolkata` collection job; English, Hindi, and Gujarati UI locales; Light & Dark themes.

---

## Quick Start (Windows 10/11)

### 1. Automated Setup

```bat
setup.bat
```

This creates `.venv`, installs dependencies, generates `.env` with a random `SECRET_KEY`, initializes SQLite + Alembic migrations, generates SVG assets, seeds 71,221 synthetic demonstration records (`seed=42`), and trains baseline forecasting models.

### 2. Create an Administrator Account

```bat
.venv\Scripts\python.exe scripts\create_admin.py
```

*(Optional)* To create local demo Farmer/Trader accounts with randomly generated credentials printed once to stdout:

```bat
.venv\Scripts\python.exe scripts\seed_demo_accounts.py
```

### 3. Start the Application

```bat
run.bat
```

- Web App: `http://127.0.0.1:8000`
- Swagger API Docs: `http://127.0.0.1:8000/docs`

### 4. Run Automated Tests

```bat
run_tests.bat
```

### 5. Run Standalone Scheduler (Optional)

```bat
run_scheduler.bat
```

---

## Deploying to Render

The repository includes a [render.yaml](render.yaml) blueprint and automatic startup database initialization (`ensure_database_initialized` in `app/main.py`) so SQLite tables and demonstration reference data are created cleanly even when `data/app.db` does not exist yet.

- **Build Command:** `pip install -r requirements.txt && python scripts/setup_database.py && python scripts/seed_demo_data.py`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`

Note: On Render's free tier, the local filesystem is ephemeral across restarts/redeploys; attach a persistent disk or external database if user accounts and uploaded data must persist across redeploys.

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
