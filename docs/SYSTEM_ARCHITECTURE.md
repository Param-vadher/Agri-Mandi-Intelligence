# System Architecture & Technical Diagrams

## 1. High-Level System Architecture

```mermaid
flowchart TB
    UI["Browser UI (Bootstrap 5, Plotly.js, Leaflet.js, ES6+)"] --> MW["FastAPI + SecurityHeadersMiddleware (CSP, CSRF, CORS)"]
    MW --> AUTH["Auth & RBAC Layer (Argon2id, HttpOnly Sessions, Permissions)"]
    AUTH --> API["REST API v1 & Jinja2 Page Routers"]
    API --> ANALYTICS["Analytics Engine (Transport, Arbitrage, NumPy Matrix, Volatility, Elasticity)"]
    API --> ML["ForecastEngine (Naive, MA, Ridge, RandomForest, ARIMA)"]
    API --> REPORTS["ReportGenerator (CSV, Excel, ReportLab PDF)"]
    API --> ADMIN["PipelineService & APScheduler (18:00 IST)"]
    ADMIN --> CRAWL["Crawlers & CSVImporter"]
    CRAWL --> CLEAN["AgriRegexCleaner + UnitConverter + DataValidator + DuplicateHandler"]
    CLEAN --> PARQUET["MandiHistoryStore (Hive Partitioned Parquet: demo / real)"]
    AUTH --> SQLITE["SQLite (app.db via SQLAlchemy & Alembic)"]
    ANALYTICS --> PARQUET
    ML --> PARQUET
```

## 2. Use Case Diagram

```mermaid
flowchart LR
    Farmer((Farmer))
    Trader((Trader))
    Admin((Administrator))

    Farmer --> UC1["View Prices, Volatility & Forecasts"]
    Farmer --> UC2["Calculate Transport & Single-Pair Arbitrage"]
    Farmer --> UC3["Manage Watchlist, Alerts & Download Reports"]

    Trader --> UC1
    Trader --> UC2
    Trader --> UC4["NumPy Arbitrage Matrix & Elasticity Regression"]

    Admin --> UC5["Manage Users, Roles & Commodity Aliases"]
    Admin --> UC6["Trigger Crawlers, Import CSV/XLSX & Review Rejections"]
    Admin --> UC7["Train Models, Run Benchmarks & Inspect Audit Logs"]
```

## 3. UML Class Diagram (Mandatory OOP Core)

```mermaid
classDiagram
    class Commodity {
        -_commodity_id: str
        -_name: str
        -_varieties: List[str]
        -_grades: List[str]
        +add_variety(name)
        +supports_grade(grade) bool
        +estimate_spoilage_loss_inr(price, days) float
    }
    class MandiMarket {
        -_market_id: str
        -_name: str
        -_history_store: MandiHistoryStore
        +get_price_history(commodity, start, end) DataFrame
        +get_latest_price(commodity) float
    }
    class MandiPortalCrawler {
        <<abstract>>
        +source_name: str
        +safe_get(url) Response
        +fetch_records()* List
        +parse_payload(raw)* List
    }
    class AgmarknetCrawler
    class APMCCrawler
    class AgriRegexCleaner {
        +normalize_commodity(raw) Tuple
        +normalize_grade(raw) str
        +parse_price(raw) float
        +compute_standardization_rate(names) Dict
    }
    class MandiHistoryStore {
        +append_records(records, batch_id, mode) Dict
        +query_prices(...) DataFrame
        +export_consolidated_parquet(path) Path
    }
    class ArbitrageCalculator {
        +calculate_single(src, dst, freight, qty) Dict
        +compute_profit_matrix(markets, prices, freight_mat) Dict
    }
    MandiPortalCrawler <|-- AgmarknetCrawler
    MandiPortalCrawler <|-- APMCCrawler
    MandiMarket o-- MandiHistoryStore
```

## 4. Entity-Relationship (ER) Diagram (SQLite Core Tables)

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned_to
    USERS ||--o{ SESSIONS : owns
    USERS ||--o{ WATCHLISTS : owns
    WATCHLISTS ||--o{ WATCHLIST_ITEMS : contains
    USERS ||--o{ ALERTS : configures
    USERS ||--o{ NOTIFICATIONS : receives
    STATES ||--o{ DISTRICTS : contains
    STATES ||--o{ MANDIS : hosts
    COMMODITY_CATEGORIES ||--o{ COMMODITIES : groups
    COMMODITIES ||--o{ COMMODITY_ALIASES : maps
    COMMODITIES ||--o{ COMMODITY_VARIETIES : has
```

## 5. Data Flow Diagrams (DFD Level 0, Level 1, Level 2)

```mermaid
flowchart LR
    EXT["APMC Portals / Open Data APIs / CSV Uploads"] --> P0["Level 0: AgriMandi Intelligence System"]
    USR["Farmer / Trader / Admin"] <--> P0
    P0 --> STORE["Parquet Time-Series & SQLite Metadata"]
```

```mermaid
flowchart TD
    S["Raw Sources"] --> P1["1.0 Extract & Validate Upload/URL"]
    P1 --> P2["2.0 Regex Clean & Unit Convert"]
    P2 --> P3["3.0 Validate & Deduplicate"]
    P3 -->|Valid| D1[("Partitioned Parquet")]
    P3 -->|Invalid| D2[("Rejected Records Table")]
    D1 --> P4["4.0 Analytics & ML Forecasting"]
    P4 --> P5["5.0 Dashboard, Alerts & Reports"]
```

```mermaid
flowchart LR
    R["Raw Price & Crop String"] --> R1["2.1 Strip Currency Symbols"]
    R --> R2["2.2 Map Crop Alias (EN/HI/GU)"]
    R --> R3["2.3 Normalize Grade (FAQ/Grade-A)"]
    R1 --> U["2.4 UnitConverter -> INR/Quintal"]
```

## 6. Activity, Sequence, ETL, Arbitrage & Forecasting Workflows

```mermaid
sequenceDiagram
    actor User
    participant Browser
    participant FastAPI
    participant ArbitrageCalc
    participant Store as MandiHistoryStore
    User->>Browser: Select Commodity & Submit
    Browser->>FastAPI: GET /api/v1/arbitrage/matrix
    FastAPI->>FastAPI: Verify Session + Trader/Admin RBAC
    FastAPI->>Store: query_prices(commodity, mode)
    Store-->>FastAPI: Partition-pruned DataFrame
    FastAPI->>ArbitrageCalc: compute_profit_matrix(markets, prices, freight)
    ArbitrageCalc-->>Browser: Net Margin Matrix + Ranked Pairs
```

```mermaid
flowchart TD
    A["Load Chronological Series"] --> B["Causal Lag, Rolling & Calendar Features"]
    B --> C["Split 80% Train / 20% Walk-Forward Window"]
    C --> D["Fit Model strictly on t <= origin"]
    D --> E["Predict t + 1..7 & Compare Direction vs Origin"]
    E --> F["Compute MAE, RMSE, MAPE, Directional Accuracy"]
```
