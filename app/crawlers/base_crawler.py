"""Abstract base class for agricultural market portal crawlers with SSRF and size protections."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

import requests

from app.config import get_settings
from app.core.exceptions import CrawlerError
from app.core.logger import get_logger
from app.core.security import APPROVED_DATA_SOURCE_HOSTS, validate_outbound_url

logger = get_logger("agrimandi.crawlers")


class MandiPortalCrawler(ABC):
    """Abstract base interface for all agricultural wholesale market data adapters."""

    source_name: str = "BaseCrawler"
    source_url: str = ""
    data_mode: str = "real"

    def __init__(self, timeout_seconds: Optional[int] = None, max_retries: int = 2) -> None:
        settings = get_settings()
        self.settings = settings
        self.timeout_seconds = timeout_seconds or settings.OUTBOUND_TIMEOUT_SECONDS
        self.max_retries = max_retries
        self._last_request_ts = 0.0

    def _rate_limit_wait(self, min_interval_sec: float = 0.6) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < min_interval_sec:
            time.sleep(min_interval_sec - elapsed)
        self._last_request_ts = time.monotonic()

    def safe_get(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> requests.Response:
        """Perform a validated, timeout-bounded, response-size-limited HTTP GET request."""
        validated_url = validate_outbound_url(
            url, allowed_hosts=APPROVED_DATA_SOURCE_HOSTS, resolve_dns=True
        )
        req_headers = {
            "User-Agent": "AgriMandi-Intelligence/1.0 (+academic-market-research)",
            **(headers or {}),
        }

        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            self._rate_limit_wait()
            try:
                resp = requests.get(
                    validated_url,
                    params=params,
                    headers=req_headers,
                    timeout=self.timeout_seconds,
                    allow_redirects=False,
                    stream=True,
                )
                if resp.is_redirect or resp.is_permanent_redirect:
                    loc = resp.headers.get("Location", "")
                    if loc:
                        validate_outbound_url(loc, allowed_hosts=APPROVED_DATA_SOURCE_HOSTS, resolve_dns=True)
                    raise CrawlerError(f"Unexpected redirect from {validated_url}")

                resp.raise_for_status()
                chunks: List[bytes] = []
                total_bytes = 0
                for chunk in resp.iter_content(chunk_size=65536):
                    total_bytes += len(chunk)
                    if total_bytes > self.settings.OUTBOUND_MAX_BYTES:
                        resp.close()
                        raise CrawlerError("Remote response exceeded maximum allowed byte size.")
                    chunks.append(chunk)
                resp._content = b"".join(chunks)
                return resp
            except Exception as exc:
                last_exc = exc
                logger.warning("Attempt %d failed for %s: %s", attempt + 1, validated_url, exc)
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))

        raise CrawlerError(f"Failed fetching {validated_url}: {last_exc}")

    def archive_raw_payload(self, payload: Any, prefix: str, ext: str = "json") -> Path:
        """Persist raw fetched response for auditability and reproducibility."""
        target_dir = self.settings.raw_real_dir if self.data_mode == "real" else self.settings.raw_demo_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = target_dir / f"{prefix}_{ts}.{ext}"
        if isinstance(payload, (dict, list)):
            out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        else:
            out_path.write_text(str(payload), encoding="utf-8")
        return out_path

    @abstractmethod
    def fetch_records(self, **kwargs: Any) -> List[Dict[str, Any]]:
        """Fetch raw agricultural price records from the source."""

    @abstractmethod
    def parse_payload(self, raw_payload: Any) -> List[Dict[str, Any]]:
        """Parse raw source payload into intermediate dictionaries for regex cleaning."""
