"""CEDA Ashoka University Agricultural Market API client."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.logger import get_logger
from app.crawlers.base_crawler import MandiPortalCrawler

logger = get_logger("agrimandi.crawlers.ceda")


class CedaClient(MandiPortalCrawler):
    """Adapter for CEDA Ashoka Agmarknet REST API (requires configured API key)."""

    source_name = "CEDA Ashoka Agmarknet API"
    source_url = "https://api.ceda.ashoka.edu.in/"
    data_mode = "real"

    def parse_payload(self, raw_payload: Any) -> List[Dict[str, Any]]:
        collected_at = datetime.now(timezone.utc).isoformat()
        rows = raw_payload.get("output", {}).get("data", []) if isinstance(raw_payload, dict) else []
        parsed: List[Dict[str, Any]] = []
        for item in rows:
            parsed.append(
                {
                    "state": item.get("state_name", ""),
                    "district": item.get("district_name", ""),
                    "market_name": item.get("market_name", ""),
                    "commodity_name": item.get("commodity_name", ""),
                    "variety": item.get("variety", "Other"),
                    "grade": item.get("grade", "FAQ"),
                    "min_price": item.get("min_price"),
                    "max_price": item.get("max_price"),
                    "modal_price": item.get("modal_price"),
                    "arrival_quantity": item.get("arrivals"),
                    "reporting_date": item.get("date"),
                    "source_name": self.source_name,
                    "source_url": self.source_url,
                    "collected_at": collected_at,
                }
            )
        return parsed

    def fetch_records(self, **kwargs: Any) -> List[Dict[str, Any]]:
        api_key = self.settings.CEDA_API_KEY.strip()
        if not api_key:
            logger.info("CEDA_API_KEY not configured; skipping CEDA API fetch.")
            return []
        headers = {"Authorization": f"Bearer {api_key}"}
        resp = self.safe_get("https://api.ceda.ashoka.edu.in/v1/agmarknet/prices", headers=headers)
        payload = resp.json()
        self.archive_raw_payload(payload, prefix="ceda_prices", ext="json")
        return self.parse_payload(payload)
