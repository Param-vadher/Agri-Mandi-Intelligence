"""Price and arrival anomaly detection (Z-score, IQR, rolling deviation) without auto-deletion."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd


class AnomalyDetector:
    """Flag unusual price/arrival observations for analyst review instead of deleting records."""

    @staticmethod
    def detect(df: pd.DataFrame, z_threshold: float = 2.5, rolling_window: int = 14) -> Dict[str, Any]:
        if df.empty or len(df) < 10:
            return {"available": False, "flagged_count": 0, "anomalies": [], "reason": "Insufficient rows (<10)."}

        work = df.copy()
        work["reporting_date"] = pd.to_datetime(work["reporting_date"])
        work = work.sort_values("reporting_date").reset_index(drop=True)

        prices = work["modal_price"].astype(float)
        mean_p = float(prices.mean())
        std_p = float(prices.std(ddof=1))
        q1 = float(prices.quantile(0.25))
        q3 = float(prices.quantile(0.75))
        iqr = q3 - q1
        iqr_low = q1 - 1.5 * iqr
        iqr_high = q3 + 1.5 * iqr

        roll_mean = prices.rolling(window=rolling_window, min_periods=5).mean()
        roll_std = prices.rolling(window=rolling_window, min_periods=5).std(ddof=1)

        flagged: List[Dict[str, Any]] = []
        for idx, row in work.iterrows():
            p = float(row["modal_price"])
            reasons: List[str] = []
            z_val = ((p - mean_p) / std_p) if std_p > 1e-9 else 0.0
            if abs(z_val) >= z_threshold:
                reasons.append(f"Z-score ({z_val:.2f})")
            if iqr > 0 and (p < iqr_low or p > iqr_high):
                reasons.append("IQR outlier")
            rm = roll_mean.iloc[idx]
            rs = roll_std.iloc[idx]
            if not pd.isna(rm) and not pd.isna(rs) and rs > 1e-9:
                rz = (p - float(rm)) / float(rs)
                if abs(rz) >= z_threshold:
                    reasons.append(f"Rolling {rolling_window}d deviation ({rz:.2f}σ)")

            if reasons:
                flagged.append(
                    {
                        "date": row["reporting_date"].strftime("%Y-%m-%d"),
                        "market_name": row.get("market_name", ""),
                        "commodity_name": row.get("commodity_name", ""),
                        "modal_price": round(p, 2),
                        "arrival_quantity": None if pd.isna(row.get("arrival_quantity")) else round(float(row["arrival_quantity"]), 2),
                        "z_score": round(z_val, 2),
                        "reasons": reasons,
                        "status": "flagged_for_review",
                    }
                )

        return {
            "available": True,
            "total_evaluated": int(len(work)),
            "flagged_count": len(flagged),
            "iqr_bounds": [round(iqr_low, 2), round(iqr_high, 2)],
            "anomalies": flagged[-40:][::-1],
        }
