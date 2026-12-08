"""Secure CSV and Excel dataset importer with strict structural and size validation."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set
import uuid
import zipfile

import openpyxl
import pandas as pd

from app.config import get_settings
from app.core.exceptions import DataValidationError


ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
REQUIRED_COLUMNS_ANY = {
    "commodity",
    "commodity_name",
    "market",
    "market_name",
    "modal_price",
    "modal price",
}


class CSVImporter:
    """Validate and parse uploaded CSV and macro-free XLSX agricultural datasets."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def validate_upload_file(self, filename: str, content: bytes) -> Path:
        """Validate extension, size, and binary container before saving to private temp folder."""
        if not filename:
            raise DataValidationError("Uploaded filename is missing.")

        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise DataValidationError(
                f"Unsupported file type '{ext}'. Only .csv and macro-free .xlsx files are allowed."
            )

        if len(content) == 0:
            raise DataValidationError("Uploaded file is empty.")
        if len(content) > self.settings.MAX_UPLOAD_SIZE:
            raise DataValidationError(
                f"Uploaded file exceeds maximum limit of {self.settings.MAX_UPLOAD_SIZE // (1024 * 1024)} MB."
            )

        # Reject binary executables disguised as CSV/XLSX
        if content[:2] == b"MZ" or content[:4] == b"\x7fELF":
            raise DataValidationError("Executable file headers are strictly prohibited.")

        safe_name = f"upload_{uuid.uuid4().hex}{ext}"
        self.settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        dest_path = self.settings.uploads_dir / safe_name
        dest_path.write_bytes(content)

        if ext == ".xlsx":
            try:
                with zipfile.ZipFile(dest_path, "r") as zf:
                    names = zf.namelist()
                    if any("vbaproject.bin" in n.lower() for n in names):
                        dest_path.unlink(missing_ok=True)
                        raise DataValidationError("Macro-enabled Excel workbooks are prohibited.")
            except zipfile.BadZipFile as exc:
                dest_path.unlink(missing_ok=True)
                raise DataValidationError("Invalid .xlsx file structure.") from exc

        return dest_path

    def parse_file(self, file_path: Path, source_name: str = "Admin CSV/Excel Upload") -> List[Dict[str, Any]]:
        """Parse validated CSV or XLSX into raw records while enforcing row/column limits."""
        ext = file_path.suffix.lower()
        try:
            if ext == ".csv":
                df = pd.read_csv(file_path, nrows=self.settings.MAX_UPLOAD_ROWS + 1)
            elif ext == ".xlsx":
                wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
                sheet = wb.active
                rows = list(sheet.iter_rows(values_only=True, max_row=self.settings.MAX_UPLOAD_ROWS + 2))
                wb.close()
                if not rows:
                    raise DataValidationError("Excel worksheet is empty.")
                headers = [str(c).strip() if c is not None else f"col_{idx}" for idx, c in enumerate(rows[0])]
                df = pd.DataFrame(rows[1:], columns=headers)
            else:
                raise DataValidationError("Unsupported import extension.")

            if len(df) > self.settings.MAX_UPLOAD_ROWS:
                raise DataValidationError(
                    f"Import exceeds row limit ({self.settings.MAX_UPLOAD_ROWS} rows)."
                )
            if len(df.columns) > self.settings.MAX_UPLOAD_COLS:
                raise DataValidationError(
                    f"Import exceeds column limit ({self.settings.MAX_UPLOAD_COLS} columns)."
                )

            normalized_cols = {str(c).strip().lower(): c for c in df.columns}
            has_commodity = bool({"commodity", "commodity_name"} & set(normalized_cols))
            has_market = bool({"market", "market_name", "mandi"} & set(normalized_cols))
            has_price = bool({"modal_price", "modal price", "modal"} & set(normalized_cols))
            if not (has_commodity and has_market and has_price):
                raise DataValidationError(
                    "File must include commodity, market, and modal_price columns."
                )

            collected_at = datetime.now(timezone.utc).isoformat()
            records: List[Dict[str, Any]] = []
            for _, row in df.iterrows():
                r = {str(k).strip().lower(): (None if pd.isna(v) else v) for k, v in row.items()}
                records.append(
                    {
                        "reporting_date": r.get("reporting_date") or r.get("date") or r.get("price date"),
                        "state": r.get("state") or r.get("state name"),
                        "district": r.get("district") or r.get("district name") or "Unknown",
                        "market_name": r.get("market_name") or r.get("market") or r.get("mandi"),
                        "commodity_name": r.get("commodity_name") or r.get("commodity"),
                        "variety": r.get("variety") or "Other",
                        "grade": r.get("grade") or "FAQ",
                        "min_price": r.get("min_price") or r.get("min price") or r.get("min"),
                        "max_price": r.get("max_price") or r.get("max price") or r.get("max"),
                        "modal_price": r.get("modal_price") or r.get("modal price") or r.get("modal"),
                        "arrival_quantity": r.get("arrival_quantity") or r.get("arrivals") or r.get("arrival"),
                        "source_name": r.get("source_name") or source_name,
                        "source_url": r.get("source_url") or "",
                        "collected_at": collected_at,
                    }
                )
            return records
        finally:
            file_path.unlink(missing_ok=True)
