"""APScheduler service configured for Asia/Kolkata with single-instance locking."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from filelock import FileLock, Timeout

from app.config import get_settings
from app.core.logger import get_logger
from app.database import SessionLocal
from app.services.pipeline_service import PipelineService

logger = get_logger("agrimandi.scheduler")


class PipelineScheduler:
    """Manage daily automated data collection at 18:00 IST without overlapping jobs."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.tz = ZoneInfo(self.settings.TIMEZONE)
        self.scheduler = BackgroundScheduler(timezone=self.tz)
        self._lock = FileLock(str(self.settings.data_dir / ".scheduler.lock"), timeout=0.1)
        self._started = False

    def _run_daily_job(self) -> None:
        try:
            with self._lock:
                logger.info("Running scheduled AgriMandi collection cycle (%s).", self.settings.TIMEZONE)
                db = SessionLocal()
                try:
                    PipelineService().run_collection_cycle(db, triggered_by="apscheduler_daily")
                finally:
                    db.close()
        except Timeout:
            logger.info("Skipping scheduled cycle because another scheduler instance holds the lock.")
        except Exception as exc:
            logger.error("Scheduled collection cycle failed: %s", exc)

    def start(self) -> None:
        if self._started or not self.settings.SCHEDULER_ENABLED:
            return
        trigger = CronTrigger(
            hour=self.settings.SCHEDULER_CRON_HOUR,
            minute=self.settings.SCHEDULER_CRON_MINUTE,
            timezone=self.tz,
        )
        self.scheduler.add_job(
            self._run_daily_job,
            trigger=trigger,
            id="daily_mandi_collection",
            name="Daily Agricultural Mandi Collection (IST)",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.start()
        self._started = True
        logger.info(
            "PipelineScheduler started (daily at %02d:%02d %s).",
            self.settings.SCHEDULER_CRON_HOUR,
            self.settings.SCHEDULER_CRON_MINUTE,
            self.settings.TIMEZONE,
        )

    def shutdown(self) -> None:
        if self._started:
            self.scheduler.shutdown(wait=False)
            self._started = False

    def get_jobs_status(self) -> List[Dict[str, Any]]:
        jobs = self.scheduler.get_jobs() if self._started else []
        out: List[Dict[str, Any]] = []
        for j in jobs:
            out.append(
                {
                    "id": j.id,
                    "name": j.name,
                    "next_run_time": j.next_run_time.isoformat() if j.next_run_time else None,
                    "timezone": self.settings.TIMEZONE,
                }
            )
        if not out:
            out.append(
                {
                    "id": "daily_mandi_collection",
                    "name": "Daily Agricultural Mandi Collection (IST)",
                    "next_run_time": f"Configured daily at {self.settings.SCHEDULER_CRON_HOUR:02d}:{self.settings.SCHEDULER_CRON_MINUTE:02d} {self.settings.TIMEZONE}",
                    "timezone": self.settings.TIMEZONE,
                }
            )
        return out


pipeline_scheduler = PipelineScheduler()
