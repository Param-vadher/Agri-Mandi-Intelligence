"""Seasonal monthly price and arrival analysis."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class SeasonalAnalyzer:
    """Analyze monthly seasonality patterns in commodity prices and arrivals."""

    @staticmethod
    def analyze(df: pd.DataFrame) -> Dict[str, Any]:
        if df.empty:
            return {"available": False, "monthly_summary": [], "heatmap": []}

        work = df.copy()
        work["dt"] = pd.to_datetime(work["reporting_date"])
        work["month_num"] = work["dt"].dt.month
        work["year_num"] = work["dt"].dt.year

        monthly = (
            work.groupby("month_num", as_index=False)
            .agg(
                avg_modal_price=("modal_price", "mean"),
                min_modal_price=("modal_price", "min"),
                max_modal_price=("modal_price", "max"),
                avg_arrival=("arrival_quantity", "mean"),
                observations=("modal_price", "count"),
            )
            .sort_values("month_num")
        )

        monthly_summary: List[Dict[str, Any]] = []
        for _, row in monthly.iterrows():
            m_idx = int(row["month_num"])
            monthly_summary.append(
                {
                    "month_num": m_idx,
                    "month_label": MONTH_LABELS[m_idx - 1],
                    "avg_modal_price": round(float(row["avg_modal_price"]), 2),
                    "min_modal_price": round(float(row["min_modal_price"]), 2),
                    "max_modal_price": round(float(row["max_modal_price"]), 2),
                    "avg_arrival_qtl": None if pd.isna(row["avg_arrival"]) else round(float(row["avg_arrival"]), 1),
                    "observations": int(row["observations"]),
                }
            )

        # Market x Month heatmap matrix (top 12 markets by observation count)
        top_markets = work["market_name"].value_counts().head(12).index.tolist()
        sub = work[work["market_name"].isin(top_markets)]
        pivot = sub.pivot_table(index="market_name", columns="month_num", values="modal_price", aggfunc="mean")
        heatmap_rows = []
        for mname in top_markets:
            if mname not in pivot.index:
                continue
            vals = [
                None if (m not in pivot.columns or pd.isna(pivot.loc[mname, m])) else round(float(pivot.loc[mname, m]), 2)
                for m in range(1, 13)
            ]
            heatmap_rows.append({"market_name": mname, "monthly_prices": vals})

        peak_month = max(monthly_summary, key=lambda x: x["avg_modal_price"])["month_label"] if monthly_summary else None
        trough_month = min(monthly_summary, key=lambda x: x["avg_modal_price"])["month_label"] if monthly_summary else None

        return {
            "available": True,
            "months": MONTH_LABELS,
            "monthly_summary": monthly_summary,
            "heatmap": heatmap_rows,
            "peak_price_month": peak_month,
            "lowest_price_month": trough_month,
            "yoy_available": work["year_num"].nunique() >= 2,
        }
