"""Unit conversion helpers separating numeric extraction from weight/price normalization."""

from __future__ import annotations

import re
from typing import Optional, Tuple


class UnitConverter:
    """Convert agricultural prices and arrival quantities to standard INR/Quintal and Quintals."""

    # Conversion factors to Quintals (1 Quintal = 100 kg)
    _TO_QUINTAL_FACTOR = {
        "qtl": 1.0,
        "qtls": 1.0,
        "quintal": 1.0,
        "quintals": 1.0,
        "kg": 0.01,
        "kgs": 0.01,
        "kilogram": 0.01,
        "kilograms": 0.01,
        "ton": 10.0,
        "tons": 10.0,
        "tonne": 10.0,
        "tonnes": 10.0,
        "mt": 10.0,
        "metric tonne": 10.0,
        "metric ton": 10.0,
        "mann": 0.20,  # 20 kg regional Gujarat/North India unit
        "maund": 0.40,  # 40 kg standard maund
    }

    _UNIT_CLEAN_RE = re.compile(r"[^a-z\s]", flags=re.IGNORECASE)

    @classmethod
    def normalize_unit_name(cls, unit: Optional[str]) -> Tuple[str, bool]:
        """Return (canonical_unit_name, is_known_unit)."""
        if not unit:
            return "Quintal", True
        cleaned = cls._UNIT_CLEAN_RE.sub("", unit.strip().lower()).strip()
        if cleaned in cls._TO_QUINTAL_FACTOR:
            factor = cls._TO_QUINTAL_FACTOR[cleaned]
            if factor == 1.0:
                return "Quintal", True
            if factor == 0.01:
                return "Kg", True
            if factor == 10.0:
                return "Tonne", True
            return cleaned.title(), True
        return unit.strip(), False

    @classmethod
    def price_to_per_quintal(
        cls,
        amount: Optional[float],
        unit_qty: float = 1.0,
        unit: str = "Quintal",
    ) -> Tuple[Optional[float], bool]:
        """Convert price per (unit_qty * unit) to INR per Quintal. Returns (converted, is_known_unit)."""
        if amount is None:
            return None, True
        if unit_qty <= 0:
            return None, False

        key = cls._UNIT_CLEAN_RE.sub("", unit.strip().lower()).strip()
        if key not in cls._TO_QUINTAL_FACTOR:
            return None, False

        quintals_represented = unit_qty * cls._TO_QUINTAL_FACTOR[key]
        if quintals_represented <= 0:
            return None, False

        return round(amount / quintals_represented, 2), True

    @classmethod
    def quantity_to_quintals(
        cls,
        quantity: Optional[float],
        unit: str = "Quintal",
    ) -> Tuple[Optional[float], bool]:
        """Convert arrival quantity into Quintals. Returns (converted, is_known_unit)."""
        if quantity is None:
            return None, True
        key = cls._UNIT_CLEAN_RE.sub("", unit.strip().lower()).strip()
        if key not in cls._TO_QUINTAL_FACTOR:
            return None, False
        return round(quantity * cls._TO_QUINTAL_FACTOR[key], 2), True

    @classmethod
    def per_quintal_to_per_kg(cls, price_per_quintal: float) -> float:
        return round(price_per_quintal / 100.0, 2)
