"""Transportation cost modeling and OSRM/cached road distance resolution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.exceptions import DataValidationError
from app.core.security import APPROVED_DATA_SOURCE_HOSTS, validate_outbound_url
from app.models.market import Mandi, MarketDistance, TransportRate


@dataclass
class TransportInput:
    quantity_quintals: float
    distance_km: float
    rate_per_km_inr: float
    vehicle_capacity_quintals: float = 90.0
    round_trip: bool = False
    tolls_inr: float = 0.0
    loading_per_qtl_inr: float = 15.0
    unloading_per_qtl_inr: float = 15.0
    packaging_per_qtl_inr: float = 0.0
    storage_per_qtl_inr: float = 0.0
    commission_pct: float = 0.0
    spoilage_pct: float = 0.0
    other_freight_costs_inr: float = 0.0
    source_modal_price: float = 0.0


class TransportCostModel:
    """Authoritative server-side transportation and ancillary marketing cost calculator."""

    @staticmethod
    def resolve_distance_km(
        db: Session,
        source_mandi_id: int,
        destination_mandi_id: int,
        use_osrm: bool = False,
    ) -> Dict[str, Any]:
        """Resolve road distance from cache, optional OSRM API, or report unavailable."""
        if source_mandi_id == destination_mandi_id:
            return {"distance_km": 0.0, "estimated_hours": 0.0, "source": "same_market"}

        cached = (
            db.query(MarketDistance)
            .filter(
                MarketDistance.source_mandi_id == source_mandi_id,
                MarketDistance.destination_mandi_id == destination_mandi_id,
            )
            .first()
        )

        if use_osrm:
            src = db.query(Mandi).filter(Mandi.id == source_mandi_id).first()
            dst = db.query(Mandi).filter(Mandi.id == destination_mandi_id).first()
            if src and dst and src.latitude and src.longitude and dst.latitude and dst.longitude:
                settings = get_settings()
                base = settings.OSRM_BASE_URL.rstrip("/")
                osrm_url = (
                    f"{base}/route/v1/driving/"
                    f"{src.longitude},{src.latitude};{dst.longitude},{dst.latitude}?overview=false"
                )
                try:
                    safe_url = validate_outbound_url(osrm_url, allowed_hosts=APPROVED_DATA_SOURCE_HOSTS)
                    resp = requests.get(safe_url, timeout=6)
                    if resp.ok:
                        data = resp.json()
                        routes = data.get("routes", [])
                        if routes:
                            km = round(float(routes[0]["distance"]) / 1000.0, 1)
                            hrs = round(float(routes[0]["duration"]) / 3600.0, 2)
                            if cached:
                                cached.road_distance_km = km
                                cached.estimated_hours = hrs
                                cached.distance_source = "osrm_routing_api"
                            else:
                                db.add(
                                    MarketDistance(
                                        source_mandi_id=source_mandi_id,
                                        destination_mandi_id=destination_mandi_id,
                                        road_distance_km=km,
                                        estimated_hours=hrs,
                                        distance_source="osrm_routing_api",
                                    )
                                )
                            db.commit()
                            return {"distance_km": km, "estimated_hours": hrs, "source": "osrm_routing_api"}
                except Exception:
                    pass

        if cached:
            return {
                "distance_km": cached.road_distance_km,
                "estimated_hours": cached.estimated_hours,
                "source": cached.distance_source,
            }

        return {"distance_km": None, "estimated_hours": None, "source": "unavailable"}

    @staticmethod
    def calculate(inp: TransportInput) -> Dict[str, Any]:
        """Compute total freight, freight per quintal, and enhanced handling breakdown."""
        if inp.quantity_quintals <= 0:
            raise DataValidationError("Quantity in quintals must be greater than zero.")
        if inp.distance_km < 0:
            raise DataValidationError("Road distance cannot be negative.")
        if inp.rate_per_km_inr < 0:
            raise DataValidationError("Transportation rate per km cannot be negative.")

        effective_distance = inp.distance_km * (2.0 if inp.round_trip else 1.0)
        trips_required = (
            1
            if inp.vehicle_capacity_quintals <= 0
            else max(1, int((inp.quantity_quintals + inp.vehicle_capacity_quintals - 1e-9) // inp.vehicle_capacity_quintals))
        )
        capacity_warning = (
            f"Quantity ({inp.quantity_quintals:.1f} qtl) exceeds single-vehicle capacity "
            f"({inp.vehicle_capacity_quintals:.1f} qtl); calculated for {trips_required} trip(s)."
            if inp.vehicle_capacity_quintals > 0 and inp.quantity_quintals > inp.vehicle_capacity_quintals
            else None
        )

        # Core freight formula: Distance * Rate per km + freight-related additional costs
        base_distance_freight = effective_distance * inp.rate_per_km_inr * trips_required
        freight_related_extra = (inp.tolls_inr * (2.0 if inp.round_trip else 1.0) * trips_required) + inp.other_freight_costs_inr
        total_freight = round(base_distance_freight + freight_related_extra, 2)
        freight_per_quintal = round(total_freight / inp.quantity_quintals, 2)

        # Enhanced marketing & handling expenses (kept distinct from pure freight)
        loading_total = round(inp.loading_per_qtl_inr * inp.quantity_quintals, 2)
        unloading_total = round(inp.unloading_per_qtl_inr * inp.quantity_quintals, 2)
        packaging_total = round(inp.packaging_per_qtl_inr * inp.quantity_quintals, 2)
        storage_total = round(inp.storage_per_qtl_inr * inp.quantity_quintals, 2)
        commission_per_qtl = round(inp.source_modal_price * (inp.commission_pct / 100.0), 2)
        spoilage_per_qtl = round(inp.source_modal_price * (inp.spoilage_pct / 100.0), 2)

        additional_per_qtl = round(
            inp.loading_per_qtl_inr
            + inp.unloading_per_qtl_inr
            + inp.packaging_per_qtl_inr
            + inp.storage_per_qtl_inr
            + commission_per_qtl
            + spoilage_per_qtl,
            2,
        )
        all_in_cost_per_qtl = round(freight_per_quintal + additional_per_qtl, 2)
        all_in_total_cost = round(total_freight + additional_per_qtl * inp.quantity_quintals, 2)

        return {
            "quantity_quintals": round(inp.quantity_quintals, 2),
            "one_way_distance_km": round(inp.distance_km, 2),
            "effective_distance_km": round(effective_distance, 2),
            "trips_required": trips_required,
            "capacity_warning": capacity_warning,
            "base_distance_freight_inr": round(base_distance_freight, 2),
            "tolls_and_freight_extras_inr": round(freight_related_extra, 2),
            "total_freight_inr": total_freight,
            "freight_per_quintal_inr": freight_per_quintal,
            "handling_breakdown_inr": {
                "loading_total": loading_total,
                "unloading_total": unloading_total,
                "packaging_total": packaging_total,
                "storage_total": storage_total,
                "commission_total": round(commission_per_qtl * inp.quantity_quintals, 2),
                "spoilage_total": round(spoilage_per_qtl * inp.quantity_quintals, 2),
            },
            "additional_cost_per_quintal_inr": additional_per_qtl,
            "all_in_cost_per_quintal_inr": all_in_cost_per_qtl,
            "all_in_total_cost_inr": all_in_total_cost,
        }
