"""Regularized Linear Regression forecaster with strictly causal lag/seasonal features."""

from __future__ import annotations

from datetime import timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.forecasting.base_model import BaseForecastModel, FEATURE_COLUMNS, build_causal_features, prepare_time_series


class LinearRegressionModel(BaseForecastModel):
    model_name = "linear_regression"
    display_name = "Linear Regression (L2 Causal Features)"
    supports_intervals = True

    def __init__(self, alpha: float = 2.0) -> None:
        self.pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("ridge", Ridge(alpha=alpha, random_state=42)),
            ]
        )
        self.residual_std: float = 0.0
        self.is_fitted: bool = False

    def fit(self, train_df: pd.DataFrame) -> "LinearRegressionModel":
        feat_df = build_causal_features(train_df).dropna(subset=FEATURE_COLUMNS + ["target_next"])
        if len(feat_df) < 15:
            self.is_fitted = False
            return self
        X = feat_df[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
        y = feat_df["target_next"].to_numpy(dtype=np.float64)
        self.pipeline.fit(X, y)
        preds = self.pipeline.predict(X)
        self.residual_std = float(np.std(y - preds, ddof=1)) if len(y) > 2 else 0.0
        self.is_fitted = True
        return self

    def predict_next_n(self, history_df: pd.DataFrame, horizon_days: int = 7) -> List[Dict[str, Optional[float]]]:
        ts = prepare_time_series(history_df)
        if ts.empty:
            return []
        if not self.is_fitted:
            last_p = float(ts["modal_price"].iloc[-1])
            last_d = ts["reporting_date"].iloc[-1]
            return [
                {
                    "step": s,
                    "date": (last_d + timedelta(days=s)).strftime("%Y-%m-%d"),
                    "predicted_price": round(last_p, 2),
                    "lower_bound": None,
                    "upper_bound": None,
                }
                for s in range(1, horizon_days + 1)
            ]

        work = ts.copy()
        last_arr = float(work["arrival_quantity"].dropna().iloc[-1]) if "arrival_quantity" in work.columns and not work["arrival_quantity"].dropna().empty else 0.0
        preds: List[Dict[str, Optional[float]]] = []

        for step in range(1, horizon_days + 1):
            feat_df = build_causal_features(work)
            row = feat_df.iloc[-1:]
            X = row[FEATURE_COLUMNS].ffill(axis=1).fillna(float(work["modal_price"].iloc[-1])).to_numpy(dtype=np.float64)
            pred = max(50.0, float(self.pipeline.predict(X)[0]))
            next_date = work["reporting_date"].iloc[-1] + timedelta(days=1)
            margin = 1.96 * self.residual_std * np.sqrt(step) if self.residual_std > 0 else 0.0
            preds.append(
                {
                    "step": step,
                    "date": next_date.strftime("%Y-%m-%d"),
                    "predicted_price": round(pred, 2),
                    "lower_bound": round(max(1.0, pred - margin), 2) if margin > 0 else None,
                    "upper_bound": round(pred + margin, 2) if margin > 0 else None,
                }
            )
            new_row = pd.DataFrame(
                [{"reporting_date": next_date, "modal_price": pred, "arrival_quantity": last_arr}]
            )
            work = pd.concat([work, new_row], ignore_index=True)
        return preds
