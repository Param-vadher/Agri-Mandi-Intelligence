"""Market data, commodity, mandi, and dashboard summary REST APIs."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.analytics.arbitrage_calculator import ArbitrageCalculator
from app.analytics.market_comparison import MarketComparator
from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.config import get_settings
from app.core.permissions import get_current_user
from app.database import get_db
from app.models.auth import User
from app.models.market import Commodity, CommodityVariety, Mandi, TransportRate
from app.models.operations import IngestionBatch
from app.storage.mandi_history_store import MandiHistoryStore

router = APIRouter(prefix="/api/v1", tags=["Market Data"])


def _data_mode(mode: Optional[str]) -> str:
    if mode in ("demo", "real"):
        return mode
    return "demo" if get_settings().DEMO_MODE else "real"


@router.get("/commodities")
def list_commodities(
    category: Optional[str] = None,
    search: Optional[str] = None,
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """List commodities with latest available modal price and reporting mandi counts."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    df = store.query_prices(
        data_mode=dm,
        columns=["reporting_date", "commodity_name", "market_name", "modal_price"],
    )

    query = db.query(Commodity).filter(Commodity.is_active.is_(True))
    items = query.order_by(Commodity.name.asc()).all()

    varieties_by_cid: Dict[int, List[str]] = {}
    for v in db.query(CommodityVariety).filter(CommodityVariety.is_active.is_(True)).all():
        varieties_by_cid.setdefault(v.commodity_id, []).append(v.name)

    stats_by_comm: Dict[str, Dict[str, Any]] = {}
    if not df.empty:
        df["reporting_date"] = pd.to_datetime(df["reporting_date"]).dt.date
        for cname, grp in df.groupby("commodity_name"):
            grp_sorted = grp.sort_values("reporting_date")
            dates = sorted(grp_sorted["reporting_date"].unique())
            latest_d = dates[-1]
            latest_slice = grp_sorted[grp_sorted["reporting_date"] == latest_d]
            latest_avg = float(latest_slice["modal_price"].mean())
            prev_avg = latest_avg
            if len(dates) >= 2:
                prev_slice = grp_sorted[grp_sorted["reporting_date"] == dates[-2]]
                prev_avg = float(prev_slice["modal_price"].mean())
            chg_pct = round(((latest_avg - prev_avg) / prev_avg) * 100.0, 2) if prev_avg > 0 else 0.0
            tail_daily = (
                grp_sorted.groupby("reporting_date", as_index=False)["modal_price"]
                .mean()
                .tail(14)["modal_price"]
                .round(2)
                .tolist()
            )
            stats_by_comm[str(cname)] = {
                "latest_avg_price": round(latest_avg, 2),
                "latest_date": str(latest_d),
                "reporting_mandis": int(grp["market_name"].nunique()),
                "change_pct": chg_pct,
                "sparkline": tail_daily,
            }

    out = []
    for c in items:
        cat_name = c.category.name if c.category else "General"
        if category and cat_name.lower() != category.lower():
            continue
        if search and search.lower() not in c.name.lower() and search.lower() not in (c.hindi_name or "").lower():
            continue
        st = stats_by_comm.get(c.name, {})
        out.append(
            {
                "id": c.id,
                "commodity_code": c.commodity_code,
                "name": c.name,
                "hindi_name": c.hindi_name,
                "gujarati_name": c.gujarati_name,
                "category": cat_name,
                "default_unit": c.default_unit,
                "spoilage_risk_pct_per_day": c.spoilage_risk_pct_per_day,
                "shelf_life_days": c.shelf_life_days,
                "image_path": c.image_path,
                "varieties": varieties_by_cid.get(c.id, []),
                **st,
            }
        )
    return {"data_mode": dm, "count": len(out), "items": out}


