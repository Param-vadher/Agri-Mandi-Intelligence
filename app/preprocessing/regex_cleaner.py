"""Regex-based standardization for commodities, grades, prices, dates, and units."""

from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple


DEFAULT_COMMODITY_ALIASES: Dict[str, str] = {
    # English variants & typos
    "onion": "Onion",
    "red onion": "Onion",
    "nasik onion": "Onion",
    "kanda": "Onion",
    "pyaz": "Onion",
    "pyaaz": "Onion",
    "dungri": "Onion",
    "potato": "Potato",
    "aloo": "Potato",
    "alu": "Potato",
    "batata": "Potato",
    "tomato": "Tomato",
    "tamatar": "Tomato",
    "tameta": "Tomato",
    "wheat": "Wheat",
    "gehun": "Wheat",
    "gehu": "Wheat",
    "ghau": "Wheat",
    "lokwan wheat": "Wheat",
    "rice": "Rice",
    "paddy": "Rice",
    "chawal": "Rice",
    "dhan": "Rice",
    "chokha": "Rice",
    "cotton": "Cotton",
    "kapas": "Cotton",
    "narma": "Cotton",
    "rui": "Cotton",
    "groundnut": "Groundnut",
    "ground nut": "Groundnut",
    "ground-nut": "Groundnut",
    "peanut": "Groundnut",
    "mungfali": "Groundnut",
    "moongfali": "Groundnut",
    "singdana": "Groundnut",
    "magfali": "Groundnut",
    "cumin": "Cumin",
    "cumin seed": "Cumin",
    "cumin seeds": "Cumin",
    "jeera": "Cumin",
    "jira": "Cumin",
    "jiru": "Cumin",
    "soybean": "Soybean",
    "soyabean": "Soybean",
    "soya bean": "Soybean",
    "soya": "Soybean",
    "maize": "Maize",
    "corn": "Maize",
    "makka": "Maize",
    "makai": "Maize",
    "bajra": "Bajra",
    "pearl millet": "Bajra",
    "bajri": "Bajra",
    "mustard": "Mustard",
    "mustard seed": "Mustard",
    "sarson": "Mustard",
    "rai": "Mustard",
    "raido": "Mustard",
    "garlic": "Garlic",
    "lahsun": "Garlic",
    "lasan": "Garlic",
    "turmeric": "Turmeric",
    "haldi": "Turmeric",
    "haldar": "Turmeric",
    "coriander": "Coriander",
    "coriander seed": "Coriander",
    "dhaniya": "Coriander",
    "dhana": "Coriander",
    "chilli": "Chilli",
    "chili": "Chilli",
    "red chilli": "Chilli",
    "mirch": "Chilli",
    "marcha": "Chilli",
    "chickpea": "Chickpea",
    "gram": "Chickpea",
    "bengal gram": "Chickpea",
    "chana": "Chickpea",
    "sesame": "Sesame",
    "sesamum": "Sesame",
    "gingelly": "Sesame",
    "til": "Sesame",
    "tal": "Sesame",
    "castor": "Castor",
    "castor seed": "Castor",
    "castor seeds": "Castor",
    "arandi": "Castor",
    "eranda": "Castor",
    "divela": "Castor",
    "pigeon pea": "Pigeon pea",
    "pigeonpea": "Pigeon pea",
    "arhar": "Pigeon pea",
    "tur": "Pigeon pea",
    "toor": "Pigeon pea",
    "tuver": "Pigeon pea",
}


