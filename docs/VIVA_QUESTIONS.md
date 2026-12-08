# Viva Questions & Answers — AgriMandi Intelligence (55 Questions)

1. **What problem does AgriMandi Intelligence solve?**  
   It helps farmers and traders compare wholesale mandi prices *after* accounting for road freight, loading/unloading, commissions, packaging, storage, spoilage, and price volatility rather than relying solely on headline prices.
2. **Why is a higher mandi price not always better?**  
   Longer haulage distances, multi-trip vehicle costs, market commissions, and perishable spoilage can reduce net realization below a closer mandi.
3. **What is the academic Net Arbitrage Margin formula?**  
   `((Destination Modal Price - Source Modal Price - Freight per Quintal) / Source Modal Price) * 100`.
4. **Verify the compulsory numerical example.**  
   Source = ₹2,000, Destination = ₹2,700, Freight = ₹250 -> Net Advantage = ₹450/qtl; Net Margin = `(450 / 2000) * 100 = 22.5%` (exceeds the 12% opportunity threshold).
5. **Why separate academic arbitrage from the enhanced estimate?**  
   To preserve exact verification against the academic formula while still letting practitioners model commissions, packaging, storage, and spoilage transparently.
6. **How does NumPy compute the inter-mandi profit matrix?**  
   Via broadcasting: `prices[np.newaxis, :] - prices[:, np.newaxis] - freight_matrix`, keeping diagonal and missing pairs as `NaN` (never zero).
7. **Why must missing prices or transport costs never be converted to zero?**  
   Zero freight or zero price fabricates false high-margin opportunities or division-by-zero errors.
8. **How is 7-day rolling volatility calculated?**  
   `StdDev(7 daily log returns) * sqrt(7) * 100`, where `log return = ln(P_t / P_{t-1})`.
9. **How many consecutive prices are required for 7-day volatility?**  
   Eight prices, because 7 daily log returns require 8 price points.
10. **Are the `<5%` / `5–15%` / `>15%` volatility categories official standards?**  
    No, they are configurable project-defined thresholds.
11. **What is the Arrival-Price Elasticity formula in this project?**  
    `Covariance(Arrival Quantity, Modal Price) / Variance(Arrival Quantity)`, which equals the OLS linear regression slope.
12. **What is the difference between that slope and log-log elasticity?**  
    `Cov(Q, P)/Var(Q)` has units (INR/qtl per quintal), whereas `Cov(ln Q, ln P)/Var(ln Q)` is dimensionless. Both are computed separately.
13. **Why use Apache Parquet alongside SQLite?**  
    SQLite is ideal for transactional user, auth, metadata, and audit records; partitioned columnar Parquet excels at analytical scans over tens of thousands of historical price rows.
14. **How are Parquet partitions organized?**  
    Hive-style `year=YYYY/month=MM/part-<batch_id>.parquet` under separate `demo/` and `real/` directories.
15. **How is concurrent Parquet corruption prevented?**  
    Using `filelock.FileLock` per mode and atomic temp-file writes followed by `os.replace()`.
16. **How are duplicate records detected and resolved?**  
    Via a 24-char SHA-256 composite key on `(date, state, market, commodity, variety, grade, mode)`, preferring higher-priority official sources or newer timestamps.
17. **What is Commodity Standardization Rate?**  
    `(Successfully Mapped Raw Names / Total Raw Names Evaluated) * 100`, measured across evaluated records.
18. **Give examples of Regex normalization rules.**  
    `Ground Nut` / `Ground-Nut` -> `Groundnut`, `SOYABEAN` -> `Soybean`, `F.A.Q.` -> `FAQ`, `Grade A` -> `Grade-A`, `Rs. 2,500/-` -> `2500.0`.
19. **Why separate numeric extraction from unit conversion?**  
    Extraction isolates amount and unit (`500`, `20 kg`), while conversion applies deterministic factors (`1 qtl = 100 kg`, `1 tonne = 10 qtl`) and flags unknown units instead of guessing.
20. **How does `MandiPortalCrawler` demonstrate OOP Abstraction and Polymorphism?**  
    It is an `ABC` defining abstract `fetch_records()` and `parse_payload()`, overridden polymorphically by `AgmarknetCrawler`, `DataGovCrawler`, `CedaClient`, and `APMCCrawler`.
21. **How does `MandiMarket` demonstrate Composition?**  
    `MandiMarket` holds a `MandiHistoryStore` instance and delegates `get_price_history()` queries to it.
22. **How does `Commodity` demonstrate Encapsulation?**  
    Private attributes (`_name`, `_spoilage_risk_pct_per_day`) are guarded by `@property` getters and validating setters.
23. **What five forecasting models are implemented?**  
    Naive Last-Observed, 7-Day Moving Average, L2 Linear Regression (Ridge), Random Forest Regressor, and Statsmodels ARIMA/ARI.
24. **How is future data leakage prevented in ML forecasting?**  
    Features use strictly past observations (`lag_1..7`, `ma_7`, `vol_7`, `arrival_lag_1`), and `ModelEvaluator` uses chronological walk-forward slices (`<= origin`).
25. **How is Forecast Directional Accuracy evaluated?**  
    By comparing `sign(predicted - origin_price)` against `sign(actual - origin_price)` relative to the *same* forecast-origin price, treating exact flat prices (`|delta| < 1e-6`) as direction `0`.
