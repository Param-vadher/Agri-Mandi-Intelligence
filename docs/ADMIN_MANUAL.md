# Administrator Manual — AgriMandi Intelligence

## 1. Provisioning an Administrator
Public registration cannot create administrators. Run locally:
```bat
.venv\Scripts\python.exe scripts\create_admin.py
```

## 2. User & Role Management (`/admin`)
- Search users by username or email, activate/deactivate accounts, and audit account activity.
- The system blocks deactivation or demotion of the **last active administrator** to prevent lockout.

## 3. Data Collection, Imports & Quality Control
- **Run Data Sync:** Triggers enabled data-source adapters (`AgmarknetCrawler`, `DataGovCrawler`, `CedaClient`, `APMCCrawler`), records `ScrapingLog` & `IngestionBatch`, and evaluates user alerts.
- **Import CSV / Excel:** Upload `.csv` or macro-free `.xlsx` datasets containing `commodity`, `market`, and `modal_price` columns. Invalid rows (e.g., `min > modal`, negative arrivals, unrecognized units) are quarantined in `rejected_records` for review.
- **Commodity Aliases:** Map new regional crop spellings directly in the Admin Panel so `AgriRegexCleaner` standardizes future records automatically.

## 4. Model Training & Benchmarks
- Train and evaluate all 5 forecasting models (`naive`, `moving_average`, `linear_regression`, `random_forest`, `arima`) for any `(Commodity, Mandi)` pair directly from `/admin`.
- Run **Benchmark Parquet** to measure live `time.perf_counter()` incremental append throughput.
- Inspect **Audit Logs** to review logins, failed login attempts, imports, settings changes, and admin actions.
