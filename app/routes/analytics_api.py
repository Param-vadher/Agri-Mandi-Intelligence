"""Analytics, transport, arbitrage, volatility, elasticity, forecasting, evaluation, and report REST APIs."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analytics.anomaly_detector import AnomalyDetector
from app.analytics.arbitrage_calculator import ArbitrageCalculator
from app.analytics.elasticity_analyzer import ElasticityAnalyzer
from app.analytics.evaluation_metrics import EvaluationMetrics
from app.analytics.recommendation_engine import RecommendationEngine
from app.analytics.seasonal_analysis import SeasonalAnalyzer
from app.analytics.transport_cost import TransportCostModel, TransportInput
from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.config import get_settings
from app.core.permissions import get_current_user, require_trader_or_admin, verify_csrf
from app.database import get_db
from app.forecasting.forecast_engine import ForecastEngine
from app.models.auth import User
from app.models.market import Mandi, TransportRate
from app.services.report_generator import ReportGenerator
from app.storage.mandi_history_store import MandiHistoryStore

router = APIRouter(prefix="/api/v1", tags=["Analytics & Forecasting"])


def _data_mode(mode: Optional[str]) -> str:
    if mode in ("demo", "real"):
        return mode
    return "demo" if get_settings().DEMO_MODE else "real"


class TransportCalculateSchema(BaseModel):
    source_mandi_id: Optional[int] = None
    destination_mandi_id: Optional[int] = None
    distance_km: Optional[float] = Field(default=None, ge=0)
    use_osrm: bool = False
    quantity_quintals: float = Field(default=50.0, gt=0)
    vehicle_type: Optional[str] = None
    rate_per_km_inr: Optional[float] = Field(default=None, ge=0)
    vehicle_capacity_quintals: Optional[float] = Field(default=None, gt=0)
    round_trip: bool = False
    tolls_inr: Optional[float] = Field(default=None, ge=0)
    loading_per_qtl_inr: float = Field(default=15.0, ge=0)
    unloading_per_qtl_inr: float = Field(default=15.0, ge=0)
    packaging_per_qtl_inr: float = Field(default=0.0, ge=0)
    storage_per_qtl_inr: float = Field(default=0.0, ge=0)
    commission_pct: float = Field(default=0.0, ge=0, le=20)
    spoilage_pct: float = Field(default=0.0, ge=0, le=50)
    other_freight_costs_inr: float = Field(default=0.0, ge=0)
    source_modal_price: float = Field(default=0.0, ge=0)


class ArbitrageCalculateSchema(BaseModel):
    source_modal_price: float = Field(gt=0)
    destination_modal_price: float = Field(gt=0)
    freight_per_quintal: float = Field(ge=0)
    quantity_quintals: float = Field(default=50.0, gt=0)
    additional_cost_per_quintal: float = Field(default=0.0, ge=0)


@router.get("/transport/distance")
def lookup_road_distance(
    source_mandi_id: int,
    destination_mandi_id: int,
    use_osrm: bool = False,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    return TransportCostModel.resolve_distance_km(db, source_mandi_id, destination_mandi_id, use_osrm=use_osrm)


@router.post("/transport/calculate")
def calculate_transport(
    payload: TransportCalculateSchema,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf),
):
    """Server-side authoritative transportation cost calculation."""
    distance_km = payload.distance_km
    dist_source = "manual_input"
    if distance_km is None:
        if not (payload.source_mandi_id and payload.destination_mandi_id):
            raise HTTPException(status_code=422, detail="Provide distance_km or both source_mandi_id and destination_mandi_id.")
        dist_info = TransportCostModel.resolve_distance_km(
            db, payload.source_mandi_id, payload.destination_mandi_id, use_osrm=payload.use_osrm
        )
        if dist_info.get("distance_km") is None:
            raise HTTPException(status_code=404, detail="Road distance unavailable for this market pair; supply manual distance.")
        distance_km = float(dist_info["distance_km"])
        dist_source = str(dist_info.get("source"))

    rate_obj = (
        db.query(TransportRate).filter(TransportRate.vehicle_type == payload.vehicle_type).first()
        if payload.vehicle_type
        else db.query(TransportRate)
        .filter(TransportRate.capacity_quintals >= payload.quantity_quintals)
        .order_by(TransportRate.capacity_quintals.asc())
        .first()
        or db.query(TransportRate).order_by(TransportRate.capacity_quintals.desc()).first()
    )

    rate_per_km = payload.rate_per_km_inr if payload.rate_per_km_inr is not None else (rate_obj.rate_per_km_inr if rate_obj else 38.0)
    cap = payload.vehicle_capacity_quintals if payload.vehicle_capacity_quintals is not None else (rate_obj.capacity_quintals if rate_obj else 90.0)
    tolls = payload.tolls_inr if payload.tolls_inr is not None else round((distance_km / 100.0) * (rate_obj.toll_estimate_per_100km if rate_obj else 180.0), 2)

    res = TransportCostModel.calculate(
        TransportInput(
            quantity_quintals=payload.quantity_quintals,
            distance_km=distance_km,
            rate_per_km_inr=rate_per_km,
            vehicle_capacity_quintals=cap,
            round_trip=payload.round_trip,
            tolls_inr=tolls,
            loading_per_qtl_inr=payload.loading_per_qtl_inr,
            unloading_per_qtl_inr=payload.unloading_per_qtl_inr,
            packaging_per_qtl_inr=payload.packaging_per_qtl_inr,
            storage_per_qtl_inr=payload.storage_per_qtl_inr,
            commission_pct=payload.commission_pct,
            spoilage_pct=payload.spoilage_pct,
            other_freight_costs_inr=payload.other_freight_costs_inr,
            source_modal_price=payload.source_modal_price,
        )
    )
    res["distance_source"] = dist_source
    return res


@router.post("/arbitrage/calculate")
def calculate_arbitrage(
    payload: ArbitrageCalculateSchema,
    _user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf),
):
    """Calculate academic net arbitrage margin and optional enhanced cost-adjusted margin."""
    calc = ArbitrageCalculator(opportunity_threshold_pct=get_settings().ARBITRAGE_THRESHOLD_PCT)
    return calc.calculate_single(
        source_modal_price=payload.source_modal_price,
        destination_modal_price=payload.destination_modal_price,
        freight_per_quintal=payload.freight_per_quintal,
        quantity_quintals=payload.quantity_quintals,
        additional_cost_per_quintal=payload.additional_cost_per_quintal,
    )


@router.get("/arbitrage/matrix")
def arbitrage_matrix(
    commodity: str = "Onion",
    quantity_quintals: float = Query(default=50.0, gt=0),
    vehicle_type: Optional[str] = None,
    state: Optional[str] = None,
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_trader_or_admin),
):
    """Compute NumPy pairwise inter-mandi profit matrix (Trader & Admin role)."""
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity, state=state or None)
    if df.empty:
        return {"markets": [], "net_advantage_matrix": [], "net_margin_pct_matrix": [], "freight_matrix": [], "opportunities": []}

    latest = df.sort_values("reporting_date", ascending=False).groupby("market_name", as_index=False).first()
    market_names = latest["market_name"].tolist()
    prices = latest["modal_price"].to_numpy(dtype=np.float64)

    mandis_by_name = {m.name: m for m in db.query(Mandi).all()}
    rate_obj = (
        db.query(TransportRate).filter(TransportRate.vehicle_type == vehicle_type).first()
        if vehicle_type
        else db.query(TransportRate).filter(TransportRate.capacity_quintals >= quantity_quintals).order_by(TransportRate.capacity_quintals.asc()).first()
    ) or db.query(TransportRate).order_by(TransportRate.capacity_quintals.desc()).first()

    n = len(market_names)
    freight_mat = np.full((n, n), np.nan, dtype=np.float64)
    for i, src_name in enumerate(market_names):
        for j, dst_name in enumerate(market_names):
            if i == j:
                continue
            src_m = mandis_by_name.get(src_name)
            dst_m = mandis_by_name.get(dst_name)
            if not (src_m and dst_m and rate_obj):
                continue
            dist = TransportCostModel.resolve_distance_km(db, src_m.id, dst_m.id)
            km = dist.get("distance_km")
            if km is None:
                continue
            tolls = round((km / 100.0) * rate_obj.toll_estimate_per_100km, 2)
            tr = TransportCostModel.calculate(
                TransportInput(
                    quantity_quintals=quantity_quintals,
                    distance_km=float(km),
                    rate_per_km_inr=rate_obj.rate_per_km_inr,
                    vehicle_capacity_quintals=rate_obj.capacity_quintals,
                    tolls_inr=tolls,
                )
            )
            freight_mat[i, j] = tr["freight_per_quintal_inr"]

    calc = ArbitrageCalculator(opportunity_threshold_pct=get_settings().ARBITRAGE_THRESHOLD_PCT)
    res = calc.compute_profit_matrix(market_names, prices, freight_mat, top_n=40)
    res["commodity"] = commodity
    res["vehicle_type"] = rate_obj.vehicle_type if rate_obj else "Standard"
    res["quantity_quintals"] = quantity_quintals
    return res


@router.get("/arbitrage/opportunities")
def arbitrage_opportunities(
    commodity: str = "Onion",
    quantity_quintals: float = Query(default=50.0, gt=0),
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Ranked inter-mandi arbitrage opportunities accessible to Farmers, Traders, and Admins."""
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity)
    if df.empty:
        return {"commodity": commodity, "opportunities": []}
    latest = df.sort_values("reporting_date", ascending=False).groupby("market_name", as_index=False).first()
    market_names = latest["market_name"].tolist()
    prices = latest["modal_price"].to_numpy(dtype=np.float64)

    mandis_by_name = {m.name: m for m in db.query(Mandi).all()}
    rate_obj = db.query(TransportRate).filter(TransportRate.capacity_quintals >= quantity_quintals).order_by(TransportRate.capacity_quintals.asc()).first() or db.query(TransportRate).first()
    n = len(market_names)
    freight_mat = np.full((n, n), np.nan, dtype=np.float64)
    for i, sname in enumerate(market_names):
        for j, dname in enumerate(market_names):
            if i == j or sname not in mandis_by_name or dname not in mandis_by_name or not rate_obj:
                continue
            dist = TransportCostModel.resolve_distance_km(db, mandis_by_name[sname].id, mandis_by_name[dname].id)
            km = dist.get("distance_km")
            if km is None:
                continue
            tr = TransportCostModel.calculate(
                TransportInput(
                    quantity_quintals=quantity_quintals,
                    distance_km=float(km),
                    rate_per_km_inr=rate_obj.rate_per_km_inr,
                    vehicle_capacity_quintals=rate_obj.capacity_quintals,
                )
            )
            freight_mat[i, j] = tr["freight_per_quintal_inr"]

    calc = ArbitrageCalculator(opportunity_threshold_pct=get_settings().ARBITRAGE_THRESHOLD_PCT)
    res = calc.compute_profit_matrix(market_names, prices, freight_mat, top_n=20)
    return {"commodity": commodity, "summary": res["summary"], "opportunities": res["opportunities"]}


