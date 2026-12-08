"""AGMARKNET agricultural portal adapter with explicit demo fallback."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Dict, List

from bs4 import BeautifulSoup

from app.core.logger import get_logger
from app.crawlers.base_crawler import MandiPortalCrawler

logger = get_logger("agrimandi.crawlers.agmarknet")


class AgmarknetCrawler(MandiPortalCrawler):
    """Crawler adapter for official AGMARKNET portal price tables."""

    source_name = "AGMARKNET Portal"
    source_url = "https://agmarknet.gov.in/"
    data_mode = "real"

    def parse_payload(self, raw_payload: Any) -> List[Dict[str, Any]]:
        """Parse HTML price table or JSON records from AGMARKNET."""
        collected_at = datetime.now(timezone.utc).isoformat()
        if isinstance(raw_payload, list):
            return [
                {
                    **item,
                    "source_name": self.source_name,
                    "source_url": self.source_url,
                    "collected_at": collected_at,
                }
                for item in raw_payload
            ]

        if isinstance(raw_payload, str):
            soup = BeautifulSoup(raw_payload, "lxml")
            records: List[Dict[str, Any]] = []
            for table in soup.find_all("table"):
                headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
                if not headers or not any("modal" in h or "commodity" in h for h in headers):
                    continue
                for tr in table.find_all("tr")[1:]:
                    cells = [td.get_text(strip=True) for td in tr.find_all("td")]
                    if len(cells) < 6:
                        continue
                    row_map = dict(zip(headers, cells))
                    records.append(
                        {
                            "state": row_map.get("state") or row_map.get("state name", ""),
                            "district": row_map.get("district") or row_map.get("district name", ""),
                            "market_name": row_map.get("market") or row_map.get("market name", ""),
                            "commodity_name": row_map.get("commodity", ""),
                            "variety": row_map.get("variety", "Other"),
                            "grade": row_map.get("grade", "FAQ"),
                            "min_price": row_map.get("min price") or row_map.get("min_price"),
                            "max_price": row_map.get("max price") or row_map.get("max_price"),
                            "modal_price": row_map.get("modal price") or row_map.get("modal_price"),
                            "arrival_quantity": row_map.get("arrivals") or row_map.get("arrival_quantity"),
                            "reporting_date": row_map.get("price date") or row_map.get("reporting_date"),
                            "source_name": self.source_name,
                            "source_url": self.source_url,
                            "collected_at": collected_at,
                        }
                    )
            return records
        return []

    def fetch_records(self, allow_demo_fallback: bool = True, **kwargs: Any) -> List[Dict[str, Any]]:
        """Attempt live AGMARKNET fetch; fallback cleanly to sample raw fixture in demo mode."""
        try:
            resp = self.safe_get(self.source_url)
            self.archive_raw_payload(resp.text, prefix="agmarknet_home", ext="html")
            parsed = self.parse_payload(resp.text)
            if parsed:
                return parsed
            logger.info("AGMARKNET homepage returned no direct static price table; live form query requires interactive ASP.NET postback.")
        except Exception as exc:
            logger.warning("AGMARKNET live fetch unavailable (%s).", exc)

        if allow_demo_fallback and self.settings.DEMO_MODE:
            sample_json = self.settings.sample_dir / "raw_mandi_prices.json"
            if sample_json.exists():
                self.data_mode = "demo"
                raw = json.loads(sample_json.read_text(encoding="utf-8"))
                return self.parse_payload(raw)
        return []
