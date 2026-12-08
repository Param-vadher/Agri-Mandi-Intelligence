"""7-Day Moving Average baseline forecaster."""

from __future__ import annotations

from datetime import timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from app.forecasting.base_model import BaseForecastModel, prepare_time_series


class MovingAverageModel(BaseForecastModel):
    model_name = "moving_average"
    display_name = "Moving Average (7-Day)"
    supports_intervals = True

    def __init__(self, window: int = 7) -> None:
        self.window = window

    def fit(self, train_df: pd.DataFrame) -> "MovingAverageModel":
        return self

    def predict_next_n(self, history_df: pd.DataFrame, horizon_days: int = 7) -> List[Dict[str, Optional[float]]]:
        ts = prepare_time_series(history_df)
        if ts.empty:
            return []
        buf = ts["modal_price"].astype(float).tolist()
        recent_std = float(np.std(buf[-max(self.window, 7):], ddof=1)) if len(buf) >= 3 else 0.0
        last_date = ts["reporting_date"].iloc[-1]

        preds: List[Dict[str, Optional[float]]] = []
        for step in range(1, horizon_days + 1):
            w_vals = buf[-self.window :]
            pred = float(np.mean(w_vals))
            margin = 1.96 * recent_std * np.sqrt(step / self.window) if recent_std > 0 else 0.0
            preds.append(
                {
                    "step": step,
                    "date": (last_date + timedelta(days=step)).strftime("%Y-%m-%d"),
                    "predicted_price": round(pred, 2),
                    "lower_bound": round(max(1.0, pred - margin), 2) if margin > 0 else None,
                    "upper_bound": round(pred + margin, 2) if margin > 0 else None,
                }
            )
            buf.append(pred)
        return preds