@router.get("/volatility")
def volatility_endpoint(
    commodity: str = "Onion",
    market: Optional[str] = None,
    window: int = Query(default=7, ge=3, le=90),
    mode: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    """Rolling price volatility analysis and risk comparison across mandis."""
    dm = _data_mode(mode)
    settings = get_settings()
    analyzer = VolatilityAnalyzer(settings.VOLATILITY_LOW_PCT, settings.VOLATILITY_HIGH_PCT)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity)
    if df.empty:
        return {"available": False, "reason": f"No records for {commodity}."}

    # Per-market risk comparison
    market_comparison = []
    for mname, grp in df.groupby("market_name"):
        res = analyzer.analyze_series(grp, window=window)
        if res.get("available"):
            market_comparison.append(
                {
                    "market_name": mname,
                    "latest_volatility_pct": res["latest_volatility_pct"],
                    "average_volatility_pct": res["average_volatility_pct"],
                    "risk_category": res["risk_category"],
                    "observations": res["observations"],
                }
            )
    market_comparison.sort(key=lambda x: x["latest_volatility_pct"], reverse=True)

    target_market = market or (market_comparison[0]["market_name"] if market_comparison else None)
    focus_df = df[df["market_name"] == target_market] if target_market else df
    detail = analyzer.analyze_series(focus_df, window=window)
    detail["commodity"] = commodity
    detail["market"] = target_market
    detail["market_comparison"] = market_comparison
    return detail


