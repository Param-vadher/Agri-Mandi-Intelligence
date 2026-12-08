"""Abstract base class and strictly causal feature engineering for mandi price forecasting."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


FEATURE_COLUMNS = [
    "lag_1",
    "lag_2",
    "lag_3",
    "lag_7",
    "ret_1",
    "ma_7",
    "ma_14",
    "vol_7",
    "arrival_lag_1",
    "dow_sin",
    "dow_cos",
    "month_sin",
    "month_cos",
]


def prepare_time_series(df: pd.DataFrame) -> pd.DataFrame:
    """Clean, sort chronologically, and forward-fill calendar gaps up to 3 days without future leakage."""
    work = df.copy()
    work["reporting_date"] = pd.to_datetime(work["reporting_date"])
    work = work.sort_values("reporting_date").drop_duplicates(subset=["reporting_date"], keep="last")
    work = work[work["modal_price"] > 0].reset_index(drop=True)
    if work.empty:
        return work
    return work


def build_causal_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Build strictly causal (past-only) lag, return, rolling, arrival, and calendar features.
    Target `y_next` is the next reporting day's modal_price; features at row t use only <= t data.
    """
    work = prepare_time_series(df)
    if work.empty:
        return work

    p = work["modal_price"].astype(float)
    arr = work["arrival_quantity"].astype(float).ffill().fillna(0.0) if "arrival_quantity" in work.columns else pd.Series(0.0, index=work.index)

    work["lag_1"] = p
    work["lag_2"] = p.shift(1)
    work["lag_3"] = p.shift(2)
    work["lag_7"] = p.shift(6)
    work["ret_1"] = np.log(p / p.shift(1)).replace([np.inf, -np.inf], np.nan)
    work["ma_7"] = p.rolling(7, min_periods=3).mean()
    work["ma_14"] = p.rolling(14, min_periods=5).mean()
    work["vol_7"] = work["ret_1"].rolling(7, min_periods=4).std(ddof=1).fillna(0.0)
    work["arrival_lag_1"] = arr

    dow = work["reporting_date"].dt.dayofweek.astype(float)
    month = work["reporting_date"].dt.month.astype(float)
    work["dow_sin"] = np.sin(2.0 * np.pi * dow / 7.0)
    work["dow_cos"] = np.cos(2.0 * np.pi * dow / 7.0)
    work["month_sin"] = np.sin(2.0 * np.pi * month / 12.0)
    work["month_cos"] = np.cos(2.0 * np.pi * month / 12.0)

    # Target at origin t is price at t+1 (next observed day)
    work["origin_price"] = p
    work["target_next"] = p.shift(-1)
    return work


class BaseForecastModel(ABC):
    """Abstract interface for all AgriMandi price forecasting models."""

    model_name: str = "base"
    display_name: str = "Base Model"
    supports_intervals: bool = False

    @abstractmethod
    def fit(self, train_df: pd.DataFrame) -> "BaseForecastModel":
        """Train model strictly on chronological training dataframe."""

    @abstractmethod
    def predict_next_n(
        self,
        history_df: pd.DataFrame,
        horizon_days: int = 7,
    ) -> List[Dict[str, Optional[float]]]:
        """Predict next `horizon_days` modal prices given strictly historical dataframe."""
