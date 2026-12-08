"""Permitted regional APMC HTML bulletin scraper and tested local HTML fixture adapter."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

from app.core.logger import get_logger
from app.crawlers.base_crawler import MandiPortalCrawler

logger = get_logger("agrimandi.crawlers.apmc")


class APMCCrawler(MandiPortalCrawler):
    """BeautifulSoup4 + lxml HTML parser for permitted regional APMC price boards."""

    source_name = "Regional APMC Bulletin"
    source_url = "https://apmcrajkot.com/"
    data_mode = "demo"

    def parse_payload(self, raw_payload: Any) -> List[Dict[str, Any]]:
        if not isinstance(raw_payload, str):
            return []
        collected_at = datetime.now(timezone.utc).isoformat()
        soup = BeautifulSoup(raw_payload, "lxml")

        meta_state = soup.find("meta", attrs={"name": "apmc-state"})
        meta_district = soup.find("meta", attrs={"name": "apmc-district"})
        meta_market = soup.find("meta", attrs={"name": "apmc-market"})
        default_state = meta_state["content"] if meta_state and meta_state.get("content") else "Gujarat"
        default_district = meta_district["content"] if meta_district and meta_district.get("content") else "Rajkot"
        default_market = meta_market["content"] if meta_market and meta_market.get("content") else "Rajkot APMC"

        records: List[Dict[str, Any]] = []
        for table in soup.select("table.apmc-price-table, table"):
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            if not headers:
                continue
            for tr in table.find_all("tr"):
                tds = tr.find_all("td")
                if not tds:
                    continue
                vals = [td.get_text(strip=True) for td in tds]
                row = dict(zip(headers, vals))
                commodity = row.get("commodity") or row.get("crop") or ""
                if not commodity:
                    continue
                records.append(
                    {
                        "state": row.get("state") or default_state,
                        "district": row.get("district") or default_district,
                        "market_name": row.get("mandi") or row.get("market") or default_market,
                        "commodity_name": commodity,
                        "variety": row.get("variety") or "Other",
                        "grade": row.get("grade") or "FAQ",
                        "min_price": row.get("min price") or row.get("min") or row.get("low"),
                        "max_price": row.get("max price") or row.get("max") or row.get("high"),
                        "modal_price": row.get("modal price") or row.get("modal") or row.get("avg"),
                        "arrival_quantity": row.get("arrival") or row.get("arrivals"),
                        "reporting_date": row.get("date") or row.get("reporting date"),
                        "source_name": self.source_name,
                        "source_url": self.source_url,
                        "collected_at": collected_at,
                    }
                )
        return records

    def fetch_records(
        self,
        html_fixture_path: Optional[Path] = None,
        live_url: Optional[str] = None,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        if live_url:
            try:
                self.source_url = live_url
                resp = self.safe_get(live_url)
                self.data_mode = "real"
                self.archive_raw_payload(resp.text, prefix="apmc_live", ext="html")
                parsed = self.parse_payload(resp.text)
                if parsed:
                    return parsed
            except Exception as exc:
                logger.warning("Live APMC fetch failed for %s: %s", live_url, exc)

        fixture = html_fixture_path or (self.settings.sample_dir / "raw_apmc_bulletin.html")
        if fixture.exists():
            self.data_mode = "demo"
            html_content = fixture.read_text(encoding="utf-8")
            return self.parse_payload(html_content)
        return []
