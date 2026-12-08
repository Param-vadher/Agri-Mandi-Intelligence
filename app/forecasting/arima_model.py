"""Statsmodels ARIMA / ARI(2,1) forecaster when sufficient historical observations are available."""

from __future__ import annotations

from datetime import timedelta
from typing import Dict, List, Optional
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.ar_model import AutoReg

from app.forecasting.base_model import BaseForecastModel, prepare_time_series


def _get_statsmodels_arima():
    try:
        from statsmodels.tsa.arima.model import ARIMA  # type: ignore
        return ARIMA
    except (ImportError, OSError):
        return None


class ARIMAModel(BaseForecastModel):
    model_name = "arima"
    display_name = "ARIMA (2,1,1) / Statsmodels ARI"
    supports_intervals = True

    def __init__(self, order: tuple[int, int, int] = (2, 1, 1)) -> None:
        self.order = order
        self._fallback_price: Optional[float] = None
        self._use_autoreg_diff: bool = False

    def fit(self, train_df: pd.DataFrame) -> "ARIMAModel":
        ts = prepare_time_series(train_df)
        self._fallback_price = float(ts["modal_price"].iloc[-1]) if not ts.empty else None
        self._use_autoreg_diff = _get_statsmodels_arima() is None
        return self

    def predict_next_n(self, history_df: pd.DataFrame, horizon_days: int = 7) -> List[Dict[str, Optional[float]]]:
        ts = prepare_time_series(history_df)
        if ts.empty:
            return []
        last_date = ts["reporting_date"].iloc[-1]
        series = ts["modal_price"].astype(float).to_numpy()

        if len(ts) >= 40:
            arima_cls = _get_statsmodels_arima()
            if arima_cls is not None:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    try:
                        res = arima_cls(series, order=self.order).fit()
                        fc = res.get_forecast(steps=horizon_days)
                        mean_vals = fc.predicted_mean
                        conf = fc.conf_int(alpha=0.05)
                        preds: List[Dict[str, Optional[float]]] = []
                        for step in range(1, horizon_days + 1):
                            p = max(50.0, float(mean_vals[step - 1]))
                            low = max(1.0, float(conf[step - 1, 0]))
                            high = max(p, float(conf[step - 1, 1]))
                            preds.append(
                                {
                                    "step": step,
                                    "date": (last_date + timedelta(days=step)).strftime("%Y-%m-%d"),
                                    "predicted_price": round(p, 2),
                                    "lower_bound": round(low, 2),
                                    "upper_bound": round(high, 2),
                                }
                            )
                        return preds
                    except Exception:
                        pass

            # Pure-Statsmodels AutoReg on first differences: equivalent to ARIMA(p, 1, 0)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    diffs = np.diff(series)
                    p_order = max(1, self.order[0])
                    res = AutoReg(diffs, lags=p_order, old_names=False).fit()
                    diff_preds = res.predict(start=len(diffs), end=len(diffs) + horizon_days - 1)
                    resid_std = float(np.std(res.resid, ddof=1)) if len(res.resid) > 2 else 0.0
                    preds = []
                    cur_level = float(series[-1])
                    for step in range(1, horizon_days + 1):
                        cur_level = max(50.0, cur_level + float(diff_preds[step - 1]))
                        margin = 1.96 * resid_std * np.sqrt(step) if resid_std > 0 else 0.0
                        preds.append(
                            {
                                "step": step,
                                "date": (last_date + timedelta(days=step)).strftime("%Y-%m-%d"),
                                "predicted_price": round(cur_level, 2),
                                "lower_bound": round(max(1.0, cur_level - margin), 2) if margin > 0 else None,
                                "upper_bound": round(cur_level + margin, 2) if margin > 0 else None,
                            }
                        )
                    return preds
                except Exception:
                    pass

        last_p = float(series[-1])
        return [
            {
                "step": s,
                "date": (last_date + timedelta(days=s)).strftime("%Y-%m-%d"),
                "predicted_price": round(last_p, 2),
                "lower_bound": None,
                "upper_bound": None,
            }
            for s in range(1, horizon_days + 1)
        ]
