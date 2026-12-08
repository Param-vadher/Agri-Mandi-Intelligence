"""Agricultural commodities, markets, states, districts, transport rates, and distances."""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utcnow
from app.database import Base


class State(Base):
    __tablename__ = "states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class District(Base):
    __tablename__ = "districts"
    __table_args__ = (UniqueConstraint("state_id", "name", name="uq_state_district"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("states.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    state: Mapped["State"] = relationship("State", lazy="selectin")


class Mandi(Base):
    __tablename__ = "mandis"
    __table_args__ = (Index("ix_mandis_state_name", "state_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    state_id: Mapped[int] = mapped_column(ForeignKey("states.id"), nullable=False, index=True)
    district_id: Mapped[int] = mapped_column(ForeignKey("districts.id"), nullable=False, index=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coordinates_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    apmc_portal_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    state: Mapped["State"] = relationship("State", lazy="selectin")
    district: Mapped["District"] = relationship("District", lazy="selectin")


class CommodityCategory(Base):
    __tablename__ = "commodity_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    icon_name: Mapped[str] = mapped_column(String(64), default="sprout", nullable=False)


class Commodity(Base):
    __tablename__ = "commodities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    commodity_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    hindi_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    gujarati_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("commodity_categories.id"), nullable=False, index=True
    )
    default_unit: Mapped[str] = mapped_column(String(24), default="Quintal", nullable=False)
    spoilage_risk_pct_per_day: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    shelf_life_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    category: Mapped["CommodityCategory"] = relationship("CommodityCategory", lazy="selectin")


class CommodityAlias(Base):
    __tablename__ = "commodity_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    commodity_id: Mapped[int] = mapped_column(
        ForeignKey("commodities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alias_text: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    is_regex: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    commodity: Mapped["Commodity"] = relationship("Commodity", lazy="selectin")


class CommodityVariety(Base):
    __tablename__ = "commodity_varieties"
    __table_args__ = (UniqueConstraint("commodity_id", "name", name="uq_commodity_variety"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    commodity_id: Mapped[int] = mapped_column(
        ForeignKey("commodities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CommodityGrade(Base):
    __tablename__ = "commodity_grades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)


class TransportRate(Base):
    __tablename__ = "transport_rates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vehicle_type: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    capacity_quintals: Mapped[float] = mapped_column(Float, nullable=False)
    rate_per_km_inr: Mapped[float] = mapped_column(Float, nullable=False)
    loading_charge_per_quintal: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    unloading_charge_per_quintal: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
    toll_estimate_per_100km: Mapped[float] = mapped_column(Float, default=180.0, nullable=False)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)


class MarketDistance(Base):
    __tablename__ = "market_distances"
    __table_args__ = (
        UniqueConstraint("source_mandi_id", "destination_mandi_id", name="uq_mandi_pair_distance"),
        Index("ix_distance_lookup", "source_mandi_id", "destination_mandi_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_mandi_id: Mapped[int] = mapped_column(
        ForeignKey("mandis.id", ondelete="CASCADE"), nullable=False
    )
    destination_mandi_id: Mapped[int] = mapped_column(
        ForeignKey("mandis.id", ondelete="CASCADE"), nullable=False
    )
    road_distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    distance_source: Mapped[str] = mapped_column(String(32), default="synthetic_road_estimate", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
