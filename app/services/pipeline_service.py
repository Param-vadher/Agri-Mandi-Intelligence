"""End-to-end ETL ingestion pipeline orchestrating extract, clean, validate, and Parquet append."""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.logger import get_logger
from app.core.security import utcnow
from app.crawlers.agmarknet_crawler import AgmarknetCrawler
from app.crawlers.apmc_crawler import APMCCrawler
from app.crawlers.ceda_client import CedaClient
from app.crawlers.data_gov_crawler import DataGovCrawler
from app.models.auth import Role, User, UserRole
from app.models.operations import DataSource, IngestionBatch, RejectedRecord, ScrapingLog
from app.preprocessing.data_validator import DataValidator
from app.preprocessing.regex_cleaner import AgriRegexCleaner
from app.preprocessing.unit_converter import UnitConverter
from app.services.notification_service import NotificationService
from app.storage.mandi_history_store import MandiHistoryStore

logger = get_logger("agrimandi.pipeline")


class PipelineService:
    """Coordinate data collection, standardization, validation, Parquet storage, and alert checks."""

    def __init__(self, store: Optional[MandiHistoryStore] = None) -> None:
        self.settings = get_settings()
        self.store = store or MandiHistoryStore()
        self.cleaner = AgriRegexCleaner(alias_file=self.settings.sample_dir / "commodity_aliases.json")
        self.validator = DataValidator()
        self.notifications = NotificationService()

    def normalize_raw_records(self, raw_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Apply Regex cleaning and UnitConverter normalization to raw scraped/imported rows."""
        cleaned: List[Dict[str, Any]] = []
        for raw in raw_records:
            cname, _ = self.cleaner.normalize_commodity(raw.get("commodity_name"))
            variety = self.cleaner.normalize_variety(raw.get("variety"))
            grade = self.cleaner.normalize_grade(raw.get("grade"))
            rep_d = self.cleaner.normalize_date(raw.get("reporting_date"))

            min_amt, min_uq, min_u = self.cleaner.extract_price_and_unit(raw.get("min_price"))
            max_amt, max_uq, max_u = self.cleaner.extract_price_and_unit(raw.get("max_price"))
            mod_amt, mod_uq, mod_u = self.cleaner.extract_price_and_unit(raw.get("modal_price"))

            min_p, ok_u1 = UnitConverter.price_to_per_quintal(min_amt, min_uq, min_u)
            max_p, ok_u2 = UnitConverter.price_to_per_quintal(max_amt, max_uq, max_u)
            mod_p, ok_u3 = UnitConverter.price_to_per_quintal(mod_amt, mod_uq, mod_u)

            arr_qty, arr_u = self.cleaner.parse_quantity_and_unit(raw.get("arrival_quantity"))
            arr_qtl, ok_au = UnitConverter.quantity_to_quintals(arr_qty, arr_u)

            unknown_flag = not (ok_u1 and ok_u2 and ok_u3 and ok_au)
            cleaned.append(
                {
                    "reporting_date": rep_d,
                    "state": str(raw.get("state") or "").strip(),
                    "district": str(raw.get("district") or "Unknown").strip(),
                    "market_id": str(raw.get("market_id") or "EXT").strip(),
                    "market_name": str(raw.get("market_name") or "").strip(),
                    "commodity_id": str(raw.get("commodity_id") or "EXT").strip(),
                    "commodity_name": cname,
                    "variety": variety,
                    "grade": grade,
                    "min_price": min_p,
                    "max_price": max_p,
                    "modal_price": mod_p,
                    "price_unit": "INR/Quintal",
                    "arrival_quantity": arr_qtl,
                    "arrival_unit": "Quintal",
                    "source_name": raw.get("source_name") or "External Source",
                    "source_url": raw.get("source_url") or "",
                    "collected_at": raw.get("collected_at") or utcnow().isoformat(),
                    "unknown_unit_flagged": unknown_flag,
                    "raw_unit": mod_u if not ok_u3 else arr_u,
                }
            )
        return cleaned

    def ingest_records(
        self,
        db: Session,
        raw_records: List[Dict[str, Any]],
        source_name: str,
        data_mode: str = "demo",
        triggered_by: str = "system",
    ) -> Dict[str, Any]:
        """Standardize, validate, append to Parquet, record rejection/batch logs, and run alerts."""
        batch_id = f"{data_mode}_{uuid.uuid4().hex[:10]}"
        normalized = self.normalize_raw_records(raw_records)
        valid_records, rejected_records = self.validator.validate_batch(normalized)

        write_res = self.store.append_records(valid_records, batch_id=batch_id, data_mode=data_mode)

        for rej in rejected_records:
            db.add(
                RejectedRecord(
                    batch_id=batch_id,
                    source_name=source_name,
                    raw_payload=json.dumps(rej["raw_payload"], default=str),
                    rejection_reason=rej["rejection_reason"],
                    resolved=False,
                )
            )

        batch_row = IngestionBatch(
            batch_id=batch_id,
            source_name=source_name,
            data_mode=data_mode,
            raw_count=len(raw_records),
            valid_count=write_res["appended_count"],
            duplicate_count=write_res["duplicate_count"],
            rejected_count=len(rejected_records),
            write_elapsed_sec=write_res["write_elapsed_sec"],
            throughput_rec_per_sec=write_res["throughput_rec_per_sec"],
            status="completed",
            triggered_by=triggered_by,
        )
        db.add(batch_row)
        db.commit()

        # Evaluate configured alerts if new records arrived
        alerts_triggered = 0
        if write_res["appended_count"] > 0:
            df_latest = self.store.query_prices(data_mode=data_mode)
            alerts_triggered = self.notifications.evaluate_alerts(db, df_latest)

        return {
            "batch_id": batch_id,
            "source_name": source_name,
            "data_mode": data_mode,
            "raw_count": len(raw_records),
            "appended_count": write_res["appended_count"],
            "duplicate_count": write_res["duplicate_count"],
            "rejected_count": len(rejected_records),
            "write_elapsed_sec": write_res["write_elapsed_sec"],
            "throughput_rec_per_sec": write_res["throughput_rec_per_sec"],
            "alerts_triggered": alerts_triggered,
        }

    def run_collection_cycle(self, db: Session, triggered_by: str = "scheduler") -> Dict[str, Any]:
        """Run enabled data-source adapters, log outcomes, and notify admins on failures."""
        crawlers = [
            AgmarknetCrawler(),
            DataGovCrawler(),
            CedaClient(),
            APMCCrawler(),
        ]
        results: List[Dict[str, Any]] = []
        failures: List[str] = []

        for crawler in crawlers:
            t0 = time.perf_counter()
            ds_row = db.query(DataSource).filter(DataSource.name == crawler.source_name).first()
            if ds_row and not ds_row.is_enabled:
                continue
            try:
                raw = crawler.fetch_records()
                elapsed = round(time.perf_counter() - t0, 3)
                mode = "demo" if crawler.data_mode == "demo" or self.settings.DEMO_MODE else "real"
                status_str = "success" if raw else "fallback"
                db.add(
                    ScrapingLog(
                        source_name=crawler.source_name,
                        target_url=crawler.source_url,
                        status=status_str,
                        records_fetched=len(raw),
                        duration_sec=elapsed,
                    )
                )
                if ds_row:
                    ds_row.last_sync_at = utcnow()
                    ds_row.last_status = status_str
                db.commit()

                if raw:
                    ingest_summary = self.ingest_records(
                        db, raw, source_name=crawler.source_name, data_mode=mode, triggered_by=triggered_by
                    )
                    results.append(ingest_summary)
                else:
                    results.append({"source_name": crawler.source_name, "raw_count": 0, "status": "no_new_records"})
            except Exception as exc:
                elapsed = round(time.perf_counter() - t0, 3)
                err_msg = str(exc)
                failures.append(f"{crawler.source_name}: {err_msg}")
                db.add(
                    ScrapingLog(
                        source_name=crawler.source_name,
                        target_url=crawler.source_url,
                        status="failed",
                        records_fetched=0,
                        duration_sec=elapsed,
                        error_message=err_msg[:1000],
                    )
                )
                if ds_row:
                    ds_row.last_sync_at = utcnow()
                    ds_row.last_status = "failed"
                db.commit()

        # Notify admins if any collection failures occurred
        if failures:
            admin_users = (
                db.query(User)
                .join(UserRole, User.id == UserRole.user_id)
                .join(Role, Role.id == UserRole.role_id)
                .filter(Role.name == "admin", User.is_active.is_(True))
                .all()
            )
            for adm in admin_users:
                self.notifications.create_notification(
                    db=db,
                    user_id=adm.id,
                    title="Data Synchronization Warning",
                    message="Collection errors occurred: " + "; ".join(failures),
                    category="warning",
                )

        return {"results": results, "failures": failures, "ran_at": utcnow().isoformat()}