@router.get("/mandis")
def list_mandis(
    state: Optional[str] = None,
    search: Optional[str] = None,
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """List mandi markets with state, district, coordinates, and reporting summary."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    df = store.query_prices(
        data_mode=dm,
        columns=["reporting_date", "market_name", "commodity_name", "modal_price"],
    )

    mkt_stats: Dict[str, Dict[str, Any]] = {}
    if not df.empty:
        for mname, grp in df.groupby("market_name"):
            mkt_stats[str(mname)] = {
                "commodity_count": int(grp["commodity_name"].nunique()),
                "latest_date": str(max(grp["reporting_date"])),
                "record_count": int(len(grp)),
            }

    mandis = db.query(Mandi).filter(Mandi.is_active.is_(True)).order_by(Mandi.name.asc()).all()
    out = []
    for m in mandis:
        sname = m.state.name if m.state else ""
        dname = m.district.name if m.district else ""
        if state and sname.lower() != state.lower():
            continue
        if search and search.lower() not in m.name.lower() and search.lower() not in dname.lower():
            continue
        st = mkt_stats.get(m.name, {"commodity_count": 0, "latest_date": None, "record_count": 0})
        out.append(
            {
                "id": m.id,
                "market_code": m.market_code,
                "name": m.name,
                "state": sname,
                "district": dname,
                "latitude": m.latitude,
                "longitude": m.longitude,
                "coordinates_verified": m.coordinates_verified,
                "is_demo": m.is_demo,
                "notes": m.notes,
                **st,
            }
        )
    return {"data_mode": dm, "count": len(out), "items": out}


@router.get("/prices")
def query_prices_paginated(
    commodity: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    market: Optional[str] = None,
    variety: Optional[str] = None,
    grade: Optional[str] = None,
    source: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    search: Optional[str] = None,
    sort_by: str = Query(default="reporting_date"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Server-side paginated, searchable, filterable mandi price table."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    df = store.query_prices(
        data_mode=dm,
        commodity_name=commodity or None,
        state=state or None,
        district=district or None,
        market_name=market or None,
        variety=variety or None,
        grade=grade or None,
        source_name=source or None,
        start_date=start_date,
        end_date=end_date,
    )

    if df.empty:
        return {"data_mode": dm, "total": 0, "page": page, "page_size": page_size, "items": []}

    if search:
        s = search.strip().lower()
        mask = (
            df["commodity_name"].str.lower().str.contains(s, na=False)
            | df["market_name"].str.lower().str.contains(s, na=False)
            | df["state"].str.lower().str.contains(s, na=False)
            | df["district"].str.lower().str.contains(s, na=False)
            | df["variety"].str.lower().str.contains(s, na=False)
        )
        df = df[mask]

    # Map category & compute daily change when possible
    cat_map = {c.name: (c.category.name if c.category else "General") for c in db.query(Commodity).all()}
    df["category"] = df["commodity_name"].map(cat_map).fillna("General")

    allowed_sort = {
        "reporting_date",
        "commodity_name",
        "state",
        "market_name",
        "min_price",
        "max_price",
        "modal_price",
        "arrival_quantity",
    }
    col = sort_by if sort_by in allowed_sort else "reporting_date"
    asc = sort_dir.lower() == "asc"
    df = df.sort_values(col, ascending=asc)

    total = len(df)
    start_idx = (page - 1) * page_size
    page_df = df.iloc[start_idx : start_idx + page_size].copy()

    latest_overall = max(df["reporting_date"]) if not df.empty else None
    # Lookup previous day modal price per (commodity, market) for daily price change indicator
    df_sorted_chrono = df.sort_values(["commodity_name", "market_name", "reporting_date"])
    df_sorted_chrono["prev_modal"] = df_sorted_chrono.groupby(["commodity_name", "market_name"])["modal_price"].shift(1)
    prev_map = df_sorted_chrono.set_index("record_id")["prev_modal"].to_dict()

    records = []
    for _, row in page_df.iterrows():
        rep_d = row["reporting_date"]
        freshness_days = (latest_overall - rep_d).days if latest_overall and rep_d else 0
        prev_m = prev_map.get(row["record_id"])
        cur_m = float(row["modal_price"])
        chg_pct = round(((cur_m - float(prev_m)) / float(prev_m)) * 100.0, 2) if prev_m and not pd.isna(prev_m) and float(prev_m) > 0 else 0.0
        records.append(
            {
                "record_id": row["record_id"],
                "reporting_date": str(rep_d),
                "commodity_name": row["commodity_name"],
                "category": row["category"],
                "state": row["state"],
                "district": row["district"],
                "market_name": row["market_name"],
                "variety": row["variety"],
                "grade": row["grade"],
                "min_price": round(float(row["min_price"]), 2),
                "max_price": round(float(row["max_price"]), 2),
                "modal_price": round(cur_m, 2),
                "modal_price_per_kg": round(cur_m / 100.0, 2),
                "daily_change_pct": chg_pct,
                "arrival_quantity": None if pd.isna(row["arrival_quantity"]) else round(float(row["arrival_quantity"]), 1),
                "source_name": row["source_name"],
                "freshness_days": int(freshness_days),
                "data_mode": row["data_mode"],
            }
        )

    return {"data_mode": dm, "total": total, "page": page, "page_size": page_size, "items": records}


@router.get("/prices/filters")
def price_filter_options(mode: Optional[str] = None, _user: User = Depends(get_current_user)):
    """Return distinct filter options for the Mandi Prices explorer."""
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(
        data_mode=dm,
        columns=["state", "district", "commodity_name", "variety", "grade", "source_name"],
    )
    if df.empty:
        return {"states": [], "districts": [], "commodities": [], "varieties": [], "grades": [], "sources": []}
    return {
        "states": sorted(df["state"].dropna().unique().tolist()),
        "districts": sorted(df["district"].dropna().unique().tolist()),
        "commodities": sorted(df["commodity_name"].dropna().unique().tolist()),
        "varieties": sorted(df["variety"].dropna().unique().tolist()),
        "grades": sorted(df["grade"].dropna().unique().tolist()),
        "sources": sorted(df["source_name"].dropna().unique().tolist()),
    }


@router.get("/prices/latest")
def latest_prices(
    commodity: Optional[str] = None,
    limit: int = Query(default=25, ge=1, le=200),
    mode: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    """Latest published modal price per (commodity, market) pair."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    df = store.query_prices(data_mode=dm, commodity_name=commodity or None)
    if df.empty:
        return {"data_mode": dm, "items": []}
    df = df.sort_values("reporting_date", ascending=False)
    latest = df.groupby(["commodity_name", "market_name"], as_index=False).first().head(limit)
    latest["reporting_date"] = latest["reporting_date"].astype(str)
    return {"data_mode": dm, "items": latest.to_dict(orient="records")}


@router.get("/prices/history")
def price_history(
    commodity: str,
    market: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    mode: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    """Historical time-series for a commodity (optionally filtered to a specific mandi)."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    df = store.query_prices(
        data_mode=dm,
        commodity_name=commodity,
        market_name=market or None,
        start_date=start_date,
        end_date=end_date,
    )
    if df.empty:
        return {"data_mode": dm, "commodity": commodity, "market": market, "series": []}
    df = df.sort_values("reporting_date")
    if market:
        rows = [
            {
                "date": str(r["reporting_date"]),
                "min_price": round(float(r["min_price"]), 2),
                "modal_price": round(float(r["modal_price"]), 2),
                "max_price": round(float(r["max_price"]), 2),
                "arrival_quantity": None if pd.isna(r["arrival_quantity"]) else round(float(r["arrival_quantity"]), 1),
            }
            for _, r in df.iterrows()
        ]
    else:
        grouped = df.groupby("reporting_date", as_index=False).agg(
            min_price=("min_price", "mean"),
            modal_price=("modal_price", "mean"),
            max_price=("max_price", "mean"),
            arrival_quantity=("arrival_quantity", "sum"),
        )
        rows = [
            {
                "date": str(r["reporting_date"]),
                "min_price": round(float(r["min_price"]), 2),
                "modal_price": round(float(r["modal_price"]), 2),
                "max_price": round(float(r["max_price"]), 2),
                "arrival_quantity": round(float(r["arrival_quantity"]), 1),
            }
            for _, r in grouped.iterrows()
        ]
    return {"data_mode": dm, "commodity": commodity, "market": market, "series": rows}


@router.get("/markets/compare")
def compare_markets(
    commodity: str,
    markets: str = Query(..., description="Comma-separated mandi names"),
    reference_market: Optional[str] = None,
    variety: Optional[str] = None,
    grade: Optional[str] = None,
    quantity_quintals: float = Query(default=50.0, gt=0),
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Compare multiple mandis for the same commodity while surfacing incompatibilities."""
    dm = _data_mode(mode)
    market_list = [m.strip() for m in markets.split(",") if m.strip()]
    if len(market_list) < 2:
        raise HTTPException(status_code=422, detail="Select at least 2 mandis to compare.")
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity)
    return MarketComparator.compare(
        db=db,
        df=df,
        commodity_name=commodity,
        market_names=market_list,
        reference_market=reference_market,
        variety=variety or None,
        grade=grade or None,
        quantity_quintals=quantity_quintals,
    )


@router.get("/transport/vehicles")
def list_transport_vehicles(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    rates = db.query(TransportRate).order_by(TransportRate.capacity_quintals.asc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "vehicle_type": r.vehicle_type,
                "capacity_quintals": r.capacity_quintals,
                "rate_per_km_inr": r.rate_per_km_inr,
                "loading_charge_per_quintal": r.loading_charge_per_quintal,
                "unloading_charge_per_quintal": r.unloading_charge_per_quintal,
                "toll_estimate_per_100km": r.toll_estimate_per_100km,
                "is_illustrative": r.is_illustrative,
                "notes": r.notes,
            }
            for r in rates
        ]
    }


