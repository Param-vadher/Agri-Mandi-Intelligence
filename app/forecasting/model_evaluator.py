"""Chronological walk-forward backtesting and directional accuracy evaluation."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from app.forecasting.base_model import BaseForecastModel, prepare_time_series


def _direction(delta: float, tol: float = 1e-6) -> int:
    if delta > tol:
        return 1
    if delta < -tol:
        return -1
    return 0


def compute_directional_accuracy(
    origin_prices: List[float],
    actual_prices: List[float],
    predicted_prices: List[float],
) -> Dict[str, Any]:
    """
    Compare actual vs predicted price movement direction relative to the SAME forecast-origin price.
    Unchanged prices (|delta| < 1e-6) receive direction 0 and match only if both are unchanged.
    """
    n = min(len(origin_prices), len(actual_prices), len(predicted_prices))
    if n == 0:
        return {"evaluated_points": 0, "correct_direction_count": 0, "directional_accuracy_pct": None}

    correct = 0
    for orig, act, pred in zip(origin_prices[:n], actual_prices[:n], predicted_prices[:n]):
        actual_dir = _direction(act - orig)
        pred_dir = _direction(pred - orig)
        if actual_dir == pred_dir:
            correct += 1

    return {
        "evaluated_points": n,
        "correct_direction_count": correct,
        "directional_accuracy_pct": round((correct / n) * 100.0, 2),
        "unchanged_handling": "Exact zero-change (|delta| < 1e-6) is classified as flat (0) and matches only if both actual and predicted are flat.",
    }


class ModelEvaluator:
    """Walk-forward evaluator ensuring zero future leakage during backtesting."""

    @staticmethod
    def walk_forward_evaluate(
        model_factory,
        df: pd.DataFrame,
        test_points: int = 24,
        horizon_step: int = 1,
    ) -> Dict[str, Any]:
        ts = prepare_time_series(df)
        if len(ts) < 40:
            return {"available": False, "reason": f"Requires >= 40 observations (found {len(ts)})."}

        eval_n = min(test_points, max(8, int(len(ts) * 0.20)))
        split_idx = len(ts) - eval_n - horizon_step
        if split_idx < 25:
            return {"available": False, "reason": "Insufficient training observations prior to test window."}

        # Initial fit on strictly pre-test chronological training slice
        model: BaseForecastModel = model_factory()
        model.fit(ts.iloc[:split_idx].copy())

        origins: List[float] = []
        actuals: List[float] = []
        preds: List[float] = []

        for idx in range(split_idx, len(ts) - horizon_step):
            history_slice = ts.iloc[: idx + 1].copy()
            # Refit periodically or predict directly using causal history slice
            if model.model_name in {"linear_regression", "random_forest"} and (idx - split_idx) % 10 == 0:
                model.fit(history_slice)

            fc = model.predict_next_n(history_slice, horizon_days=horizon_step)
            if not fc or len(fc) < horizon_step:
                continue
            pred_val = float(fc[horizon_step - 1]["predicted_price"])
            orig_val = float(ts["modal_price"].iloc[idx])
            act_val = float(ts["modal_price"].iloc[idx + horizon_step])

            origins.append(orig_val)
            actuals.append(act_val)
            preds.append(pred_val)

        if not actuals:
            return {"available": False, "reason": "No walk-forward test predictions generated."}

        act_arr = np.array(actuals, dtype=np.float64)
        pred_arr = np.array(preds, dtype=np.float64)
        errors = act_arr - pred_arr

        mae = round(float(np.mean(np.abs(errors))), 2)
        rmse = round(float(np.sqrt(np.mean(errors ** 2))), 2)
        nonzero = act_arr > 0
        mape = round(float(np.mean(np.abs(errors[nonzero] / act_arr[nonzero])) * 100.0), 2) if np.any(nonzero) else None
        dir_info = compute_directional_accuracy(origins, actuals, preds)

        return {
            "available": True,
            "model_name": model.model_name,
            "display_name": model.display_name,
            "horizon_days": horizon_step,
            "evaluated_points": len(actuals),
            "mae": mae,
            "rmse": rmse,
            "mape": mape,
            "directional_accuracy_pct": dir_info["directional_accuracy_pct"],
            "correct_direction_count": dir_info["correct_direction_count"],
        }
