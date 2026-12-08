"""Forecasting orchestrator: trains models on demand, caches artifacts, evaluates walk-forward metrics."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd
from sqlalchemy.orm import Session

from app.config import get_settings
from app.forecasting.arima_model import ARIMAModel
from app.forecasting.base_model import BaseForecastModel, prepare_time_series
from app.forecasting.linear_regression import LinearRegressionModel
from app.forecasting.model_evaluator import ModelEvaluator
from app.forecasting.moving_average import MovingAverageModel
from app.forecasting.naive_model import NaiveModel
from app.forecasting.random_forest import RandomForestModel
from app.models.operations import ForecastMetricRecord, ModelRegistry

MODEL_FACTORIES = {
    "naive": NaiveModel,
    "moving_average": MovingAverageModel,
    "linear_regression": LinearRegressionModel,
    "random_forest": RandomForestModel,
    "arima": ARIMAModel,
}


def _safe_slug(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text.lower()).strip("_")


class ForecastEngine:
    """Manage training, walk-forward validation, artifact persistence, and forecasting."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.settings.model_artifacts_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def list_supported_models() -> List[Dict[str, str]]:
        return [
            {"key": k, "display_name": cls().display_name}
            for k, cls in MODEL_FACTORIES.items()
        ]

    def _artifact_path(self, model_name: str, commodity: str, market: str) -> Path:
        key = f"{model_name}__{_safe_slug(commodity)}__{_safe_slug(market)}"
        return self.settings.model_artifacts_dir / f"{key}.joblib"

    def train_and_evaluate(
        self,
        db: Session,
        df: pd.DataFrame,
        commodity_name: str,
        market_name: str,
        model_names: Optional[List[str]] = None,
        horizon_days: int = 7,
    ) -> Dict[str, Any]:
        """Train selected models chronologically, evaluate walk-forward, and persist artifacts & DB rows."""
        sub = df[(df["commodity_name"] == commodity_name) & (df["market_name"] == market_name)].copy()
        ts = prepare_time_series(sub)
        if len(ts) < 25:
            return {
                "available": False,
                "reason": f"Insufficient history for {commodity_name} at {market_name} ({len(ts)} rows).",
                "models": [],
            }

        chosen = model_names or list(MODEL_FACTORIES.keys())
        metrics_out: List[Dict[str, Any]] = []
        now_utc = datetime.now(timezone.utc)

        for mkey in chosen:
            factory = MODEL_FACTORIES.get(mkey)
            if not factory:
                continue

            eval_res = ModelEvaluator.walk_forward_evaluate(factory, ts, test_points=24, horizon_step=1)
            model_inst: BaseForecastModel = factory().fit(ts)
            artifact_file = self._artifact_path(mkey, commodity_name, market_name)

            # Save sklearn/linear/naive/MA artifacts cleanly via joblib (ARIMA statsmodels object can be large, store metadata + refit)
            if mkey != "arima":
                joblib.dump(model_inst, artifact_file)
            else:
                joblib.dump({"model_name": "arima", "order": model_inst.order, "trained_at": now_utc.isoformat()}, artifact_file)

            model_key = f"{mkey}:{commodity_name}:{market_name}"
            reg = db.query(ModelRegistry).filter(ModelRegistry.model_key == model_key).first()
            if reg:
                reg.artifact_path = str(artifact_file)
                reg.training_rows = len(ts)
                reg.trained_at = now_utc
                reg.horizon_days = horizon_days
            else:
                db.add(
                    ModelRegistry(
                        model_key=model_key,
                        model_name=mkey,
                        commodity_name=commodity_name,
                        market_name=market_name,
                        horizon_days=horizon_days,
                        artifact_path=str(artifact_file),
                        training_rows=len(ts),
                        is_active=True,
                        trained_at=now_utc,
                    )
                )

            if eval_res.get("available"):
                db.add(
                    ForecastMetricRecord(
                        model_key=model_key,
                        model_name=mkey,
                        commodity_name=commodity_name,
                        market_name=market_name,
                        horizon_days=1,
                        mae=eval_res["mae"],
                        rmse=eval_res["rmse"],
                        mape=eval_res["mape"],
                        directional_accuracy_pct=eval_res["directional_accuracy_pct"],
                        evaluated_points=eval_res["evaluated_points"],
                        recorded_at=now_utc,
                    )
                )
                metrics_out.append(eval_res)
            else:
                metrics_out.append(
                    {
                        "available": False,
                        "model_name": mkey,
                        "display_name": factory().display_name,
                        "reason": eval_res.get("reason", "Evaluation unavailable"),
                    }
                )

        db.commit()
        return {
            "available": True,
            "commodity_name": commodity_name,
            "market_name": market_name,
            "training_rows": len(ts),
            "trained_at": now_utc.isoformat(),
            "metrics": metrics_out,
        }

    def forecast(
        self,
        db: Session,
        df: pd.DataFrame,
        commodity_name: str,
        market_name: str,
        model_name: str = "random_forest",
        horizon_days: int = 7,
    ) -> Dict[str, Any]:
        """Generate multi-horizon price forecasts using trained artifact or on-demand fit."""
        if model_name not in MODEL_FACTORIES:
            model_name = "random_forest"
        horizon_days = max(1, min(14, int(horizon_days)))

        sub = df[(df["commodity_name"] == commodity_name) & (df["market_name"] == market_name)].copy()
        ts = prepare_time_series(sub)
        if len(ts) < 10:
            return {
                "available": False,
                "reason": f"Insufficient historical records for {commodity_name} at {market_name}.",
            }

        artifact_file = self._artifact_path(model_name, commodity_name, market_name)
        model_key = f"{model_name}:{commodity_name}:{market_name}"
        reg = db.query(ModelRegistry).filter(ModelRegistry.model_key == model_key).first()

        if artifact_file.exists() and model_name != "arima":
            model_inst: BaseForecastModel = joblib.load(artifact_file)
            trained_at = reg.trained_at.isoformat() if reg else datetime.now(timezone.utc).isoformat()
        else:
            self.train_and_evaluate(db, df, commodity_name, market_name, model_names=[model_name], horizon_days=horizon_days)
            if artifact_file.exists() and model_name != "arima":
                model_inst = joblib.load(artifact_file)
            else:
                model_inst = MODEL_FACTORIES[model_name]().fit(ts)
            trained_at = datetime.now(timezone.utc).isoformat()

        predictions = model_inst.predict_next_n(ts, horizon_days=horizon_days)
        latest_actual = float(ts["modal_price"].iloc[-1])
        latest_date = ts["reporting_date"].iloc[-1].strftime("%Y-%m-%d")

        final_pred = float(predictions[-1]["predicted_price"]) if predictions else latest_actual
        if final_pred > latest_actual * 1.002:
            direction = "Upward"
        elif final_pred < latest_actual * 0.998:
            direction = "Downward"
        else:
            direction = "Stable"

        # Fetch recorded walk-forward metrics for comparison across all models
        latest_metrics = (
            db.query(ForecastMetricRecord)
            .filter(
                ForecastMetricRecord.commodity_name == commodity_name,
                ForecastMetricRecord.market_name == market_name,
            )
            .order_by(ForecastMetricRecord.recorded_at.desc())
            .limit(10)
            .all()
        )
        seen_models = set()
        perf_rows = []
        for m in latest_metrics:
            if m.model_name in seen_models:
                continue
            seen_models.add(m.model_name)
            perf_rows.append(
                {
                    "model_name": m.model_name,
                    "mae": m.mae,
                    "rmse": m.rmse,
                    "mape": m.mape,
                    "directional_accuracy_pct": m.directional_accuracy_pct,
                    "evaluated_points": m.evaluated_points,
                }
            )

        hist_tail = ts.tail(60)
        history = [
            {"date": d.strftime("%Y-%m-%d"), "modal_price": round(float(p), 2)}
            for d, p in zip(hist_tail["reporting_date"], hist_tail["modal_price"])
        ]

        return {
            "available": True,
            "commodity_name": commodity_name,
            "market_name": market_name,
            "model_name": model_name,
            "display_name": model_inst.display_name,
            "horizon_days": horizon_days,
            "latest_observed_date": latest_date,
            "latest_observed_price": round(latest_actual, 2),
            "predicted_direction": direction,
            "supports_intervals": model_inst.supports_intervals,
            "trained_at": trained_at,
            "history": history,
            "forecast": predictions,
            "model_comparison": perf_rows,
            "disclaimer": "Forecasts are statistical estimates derived from historical data and are not guaranteed market outcomes.",
        }
