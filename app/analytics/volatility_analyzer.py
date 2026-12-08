"""Rolling price volatility analysis using daily logarithmic returns."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd


class VolatilityAnalyzer:
    """Compute multi-horizon rolling price volatility and spike detection."""

    def __init__(self, low_threshold_pct: float = 5.0, high_threshold_pct: float = 15.0) -> None:
        self.low_threshold_pct = float(low_threshold_pct)
        self.high_threshold_pct = float(high_threshold_pct)

    def classify_volatility(self, vol_pct: float) -> Dict[str, str]:
        """Classify volatility using project-defined thresholds (not official standards)."""
        if vol_pct < self.low_threshold_pct:
            return {"level": "Low", "badge": "success"}
        if vol_pct <= self.high_threshold_pct:
            return {"level": "Moderate", "badge": "warning"}
        return {"level": "High", "badge": "danger"}

    def analyze_series(self, df: pd.DataFrame, window: int = 7) -> Dict[str, Any]:
        """
        Compute daily log returns ln(P_t / P_{t-1}) and rolling window volatility:
        Volatility(W) = StdDev(W daily log returns) * sqrt(W) * 100.
        Handles missing reporting dates explicitly without fabricating prices.
        """
        if df.empty or len(df) < window + 1:
            return {
                "available": False,
                "reason": f"Requires at least {window + 1} reporting dates for {window}-day rolling volatility (found {len(df)}).",
                "window_days": window,
                "latest_volatility_pct": None,
                "average_volatility_pct": None,
                "risk_category": None,
                "series": [],
                "spikes": [],
                "return_histogram": [],
                "threshold_note": "Risk categories (<5% Low, 5%-15% Moderate, >15% High) are project-defined thresholds.",
            }

        work = df.copy()
        work["reporting_date"] = pd.to_datetime(work["reporting_date"])
        work = work.sort_values("reporting_date").drop_duplicates(subset=["reporting_date"], keep="last")
        work = work[work["modal_price"] > 0].reset_index(drop=True)

        if len(work) < window + 1:
            return {
                "available": False,
                "reason": f"Insufficient valid positive price observations ({len(work)}) for {window}-day volatility.",
                "window_days": window,
                "latest_volatility_pct": None,
                "average_volatility_pct": None,
                "risk_category": None,
                "series": [],
                "spikes": [],
                "return_histogram": [],
                "threshold_note": "Risk categories (<5% Low, 5%-15% Moderate, >15% High) are project-defined thresholds.",
            }

        work["date_gap_days"] = work["reporting_date"].diff().dt.days
        work["log_return"] = np.log(work["modal_price"] / work["modal_price"].shift(1))
        # Rolling standard deviation (ddof=1) scaled by sqrt(window) and *100 for percentage
        work["rolling_vol_pct"] = work["log_return"].rolling(window=window, min_periods=window).std(ddof=1) * np.sqrt(window) * 100.0

        valid_vols = work["rolling_vol_pct"].dropna()
        if valid_vols.empty:
            return {
                "available": False,
                "reason": "Not enough valid consecutive returns to compute rolling volatility.",
                "window_days": window,
                "latest_volatility_pct": None,
                "average_volatility_pct": None,
                "risk_category": None,
                "series": [],
                "spikes": [],
                "return_histogram": [],
                "threshold_note": "Risk categories (<5% Low, 5%-15% Moderate, >15% High) are project-defined thresholds.",
            }

        latest_vol = round(float(valid_vols.iloc[-1]), 2)
        avg_vol = round(float(valid_vols.mean()), 2)
        risk_cat = self.classify_volatility(latest_vol)

        # Spike detection via Z-score of log returns
        rets = work["log_return"].dropna()
        ret_std = float(rets.std(ddof=1)) if len(rets) > 1 else 0.0
        ret_mean = float(rets.mean()) if len(rets) > 0 else 0.0
        spikes: List[Dict[str, Any]] = []
        if ret_std > 0:
            for _, row in work.dropna(subset=["log_return"]).iterrows():
                z = (float(row["log_return"]) - ret_mean) / ret_std
                if abs(z) >= 2.5:
                    spikes.append(
                        {
                            "date": row["reporting_date"].strftime("%Y-%m-%d"),
                            "modal_price": round(float(row["modal_price"]), 2),
                            "log_return_pct": round(float(row["log_return"]) * 100.0, 2),
                            "z_score": round(z, 2),
                        }
                    )

        series = [
            {
                "date": row["reporting_date"].strftime("%Y-%m-%d"),
                "modal_price": round(float(row["modal_price"]), 2),
                "log_return_pct": None if pd.isna(row["log_return"]) else round(float(row["log_return"]) * 100.0, 3),
                "volatility_pct": None if pd.isna(row["rolling_vol_pct"]) else round(float(row["rolling_vol_pct"]), 2),
                "date_gap_days": None if pd.isna(row["date_gap_days"]) else int(row["date_gap_days"]),
            }
            for _, row in work.iterrows()
        ]

        return {
            "available": True,
            "window_days": window,
            "observations": int(len(work)),
            "missing_date_gaps": int((work["date_gap_days"] > 1).sum()),
            "latest_volatility_pct": latest_vol,
            "average_volatility_pct": avg_vol,
            "max_volatility_pct": round(float(valid_vols.max()), 2),
            "risk_category": risk_cat,
            "series": series,
            "spikes": spikes[-15:],
            "log_returns_pct": [round(float(r) * 100.0, 3) for r in rets.tolist()],
            "threshold_note": "Risk categories (<5% Low, 5%-15% Moderate, >15% High) are project-defined thresholds, not official standards.",
        }