@router.get("/arrivals")
def arrivals_endpoint(
    commodity: str = "Onion",
    market: Optional[str] = None,
    mode: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    """Historical arrival quantities and anomalies."""
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity, market_name=market or None)
    if df.empty:
        return {"available": False, "series": []}
    df["reporting_date"] = pd.to_datetime(df["reporting_date"]).dt.date
    grouped = (
        df.groupby("reporting_date", as_index=False)
        .agg(arrival_quantity=("arrival_quantity", "sum"), modal_price=("modal_price", "mean"))
        .sort_values("reporting_date")
    )
    return {
        "available": True,
        "commodity": commodity,
        "market": market or "All Markets",
        "series": [
            {
                "date": str(r["reporting_date"]),
                "arrival_quantity": round(float(r["arrival_quantity"]), 1),
                "modal_price": round(float(r["modal_price"]), 2),
            }
            for _, r in grouped.iterrows()
        ],
    }


@router.get("/elasticity")
def elasticity_endpoint(
    commodity: str = "Onion",
    market: Optional[str] = None,
    mode: Optional[str] = None,
    _user: User = Depends(require_trader_or_admin),
):
    """Arrival-price elasticity (Cov/Var regression slope) for Trader & Admin roles."""
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity, market_name=market or None)
    res = ElasticityAnalyzer().analyze(df)
    res["commodity"] = commodity
    res["market"] = market or "All Reporting Mandis"
    return res


