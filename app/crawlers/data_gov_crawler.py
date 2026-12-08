"""data.gov.in Open Government Data API adapter for agricultural mandi prices."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.logger import get_logger
from app.crawlers.base_crawler import MandiPortalCrawler

logger = get_logger("agrimandi.crawlers.datagov")


class DataGovCrawler(MandiPortalCrawler):
    """Fetch agricultural market records from api.data.gov.in when API key & resource ID are configured."""

    source_name = "data.gov.in Open Government Data"
    source_url = "https://api.data.gov.in/"
    data_mode = "real"

    def parse_payload(self, raw_payload: Any) -> List[Dict[str, Any]]:
        collected_at = datetime.now(timezone.utc).isoformat()
        records_raw = raw_payload.get("records", []) if isinstance(raw_payload, dict) else []
        parsed: List[Dict[str, Any]] = []
        for item in records_raw:
            parsed.append(
                {
                    "state": item.get("state") or item.get("State", ""),
                    "district": item.get("district") or item.get("District", ""),
                    "market_name": item.get("market") or item.get("Market", ""),
                    "commodity_name": item.get("commodity") or item.get("Commodity", ""),
                    "variety": item.get("variety") or item.get("Variety", "Other"),
                    "grade": item.get("grade") or item.get("Grade", "FAQ"),
                    "min_price": item.get("min_price") or item.get("Min_x0020_Price"),
                    "max_price": item.get("max_price") or item.get("Max_x0020_Price"),
                    "modal_price": item.get("modal_price") or item.get("Modal_x0020_Price"),
                    "arrival_quantity": item.get("arrival_quantity"),
                    "reporting_date": item.get("arrival_date") or item.get("Arrival_Date"),
                    "source_name": self.source_name,
                    "source_url": self.source_url,
                    "collected_at": collected_at,
                }
            )
        return parsed

    def fetch_records(self, limit: int = 200, max_pages: int = 3, **kwargs: Any) -> List[Dict[str, Any]]:
        api_key = self.settings.DATA_GOV_API_KEY.strip()
        resource_id = self.settings.DATA_GOV_RESOURCE_ID.strip()
        if not api_key or not resource_id:
            logger.info("DATA_GOV_API_KEY or DATA_GOV_RESOURCE_ID not configured; skipping data.gov.in API fetch.")
            return []

        endpoint = f"https://api.data.gov.in/resource/{resource_id}"
        all_records: List[Dict[str, Any]] = []
        for page in range(max_pages):
            params = {
                "api-key": api_key,
                "format": "json",
                "limit": limit,
                "offset": page * limit,
            }
            resp = self.safe_get(endpoint, params=params)
            payload = resp.json()
            self.archive_raw_payload(payload, prefix=f"datagov_p{page}", ext="json")
            batch = self.parse_payload(payload)
            all_records.extend(batch)
            if len(batch) < limit:
                break
        return all_records
