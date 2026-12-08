# Automated Testing Report — AgriMandi Intelligence

**Executed Command:** `.venv\Scripts\python.exe -m pytest -v`  
**Result:** **22 passed, 0 failed** in `84.73s`  
**Dependency Vulnerability Audit:** `pip-audit` reported **No known vulnerabilities found** across all installed packages.

---

## 1. Unit Tests (`tests/unit/test_analytics_and_oop.py` — 9 Passed)
- `test_oop_abstraction_inheritance_encapsulation_composition`: Verified ABC enforcement on `MandiPortalCrawler` & `BaseForecastModel`, encapsulated property validation on `Commodity`, and `MandiMarket` composition with `MandiHistoryStore`.
- `test_regex_cleaner_and_standardization_rate`: Verified `Ground Nut` / `Ground-Nut` -> `Groundnut`, `SOYABEAN` -> `Soybean`, `Jeera` -> `Cumin`, `Kanda` -> `Onion`, `F.A.Q.` -> `FAQ`, `Grade A` -> `Grade-A`, `Rs. 2,500/-` -> `2500.0`, `₹2,500.50` -> `2500.5`, date normalization, and 75.0% standardization rate calculation.
- `test_unit_converter_and_separation`: Verified `₹500 per 20 kilograms` -> `₹2,500.0/quintal`, `4.5 tonnes` -> `45.0 quintals`, and unknown unit flagging.
- `test_data_validator_and_duplicate_handler`: Verified `min <= modal <= max` validation, rejection messages, and source-priority deduplication.
- `test_transport_and_arbitrage_academic_example`: Verified `300 km * ₹38 + ₹1,100 tolls / 50 qtl = ₹250/qtl` and exact academic test case (`₹2,000` source, `₹2,700` destination, `₹250` freight = `₹450/qtl`, `22.5%`).
- `test_numpy_arbitrage_matrix_missing_and_diagonal`: Verified NumPy broadcasting, diagonal `None`/`NaN`, and missing values preserved as `None`.
- `test_rolling_volatility_and_elasticity`: Verified 7-day rolling log-return volatility, insufficient observation guard, and negative supply-price elasticity slope.
- `test_directional_accuracy_formula`: Verified origin-relative directional accuracy including flat-price matching.
- `test_parquet_append_and_throughput`: Verified incremental Parquet append, timed throughput (`>0 rec/s`), and cross-batch duplicate rejection (`150` duplicates skipped).

## 2. Integration Tests (`tests/integration/test_api_flows.py` — 4 Passed)
- `test_health_ready_and_landing_page`
- `test_registration_login_dashboard_prices_and_reports` (verified CSV, XLSX, and ReportLab PDF downloads)
- `test_trader_matrix_elasticity_and_watchlist_alerts`
- `test_admin_collection_csv_upload_and_logs`

## 3. Defensive Security Tests (`tests/security/test_security_controls.py` — 8 Passed)
- `test_unauthenticated_access_blocked` (API `401`, HTML `302` to `/login`)
- `test_public_admin_registration_blocked` (`422`)
- `test_rbac_enforcement_farmer_vs_trader_vs_admin` (`403` enforcement)
- `test_object_ownership_isolation` (`404` on cross-user delete)
- `test_csrf_protection_enforced` (`403` without `X-CSRF-Token`)
- `test_session_invalidation_after_logout_and_password_reset_expiry`
- `test_file_upload_rejections` (`.exe` and disguised `MZ` headers rejected `422`)
- `test_outbound_ssrf_and_spreadsheet_formula_sanitization_and_headers`

## 4. Browser E2E & Responsive Tests (`tests/browser/test_ui_e2e.py` — 1 Comprehensive Flow Passed)
- Executed in headless Chrome against live Uvicorn (`http://127.0.0.1:8765`) with zero uncaught JS errors (`console_errors == []`).
- Verified landing page, light/dark toggle, login flow, dashboard KPI counters & Plotly charts, sidebar collapse, mandi prices table, arbitrage analyzer (`22.50%`), NumPy matrix heatmap, volatility, forecasting, evaluation metrics, admin panel, and responsive layouts without horizontal overflow at `360px`, `390px`, `768px`, `1024px`, `1440px`, and `1920px`.
- Captured 9 real UI screenshots under `docs/screenshots/`.