26. **How is Incremental Parquet Write Throughput measured?**  
    `appended_records / elapsed_seconds` using `time.perf_counter()`.
27. **How are passwords hashed?**  
    Argon2id (`argon2-cffi`, `Type.ID`) with automatic rehash checks.
28. **Why store SHA-256 hashes of session and reset tokens in SQLite?**  
    So a database read leak does not expose usable bearer session or reset tokens.
29. **How is CSRF prevented?**  
    Double-submit HMAC-SHA256 signed token in `agrimandi_csrf` cookie matched against `X-CSRF-Token` header on state-changing requests.
30. **Why is `localStorage` NOT used for session tokens?**  
    `localStorage` is readable by any XSS script; `HttpOnly` cookies protect session identifiers from JavaScript access.
31. **How is public Administrator registration prevented?**  
    `RegisterRequest` restricts `role` to `Literal["farmer", "trader"]`, and the backend enforces that list; admins are created only via `scripts/create_admin.py`.
32. **How is the last active administrator protected?**  
    `PATCH /api/v1/admin/users/{id}` counts active admins and rejects deactivation or demotion if count <= 1.
33. **How is SSRF prevented in crawlers and OSRM lookups?**  
    `validate_outbound_url` enforces `http/https`, blocks private/loopback/link-local IPs, verifies DNS IPs, and checks `APPROVED_DATA_SOURCE_HOSTS`.
34. **How are CSV/Excel uploads secured?**  
    Extension allowlist (`.csv`, `.xlsx`), 10 MB / 50k row / 40 col limits, binary header (`MZ`/`ELF`) rejection, `vbaProject.bin` macro rejection, UUID temp paths outside `static/`.
35. **What is Spreadsheet Formula Injection and how is it mitigated?**  
    Malicious cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` execute formulas in Excel; `sanitize_spreadsheet_cell` prefixes them with `'`.
36. **Why avoid treating Haversine straight-line distance as road distance?**  
    Straight-line distance underestimates actual highway distance and freight cost; we use cached/OSRM road distances or manual entry.
37. **How are unusual price spikes handled in `AnomalyDetector`?**  
    Flagged with Z-score/IQR/rolling deviation reasons for review rather than silently deleted.
38. **How does APScheduler prevent duplicate daily jobs?**  
    Configured with `Asia/Kolkata`, `max_instances=1`, `coalesce=True`, and a `FileLock` guard.
39. **How does multilingual support (`en`, `hi`, `gu`) handle missing keys?**  
    `get_translations()` merges target locale keys over English defaults so missing keys fall back cleanly to English.
40. **How are Light/Dark themes prevented from flashing on page load?**  
    An inline `<script>` in `<head>` reads `localStorage` and sets `data-theme` before first paint.
41. **How are synthetic and real data kept separate?**  
    Separate directory trees (`data/processed/demo/` vs `data/processed/real/`) and explicit `data_mode` tagging.
42. **Why not train models for every mandi-commodity pair on server startup?**  
    Doing so would stall startup on 8 GB laptops; models train via controlled CLI/admin jobs or on demand.
43. **How are password reset responses protected against account enumeration?**  
    `POST /api/v1/auth/forgot-password` returns the exact same generic message whether the email exists or not.
44. **What HTTP security headers does the app set?**  
    `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`.
45. **How does `DataValidator` enforce price consistency?**  
    Requires strictly positive prices and `min_price <= modal_price <= max_price`, plus non-negative arrivals.
46. **What happens when Leaflet map tiles cannot load offline?**  
    `tileerror` surfaces a graceful non-blocking offline notice while market markers and distance lookup remain usable.
47. **How does ReportLab generate branded PDFs?**  
    Builds landscape/portrait A4 tables with AgriMandi headers, applied filter summaries, source citations, page numbers, and analytical disclaimers.
48. **What is `DuplicateHandler`'s conflict-resolution strategy?**  
    Deterministic source priority (`AGMARKNET > CEDA > data.gov.in > APMC > CSV > Demo`), breaking ties by latest `collected_at`.
49. **Why use `time.perf_counter()` for throughput?**  
    It provides monotonic high-resolution wall-clock timing unaffected by system clock adjustments.
50. **What does `/health` vs `/ready` check?**  
    `/health` confirms liveness and mode; `/ready` executes `SELECT 1` against SQLite to verify database readiness.
51. **How are object ownership checks enforced?**  
    Watchlist, alert, and notification queries filter by `user_id == current_user.id`.
52. **What happens to active sessions when a user changes or resets their password?**  
    `revoke_all_user_sessions()` invalidates all prior sessions immediately.
53. **Why bundle frontend JS/CSS libraries locally in `app/static/vendor/`?**  
    Ensures deterministic offline operation and avoids relaxing CSP to external CDNs.
54. **What are the system's key limitations?**  
    Live external crawling depends on network/API keys (e.g., `DATA_GOV_API_KEY`); in-memory rate limiting is single-process.
55. **What future enhancements would extend this platform?**  
    Redis-backed distributed rate limiting, PostgreSQL/TimescaleDB scaling, and multi-variate weather/NDVI exogenous forecasting features.
