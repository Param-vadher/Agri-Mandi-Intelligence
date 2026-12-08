"""Transparent scenario-based market recommendation engine."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.analytics.arbitrage_calculator import ArbitrageCalculator
from app.analytics.transport_cost import TransportCostModel, TransportInput
from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.models.market import Mandi, TransportRate


class RecommendationEngine:
    """Rank destination markets transparently using net price, freight, volatility, distance, and freshness."""

    def __init__(self, arbitrage_threshold_pct: float = 12.0) -> None:
        self.arb = ArbitrageCalculator(opportunity_threshold_pct=arbitrage_threshold_pct)
        self.vol = VolatilityAnalyzer()

    def recommend_destinations(
        self,
        db: Session,
        df: pd.DataFrame,
        commodity_name: str,
        source_market_name: str,
        quantity_quintals: float = 50.0,
        vehicle_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Score and rank eligible destination mandis with full formula & weight transparency."""
        sub = df[df["commodity_name"] == commodity_name].copy()
        if sub.empty:
            return {"available": False, "reason": f"No records for {commodity_name}.", "recommendations": []}

        sub["reporting_date"] = pd.to_datetime(sub["reporting_date"]).dt.date
        latest_global = sub["reporting_date"].max()

        # Latest record per market
        latest_per_market = (
            sub.sort_values("reporting_date", ascending=False)
            .groupby("market_name", as_index=False)
            .first()
        )
        src_row = latest_per_market[latest_per_market["market_name"] == source_market_name]
        if src_row.empty:
            return {
                "available": False,
                "reason": f"Source mandi '{source_market_name}' has no reported records for {commodity_name}.",
                "recommendations": [],
            }

        src_price = float(src_row.iloc[0]["modal_price"])
        src_grade = str(src_row.iloc[0]["grade"])
        src_variety = str(src_row.iloc[0]["variety"])

        rate_obj = (
            db.query(TransportRate).filter(TransportRate.vehicle_type == vehicle_type).first()
            if vehicle_type
            else db.query(TransportRate).filter(TransportRate.capacity_quintals >= quantity_quintals).order_by(TransportRate.capacity_quintals.asc()).first()
        )
        if not rate_obj:
            rate_obj = db.query(TransportRate).order_by(TransportRate.capacity_quintals.desc()).first()

        mandis_by_name = {m.name: m for m in db.query(Mandi).all()}
        src_mandi = mandis_by_name.get(source_market_name)
        if not src_mandi or not rate_obj:
            return {"available": False, "reason": "Mandi metadata or transport rates unavailable.", "recommendations": []}

        candidates: List[Dict[str, Any]] = []
        for _, row in latest_per_market.iterrows():
            dst_name = str(row["market_name"])
            if dst_name == source_market_name:
                continue
            dst_mandi = mandis_by_name.get(dst_name)
            if not dst_mandi:
                continue

            dist_info = TransportCostModel.resolve_distance_km(db, src_mandi.id, dst_mandi.id, use_osrm=False)
            dist_km = dist_info.get("distance_km")
            if dist_km is None:
                continue

            tolls = round((dist_km / 100.0) * rate_obj.toll_estimate_per_100km, 2)
            tr = TransportCostModel.calculate(
                TransportInput(
                    quantity_quintals=quantity_quintals,
                    distance_km=dist_km,
                    rate_per_km_inr=rate_obj.rate_per_km_inr,
                    vehicle_capacity_quintals=rate_obj.capacity_quintals,
                    tolls_inr=tolls,
                    loading_per_qtl_inr=rate_obj.loading_charge_per_quintal,
                    unloading_per_qtl_inr=rate_obj.unloading_charge_per_quintal,
                    source_modal_price=src_price,
                )
            )
            dst_price = float(row["modal_price"])
            arb_res = self.arb.calculate_single(
                source_modal_price=src_price,
                destination_modal_price=dst_price,
                freight_per_quintal=tr["freight_per_quintal_inr"],
                quantity_quintals=quantity_quintals,
                additional_cost_per_quintal=tr["additional_cost_per_quintal_inr"],
            )

            mkt_hist = sub[sub["market_name"] == dst_name]
            vol_res = self.vol.analyze_series(mkt_hist, window=7)
            vol_pct = vol_res["latest_volatility_pct"] if vol_res["available"] else 10.0

            rep_d = row["reporting_date"]
            staleness_days = max(0, (latest_global - rep_d).days) if isinstance(rep_d, date) else 0
            freshness_score = max(0.0, 100.0 - staleness_days * 15.0)
            margin_score = max(0.0, min(100.0, (arb_res["net_margin_pct"] + 10.0) * 2.5))
            stability_score = max(0.0, 100.0 - vol_pct * 3.0)
            proximity_score = max(0.0, 100.0 - (dist_km / 20.0))

            # Transparent weighted composite score (50% Net Margin, 20% Stability, 15% Proximity, 15% Freshness)
            composite = round(
                0.50 * margin_score
                + 0.20 * stability_score
                + 0.15 * proximity_score
                + 0.15 * freshness_score,
                2,
            )

            candidates.append(
                {
                    "destination_mandi": dst_name,
                    "state": str(row["state"]),
                    "grade": str(row["grade"]),
                    "variety": str(row["variety"]),
                    "grade_compatible": str(row["grade"]) == src_grade,
                    "reporting_date": str(rep_d),
                    "staleness_days": staleness_days,
                    "distance_km": dist_km,
                    "distance_source": dist_info.get("source"),
                    "destination_modal_price": dst_price,
                    "freight_per_quintal": tr["freight_per_quintal_inr"],
                    "net_advantage_per_quintal": arb_res["net_advantage_per_quintal"],
                    "net_margin_pct": arb_res["net_margin_pct"],
                    "enhanced_margin_pct": arb_res["enhanced_estimate"]["net_margin_pct"],
                    "volatility_7d_pct": vol_res["latest_volatility_pct"],
                    "classification": arb_res["classification"],
                    "composite_score": composite,
                    "score_breakdown": {
                        "margin_component": round(margin_score, 1),
                        "stability_component": round(stability_score, 1),
                        "proximity_component": round(proximity_score, 1),
                        "freshness_component": round(freshness_score, 1),
                    },
                }
            )

        candidates.sort(key=lambda x: x["composite_score"], reverse=True)
        return {
            "available": True,
            "commodity_name": commodity_name,
            "source_mandi": source_market_name,
            "source_modal_price": src_price,
            "source_grade": src_grade,
            "source_variety": src_variety,
            "quantity_quintals": quantity_quintals,
            "vehicle_used": rate_obj.vehicle_type,
            "weights": {
                "net_margin": 0.50,
                "price_stability": 0.20,
                "route_proximity": 0.15,
                "data_freshness": 0.15,
            },
            "assumptions": (
                f"Vehicle: {rate_obj.vehicle_type} (₹{rate_obj.rate_per_km_inr}/km, "
                f"cap {rate_obj.capacity_quintals} qtl); distances from cached synthetic/OSRM estimates. "
                "Comparisons across different grades/varieties are flagged."
            ),
            "recommendations": candidates[:12],
        }
