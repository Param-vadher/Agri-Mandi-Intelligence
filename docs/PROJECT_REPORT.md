# Academic Project Report — AgriMandi Intelligence

**Project Title:** AgriMandi Intelligence — Agricultural Mandi Price Volatility & Arbitrage Analyzer  
**Tagline:** Smarter Markets. Better Decisions.

---

## Abstract
Agricultural wholesale price dispersion across regional Agricultural Produce Market Committees (APMCs) creates both risk and spatial arbitrage potential for farmers and traders. However, raw headline prices across mandis cannot be compared directly because transport distance, vehicle capacity, loading/unloading, commissions, packaging, storage, and perishable spoilage substantially alter net realization. **AgriMandi Intelligence** addresses this problem through an end-to-end Python platform combining regex data standardization, append-only Hive-partitioned Apache Parquet historical storage, NumPy vectorized inter-mandi arbitrage matrices, log-return rolling volatility analytics, covariance/variance arrival-price elasticity, and walk-forward machine learning price forecasting.

---

## 1. Introduction & Problem Statement
Farmers and traders frequently lack consolidated, cost-adjusted visibility into surrounding agricultural markets. Regional portals publish inconsistent crop spellings (*Ground Nut* vs *Groundnut*, *SOYABEAN*, *Kanda*, *Jeera*), mixed units (*₹500 per 20 kg* vs *INR/Quintal*), and mixed grades (*F.A.Q.* vs *Grade A*). Furthermore, selecting a distant high-price mandi without computing transport costs or evaluating 7-day price volatility risks net financial loss.

---

## 2. Objectives & Scope
- Collect or import agricultural mandi price records via modular crawler adapters and validated CSV/Excel uploads.
- Standardize heterogeneous crop names, varieties, grades, currency formats, dates, and weight units using Python regular expressions.
- Maintain append-only partitioned Parquet historical storage (`demo` and `real` separated) alongside SQLite transactional metadata.
- Implement server-side transportation cost modeling, academic Net Arbitrage Margin calculation, NumPy pairwise profit matrices, rolling volatility, and arrival-price elasticity.
- Train and evaluate five chronological forecasting models without future data leakage.
- Enforce defense-in-depth web security (Argon2id, HttpOnly sessions, CSRF, RBAC, upload validation, SSRF allowlisting, and formula-injection escaping).

---

## 3. Existing vs. Proposed System
- **Existing System:** Fragmented state portals, manual spreadsheet tracking, straight-line distance guesswork, no standardization of regional crop names, and no systematic volatility or walk-forward forecasting evaluation.
- **Proposed System:** Unified FastAPI + Bootstrap 5 + Plotly/Leaflet platform offering automated regex standardization, partitioned Parquet analytics, transparent cost-adjusted comparisons, and reproducible evaluation metrics.

---

## 4. Feasibility Study
- **Technical:** Implemented entirely in open-source Python (`FastAPI`, `SQLAlchemy`, `PyArrow`, `NumPy`, `Pandas`, `Scikit-learn`, `Statsmodels`) and local vendor JS libraries.
- **Operational:** Designed for an ordinary 8 GB RAM Windows 10/11 laptop (Core i3 / Ryzen 3) without a GPU. Partition pruning returned 7,889 Onion rows in `0.0545s`, and 1,000-row incremental Parquet appends ran in `0.021967s` (`45,523.04 rec/s`).
- **Economic:** Zero licensing cost; open-source stack with offline-capable vendor assets.

---

