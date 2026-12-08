"""Computation and reporting for the six mandatory academic evaluation metrics."""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
import uuid

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.analytics.arbitrage_calculator import ArbitrageCalculator
from app.analytics.elasticity_analyzer import ElasticityAnalyzer
from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.config import get_settings
from app.models.operations import EvaluationHistory, ForecastMetricRecord, IngestionBatch
from app.preprocessing.regex_cleaner import AgriRegexCleaner
from app.storage.mandi_history_store import MandiHistoryStore


class EvaluationMetrics:
    """Compute all six compulsory academic metrics from actual project datasets and benchmarks."""

    def __init__(self, store: Optional[MandiHistoryStore] = None) -> None:
        self.settings = get_settings()
        self.store = store or MandiHistoryStore()
        self.arb = ArbitrageCalculator(opportunity_threshold_pct=self.settings.ARBITRAGE_THRESHOLD_PCT)
        self.vol = VolatilityAnalyzer(
            low_threshold_pct=self.settings.VOLATILITY_LOW_PCT,
            high_threshold_pct=self.settings.VOLATILITY_HIGH_PCT,
        )
        self.elast = ElasticityAnalyzer()
        self.cleaner = AgriRegexCleaner()

    def measure_parquet_throughput_benchmark(self, sample_size: int = 1000) -> Dict[str, Any]:
        """Execute an actual timed incremental Parquet write to an isolated benchmark directory."""
        bench_dir = self.settings.data_dir / "backups" / "throughput_benchmark"
        bench_dir.mkdir(parents=True, exist_ok=True)
        bench_store = MandiHistoryStore(base_data_dir=bench_dir)

        # Clean previous benchmark files so repeat runs measure fresh incremental write
        for f in bench_store.demo_root.rglob("part-*.parquet"):
            f.unlink(missing_ok=True)

        rows = [
            {
                "reporting_date": "2026-12-01",
                "state": "Gujarat",
                "district": "Rajkot",
                "market_id": f"BM-{i % 10}",
                "market_name": f"Benchmark Mandi {i % 10}",
                "commodity_id": "BM-ONN",
                "commodity_name": "Onion",
                "variety": f"Var-{i}",
                "grade": "FAQ",
                "min_price": 1900.0,
                "max_price": 2300.0,
                "modal_price": 2100.0 + (i % 50),
                "arrival_quantity": 400.0 + i,
                "source_name": "Throughput Benchmark",
                "source_url": "",
            }
            for i in range(sample_size)
        ]
        res = bench_store.append_records(rows, batch_id=f"bench_{uuid.uuid4().hex[:8]}", data_mode="demo")
        return {
            "records_written": res["appended_count"],
            "write_elapsed_sec": res["write_elapsed_sec"],
            "throughput_rec_per_sec": res["throughput_rec_per_sec"],
        }

    def compute_all(
        self,
        db: Session,
        commodity_name: str = "Onion",
        data_mode: str = "demo",
        run_live_throughput_benchmark: bool = False,
        save_snapshot: bool = False,
    ) -> Dict[str, Any]:
        """Calculate all six evaluation metrics from real stored data and model metrics."""
        df = self.store.query_prices(data_mode=data_mode)
        summary = self.store.get_summary_stats(data_mode=data_mode)

        # 1. Net Arbitrage Margin (actual dataset median/top opportunity + deterministic test case)
        arb_case = self.arb.calculate_single(2000.0, 2700.0, 250.0, quantity_quintals=50.0)
        sub_c = df[df["commodity_name"] == commodity_name].copy() if not df.empty else pd.DataFrame()
        top_arb_margin = None
        positive_arb_count = 0
        above_12_count = 0
        if not sub_c.empty:
            latest_per_mkt = sub_c.sort_values("reporting_date", ascending=False).groupby("market_name", as_index=False).first()
            if len(latest_per_mkt) >= 2:
                mkts = latest_per_mkt["market_name"].tolist()
                prices = latest_per_mkt["modal_price"].to_numpy(dtype=np.float64)
                # Illustrative average ₹250/qtl corridor freight matrix when exact pairwise not requested
                n = len(mkts)
                freight = np.full((n, n), 250.0, dtype=np.float64)
                mat_res = self.arb.compute_profit_matrix(mkts, prices, freight, top_n=10)
                positive_arb_count = mat_res["summary"]["positive_pairs"]
                above_12_count = mat_res["summary"]["above_threshold_pairs"]
                if mat_res["opportunities"]:
                    top_arb_margin = mat_res["opportunities"][0]["net_margin_pct"]

        # 2. Seven-Day Rolling Volatility across markets for selected commodity
        vol_values: List[float] = []
        sample_vol_detail = None
        if not sub_c.empty:
            for mkt, grp in sub_c.groupby("market_name"):
                vres = self.vol.analyze_series(grp, window=7)
                if vres["available"] and vres["latest_volatility_pct"] is not None:
                    vol_values.append(vres["latest_volatility_pct"])
                    if sample_vol_detail is None:
                        sample_vol_detail = {"market_name": mkt, **vres}
        avg_vol_7d = round(float(np.mean(vol_values)), 2) if vol_values else None

        # 3. Arrival-Price Elasticity (Cov / Var slope)
        elast_res = self.elast.analyze(sub_c) if not sub_c.empty else {"available": False}
        elasticity_slope = elast_res.get("academic_elasticity_slope")

        # 4. Commodity Standardization Rate (evaluated against raw_mandi_prices.json + APMC fixture + alias coverage)
        raw_json_path = self.settings.sample_dir / "raw_mandi_prices.json"
        raw_names: List[str] = []
        if raw_json_path.exists():
            raw_items = json.loads(raw_json_path.read_text(encoding="utf-8"))
            raw_names.extend([str(item.get("commodity_name", "")) for item in raw_items])
        if not df.empty:
            raw_names.extend(df["commodity_name"].head(200).astype(str).tolist())
        std_rate_res = self.cleaner.compute_standardization_rate(raw_names)

        # 5. Forecast Directional Accuracy (actual evaluated walk-forward records in SQLite)
        fc_rows = db.query(ForecastMetricRecord).order_by(ForecastMetricRecord.recorded_at.desc()).limit(50).all()
        if fc_rows:
            dir_accs = [r.directional_accuracy_pct for r in fc_rows if r.directional_accuracy_pct is not None]
            avg_dir_acc = round(float(np.mean(dir_accs)), 2) if dir_accs else None
            best_fc = max(fc_rows, key=lambda r: r.directional_accuracy_pct)
            fc_summary = {
                "available": True,
                "average_directional_accuracy_pct": avg_dir_acc,
                "best_model": best_fc.model_name,
                "best_directional_accuracy_pct": best_fc.directional_accuracy_pct,
                "evaluated_series_count": len(fc_rows),
            }
        else:
            avg_dir_acc = None
            fc_summary = {
                "available": False,
                "average_directional_accuracy_pct": None,
                "reason": "No trained forecast evaluations found yet. Train models to record measured directional accuracy.",
            }

        # 6. Incremental Parquet Write Throughput (from ingestion_batches + optional live benchmark)
        latest_batch = (
            db.query(IngestionBatch)
            .filter(IngestionBatch.throughput_rec_per_sec > 0)
            .order_by(IngestionBatch.created_at.desc())
            .first()
        )
        bench_res = self.measure_parquet_throughput_benchmark(1000) if run_live_throughput_benchmark else None
        throughput_val = (
            bench_res["throughput_rec_per_sec"]
            if bench_res
            else (round(latest_batch.throughput_rec_per_sec, 2) if latest_batch else None)
        )

        result = {
            "dataset_mode": data_mode,
            "commodity_focus": commodity_name,
            "dataset_summary": summary,
            "metrics": {
                "net_arbitrage_margin": {
                    "title": "Net Arbitrage Margin (%)",
                    "formula": "((Destination Modal Price - Source Modal Price - Freight per Quintal) / Source Modal Price) * 100",
                    "measured_top_margin_pct": top_arb_margin,
                    "positive_pairs_count": positive_arb_count,
                    "above_12_pct_count": above_12_count,
                    "deterministic_example": {
                        "source_price": 2000.0,
                        "dest_price": 2700.0,
                        "freight": 250.0,
                        "net_advantage": arb_case["net_advantage_per_quintal"],
                        "net_margin_pct": arb_case["net_margin_pct"],
                    },
                },
                "rolling_volatility_7d": {
                    "title": "Seven-Day Rolling Volatility (%)",
                    "formula": "StdDev(7 daily log returns) * sqrt(7) * 100",
                    "average_volatility_pct": avg_vol_7d,
                    "markets_evaluated": len(vol_values),
                    "thresholds_note": "Project-defined: <5% Low, 5%-15% Moderate, >15% High.",
                },
                "arrival_price_elasticity": {
                    "title": "Arrival-Price Elasticity (Slope)",
                    "formula": "Covariance(Arrival Quantity, Modal Price) / Variance(Arrival Quantity)",
                    "elasticity_slope": elasticity_slope,
                    "correlation": elast_res.get("correlation"),
                    "log_log_elasticity": elast_res.get("log_log_elasticity"),
                    "observations": elast_res.get("observations", 0),
                },
                "commodity_standardization_rate": {
                    "title": "Commodity Standardization Rate (%)",
                    "formula": "(Successfully Mapped Raw Names / Total Raw Names Evaluated) * 100",
                    **std_rate_res,
                },
                "forecast_directional_accuracy": {
                    "title": "Forecast Directional Accuracy (%)",
                    "formula": "(Correct Direction Predictions / Total Evaluated Predictions) * 100",
                    **fc_summary,
                },
                "incremental_write_throughput": {
                    "title": "Incremental Parquet Write Throughput (rec/s)",
                    "formula": "Successfully Appended Records / Write Elapsed Seconds (perf_counter)",
                    "throughput_rec_per_sec": throughput_val,
                    "latest_batch_id": latest_batch.batch_id if latest_batch else None,
                    "latest_batch_records": latest_batch.valid_count if latest_batch else None,
                    "latest_batch_elapsed_sec": latest_batch.write_elapsed_sec if latest_batch else None,
                    "live_benchmark": bench_res,
                },
            },
        }

        if save_snapshot:
            db.add(
                EvaluationHistory(
                    run_label=f"{data_mode}:{commodity_name}",
                    net_arbitrage_margin_pct=top_arb_margin,
                    rolling_volatility_7d_pct=avg_vol_7d,
                    arrival_price_elasticity=elasticity_slope,
                    standardization_rate_pct=std_rate_res["standardization_rate_pct"],
                    directional_accuracy_pct=avg_dir_acc,
                    write_throughput_rec_sec=throughput_val,
                    details_json=json.dumps(result["metrics"], default=str),
                )
            )
            db.commit()

        return result
