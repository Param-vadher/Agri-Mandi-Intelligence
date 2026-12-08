"""Deterministic composite-key duplicate detection and source-priority resolution."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Iterable, List, Set, Tuple


SOURCE_PRIORITY = {
    "AGMARKNET Portal": 100,
    "CEDA Ashoka Agmarknet API": 95,
    "data.gov.in Open Government Data": 90,
    "Regional APMC Bulletin": 80,
    "Admin CSV/Excel Upload": 75,
    "AgriMandi Synthetic Demo Generator": 50,
}


class DuplicateHandler:
    """Detect and deterministically resolve duplicate mandi price records."""

    @staticmethod
    def build_record_id(record: Dict[str, Any]) -> str:
        """Generate deterministic SHA-256 prefix ID for a unique market-commodity-date-grade-variety tuple."""
        key_parts = [
            str(record.get("reporting_date", "")).strip(),
            str(record.get("state", "")).strip().lower(),
            str(record.get("market_name", "")).strip().lower(),
            str(record.get("commodity_name", "")).strip().lower(),
            str(record.get("variety", "Other")).strip().lower(),
            str(record.get("grade", "FAQ")).strip().lower(),
            str(record.get("data_mode", "demo")).strip().lower(),
        ]
        digest = hashlib.sha256("|".join(key_parts).encode("utf-8")).hexdigest()
        return digest[:24]

    @classmethod
    def deduplicate_records(
        cls,
        records: List[Dict[str, Any]],
        existing_ids: Optional[Set[str]] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Deduplicate within batch using source priority & latest timestamp, then filter against existing_ids."""
        seen_in_batch: Dict[str, Dict[str, Any]] = {}
        in_batch_dups = 0

        for rec in records:
            rec_id = cls.build_record_id(rec)
            rec["record_id"] = rec_id
            if rec_id not in seen_in_batch:
                seen_in_batch[rec_id] = rec
            else:
                in_batch_dups += 1
                prev = seen_in_batch[rec_id]
                prev_prio = SOURCE_PRIORITY.get(str(prev.get("source_name", "")), 10)
                curr_prio = SOURCE_PRIORITY.get(str(rec.get("source_name", "")), 10)
                if curr_prio > prev_prio or (
                    curr_prio == prev_prio and str(rec.get("collected_at", "")) > str(prev.get("collected_at", ""))
                ):
                    seen_in_batch[rec_id] = rec

        existing_dups = 0
        final_records: List[Dict[str, Any]] = []
        known = existing_ids or set()
        for rec_id, rec in seen_in_batch.items():
            if rec_id in known:
                existing_dups += 1
            else:
                final_records.append(rec)

        return final_records, in_batch_dups + existing_dups