## 5. Technology Stack & OOP Architecture
- **Backend:** Python 3.14.5, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic, SQLite, APScheduler (`Asia/Kolkata`).
- **Data Engineering & ML:** PyArrow, Apache Parquet, Pandas, NumPy, SciPy, Scikit-learn, Statsmodels, Joblib, DuckDB.
- **Frontend:** HTML5, CSS3 design tokens, ES6+ Fetch API, Bootstrap 5, Plotly.js, Leaflet.js, AOS, GSAP, SweetAlert2, Toastify, Flatpickr, Tom Select, CountUp.js, Tippy.js, Swiper.js.
- **Mandatory OOP Classes:** `Commodity`, `MandiMarket`, `MandiPortalCrawler` (ABC), `AgmarknetCrawler`, `APMCCrawler`, `AgriRegexCleaner`, `UnitConverter`, `DataValidator`, `MandiHistoryStore`, `TransportCostModel`, `ArbitrageCalculator`, `VolatilityAnalyzer`, `ElasticityAnalyzer`, `ForecastEngine`, `EvaluationMetrics`, `RecommendationEngine`, `ReportGenerator`, `NotificationService`, `PipelineScheduler`.

---

## 6. Analytical Formulas & Machine Learning Methodology
1. **Net Arbitrage Margin (%):** `((Destination Modal Price - Source Modal Price - Freight per Quintal) / Source Modal Price) * 100`.
2. **Seven-Day Rolling Volatility (%):** `StdDev(7 daily log returns) * sqrt(7) * 100`, where `log return = ln(P_t / P_{t-1})`.
3. **Arrival-Price Elasticity:** `Covariance(Arrival, Modal Price) / Variance(Arrival)` (OLS slope), supplemented by correlation and log-log elasticity.
4. **Commodity Standardization Rate (%):** `(Mapped Raw Names / Total Evaluated) * 100`.
5. **Forecast Directional Accuracy (%):** `(Correct Direction Predictions / Total Evaluated Predictions) * 100` relative to the same forecast-origin price.
6. **Incremental Write Throughput (rec/s):** `Appended Records / Elapsed Seconds` measured via `time.perf_counter()`.

All ML features (`lag_1..7`, `ma_7`, `ma_14`, `vol_7`, `arrival_lag_1`, cyclical day/month encodings) are strictly causal and evaluated via chronological walk-forward validation.

---

## 7. Actual Measured Evaluation Results (Synthetic Demo Dataset, Seed=42)
From `data/sample/evaluation_metrics.json`:
- **Dataset Size:** `71,221` records across `20` commodities, `25` mandis, `8` states (`2025-12-07` to `2026-12-06`), `3.97 MB` compressed Parquet.
- **Academic Baseline Arbitrage Check:** Source ₹2,000, Dest ₹2,700, Freight ₹250 → **₹450.00/qtl (22.50%)**. Across Onion mandis (benchmark ₹250/qtl), `207` positive pairs and `130` pairs above `12%` were detected.
- **7-Day Rolling Volatility (Onion):** **8.35%** average across 25 markets (Moderate project-defined category).
- **Arrival-Price Elasticity (Onion cross-market slice):** Slope `0.137033`, Pearson `r = 0.1288` (`7,889` observations).
- **Commodity Standardization Rate:** **100.0%** (`208 / 208` record evaluations mapped).
- **Forecast Directional Accuracy:** Best model **Linear Regression (`62.5%`)**; overall average across all 50 evaluated model runs including Naive flat-zero baseline is `29.33%`.
- **Incremental Parquet Write Throughput:** **45,523.04 rec/s** (`1,000` rows in `0.021967s`); `68,235.63 rec/s` on 2,000-row CLI benchmark (`0.02931s`).

---

## 8. Limitations, Conclusion & References
- **Limitations:** Live external APIs (`data.gov.in`, `CEDA`) require valid API keys and network connectivity; synthetic data (`seed=42`) is explicitly isolated in `demo` mode. Road distances without OSRM connectivity rely on pre-computed synthetic road estimates or manual input.
- **Conclusion:** AgriMandi Intelligence fulfills all academic, architectural, analytical, security, and UI/UX objectives as a verified end-to-end agricultural intelligence platform.
- **References:** AGMARKNET (`https://agmarknet.gov.in/`), data.gov.in (`https://www.data.gov.in/`), CEDA Ashoka (`https://api.ceda.ashoka.edu.in/documentation/`), e-NAM (`https://www.enam.gov.in/`), OSRM (`https://router.project-osrm.org`), FastAPI, Apache Arrow/Parquet, Scikit-learn, OWASP ASVS.
