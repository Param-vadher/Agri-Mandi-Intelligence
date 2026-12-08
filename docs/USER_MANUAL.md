# User Manual — AgriMandi Intelligence

## 1. Registering & Signing In
1. Open `http://127.0.0.1:8000` and click **Get Started** (`/register`).
2. Select **Farmer** or **Trader** role, provide username, email, full name, preferred state, and a strong password (or 14+ character passphrase).
3. Sign in via `/login`. Use the sun/moon icon in the top bar for **Light / Dark** theme and the language selector for **English / हिन्दी / ગુજરાતી**.

## 2. Navigating the Workspace
- **Dashboard (`/dashboard`):** Inspect 8 calculated KPI cards, multi-market price trends, min/modal/max comparisons, 7-day volatility bars, arrival volumes, arbitrage heatmap, top gainers/losers, and recent records.
- **Mandi Prices (`/prices`):** Search and filter by commodity, state, grade, and date range; toggle **INR/Quintal** vs **INR/Kg**; export CSV, Excel, or PDF; click the bookmark button to add items to your Watchlist.
- **Compare Markets (`/compare`):** Select 2+ mandis to compare latest modal prices, historical averages, daily changes, 7-day volatility, and transport-adjusted net prices. Compatibility warnings highlight different grades or stale reporting dates.
- **Transportation Calculator (`/transport`):** Select source & destination mandis, vehicle type, quantity, and optional handling/packaging/storage/commission/spoilage assumptions. Click **Lookup** to retrieve cached or OSRM road distance.
- **Arbitrage Analyzer (`/arbitrage`) & Matrix (`/arbitrage-matrix`):** Compute single-pair Net Arbitrage Margin and (for Traders/Admins) explore the full NumPy pairwise profit heatmap.
- **Volatility (`/volatility`) & Arrivals (`/arrivals`):** Inspect 7/14/30/90-day log-return volatility, price spike Z-scores, and arrival-price regression elasticity (Trader/Admin).
- **Price Forecast (`/forecast`) & Recommendations (`/recommendations`):** View 1, 3, and 7-day forecasts across 5 models and scenario-ranked destination markets.
- **Watchlist, Alerts & Reports:** Track preferred crops, configure price/volatility/arbitrage threshold alerts, and download branded PDF/Excel/CSV reports.
