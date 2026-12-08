"""Measure incremental Parquet write throughput and query latency."""

from pathlib import Path
import sys
import time

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.analytics.evaluation_metrics import EvaluationMetrics
from app.storage.mandi_history_store import MandiHistoryStore


def main() -> None:
    ev = EvaluationMetrics()
    bench = ev.measure_parquet_throughput_benchmark(sample_size=2000)
    print("Incremental Parquet Write Benchmark (2,000 rows):", bench)

    store = MandiHistoryStore()
    t0 = time.perf_counter()
    df = store.query_prices(data_mode="demo", commodity_name="Onion")
    q_elapsed = time.perf_counter() - t0
    print(f"Partition-pruned Onion query returned {len(df)} rows in {q_elapsed:.4f}s")


if __name__ == "__main__":
    main()