@router.get("/seasonality")
def seasonality_endpoint(
    commodity: str = "Onion",
    mode: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity)
    res = SeasonalAnalyzer.analyze(df)
    res["commodity"] = commodity
    return res


@router.get("/anomalies")
def anomalies_endpoint(
    commodity: str = "Onion",
    market: Optional[str] = None,
    mode: Optional[str] = None,
    _user: User = Depends(get_current_user),
):
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity, market_name=market or None)
    res = AnomalyDetector.detect(df)
    res["commodity"] = commodity
    return res


@router.get("/recommendations")
def recommendations_endpoint(
    commodity: str = "Onion",
    source_market: str = "Lasalgaon APMC",
    quantity_quintals: float = Query(default=50.0, gt=0),
    vehicle_type: Optional[str] = None,
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity)
    engine = RecommendationEngine(get_settings().ARBITRAGE_THRESHOLD_PCT)
    return engine.recommend_destinations(
        db=db,
        df=df,
        commodity_name=commodity,
        source_market_name=source_market,
        quantity_quintals=quantity_quintals,
        vehicle_type=vehicle_type,
    )


@router.get("/forecast")
def forecast_endpoint(
    commodity: str = "Onion",
    market: str = "Lasalgaon APMC",
    model: str = "random_forest",
    horizon: int = Query(default=7, ge=1, le=14),
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    dm = _data_mode(mode)
    df = MandiHistoryStore().query_prices(data_mode=dm, commodity_name=commodity, market_name=market)
    return ForecastEngine().forecast(
        db=db,
        df=df,
        commodity_name=commodity,
        market_name=market,
        model_name=model,
        horizon_days=horizon,
    )


@router.get("/forecast/models")
def list_forecast_models(_user: User = Depends(get_current_user)):
    return {"models": ForecastEngine.list_supported_models()}


@router.get("/forecast/metrics")
def forecast_metrics_endpoint(
    commodity: Optional[str] = None,
    market: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    from app.models.operations import ForecastMetricRecord

    q = db.query(ForecastMetricRecord)
    if commodity:
        q = q.filter(ForecastMetricRecord.commodity_name == commodity)
    if market:
        q = q.filter(ForecastMetricRecord.market_name == market)
    rows = q.order_by(ForecastMetricRecord.recorded_at.desc()).limit(50).all()
    return {
        "items": [
            {
                "model_name": r.model_name,
                "commodity_name": r.commodity_name,
                "market_name": r.market_name,
                "horizon_days": r.horizon_days,
                "mae": r.mae,
                "rmse": r.rmse,
                "mape": r.mape,
                "directional_accuracy_pct": r.directional_accuracy_pct,
                "evaluated_points": r.evaluated_points,
                "recorded_at": r.recorded_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/evaluation")
def evaluation_endpoint(
    commodity: str = "Onion",
    run_benchmark: bool = False,
    save_snapshot: bool = False,
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Compute and return all six compulsory academic evaluation metrics plus history."""
    from app.models.operations import EvaluationHistory, ForecastMetricRecord

    dm = _data_mode(mode)
    res = EvaluationMetrics().compute_all(
        db=db,
        commodity_name=commodity,
        data_mode=dm,
        run_live_throughput_benchmark=run_benchmark,
        save_snapshot=save_snapshot,
    )
    hist_rows = (
        db.query(EvaluationHistory)
        .order_by(EvaluationHistory.created_at.desc())
        .limit(12)
        .all()
    )
    res["history"] = [
        {
            "run_label": h.run_label,
            "net_arbitrage_margin_pct": h.net_arbitrage_margin_pct,
            "rolling_volatility_7d_pct": h.rolling_volatility_7d_pct,
            "arrival_price_elasticity": h.arrival_price_elasticity,
            "standardization_rate_pct": h.standardization_rate_pct,
            "directional_accuracy_pct": h.directional_accuracy_pct,
            "write_throughput_rec_sec": h.write_throughput_rec_sec,
            "created_at": h.created_at.isoformat(),
        }
        for h in reversed(hist_rows)
    ]

    fc_rows = db.query(ForecastMetricRecord).all()
    by_model: dict[str, list[ForecastMetricRecord]] = {}
    for r in fc_rows:
        by_model.setdefault(r.model_name, []).append(r)
    res["model_comparison"] = [
        {
            "model_name": mname,
            "avg_mae": round(float(np.mean([x.mae for x in rows])), 2),
            "avg_rmse": round(float(np.mean([x.rmse for x in rows])), 2),
            "avg_directional_accuracy_pct": round(float(np.mean([x.directional_accuracy_pct for x in rows])), 2),
            "evaluations": len(rows),
        }
        for mname, rows in sorted(by_model.items())
    ]
    return res


class RegexPreviewSchema(BaseModel):
    commodity: str = "Ground-Nut"
    grade: str = "F.A.Q."
    price: str = "₹500 per 20 kg"
    quantity: str = "4.5 tonnes"
    reporting_date: str = "06/12/2026"


@router.post("/tools/standardize-preview")
def standardize_preview_tool(
    payload: RegexPreviewSchema,
    _user: User = Depends(get_current_user),
    _csrf: None = Depends(verify_csrf),
):
    """Live demonstration of AgriRegexCleaner and UnitConverter standardization rules."""
    from app.preprocessing.regex_cleaner import AgriRegexCleaner
    from app.preprocessing.unit_converter import UnitConverter

    cleaner = AgriRegexCleaner(alias_file=get_settings().sample_dir / "commodity_aliases.json")
    norm_comm, mapped = cleaner.normalize_commodity(payload.commodity)
    norm_grade = cleaner.normalize_grade(payload.grade)
    norm_date = cleaner.normalize_date(payload.reporting_date)
    amt, u_qty, u_tok = cleaner.extract_price_and_unit(payload.price)
    price_qtl, price_unit_ok = UnitConverter.price_to_per_quintal(amt, u_qty, u_tok)
    qty_val, qty_unit = cleaner.parse_quantity_and_unit(payload.quantity)
    qty_qtl, qty_unit_ok = UnitConverter.quantity_to_quintals(qty_val, qty_unit)

    return {
        "commodity_standardized": norm_comm,
        "commodity_mapped": mapped,
        "grade_standardized": norm_grade,
        "date_standardized": norm_date.isoformat() if norm_date else None,
        "extracted_price_amount": amt,
        "extracted_price_unit": f"{u_qty} {u_tok}",
        "price_per_quintal_inr": price_qtl,
        "price_unit_recognized": price_unit_ok,
        "quantity_quintals": qty_qtl,
        "quantity_unit_recognized": qty_unit_ok,
    }


@router.get("/reports/export")
def export_report(
    report_type: str = Query(default="mandi_prices"),
    fmt: str = Query(default="csv"),
    commodity: Optional[str] = None,
    state: Optional[str] = None,
    market: Optional[str] = None,
    mode: Optional[str] = None,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Generate and stream downloadable CSV, Excel (.xlsx), or branded PDF reports."""
    dm = _data_mode(mode)
    store = MandiHistoryStore()
    title = "Daily Mandi Prices Report"
    filters_desc = f"Mode={dm}, Commodity={commodity or 'All'}, State={state or 'All'}, Market={market or 'All'}"

    if report_type == "evaluation":
        ev = EvaluationMetrics(store=store).compute_all(db, commodity_name=commodity or "Onion", data_mode=dm)
        rows = []
        for k, v in ev["metrics"].items():
            rows.append({"metric_key": k, "title": v["title"], "formula": v["formula"], "details": str(v)})
        df_out = pd.DataFrame(rows)
        title = "Academic Evaluation Metrics Report"
    elif report_type == "volatility":
        raw_df = store.query_prices(data_mode=dm, commodity_name=commodity or "Onion")
        analyzer = VolatilityAnalyzer()
        rows = []
        for mname, grp in raw_df.groupby("market_name"):
            vres = analyzer.analyze_series(grp, window=7)
            if vres.get("available"):
                rows.append(
                    {
                        "commodity": commodity or "Onion",
                        "market_name": mname,
                        "latest_volatility_7d_pct": vres["latest_volatility_pct"],
                        "avg_volatility_7d_pct": vres["average_volatility_pct"],
                        "risk_level": vres["risk_category"]["level"],
                        "observations": vres["observations"],
                    }
                )
        df_out = pd.DataFrame(rows)
        title = "Seven-Day Rolling Volatility Report"
    elif report_type == "arbitrage":
        raw_df = store.query_prices(data_mode=dm, commodity_name=commodity or "Onion")
        latest = raw_df.sort_values("reporting_date", ascending=False).groupby("market_name", as_index=False).first()
        mkts = latest["market_name"].tolist()
        prices = latest["modal_price"].to_numpy(dtype=np.float64)
        mandis_by_name = {m.name: m for m in db.query(Mandi).all()}
        rate_obj = db.query(TransportRate).order_by(TransportRate.capacity_quintals.asc()).offset(1).first() or db.query(TransportRate).first()
        fmat = np.full((len(mkts), len(mkts)), np.nan, dtype=np.float64)
        for i, sn in enumerate(mkts):
            for j, dn in enumerate(mkts):
                if i != j and sn in mandis_by_name and dn in mandis_by_name and rate_obj:
                    d_info = TransportCostModel.resolve_distance_km(db, mandis_by_name[sn].id, mandis_by_name[dn].id)
                    if d_info.get("distance_km") is not None:
                        tr = TransportCostModel.calculate(TransportInput(quantity_quintals=50.0, distance_km=float(d_info["distance_km"]), rate_per_km_inr=rate_obj.rate_per_km_inr, vehicle_capacity_quintals=rate_obj.capacity_quintals))
                        fmat[i, j] = tr["freight_per_quintal_inr"]
        mat_res = ArbitrageCalculator(get_settings().ARBITRAGE_THRESHOLD_PCT).compute_profit_matrix(mkts, prices, fmat, top_n=60)
        df_out = pd.DataFrame(
            [
                {
                    "source_mandi": o["source_mandi"],
                    "destination_mandi": o["destination_mandi"],
                    "source_price": o["source_price"],
                    "destination_price": o["destination_price"],
                    "freight_per_qtl": o["freight_per_quintal"],
                    "net_advantage_qtl": o["net_advantage_per_quintal"],
                    "net_margin_pct": o["net_margin_pct"],
                    "classification": o["classification"]["label"],
                }
                for o in mat_res["opportunities"]
            ]
        )
        title = f"Inter-Mandi Arbitrage Opportunities ({commodity or 'Onion'})"
    elif report_type == "arrivals":
        raw_df = store.query_prices(data_mode=dm, commodity_name=commodity or "Onion", market_name=market or None)
        el = ElasticityAnalyzer().analyze(raw_df)
        df_out = pd.DataFrame(el.get("points", []))
        title = f"Arrival-Price Relationship ({commodity or 'Onion'})"
    elif report_type == "forecasting":
        from app.models.operations import ForecastMetricRecord

        fc_rows = db.query(ForecastMetricRecord).order_by(ForecastMetricRecord.recorded_at.desc()).limit(100).all()
        df_out = pd.DataFrame(
            [
                {
                    "model_name": r.model_name,
                    "commodity_name": r.commodity_name,
                    "market_name": r.market_name,
                    "mae": r.mae,
                    "rmse": r.rmse,
                    "mape": r.mape,
                    "directional_accuracy_pct": r.directional_accuracy_pct,
                    "evaluated_points": r.evaluated_points,
                }
                for r in fc_rows
            ]
        )
        title = "Walk-Forward Price Forecasting Evaluation"
    elif report_type == "transportation":
        rates = db.query(TransportRate).all()
        df_out = pd.DataFrame(
            [
                {
                    "vehicle_type": r.vehicle_type,
                    "capacity_quintals": r.capacity_quintals,
                    "rate_per_km_inr": r.rate_per_km_inr,
                    "loading_per_qtl": r.loading_charge_per_quintal,
                    "unloading_per_qtl": r.unloading_charge_per_quintal,
                    "toll_per_100km": r.toll_estimate_per_100km,
                    "illustrative": r.is_illustrative,
                }
                for r in rates
            ]
        )
        title = "Illustrative Transportation Cost Assumptions"
    elif report_type in ("data_quality", "collection_history"):
        from app.models.operations import IngestionBatch, RejectedRecord

        if report_type == "data_quality":
            rejs = db.query(RejectedRecord).order_by(RejectedRecord.created_at.desc()).limit(200).all()
            df_out = pd.DataFrame(
                [
                    {
                        "batch_id": r.batch_id,
                        "source_name": r.source_name,
                        "rejection_reason": r.rejection_reason,
                        "resolved": r.resolved,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in rejs
                ]
            )
            title = "Data Quality & Quarantined Records"
        else:
            batches = db.query(IngestionBatch).order_by(IngestionBatch.created_at.desc()).limit(100).all()
            df_out = pd.DataFrame(
                [
                    {
                        "batch_id": b.batch_id,
                        "source_name": b.source_name,
                        "data_mode": b.data_mode,
                        "raw_count": b.raw_count,
                        "valid_count": b.valid_count,
                        "duplicate_count": b.duplicate_count,
                        "rejected_count": b.rejected_count,
                        "throughput_rec_per_sec": b.throughput_rec_per_sec,
                        "created_at": b.created_at.isoformat(),
                    }
                    for b in batches
                ]
            )
            title = "Data Collection & Ingestion History"
    elif report_type == "market_comparison":
        from app.analytics.market_comparison import MarketComparator

        raw_df = store.query_prices(data_mode=dm, commodity_name=commodity or "Onion")
        top_mkts = raw_df["market_name"].value_counts().head(6).index.tolist() if not raw_df.empty else []
        cmp_res = MarketComparator.compare(
            db=db,
            df=raw_df,
            commodity_name=commodity or "Onion",
            market_names=top_mkts,
        )
        df_out = pd.DataFrame(cmp_res.get("markets", []))
        title = f"Multi-Market Comparison ({commodity or 'Onion'})"
    else:
        df_out = store.query_prices(
            data_mode=dm,
            commodity_name=commodity or None,
            state=state or None,
            market_name=market or None,
            limit=2000,
        )
        if not df_out.empty:
            df_out = df_out[
                [
                    "reporting_date",
                    "commodity_name",
                    "state",
                    "district",
                    "market_name",
                    "variety",
                    "grade",
                    "min_price",
                    "modal_price",
                    "max_price",
                    "arrival_quantity",
                    "source_name",
                ]
            ]

    fmt_lower = fmt.lower()
    if fmt_lower == "csv":
        data = ReportGenerator.to_csv_bytes(df_out)
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="agrimandi_{report_type}.csv"'},
        )
    if fmt_lower in ("xlsx", "excel"):
        data = ReportGenerator.to_excel_bytes(df_out, title=title)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="agrimandi_{report_type}.xlsx"'},
        )
    if fmt_lower == "pdf":
        data = ReportGenerator.to_pdf_bytes(df_out, title=title, filters_summary=filters_desc)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="agrimandi_{report_type}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported report format. Use csv, xlsx, or pdf.")
