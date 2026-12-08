"""Append-only partitioned Apache Parquet historical storage for mandi price records."""

from __future__ import annotations

from datetime import date, datetime
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Sequence, Set

from filelock import FileLock
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from app.config import get_settings
from app.preprocessing.duplicate_handler import DuplicateHandler

MANDI_PARQUET_SCHEMA = pa.schema(
    [
        ("record_id", pa.string()),
        ("reporting_date", pa.date32()),
        ("state", pa.string()),
        ("district", pa.string()),
        ("market_id", pa.string()),
        ("market_name", pa.string()),
        ("commodity_id", pa.string()),
        ("commodity_name", pa.string()),
        ("variety", pa.string()),
        ("grade", pa.string()),
        ("min_price", pa.float64()),
        ("max_price", pa.float64()),
        ("modal_price", pa.float64()),
        ("price_unit", pa.string()),
        ("arrival_quantity", pa.float64()),
        ("arrival_unit", pa.string()),
        ("source_name", pa.string()),
        ("source_url", pa.string()),
        ("collected_at", pa.string()),
        ("ingestion_batch_id", pa.string()),
        ("validation_status", pa.string()),
        ("data_mode", pa.string()),
    ]
)


class MandiHistoryStore:
    """Append-only partitioned Parquet store with locking, dedup, and timed incremental writes."""

    def __init__(self, base_data_dir: Optional[Path] = None) -> None:
        settings = get_settings()
        self.base_data_dir = Path(base_data_dir) if base_data_dir else settings.data_dir
        self.demo_root = self.base_data_dir / "processed" / "demo" / "mandi_prices"
        self.real_root = self.base_data_dir / "processed" / "real" / "mandi_prices"
        self.demo_root.mkdir(parents=True, exist_ok=True)
        self.real_root.mkdir(parents=True, exist_ok=True)

    def _root_for_mode(self, data_mode: str) -> Path:
        return self.real_root if data_mode == "real" else self.demo_root

    def _lock_for_mode(self, data_mode: str) -> FileLock:
        root = self._root_for_mode(data_mode)
        return FileLock(str(root / ".ingest.lock"), timeout=30)

    def _existing_ids_for_partition(self, partition_dir: Path) -> Set[str]:
        if not partition_dir.exists():
            return set()
        ids: Set[str] = set()
        for pq_file in partition_dir.glob("part-*.parquet"):
            try:
                table = pq.read_table(pq_file, columns=["record_id"])
                ids.update(table.column("record_id").to_pylist())
            except Exception:
                continue
        return ids

    def append_records(
        self,
        records: List[Dict[str, Any]],
        batch_id: str,
        data_mode: str = "demo",
    ) -> Dict[str, Any]:
        """Append validated records into year/month Parquet partitions with timed throughput."""
        if not records:
            return {
                "appended_count": 0,
                "duplicate_count": 0,
                "write_elapsed_sec": 0.0,
                "throughput_rec_per_sec": 0.0,
                "partition_files": [],
            }

        root = self._root_for_mode(data_mode)
        lock = self._lock_for_mode(data_mode)

        normalized_rows: List[Dict[str, Any]] = []
        for rec in records:
            row = dict(rec)
            rep_d = row["reporting_date"]
            if isinstance(rep_d, str):
                rep_d = date.fromisoformat(rep_d)
            elif isinstance(rep_d, datetime):
                rep_d = rep_d.date()
            row["reporting_date"] = rep_d
            row["data_mode"] = data_mode
            row["ingestion_batch_id"] = batch_id
            row["validation_status"] = row.get("validation_status", "valid")
            row["price_unit"] = row.get("price_unit", "INR/Quintal")
            row["arrival_unit"] = row.get("arrival_unit", "Quintal")
            row["variety"] = row.get("variety") or "Other"
            row["grade"] = row.get("grade") or "FAQ"
            row["min_price"] = float(row.get("min_price") if row.get("min_price") is not None else row["modal_price"])
            row["max_price"] = float(row.get("max_price") if row.get("max_price") is not None else row["modal_price"])
            row["modal_price"] = float(row["modal_price"])
            arr = row.get("arrival_quantity")
            row["arrival_quantity"] = float(arr) if arr is not None else None
            row["collected_at"] = str(row.get("collected_at") or datetime.utcnow().isoformat())
            row["market_id"] = str(row.get("market_id") or "")
            row["commodity_id"] = str(row.get("commodity_id") or "")
            row["source_name"] = str(row.get("source_name") or "Unknown")
            row["source_url"] = str(row.get("source_url") or "")
            normalized_rows.append(row)

        with lock:
            # Group by (year, month) partition and check partition-level existing record IDs
            grouped: Dict[tuple[int, int], List[Dict[str, Any]]] = {}
            for row in normalized_rows:
                d = row["reporting_date"]
                grouped.setdefault((d.year, d.month), []).append(row)

            total_appended = 0
            total_dups = 0
            partition_files: List[str] = []

            t0 = time.perf_counter()
            for (yr, mo), part_rows in sorted(grouped.items()):
                part_dir = root / f"year={yr:04d}" / f"month={mo:02d}"
                part_dir.mkdir(parents=True, exist_ok=True)
                existing_ids = self._existing_ids_for_partition(part_dir)
                deduped, dups = DuplicateHandler.deduplicate_records(part_rows, existing_ids=existing_ids)
                total_dups += dups
                if not deduped:
                    continue

                df = pd.DataFrame(deduped)
                # Ensure column order matches schema
                col_names = [f.name for f in MANDI_PARQUET_SCHEMA]
                for c in col_names:
                    if c not in df.columns:
                        df[c] = None
                df = df[col_names]

                table = pa.Table.from_pandas(df, schema=MANDI_PARQUET_SCHEMA, preserve_index=False)
                final_path = part_dir / f"part-{batch_id}.parquet"
                tmp_path = part_dir / f".tmp-{batch_id}.parquet"
                pq.write_table(table, tmp_path, compression="snappy")
                os.replace(tmp_path, final_path)

                total_appended += len(deduped)
                partition_files.append(str(final_path))

            elapsed = max(time.perf_counter() - t0, 1e-6)
            throughput = round(total_appended / elapsed, 2) if total_appended > 0 else 0.0

        return {
            "appended_count": total_appended,
            "duplicate_count": total_dups,
            "write_elapsed_sec": round(elapsed, 6),
            "throughput_rec_per_sec": throughput,
            "partition_files": partition_files,
        }

    def query_prices(
        self,
        data_mode: str = "demo",
        commodity_name: Optional[str] = None,
        market_name: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        source_name: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        columns: Optional[Sequence[str]] = None,
        limit: Optional[int] = None,
    ) -> pd.DataFrame:
        """Read historical mandi prices with PyArrow partition/predicate pushdown."""
        root = self._root_for_mode(data_mode)
        parquet_files = list(root.rglob("part-*.parquet"))
        if not parquet_files:
            cols = list(columns) if columns else [f.name for f in MANDI_PARQUET_SCHEMA]
            return pd.DataFrame(columns=cols)

        dataset = ds.dataset(str(root), format="parquet", partitioning="hive")
        expr = None

        def _and(cur, cond):
            return cond if cur is None else (cur & cond)

        if commodity_name:
            expr = _and(expr, ds.field("commodity_name") == commodity_name)
        if market_name:
            expr = _and(expr, ds.field("market_name") == market_name)
        if state:
            expr = _and(expr, ds.field("state") == state)
        if district:
            expr = _and(expr, ds.field("district") == district)
        if variety:
            expr = _and(expr, ds.field("variety") == variety)
        if grade:
            expr = _and(expr, ds.field("grade") == grade)
        if source_name:
            expr = _and(expr, ds.field("source_name") == source_name)
        if start_date:
            expr = _and(expr, ds.field("reporting_date") >= start_date)
        if end_date:
            expr = _and(expr, ds.field("reporting_date") <= end_date)

        cols = list(columns) if columns else None
        table = dataset.to_table(columns=cols, filter=expr)
        df = table.to_pandas()
        if "reporting_date" in df.columns and not df.empty:
            df["reporting_date"] = pd.to_datetime(df["reporting_date"]).dt.date
        if limit and len(df) > limit:
            if "reporting_date" in df.columns:
                df = df.sort_values("reporting_date", ascending=False).head(limit)
            else:
                df = df.head(limit)
        return df.reset_index(drop=True)

    def get_summary_stats(self, data_mode: str = "demo") -> Dict[str, Any]:
        """Compute exact aggregate summary counts from stored Parquet dataset."""
        df = self.query_prices(
            data_mode=data_mode,
            columns=["reporting_date", "state", "market_name", "commodity_name", "modal_price"],
        )
        if df.empty:
            return {
                "total_records": 0,
                "total_commodities": 0,
                "total_mandis": 0,
                "total_states": 0,
                "latest_reporting_date": None,
                "earliest_reporting_date": None,
                "storage_bytes": self.get_storage_size_bytes(data_mode),
            }
        return {
            "total_records": int(len(df)),
            "total_commodities": int(df["commodity_name"].nunique()),
            "total_mandis": int(df["market_name"].nunique()),
            "total_states": int(df["state"].nunique()),
            "latest_reporting_date": str(max(df["reporting_date"])),
            "earliest_reporting_date": str(min(df["reporting_date"])),
            "storage_bytes": self.get_storage_size_bytes(data_mode),
        }

    def get_storage_size_bytes(self, data_mode: str = "demo") -> int:
        root = self._root_for_mode(data_mode)
        return sum(p.stat().st_size for p in root.rglob("*.parquet") if p.is_file())

    def export_consolidated_parquet(self, output_path: Path, data_mode: str = "demo") -> Path:
        """Export consolidated mandi_prices.parquet file for academic inspection."""
        df = self.query_prices(data_mode=data_mode)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pandas(df, schema=MANDI_PARQUET_SCHEMA, preserve_index=False)
        tmp = output_path.with_suffix(".tmp.parquet")
        pq.write_table(table, tmp, compression="snappy")
        os.replace(tmp, output_path)
        return output_path
