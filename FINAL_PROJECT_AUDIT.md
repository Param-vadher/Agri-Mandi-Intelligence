# Final Project Audit (`FINAL_PROJECT_AUDIT.md`)

**Project:** AgriMandi Intelligence (Agricultural Mandi Price Volatility & Arbitrage Analyzer)  
**Audit Date:** 2026-12-08

---

## 1. Implemented & Verified Functionality
- **OOP Architecture:** `Commodity`, `MandiMarket`, `MandiPortalCrawler` (ABC), `AgmarknetCrawler`, `DataGovCrawler`, `CedaClient`, `APMCCrawler`, `CSVImporter`, `AgriRegexCleaner`, `UnitConverter`, `DataValidator`, `DuplicateHandler`, `MandiHistoryStore`, `TransportCostModel`, `ArbitrageCalculator`, `VolatilityAnalyzer`, `ElasticityAnalyzer`, `AnomalyDetector`, `SeasonalAnalyzer`, `RecommendationEngine`, `BaseForecastModel` (ABC), `ForecastEngine`, `EvaluationMetrics`, `ReportGenerator`, `NotificationService`, `PipelineScheduler`.
- **Completed Pages:** Public 17-section Landing (`/`), Login, Register, Forgot/Reset/Change Password, Profile, Settings, Dashboard (`/dashboard`), Mandi Prices (`/prices`), Commodities & Detail (`/commodities`), Markets & Detail (`/markets`), Compare Markets (`/compare`), Transport Calculator (`/transport`), Arbitrage Analyzer (`/arbitrage`), Arbitrage Matrix (`/arbitrage-matrix`), Price Volatility (`/volatility`), Arrival & Elasticity Analysis (`/arrivals`), Seasonal Analysis (`/seasonality`), Price Forecast (`/forecast`), Market Recommendations (`/recommendations`), Mandi Map (`/map`), Watchlist, Alerts, Notifications, Reports Center (`/reports`), Evaluation Metrics (`/evaluation`), Data Sources (`/data-sources`), Data Quality (`/data-quality`), Methodology (`/methodology`), Administrator Panel (`/admin`), Error Pages (`401/403/404/500`).

## 2. Actual Automated Test Results
- **Test Suite (`pytest -v`):** **22 passed, 0 failed** in `84.73s`:
  - `tests/unit/test_analytics_and_oop.py`: 9 passed
  - `tests/integration/test_api_flows.py`: 4 passed (including `/api/v1/prices/filters`, `daily_change_pct`, `forecast_preview`, `/api/v1/tools/standardize-preview`, multi-format reports, `/api/v1/admin/preview-import`, `/api/v1/admin/commodities`, `/api/v1/admin/mandis`, `/api/v1/admin/models`, `/api/v1/admin/export-dataset`)
  - `tests/security/test_security_controls.py`: 8 passed
  - `tests/browser/test_ui_e2e.py`: 1 end-to-end Playwright flow passed (verified landing light/dark, login, dashboard KPIs/charts/forecast preview, sidebar toggle, prices explorer, commodity sparklines, market detail, arbitrage `22.50%`, transport calculator, matrix heatmap, volatility, forecasting, evaluation charts, data quality live regex tester, data sources, market comparison, Leaflet map, 5-tab admin panel, and `360px`–`1920px` responsive widths with 9 screenshots in `docs/screenshots/`).
- **Dependency Audit (`pip-audit`):** `No known vulnerabilities found` after upgrading `pip` to `26.3`.

## 3. Actual Measured Performance & Evaluation Metrics
- **Parquet Seed Ingestion (`seed_demo_data.py`):** `71,212` synthetic records appended in `0.920s` (`77,371.7 rec/s`); total demo dataset `71,221` records (`3.97 MB` compressed Parquet).
- **Storage Benchmark (`scripts/benchmark_storage.py`):** `2,000` incremental rows written in `0.02931s` (`68,235.63 rec/s`); partition-pruned Onion query (`7,889` rows) executed in `0.0545s`.
- **Academic Evaluation Metrics (`data/sample/evaluation_metrics.json`):**
  - Net Arbitrage Margin baseline test: `₹450.00/qtl` (`22.5%`); `207` positive Onion pairs (`130` above `12%`).
  - 7-Day Rolling Volatility (Onion average across 25 markets): `8.35%`.
  - Arrival-Price Elasticity (Onion cross-market slice, `7,889` obs): `0.137033` (Pearson `r = 0.1288`).
  - Commodity Standardization Rate: `100.0%` (`208 / 208` record evaluations).
  - Forecast Directional Accuracy: Best model `linear_regression` (`62.5%`); overall mean across 50 recorded evaluations `29.33%`.
  - Incremental Parquet Write Throughput: `45,523.04 rec/s` (`1,000` records in `0.021967s`).

## 4. Security Controls Verified
Argon2id password hashing, SHA-256 hashed server-side sessions (`HttpOnly`, `SameSite=Lax`), session rotation on login/password change, HMAC double-submit CSRF tokens, backend RBAC (`farmer`, `trader`, `admin`), last-admin deletion protection, cross-user object ownership checks, upload validation (extension, 10 MB size, macro/header checks), spreadsheet formula sanitization, SSRF host allowlist, and HTTP security headers (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).

## 5. Defects Identified & Fixed During Audit
1. **Windows Smart App Control DLL Block:** SQLAlchemy `2.1.10` (`_collections_cy`), Pandas `3.1.2` (`timezones`), and Statsmodels `statespace` (`_univariate`) `.pyd` files were blocked by Windows Application Control. Resolved by installing pure-Python SQLAlchemy `2.0.59` (`--no-binary sqlalchemy`), Pandas `2.3.3`, and adding a clean Statsmodels `AutoReg` differenced `ARI(2,1)` fallback in `ARIMAModel`.
2. **Starlette 1.x `TemplateResponse` Signature:** Updated `app/main.py` and `app/routes/pages.py` (`_CompatTemplates`) to support Starlette `1.10.0` `request`/`name`/`context` semantics.
3. **Jinja2 Macro Context Isolation:** Added safe fallback inside `macros.html` `disclaimer_banner()` when `t` is omitted from macro import context.
4. **Responsive Layout at `1024px`:** Fixed horizontal topbar overflow at `1024x768` in `dashboard.css` and `responsive.css`.
5. **Throughput Benchmark Deduplication:** Updated `EvaluationMetrics.measure_parquet_throughput_benchmark` variety keys so all 1,000 benchmark rows persist uniquely without cross-row dedup skew.

## 6. Known Limitations & External API Requirements
- **External Data APIs:** `DataGovCrawler` and `CedaClient` require `DATA_GOV_API_KEY` / `DATA_GOV_RESOURCE_ID` and `CEDA_API_KEY` in `.env`, plus live internet access. When absent, the platform runs in clearly labelled `DEMO_MODE=true` (`seed=42`).
- **Live AGMARKNET Postback Forms:** Static HTML scraping on `agmarknet.gov.in` falls back to `data/sample/raw_mandi_prices.json` when no static table is returned.
- **Map Tiles:** Leaflet uses OpenStreetMap tiles; offline environments gracefully display the offline notice banner while preserving markers and distance lookup.

## 7. Installation & Startup Commands
- Setup: `setup.bat`
- Create Admin: `.venv\Scripts\python.exe scripts\create_admin.py`
- Start Web Server: `run.bat` (`http://127.0.0.1:8000`, Swagger `/docs`)
- Start Scheduler: `run_scheduler.bat`
- Run Tests: `run_tests.bat`
