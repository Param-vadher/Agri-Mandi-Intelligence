"""Import historical CSV or Excel dataset from local disk into partitioned Parquet store."""

import argparse
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.crawlers.csv_importer import CSVImporter
from app.database import SessionLocal
from app.services.pipeline_service import PipelineService


def main() -> None:
    parser = argparse.ArgumentParser(description="Import historical mandi CSV/XLSX into AgriMandi Parquet store.")
    parser.add_argument("file_path", help="Path to CSV or macro-free XLSX file")
    parser.add_argument("--mode", choices=["demo", "real"], default="real", help="Target Parquet partition mode")
    args = parser.parse_args()

    src_path = Path(args.file_path).resolve()
    if not src_path.exists():
        print(f"Error: file not found: {src_path}")
        sys.exit(1)

    importer = CSVImporter()
    saved = importer.validate_upload_file(src_path.name, src_path.read_bytes())
    raw_records = importer.parse_file(saved, source_name=f"CLI Import ({src_path.name})")

    db = SessionLocal()
    try:
        res = PipelineService().ingest_records(
            db, raw_records, source_name=f"CLI Import ({src_path.name})", data_mode=args.mode, triggered_by="cli_import"
        )
        print("Import completed:", res)
    finally:
        db.close()


if __name__ == "__main__":
    main()
