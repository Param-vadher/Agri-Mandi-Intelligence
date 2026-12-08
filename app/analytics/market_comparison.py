"""Multi-market comparison analyzer highlighting compatibility and missing data explicitly."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.analytics.arbitrage_calculator import ArbitrageCalculator
from app.analytics.transport_cost import TransportCostModel, TransportInput
from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.models.market import Mandi, TransportRate


class MarketComparator:
    """Compare selected mandis for a commodity while flagging grade/variety/date mismatches."""

    @staticmethod
    def compare(
        db: Session,
        df: pd.DataFrame,
        commodity_name: str,
        market_names: List[str],
        reference_market: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        quantity_quintals: float = 50.0,
    ) -> Dict[str, Any]:
        sub = df[df["commodity_name"] == commodity_name].copy()
        if variety:
            sub = sub[sub["variety"] == variety]
        if grade:
            sub = sub[sub["grade"] == grade]

        if sub.empty:
            return {"available": False, "reason": "No matching records for selected filters.", "markets": [], "series": []}

        sub["reporting_date"] = pd.to_datetime(sub["reporting_date"]).dt.date
        latest_overall = sub["reporting_date"].max()

        mandis_map = {m.name: m for m in db.query(Mandi).all()}
        ref_name = reference_market or (market_names[0] if market_names else None)
        ref_mandi = mandis_map.get(ref_name) if ref_name else None
        rate_obj = db.query(TransportRate).order_by(TransportRate.capacity_quintals.asc()).offset(1).first() or db.query(TransportRate).first()

        vol_analyzer = VolatilityAnalyzer()
        arb_calc = ArbitrageCalculator()

        ref_latest = sub[sub["market_name"] == ref_name].sort_values("reporting_date", ascending=False) if ref_name else pd.DataFrame()
        ref_price = float(ref_latest.iloc[0]["modal_price"]) if not ref_latest.empty else None
        ref_grade = str(ref_latest.iloc[0]["grade"]) if not ref_latest.empty else None
        ref_variety = str(ref_latest.iloc[0]["variety"]) if not ref_latest.empty else None

        compared: List[Dict[str, Any]] = []
        warnings: List[str] = []
        series_out: List[Dict[str, Any]] = []

        for mname in market_names:
            mdf = sub[sub["market_name"] == mname].sort_values("reporting_date")
            if mdf.empty:
                warnings.append(f"'{mname}' has no records matching commodity/variety/grade filters.")
                continue

            latest = mdf.iloc[-1]
            prev = mdf.iloc[-2] if len(mdf) >= 2 else None
            daily_chg = round(float(latest["modal_price"]) - float(prev["modal_price"]), 2) if prev is not None else 0.0
            daily_chg_pct = round((daily_chg / float(prev["modal_price"])) * 100.0, 2) if prev is not None and float(prev["modal_price"]) > 0 else 0.0

            vol_res = vol_analyzer.analyze_series(mdf, window=7)
            staleness = (latest_overall - latest["reporting_date"]).days

            compatible = True
            compat_notes: List[str] = []
            if ref_grade and str(latest["grade"]) != ref_grade:
                compatible = False
                compat_notes.append(f"Grade differs ({latest['grade']} vs {ref_grade})")
            if ref_variety and str(latest["variety"]) != ref_variety:
                compatible = False
                compat_notes.append(f"Variety differs ({latest['variety']} vs {ref_variety})")
            if staleness > 3:
                compat_notes.append(f"Stale by {staleness} days")

            net_selling_price = None
            net_margin_pct = None
            distance_km = None
            if ref_mandi and mname != ref_name and mname in mandis_map and rate_obj and ref_price:
                dist = TransportCostModel.resolve_distance_km(db, ref_mandi.id, mandis_map[mname].id)
                distance_km = dist.get("distance_km")
                if distance_km is not None:
                    tr = TransportCostModel.calculate(
                        TransportInput(
                            quantity_quintals=quantity_quintals,
                            distance_km=distance_km,
                            rate_per_km_inr=rate_obj.rate_per_km_inr,
                            vehicle_capacity_quintals=rate_obj.capacity_quintals,
                        )
                    )
                    net_selling_price = round(float(latest["modal_price"]) - tr["freight_per_quintal_inr"], 2)
                    arb = arb_calc.calculate_single(ref_price, float(latest["modal_price"]), tr["freight_per_quintal_inr"], quantity_quintals)
                    net_margin_pct = arb["net_margin_pct"]

            compared.append(
                {
                    "market_name": mname,
                    "state": str(latest["state"]),
                    "variety": str(latest["variety"]),
                    "grade": str(latest["grade"]),
                    "reporting_date": str(latest["reporting_date"]),
                    "staleness_days": staleness,
                    "min_price": round(float(latest["min_price"]), 2),
                    "max_price": round(float(latest["max_price"]), 2),
                    "modal_price": round(float(latest["modal_price"]), 2),
                    "historical_avg_price": round(float(mdf["modal_price"].mean()), 2),
                    "daily_change": daily_chg,
                    "daily_change_pct": daily_chg_pct,
                    "arrival_quantity": None if pd.isna(latest["arrival_quantity"]) else round(float(latest["arrival_quantity"]), 1),
                    "volatility_7d_pct": vol_res["latest_volatility_pct"],
                    "distance_from_ref_km": distance_km,
                    "transport_adjusted_net_price": net_selling_price,
                    "net_margin_vs_ref_pct": net_margin_pct,
                    "compatible": compatible,
                    "compatibility_notes": compat_notes,
                }
            )

            tail_df = mdf.tail(90)
            series_out.append(
                {
                    "market_name": mname,
                    "dates": [str(d) for d in tail_df["reporting_date"].tolist()],
                    "modal_prices": [round(float(x), 2) for x in tail_df["modal_price"].tolist()],
                }
            )

        return {
            "available": len(compared) > 0,
            "commodity_name": commodity_name,
            "reference_market": ref_name,
            "latest_reporting_date": str(latest_overall),
            "warnings": warnings,
            "markets": compared,
            "series": series_out,
        }
