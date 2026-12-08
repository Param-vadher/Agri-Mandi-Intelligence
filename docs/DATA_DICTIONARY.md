# Data Dictionary — AgriMandi Intelligence

## 1. Historical Parquet Schema (`mandi_prices.parquet` & Partitioned Store)

Stored under `data/processed/demo/mandi_prices/year=YYYY/month=MM/part-*.parquet` (and `data/processed/real/...`).

| Column | Arrow Type | Description | Constraints / Notes |
|---|---|---|---|
| `record_id` | `string` | Deterministic SHA-256 prefix (24 hex chars) | Unique per `(date, state, market, commodity, variety, grade, mode)` |
| `reporting_date` | `date32` | Official market reporting date | ISO `YYYY-MM-DD`, valid range `[2000-01-01, today]` |
| `state` | `string` | Indian state name | e.g., `Gujarat`, `Maharashtra`, `Karnataka` |
| `district` | `string` | District name | e.g., `Rajkot`, `Nashik`, `Indore` |
| `market_id` | `string` | Market identifier code | e.g., `GJ-RAJ-01` |
| `market_name` | `string` | Standardized APMC mandi name | e.g., `Rajkot APMC` |
| `commodity_id` | `string` | Commodity identifier code | e.g., `CMD-ONN` |
| `commodity_name` | `string` | Regex-standardized commodity name | e.g., `Onion`, `Groundnut`, `Soybean` |
| `variety` | `string` | Crop variety | Preserved separately (e.g., `Nasik Red`, `G-20`) |
| `grade` | `string` | Standardized quality grade | `FAQ`, `Grade-A`, `Medium`, etc. |
| `min_price` | `float64` | Minimum wholesale price (INR/Quintal) | `> 0`, `min_price <= modal_price` |
| `max_price` | `float64` | Maximum wholesale price (INR/Quintal) | `>= modal_price`, `<= 500000` |
| `modal_price` | `float64` | Modal wholesale price (INR/Quintal) | `min_price <= modal_price <= max_price` |
| `price_unit` | `string` | Normalized price unit | Always `INR/Quintal` |
| `arrival_quantity` | `float64` | Reported daily market arrival | Nullable; `>= 0` when present |
| `arrival_unit` | `string` | Normalized arrival unit | `Quintal` (`1 qtl = 100 kg`) |
| `source_name` | `string` | Originating adapter/source | Provenance attribution |
| `source_url` | `string` | Source portal URL | Validated against allowlist |
| `collected_at` | `string` | UTC ISO-8601 ingestion timestamp | Audit timestamp |
| `ingestion_batch_id` | `string` | Batch identifier | Links to SQLite `ingestion_batches` |
| `validation_status` | `string` | Validation state | `valid` |
| `data_mode` | `string` | Dataset isolation flag | `demo` or `real` |

---

## 2. SQLite Application Tables (`data/app.db`)

Managed via SQLAlchemy 2.0 ORM and Alembic (`migrations/versions/`):

- **Identity & Auth:** `users`, `roles`, `user_roles`, `sessions`, `password_reset_tokens`
- **Market Master Data:** `states`, `districts`, `mandis`, `commodity_categories`, `commodities`, `commodity_aliases`, `commodity_varieties`, `commodity_grades`, `transport_rates`, `market_distances`
- **User Workspace:** `watchlists`, `watchlist_items`, `alerts`, `notifications`, `contact_messages`
- **Operations & ML:** `data_sources`, `scraping_logs`, `ingestion_batches`, `rejected_records`, `model_registry`, `forecast_metrics`, `evaluation_history`, `application_settings`, `audit_logs`
