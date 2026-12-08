"""Agricultural market record validation and rejection tracking."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple


class DataValidator:
    """Validate cleaned agricultural price records and capture explicit rejection reasons."""

    REQUIRED_FIELDS = (
        "reporting_date",
        "state",
        "district",
        "market_name",
        "commodity_name",
        "modal_price",
    )

    def validate_record(self, record: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Return (is_valid, rejection_reason)."""
        for field in self.REQUIRED_FIELDS:
            val = record.get(field)
            if val is None or (isinstance(val, str) and not val.strip()):
                return False, f"Missing required field: {field}"

        rep_date = record.get("reporting_date")
        if isinstance(rep_date, str):
            try:
                rep_date = date.fromisoformat(rep_date)
            except ValueError:
                return False, f"Invalid reporting_date format: {rep_date}"
        elif not isinstance(rep_date, date):
            return False, "reporting_date must be a valid date"

        if rep_date.year < 2000 or rep_date > date.today():
            return False, f"reporting_date out of valid range: {rep_date.isoformat()}"

        if record.get("unknown_unit_flagged"):
            return False, f"Unrecognized measurement unit: {record.get('raw_unit', 'unknown')}"

        try:
            min_p = float(record.get("min_price") if record.get("min_price") is not None else record["modal_price"])
            modal_p = float(record["modal_price"])
            max_p = float(record.get("max_price") if record.get("max_price") is not None else record["modal_price"])
        except (TypeError, ValueError):
            return False, "Non-numeric price encountered"

        if min_p <= 0 or modal_p <= 0 or max_p <= 0:
            return False, "Prices must be strictly positive (> 0 INR/Quintal)"

        if min_p > modal_p or modal_p > max_p:
            return (
                False,
                f"Invalid price ordering: min ({min_p}) <= modal ({modal_p}) <= max ({max_p}) violated",
            )

        if max_p > 500000:
            return False, f"Implausible modal/max price exceeding INR 500,000/qtl: {max_p}"

        arr = record.get("arrival_quantity")
        if arr is not None:
            try:
                arr_val = float(arr)
                if arr_val < 0:
                    return False, f"Negative arrival_quantity is invalid: {arr_val}"
            except (TypeError, ValueError):
                return False, "Invalid non-numeric arrival_quantity"

        return True, None

    def validate_batch(
        self, records: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Split a batch into (valid_records, rejected_records)."""
        valid: List[Dict[str, Any]] = []
        rejected: List[Dict[str, Any]] = []
        for rec in records:
            ok, reason = self.validate_record(rec)
            if ok:
                rec["validation_status"] = "valid"
                valid.append(rec)
            else:
                rejected.append({"raw_payload": rec, "rejection_reason": reason or "Validation failed"})
        return valid, rejected
