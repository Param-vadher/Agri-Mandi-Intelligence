"""Core OOP domain entities: Commodity and MandiMarket."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Dict, List, Optional

import pandas as pd

from app.core.exceptions import DataValidationError

if TYPE_CHECKING:
    from app.storage.mandi_history_store import MandiHistoryStore


class Commodity:
    """Represents an agricultural commodity with encapsulated metadata, varieties, and grades."""

    def __init__(
        self,
        commodity_id: str,
        name: str,
        category: str,
        default_unit: str = "Quintal",
        varieties: Optional[List[str]] = None,
        grades: Optional[List[str]] = None,
        spoilage_risk_pct_per_day: float = 0.5,
        hindi_name: Optional[str] = None,
        gujarati_name: Optional[str] = None,
    ) -> None:
        self._commodity_id = commodity_id.strip()
        self.name = name  # uses setter validation
        self._category = category.strip()
        self._default_unit = default_unit.strip()
        self._varieties: List[str] = sorted(set(v.strip() for v in (varieties or ["Local"]) if v.strip()))
        self._grades: List[str] = sorted(set(g.strip() for g in (grades or ["FAQ", "Grade-A"]) if g.strip()))
        self.spoilage_risk_pct_per_day = spoilage_risk_pct_per_day
        self._hindi_name = hindi_name
        self._gujarati_name = gujarati_name

    @property
    def commodity_id(self) -> str:
        return self._commodity_id

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        cleaned = (value or "").strip()
        if not cleaned:
            raise DataValidationError("Commodity name cannot be empty.")
        self._name = cleaned

    @property
    def category(self) -> str:
        return self._category

    @property
    def default_unit(self) -> str:
        return self._default_unit

    @property
    def varieties(self) -> List[str]:
        return list(self._varieties)

    @property
    def grades(self) -> List[str]:
        return list(self._grades)

    @property
    def spoilage_risk_pct_per_day(self) -> float:
        return self._spoilage_risk_pct_per_day

    @spoilage_risk_pct_per_day.setter
    def spoilage_risk_pct_per_day(self, value: float) -> None:
        if value < 0 or value > 50:
            raise DataValidationError("Spoilage risk must be between 0% and 50% per day.")
        self._spoilage_risk_pct_per_day = float(value)

    def add_variety(self, variety_name: str) -> None:
        cleaned = variety_name.strip()
        if cleaned and cleaned not in self._varieties:
            self._varieties.append(cleaned)
            self._varieties.sort()

    def supports_grade(self, grade: str) -> bool:
        return grade.strip() in self._grades

    def estimate_spoilage_loss_inr(self, modal_price: float, transit_days: float) -> float:
        """Estimate monetary spoilage loss per quintal given transit duration."""
        if modal_price <= 0 or transit_days <= 0:
            return 0.0
        pct = min(50.0, self._spoilage_risk_pct_per_day * transit_days)
        return round(modal_price * (pct / 100.0), 2)

    def to_dict(self) -> Dict[str, object]:
        return {
            "commodity_id": self._commodity_id,
            "name": self._name,
            "category": self._category,
            "default_unit": self._default_unit,
            "varieties": self.varieties,
            "grades": self.grades,
            "spoilage_risk_pct_per_day": self._spoilage_risk_pct_per_day,
            "hindi_name": self._hindi_name,
            "gujarati_name": self._gujarati_name,
        }

    def __repr__(self) -> str:
        return f"Commodity(id={self._commodity_id!r}, name={self._name!r}, category={self._category!r})"


class MandiMarket:
    """Represents an APMC mandi market with composition link to MandiHistoryStore."""

    def __init__(
        self,
        market_id: str,
        name: str,
        state: str,
        district: str,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        coordinates_verified: bool = False,
        history_store: Optional["MandiHistoryStore"] = None,
    ) -> None:
        self._market_id = market_id.strip()
        self._name = name.strip()
        self._state = state.strip()
        self._district = district.strip()
        self._latitude = latitude
        self._longitude = longitude
        self._coordinates_verified = coordinates_verified
        # Composition: MandiMarket delegates historical lookups to MandiHistoryStore
        self._history_store = history_store

    @property
    def market_id(self) -> str:
        return self._market_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def state(self) -> str:
        return self._state

    @property
    def district(self) -> str:
        return self._district

    @property
    def coordinates(self) -> Optional[tuple[float, float]]:
        if self._latitude is not None and self._longitude is not None:
            return (self._latitude, self._longitude)
        return None

    @property
    def coordinates_verified(self) -> bool:
        return self._coordinates_verified

    def attach_history_store(self, store: "MandiHistoryStore") -> None:
        self._history_store = store

    def get_price_history(
        self,
        commodity_name: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        data_mode: str = "demo",
    ) -> pd.DataFrame:
        """Retrieve historical prices for this mandi via composed MandiHistoryStore."""
        if self._history_store is None:
            raise RuntimeError("No MandiHistoryStore attached to MandiMarket instance.")
        return self._history_store.query_prices(
            market_name=self._name,
            commodity_name=commodity_name,
            start_date=start_date,
            end_date=end_date,
            data_mode=data_mode,
        )

    def get_latest_price(self, commodity_name: str, data_mode: str = "demo") -> Optional[float]:
        df = self.get_price_history(commodity_name=commodity_name, data_mode=data_mode)
        if df.empty:
            return None
        df_sorted = df.sort_values("reporting_date", ascending=False)
        return float(df_sorted.iloc[0]["modal_price"])

    def to_dict(self) -> Dict[str, object]:
        return {
            "market_id": self._market_id,
            "name": self._name,
            "state": self._state,
            "district": self._district,
            "latitude": self._latitude,
            "longitude": self._longitude,
            "coordinates_verified": self._coordinates_verified,
        }

    def __repr__(self) -> str:
        return f"MandiMarket(id={self._market_id!r}, name={self._name!r}, state={self._state!r})"
