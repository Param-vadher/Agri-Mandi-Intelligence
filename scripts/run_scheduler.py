"""Dedicated standalone APScheduler runner for daily 18:00 IST ingestion."""

from pathlib import Path
import signal
import sys
import time

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.services.scheduler_service import pipeline_scheduler


def main() -> None:
    pipeline_scheduler.start()
    print("AgriMandi Scheduler running. Press Ctrl+C to stop.")
    stop = False

    def _handle(sig, frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    while not stop:
        time.sleep(1)
    pipeline_scheduler.shutdown()
    print("Scheduler stopped cleanly.")


if __name__ == "__main__":
    main()
