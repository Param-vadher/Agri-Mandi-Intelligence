"""Naive last-observed-price baseline model."""

from __future__ import annotations

from datetime import timedelta
from typing import Dict, List, Optional

import pandas as pd

from app.forecasting.base_model import BaseForecastModel, prepare_time_series


class NaiveModel(BaseForecastModel):
    model_name = "naive"
    display_name = "Naive Baseline (Last Observed)"
    supports_intervals = False

    def __init__(self) -> None:
        self._last_price: Optional[float] = None

    def fit(self, train_df: pd.DataFrame) -> "NaiveModel":
        ts = prepare_time_series(train_df)
        if not ts.empty:
            self._last_price = float(ts["modal_price"].iloc[-1])
        return self

    def predict_next_n(self, history_df: pd.DataFrame, horizon_days: int = 7) -> List[Dict[str, Optional[float]]]:
        ts = prepare_time_series(history_df)
        last_price = float(ts["modal_price"].iloc[-1]) if not ts.empty else (self._last_price or 0.0)
        last_date = ts["reporting_date"].iloc[-1] if not ts.empty else pd.Timestamp.today()

        preds: List[Dict[str, Optional[float]]] = []
        for step in range(1, horizon_days + 1):
            preds.append(
                {
                    "step": step,
                    "date": (last_date + timedelta(days=step)).strftime("%Y-%m-%d"),
                    "predicted_price": round(last_price, 2),
                    "lower_bound": None,
                    "upper_bound": None,
                }
            )
        return preds