@router.get("/dashboard/summary")
def dashboard_summary(
    commodity: str = "Onion",
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Real backend-calculated KPI cards and chart payloads for the main dashboard."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    stats = store.get_summary_stats(data_mode=dm)
    df = store.query_prices(data_mode=dm)

    if df.empty:
        return {"data_mode": dm, "kpis": stats, "charts": {}}

    df["reporting_date"] = pd.to_datetime(df["reporting_date"]).dt.date
    latest_d = df["reporting_date"].max()

    # Arbitrage KPI across latest commodity prices (benchmark ₹250/qtl)
    sub_c = df[df["commodity_name"] == commodity].copy()
    latest_c = sub_c.sort_values("reporting_date", ascending=False).groupby("market_name", as_index=False).first()
    pos_arb = 0
    above_12_arb = 0
    heatmap_payload = {}
    if len(latest_c) >= 2:
        mkts = latest_c["market_name"].head(10).tolist()
        prices = latest_c["modal_price"].head(10).to_numpy(dtype=np.float64)
        freight = np.full((len(mkts), len(mkts)), 250.0, dtype=np.float64)
        arb_mat = ArbitrageCalculator(get_settings().ARBITRAGE_THRESHOLD_PCT).compute_profit_matrix(mkts, prices, freight, top_n=10)
        pos_arb = arb_mat["summary"]["positive_pairs"]
        above_12_arb = arb_mat["summary"]["above_threshold_pairs"]
        heatmap_payload = {
            "markets": arb_mat["markets"],
            "net_margin_pct_matrix": arb_mat["net_margin_pct_matrix"],
        }

    # Collection success rate from IngestionBatch / ScrapingLog
    batches = db.query(IngestionBatch).order_by(IngestionBatch.created_at.desc()).limit(10).all()
    total_raw = sum(b.raw_count for b in batches)
    total_valid = sum(b.valid_count for b in batches)
    collection_success_rate = round((total_valid / total_raw) * 100.0, 2) if total_raw > 0 else 100.0

    # Top Gainers & Losers (latest vs previous day per commodity)
    gainers_losers = []
    for cname, grp in df.groupby("commodity_name"):
        daily_avg = grp.groupby("reporting_date", as_index=False)["modal_price"].mean().sort_values("reporting_date")
        if len(daily_avg) >= 2:
            cur_p = float(daily_avg.iloc[-1]["modal_price"])
            prev_p = float(daily_avg.iloc[-2]["modal_price"])
            chg_pct = round(((cur_p - prev_p) / prev_p) * 100.0, 2) if prev_p > 0 else 0.0
            gainers_losers.append({"commodity": str(cname), "modal_price": round(cur_p, 2), "change_pct": chg_pct})
    gainers = sorted(gainers_losers, key=lambda x: x["change_pct"], reverse=True)[:5]
    losers = sorted(gainers_losers, key=lambda x: x["change_pct"])[:5]

    # Multi-market trend line for selected commodity (top 4 markets, last 30 reporting dates)
    top_mkts = sub_c["market_name"].value_counts().head(4).index.tolist()
    trend_series = []
    for m in top_mkts:
        mdf = sub_c[sub_c["market_name"] == m].sort_values("reporting_date").tail(30)
        trend_series.append(
            {
                "market": m,
                "dates": [str(d) for d in mdf["reporting_date"].tolist()],
                "prices": [round(float(p), 2) for p in mdf["modal_price"].tolist()],
            }
        )

    # Commodity latest modal bar & min-max-modal comparison
    comm_summary = (
        df[df["reporting_date"] >= (pd.Timestamp(latest_d) - pd.Timedelta(days=3)).date()]
        .groupby("commodity_name", as_index=False)
        .agg(min_price=("min_price", "mean"), modal_price=("modal_price", "mean"), max_price=("max_price", "mean"), arrivals=("arrival_quantity", "sum"))
        .sort_values("modal_price", ascending=False)
    )

    # Category donut distribution
    cat_map = {c.name: (c.category.name if c.category else "General") for c in db.query(Commodity).all()}
    df["category"] = df["commodity_name"].map(cat_map).fillna("General")
    cat_counts = df["category"].value_counts()

    # 7-day volatility across top commodities
    vol_analyzer = VolatilityAnalyzer()
    vol_bars = []
    for cname in comm_summary["commodity_name"].head(10).tolist():
        c_daily = df[df["commodity_name"] == cname].groupby("reporting_date", as_index=False)["modal_price"].mean()
        vres = vol_analyzer.analyze_series(c_daily, window=7)
        if vres.get("available"):
            vol_bars.append({"commodity": cname, "volatility_7d_pct": vres["latest_volatility_pct"]})

    # Recent mandi prices preview (latest 12 rows)
    recent_rows = df.sort_values("reporting_date", ascending=False).head(12).copy()
    recent_rows["reporting_date"] = recent_rows["reporting_date"].astype(str)

    # Lightweight 7-day forecast preview for focus commodity's primary mandi
    forecast_preview: Dict[str, Any] = {"available": False}
    if top_mkts:
        from app.forecasting.forecast_engine import ForecastEngine

        primary_mkt = top_mkts[0]
        fc_res = ForecastEngine().forecast(
            db=db,
            df=sub_c[sub_c["market_name"] == primary_mkt],
            commodity_name=commodity,
            market_name=primary_mkt,
            model_name="linear_regression",
            horizon_days=7,
        )
        if fc_res.get("available"):
            forecast_preview = {
                "available": True,
                "commodity_name": commodity,
                "market_name": primary_mkt,
                "model_name": fc_res["display_name"],
                "predicted_direction": fc_res["predicted_direction"],
                "history": fc_res["history"][-21:],
                "forecast": fc_res["forecast"],
            }

    return {
        "data_mode": dm,
        "last_sync": batches[0].created_at.isoformat() if batches else None,
        "kpis": {
            **stats,
            "positive_arbitrage_opportunities": pos_arb,
            "opportunities_above_12_pct": above_12_arb,
            "collection_success_rate_pct": collection_success_rate,
        },
        "charts": {
            "trend_series": trend_series,
            "commodity_bars": {
                "commodities": comm_summary["commodity_name"].tolist(),
                "min_prices": [round(float(x), 2) for x in comm_summary["min_price"].tolist()],
                "modal_prices": [round(float(x), 2) for x in comm_summary["modal_price"].tolist()],
                "max_prices": [round(float(x), 2) for x in comm_summary["max_price"].tolist()],
                "arrivals": [round(float(x), 1) for x in comm_summary["arrivals"].tolist()],
            },
            "category_distribution": {
                "labels": cat_counts.index.tolist(),
                "values": [int(v) for v in cat_counts.values.tolist()],
            },
            "volatility_bars": vol_bars,
            "arbitrage_heatmap": heatmap_payload,
            "top_gainers": gainers,
            "top_losers": losers,
            "forecast_preview": forecast_preview,
        },
        "ingestion_history": [
            {
                "batch_id": b.batch_id,
                "source_name": b.source_name,
                "valid_count": b.valid_count,
                "rejected_count": b.rejected_count,
                "throughput_rec_per_sec": b.throughput_rec_per_sec,
                "created_at": b.created_at.isoformat(),
            }
            for b in batches[:6]
        ],
        "recent_prices": recent_rows[
            ["reporting_date", "commodity_name", "market_name", "state", "grade", "min_price", "modal_price", "max_price", "arrival_quantity"]
        ].to_dict(orient="records"),
    }
