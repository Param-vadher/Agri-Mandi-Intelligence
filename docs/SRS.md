# Software Requirements Specification (SRS) — AgriMandi Intelligence

## 1. Purpose & Scope
AgriMandi Intelligence (*Agricultural Mandi Price Volatility & Arbitrage Analyzer*) collects wholesale agricultural mandi price data, standardizes heterogeneous crop/grade/unit strings via regular expressions, stores historical time-series in append-only partitioned Apache Parquet, evaluates transportation-adjusted arbitrage margins and rolling volatility, and generates walk-forward ML price forecasts.

## 2. Functional Requirements
- **FR-01 User Authentication & RBAC:** Support Farmer, Trader, and Administrator roles using Argon2id hashing, HttpOnly SameSite cookies, CSRF tokens, and single-use expiring password reset tokens. Prevent public admin registration.
- **FR-02 Data Collection & Import:** Support AGMARKNET, data.gov.in, CEDA, permitted regional APMC HTML portals, and validated `.csv`/`.xlsx` imports.
- **FR-03 Regex Standardization & Validation:** Normalize commodity spellings (English, Hindi, Gujarati), varieties, grades (`FAQ`, `Grade-A`), currency formats, dates, and units (`1 quintal = 100 kg`, `1 tonne = 10 qtl`). Quarantine invalid records (`min <= modal <= max` violations, negative arrivals).
- **FR-04 Partitioned Historical Storage:** Append-only Hive-partitioned Parquet (`year=YYYY/month=MM/part-*.parquet`) with deterministic deduplication and separate `demo` vs `real` trees.
- **FR-05 Transport & Arbitrage Analytics:** Compute server-side freight (`Distance * Rate + freight extras`), academic Net Arbitrage Margin (`((Dest - Src - Freight)/Src) * 100`), optional enhanced marketing costs, and NumPy pairwise profit matrices.
- **FR-06 Volatility, Elasticity & Seasonality:** Compute `7/14/30/90`-day log-return volatility, `Cov/Var` arrival-price elasticity, Z-score/IQR anomaly flags, and monthly seasonality.
- **FR-07 Forecasting & Academic Evaluation:** Implement Naive, Moving Average, Linear Regression, Random Forest, and ARIMA with strict chronological walk-forward validation and all six compulsory academic metrics.
- **FR-08 Workspace, Maps, Reports & Scheduler:** Watchlists, threshold alerts, CSV/XLSX/PDF exports, Leaflet/OSM market map, multilingual (`en/hi/gu`) & Light/Dark UI, and daily `18:00 Asia/Kolkata` APScheduler collection.

## 3. Non-Functional Requirements
- **NFR-01 Performance:** Runs smoothly on an 8 GB RAM Windows laptop (Core i3 / Ryzen 3) without GPU using PyArrow predicate pushdown and vectorized NumPy.
- **NFR-02 Security:** CSRF protection, SSRF URL allowlist, formula-injection escaping, upload size/macro checks, rotating audit logs, and security headers.
- **NFR-03 Transparency:** Synthetic data (`seed=42`) clearly labelled `demo`; reported prices never presented as real-time trading quotes or guaranteed profits.
