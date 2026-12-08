"""Arrival-price relationship analysis implementing academic covariance/variance slope."""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd


class ElasticityAnalyzer:
    """
    Compute Arrival-Price Elasticity via Cov(Arrival, Price) / Var(Arrival)
    (mathematically a linear regression slope) plus correlation and log-log elasticity.
    """

    def analyze(self, df: pd.DataFrame) -> Dict[str, Any]:
        if df.empty:
            return {
                "available": False,
                "reason": "No records available for arrival-price analysis.",
                "academic_elasticity_slope": None,
                "correlation": None,
                "log_log_elasticity": None,
                "points": [],
            }

        clean = df.dropna(subset=["arrival_quantity", "modal_price"]).copy()
        clean = clean[(clean["arrival_quantity"] > 0) & (clean["modal_price"] > 0)]

        if len(clean) < 5:
            return {
                "available": False,
                "reason": f"Requires at least 5 valid arrival-price observations (found {len(clean)}).",
                "academic_elasticity_slope": None,
                "correlation": None,
                "log_log_elasticity": None,
                "points": [],
            }

        q = clean["arrival_quantity"].to_numpy(dtype=np.float64)
        p = clean["modal_price"].to_numpy(dtype=np.float64)

        var_q = float(np.var(q, ddof=1))
        if var_q <= 1e-12:
            return {
                "available": False,
                "reason": "Arrival quantity has zero variance; slope is undefined.",
                "academic_elasticity_slope": None,
                "correlation": None,
                "log_log_elasticity": None,
                "points": [],
            }

        cov_qp = float(np.cov(q, p, ddof=1)[0, 1])
        slope = cov_qp / var_q
        intercept = float(np.mean(p) - slope * np.mean(q))
        corr = float(np.corrcoef(q, p)[0, 1])

        # Dimensionless log-log elasticity: Cov(ln Q, ln P) / Var(ln Q)
        log_q = np.log(q)
        log_p = np.log(p)
        var_lq = float(np.var(log_q, ddof=1))
        log_log_elast = float(np.cov(log_q, log_p, ddof=1)[0, 1] / var_lq) if var_lq > 1e-12 else None

        # Arrival anomaly detection (Z-score > 2.2)
        q_std = float(np.std(q, ddof=1))
        q_mean = float(np.mean(q))
        anomalies = []
        if q_std > 0:
            for _, row in clean.iterrows():
                z = (float(row["arrival_quantity"]) - q_mean) / q_std
                if abs(z) >= 2.2:
                    anomalies.append(
                        {
                            "date": str(row["reporting_date"]),
                            "arrival_quantity": round(float(row["arrival_quantity"]), 2),
                            "modal_price": round(float(row["modal_price"]), 2),
                            "z_score": round(z, 2),
                        }
                    )

        sorted_clean = clean.sort_values("reporting_date")
        points = [
            {
                "date": str(row["reporting_date"]),
                "arrival_quantity": round(float(row["arrival_quantity"]), 2),
                "modal_price": round(float(row["modal_price"]), 2),
                "fitted_price": round(intercept + slope * float(row["arrival_quantity"]), 2),
            }
            for _, row in sorted_clean.iterrows()
        ]

        return {
            "available": True,
            "observations": int(len(clean)),
            "covariance_qp": round(cov_qp, 4),
            "variance_q": round(var_q, 4),
            "academic_elasticity_slope": round(slope, 6),
            "regression_intercept": round(intercept, 2),
            "correlation": round(corr, 4),
            "log_log_elasticity": round(log_log_elast, 4) if log_log_elast is not None else None,
            "mean_arrival_qtl": round(q_mean, 2),
            "mean_modal_price": round(float(np.mean(p)), 2),
            "interpretation": (
                "Inverse supply-price relationship: higher arrivals tend to soften modal prices."
                if slope < 0
                else "Positive co-movement observed between arrivals and modal prices in this slice."
            ),
            "mathematical_note": "Academic formula Cov(Arrival, Price) / Var(Arrival) equals the OLS regression slope (INR/qtl per 1 qtl change in arrival). Dimensionless log-log elasticity is reported separately.",
            "anomalies": anomalies[-15:],
            "points": points,
        }
