"""Trigger a single ETL data collection cycle from CLI."""

from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.database import SessionLocal
from app.services.pipeline_service import PipelineService


def main() -> None:
    db = SessionLocal()
    try:
        res = PipelineService().run_collection_cycle(db, triggered_by="cli_collect_data")
        print("Collection cycle result:", res)
    finally:
        db.close()


if __name__ == "__main__":
    main()
