"""Train baseline and ML forecasting models on representative demo pairs and record evaluation metrics."""

import json
from pathlib import Path
import sys

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.analytics.evaluation_metrics import EvaluationMetrics
from app.config import get_settings
from app.database import SessionLocal
from app.forecasting.forecast_engine import ForecastEngine
from app.storage.mandi_history_store import MandiHistoryStore


def main() -> None:
    settings = get_settings()
    store = MandiHistoryStore()
    engine = ForecastEngine()
    df = store.query_prices(data_mode="demo")
    if df.empty:
        print("No demo records found. Run scripts/seed_demo_data.py first.")
        return

    pairs = [
        ("Onion", "Lasalgaon APMC"),
        ("Onion", "Rajkot APMC"),
        ("Potato", "Agra APMC"),
        ("Tomato", "Pune APMC"),
        ("Wheat", "Indore APMC"),
        ("Cumin", "Unjha APMC"),
        ("Groundnut", "Rajkot APMC"),
        ("Soybean", "Indore APMC"),
    ]

    db = SessionLocal()
    try:
        all_forecast_rows = []
        all_metric_rows = []
        for comm, mkt in pairs:
            train_res = engine.train_and_evaluate(db, df, comm, mkt, horizon_days=7)
            if train_res.get("available"):
                for m in train_res["metrics"]:
                    if m.get("available"):
                        all_metric_rows.append(
                            {
                                "commodity_name": comm,
                                "market_name": mkt,
                                **m,
                            }
                        )
                fc_res = engine.forecast(db, df, comm, mkt, model_name="random_forest", horizon_days=7)
                if fc_res.get("available"):
                    for step_row in fc_res["forecast"]:
                        all_forecast_rows.append(
                            {
                                "commodity_name": comm,
                                "market_name": mkt,
                                "model_name": fc_res["model_name"],
                                "latest_observed_date": fc_res["latest_observed_date"],
                                "latest_observed_price": fc_res["latest_observed_price"],
                                "predicted_direction": fc_res["predicted_direction"],
                                **step_row,
                            }
                        )

        pd.DataFrame(all_forecast_rows).to_csv(settings.sample_dir / "forecast_results.csv", index=False)
        (settings.sample_dir / "forecast_metrics.json").write_text(
            json.dumps({"walk_forward_metrics": all_metric_rows}, indent=2),
            encoding="utf-8",
        )

        ev = EvaluationMetrics(store=store)
        eval_res = ev.compute_all(
            db, commodity_name="Onion", data_mode="demo", run_live_throughput_benchmark=True, save_snapshot=True
        )
        (settings.sample_dir / "evaluation_metrics.json").write_text(
            json.dumps(eval_res, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"Trained models across {len(pairs)} pairs; recorded {len(all_metric_rows)} metric evaluations.")
        print("Exported forecast_results.csv, forecast_metrics.json, and evaluation_metrics.json.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