class AgriRegexCleaner:
    """Standardize raw agricultural market records using Python regular expressions."""

    _PRICE_CLEAN_RE = re.compile(r"(?:rs\.?|inr|₹|/-\s*$|,|\s+)", flags=re.IGNORECASE)
    _NUMERIC_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
    _WHITESPACE_RE = re.compile(r"\s+")
    _PUNCT_JOIN_RE = re.compile(r"[-_/]+")
    _FAQ_RE = re.compile(r"\bf[\s.\-_]*a[\s.\-_]*q\.?\b", flags=re.IGNORECASE)
    _GRADE_A_RE = re.compile(r"\bgrade[\s.\-_]*a\b|\ba[\s.\-_]*grade\b", flags=re.IGNORECASE)
    _GRADE_B_RE = re.compile(r"\bgrade[\s.\-_]*b\b|\bb[\s.\-_]*grade\b", flags=re.IGNORECASE)
    _GRADE_C_RE = re.compile(r"\bgrade[\s.\-_]*c\b|\bc[\s.\-_]*grade\b", flags=re.IGNORECASE)
    _MEDIUM_GRADE_RE = re.compile(r"\bmed(?:ium)?\b", flags=re.IGNORECASE)
    _SUPER_GRADE_RE = re.compile(r"\bsuper(?:\s+fine)?\b", flags=re.IGNORECASE)
    _UNIT_PER_RE = re.compile(
        r"(?:per|/)\s*(\d+(?:\.\d+)?)?\s*(kg|kgs|kilogram|kilograms|qtl|qtls|quintal|quintals|ton|tons|tonne|tonnes|mt|bag|bags)\b",
        flags=re.IGNORECASE,
    )
    _QTY_UNIT_RE = re.compile(
        r"(\d+(?:\.\d+)?)\s*(kg|kgs|kilogram|kilograms|qtl|qtls|quintal|quintals|ton|tons|tonne|tonnes|mt)\b",
        flags=re.IGNORECASE,
    )

    def __init__(self, alias_map: Optional[Dict[str, str]] = None, alias_file: Optional[Path] = None) -> None:
        self._alias_map: Dict[str, str] = {k.lower(): v for k, v in DEFAULT_COMMODITY_ALIASES.items()}
        if alias_file and alias_file.exists():
            data = json.loads(alias_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                raw_aliases = data.get("aliases", data)
                for k, v in raw_aliases.items():
                    if isinstance(k, str) and isinstance(v, str):
                        self._alias_map[self._canonical_key(k)] = v.strip()
        if alias_map:
            for k, v in alias_map.items():
                self._alias_map[self._canonical_key(k)] = v.strip()

        # Precompiled regex patterns for multi-word / hyphenated commodity spellings
        self._regex_rules: List[Tuple[re.Pattern[str], str]] = [
            (re.compile(r"\bground[\s\-_]*nut(?:s)?\b", re.IGNORECASE), "Groundnut"),
            (re.compile(r"\bsoya[\s\-_]*bean(?:s)?\b", re.IGNORECASE), "Soybean"),
            (re.compile(r"\bpigeon[\s\-_]*pea(?:s)?\b", re.IGNORECASE), "Pigeon pea"),
            (re.compile(r"\bcumin[\s\-_]*seed(?:s)?\b", re.IGNORECASE), "Cumin"),
            (re.compile(r"\bcastor[\s\-_]*seed(?:s)?\b", re.IGNORECASE), "Castor"),
            (re.compile(r"\bmustard[\s\-_]*seed(?:s)?\b", re.IGNORECASE), "Mustard"),
            (re.compile(r"\bcoriander[\s\-_]*seed(?:s)?\b", re.IGNORECASE), "Coriander"),
            (re.compile(r"\bpearl[\s\-_]*millet\b", re.IGNORECASE), "Bajra"),
            (re.compile(r"\bbengal[\s\-_]*gram\b", re.IGNORECASE), "Chickpea"),
            (re.compile(r"\bred[\s\-_]*chill?i(?:es)?\b", re.IGNORECASE), "Chilli"),
        ]

    @classmethod
    def _canonical_key(cls, raw: str) -> str:
        step1 = cls._PUNCT_JOIN_RE.sub(" ", raw.strip().lower())
        return cls._WHITESPACE_RE.sub(" ", step1).strip()

    def normalize_commodity(self, raw_name: Any) -> Tuple[str, bool]:
        """Return (standardized_commodity_name, was_mapped_successfully)."""
        if raw_name is None:
            return "Unknown", False
        text = self._WHITESPACE_RE.sub(" ", str(raw_name)).strip()
        if not text:
            return "Unknown", False

        # Direct canonical alias match (English, Hindi, Gujarati)
        key = self._canonical_key(text)
        if key in self._alias_map:
            return self._alias_map[key], True

        # Regex pattern matching (handles Ground-Nut, SOYA BEAN, etc.)
        for pattern, canonical in self._regex_rules:
            if pattern.search(text):
                return canonical, True

        # Strip bracketed suffixes e.g., "Onion (Red)" -> "Onion"
        base_only = re.sub(r"\([^)]*\)", "", text).strip()
        base_key = self._canonical_key(base_only)
        if base_key in self._alias_map:
            return self._alias_map[base_key], True

        return text.title(), False

    def compute_standardization_rate(self, raw_names: Iterable[Any]) -> Dict[str, Any]:
        """Compute Commodity Standardization Rate (%) over evaluated raw commodity names."""
        names_list = [str(n) for n in raw_names if n is not None and str(n).strip()]
        total = len(names_list)
        if total == 0:
            return {
                "total_evaluated": 0,
                "mapped_count": 0,
                "unmapped_count": 0,
                "standardization_rate_pct": 0.0,
                "unmapped_examples": [],
                "basis": "record_evaluations",
            }
        mapped = 0
        unmapped_examples: List[str] = []
        for raw in names_list:
            _, ok = self.normalize_commodity(raw)
            if ok:
                mapped += 1
            elif len(unmapped_examples) < 20 and raw not in unmapped_examples:
                unmapped_examples.append(raw)
        rate = round((mapped / total) * 100.0, 2)
        return {
            "total_evaluated": total,
            "mapped_count": mapped,
            "unmapped_count": total - mapped,
            "standardization_rate_pct": rate,
            "unmapped_examples": unmapped_examples,
            "basis": "record_evaluations",
        }

    def normalize_grade(self, raw_grade: Any) -> str:
        """Normalize quality grade tokens without merging distinct grades."""
        if raw_grade is None:
            return "FAQ"
        text = self._WHITESPACE_RE.sub(" ", str(raw_grade)).strip()
        if not text:
            return "FAQ"
        if self._FAQ_RE.search(text):
            return "FAQ"
        if self._GRADE_A_RE.search(text):
            return "Grade-A"
        if self._GRADE_B_RE.search(text):
            return "Grade-B"
        if self._GRADE_C_RE.search(text):
            return "Grade-C"
        if self._SUPER_GRADE_RE.search(text):
            return "Super"
        if self._MEDIUM_GRADE_RE.search(text):
            return "Medium"
        return text.title()

    def normalize_variety(self, raw_variety: Any) -> str:
        """Clean variety text while preserving distinct crop varieties."""
        if raw_variety is None:
            return "Other"
        text = self._WHITESPACE_RE.sub(" ", str(raw_variety)).strip()
        if not text or text.lower() in {"-", "na", "n/a", "none", "null"}:
            return "Other"
        return text.title()

    def parse_price(self, raw_price: Any) -> Optional[float]:
        """Extract numeric price from strings like 'Rs. 2,500/-' or '₹2,500.50'."""
        if raw_price is None:
            return None
        if isinstance(raw_price, (int, float)):
            val = float(raw_price)
            return round(val, 2) if val == val else None  # guard NaN
        cleaned = str(raw_price).strip()
        if not cleaned:
            return None
        # Remove unit suffixes before extracting numeric price
        cleaned = self._UNIT_PER_RE.sub("", cleaned)
        cleaned = self._PRICE_CLEAN_RE.sub("", cleaned)
        match = self._NUMERIC_RE.search(cleaned)
        if not match:
            return None
        return round(float(match.group(0)), 2)

    def extract_price_and_unit(self, raw_value: Any, default_unit: str = "Quintal") -> Tuple[Optional[float], float, str]:
        """Return (numeric_amount, unit_multiplier_qty, unit_token) separating extraction from conversion."""
        if raw_value is None:
            return None, 1.0, default_unit
        if isinstance(raw_value, (int, float)):
            return round(float(raw_value), 2), 1.0, default_unit

        text = str(raw_value).strip()
        amount = self.parse_price(text)
        unit_match = self._UNIT_PER_RE.search(text)
        if unit_match:
            qty_str, unit_tok = unit_match.group(1), unit_match.group(2)
            qty = float(qty_str) if qty_str else 1.0
            return amount, qty, unit_tok
        return amount, 1.0, default_unit

    def parse_quantity_and_unit(self, raw_qty: Any, default_unit: str = "Quintal") -> Tuple[Optional[float], str]:
        """Extract arrival quantity and unit string."""
        if raw_qty is None:
            return None, default_unit
        if isinstance(raw_qty, (int, float)):
            val = float(raw_qty)
            return (round(val, 2) if val == val else None), default_unit

        text = str(raw_qty).replace(",", "").strip()
        if not text:
            return None, default_unit
        m = self._QTY_UNIT_RE.search(text)
        if m:
            return round(float(m.group(1)), 2), m.group(2)
        num_m = self._NUMERIC_RE.search(text)
        if num_m:
            return round(float(num_m.group(0)), 2), default_unit
        return None, default_unit

    def normalize_date(self, raw_date: Any) -> Optional[date]:
        """Parse common Indian APMC and ISO date formats into a date object."""
        if raw_date is None:
            return None
        if isinstance(raw_date, datetime):
            return raw_date.date()
        if isinstance(raw_date, date):
            return raw_date

        text = self._WHITESPACE_RE.sub(" ", str(raw_date)).strip()
        if not text:
            return None

        formats = (
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%d-%b-%Y",
            "%d %b %Y",
            "%d-%B-%Y",
            "%d %B %Y",
            "%Y/%m/%d",
            "%d.%m.%Y",
        )
        for fmt in formats:
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None
