# REST API Documentation (`/api/v1/`)

Interactive OpenAPI / Swagger UI is available during local development at `http://127.0.0.1:8000/docs`.

State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) require a valid session cookie (except login/register/forgot/reset/contact) and an `X-CSRF-Token` header matching the `agrimandi_csrf` cookie.

---

## System Endpoints
- `GET /health` — Application liveness & active data mode.
- `GET /ready` — Database connectivity check.

## Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Public Farmer/Trader registration.
- `POST /api/v1/auth/login` — Argon2id login + session rotation.
- `POST /api/v1/auth/logout` — Revoke server-side session & clear cookie.
- `GET /api/v1/auth/me` — Current authenticated user details.
- `PUT /api/v1/auth/profile` — Update name, phone, state, language, theme.
- `POST /api/v1/auth/change-password` — Update password & rotate sessions.
- `POST /api/v1/auth/forgot-password` — Non-enumerating password reset request.
- `POST /api/v1/auth/reset-password` — Redeem single-use expiring reset token.

## Market Data (`/api/v1`)
- `GET /api/v1/commodities` — List commodities with latest averages & reporting counts.
- `GET /api/v1/mandis` — List mandis with state, district, coordinates, and counts.
- `GET /api/v1/prices` — Paginated, sortable, filterable price table.
- `GET /api/v1/prices/latest` — Latest modal prices by commodity/market.
- `GET /api/v1/prices/history` — Historical time series.
- `GET /api/v1/markets/compare` — Multi-market comparison & compatibility notes.
- `GET /api/v1/dashboard/summary` — Calculated dashboard KPIs & chart series.

## Analytics, Forecasting & Reports (`/api/v1`)
- `GET /api/v1/transport/distance` — Cached/OSRM road distance lookup.
- `POST /api/v1/transport/calculate` — Server-side freight & handling calculator.
- `POST /api/v1/arbitrage/calculate` — Single-pair academic + enhanced arbitrage calculator.
- `GET /api/v1/arbitrage/matrix` *(Trader/Admin)* — NumPy pairwise profit matrix.
- `GET /api/v1/arbitrage/opportunities` — Ranked arbitrage pairs.
- `GET /api/v1/volatility` — 7/14/30/90-day log-return volatility & spikes.
- `GET /api/v1/arrivals` — Arrival volume time series.
- `GET /api/v1/elasticity` *(Trader/Admin)* — `Cov/Var` slope, correlation, log-log elasticity.
- `GET /api/v1/seasonality` — Monthly price/arrival patterns & heatmap.
- `GET /api/v1/anomalies` — Z-score & IQR flagged rows.
- `GET /api/v1/recommendations` — Multi-criteria destination ranking.
- `GET /api/v1/forecast` — 1/3/7-day forecast with optional intervals.
- `GET /api/v1/forecast/models` — Supported forecast models list.
- `GET /api/v1/forecast/metrics` — Walk-forward MAE, RMSE, MAPE, Directional Accuracy.
- `GET /api/v1/evaluation` — Six compulsory academic evaluation metrics.
- `GET /api/v1/reports/export` — Download CSV, XLSX, or PDF report (`fmt=csv|xlsx|pdf`).

## Workspace & Admin (`/api/v1`)
- `GET/POST/DELETE /api/v1/watchlist` — Personal watchlist management.
- `GET/POST/DELETE /api/v1/alerts` — Threshold alert configuration.
- `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read` — In-app alerts.
- `POST /api/v1/contact` — Public contact submission.
- `GET/PATCH /api/v1/admin/users` *(Admin)* — User & role governance.
- `POST /api/v1/admin/aliases` *(Admin)* — Add commodity normalization alias.
- `POST /api/v1/admin/collect-data` *(Admin)* — Trigger ETL collection cycle.
- `POST /api/v1/admin/import-data` *(Admin)* — Upload CSV/XLSX dataset.
- `GET /api/v1/admin/rejected-records` *(Admin)* — Review quarantined records.
- `POST /api/v1/admin/train-model` *(Admin)* — Train & evaluate 5 models on demand.
- `POST /api/v1/admin/benchmark` *(Admin)* — Run live Parquet write benchmark.
- `GET /api/v1/admin/logs`, `GET /api/v1/admin/jobs`, `GET/PUT /api/v1/admin/settings` *(Admin)*.
