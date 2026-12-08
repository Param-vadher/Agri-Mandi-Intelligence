"""Idempotent database schema creation and baseline/demo reference seeding."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple

from filelock import FileLock
import pandas as pd
from sqlalchemy.orm import Session, sessionmaker

from app.config import BASE_DIR, get_settings
from app.core.logger import get_logger
from app.core.security import hash_password, validate_password_strength
from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.auth import Role, User, UserRole
from app.models.workspace import Watchlist
from app.models.market import (
    Commodity,
    CommodityAlias,
    CommodityCategory,
    CommodityGrade,
    CommodityVariety,
    District,
    Mandi,
    MarketDistance,
    State,
    TransportRate,
)
from app.models.operations import (
    ApplicationSetting,
    DataSource,
    ForecastMetricRecord,
    IngestionBatch,
    RejectedRecord,
)
from app.preprocessing.regex_cleaner import DEFAULT_COMMODITY_ALIASES
from app.storage.mandi_history_store import MandiHistoryStore

logger = get_logger("agrimandi.bootstrap")

STATES_DATA: List[Tuple[str, str, str]] = [
    ("Gujarat", "GJ", "West"),
    ("Maharashtra", "MH", "West"),
    ("Karnataka", "KA", "South"),
    ("Rajasthan", "RJ", "North-West"),
    ("Madhya Pradesh", "MP", "Central"),
    ("Punjab", "PB", "North"),
    ("Haryana", "HR", "North"),
    ("Uttar Pradesh", "UP", "North"),
]

# 25 realistic Indian APMC markets across 8 priority states
MANDIS_DATA: List[Tuple[str, str, str, str, float, float]] = [
    ("GJ-RAJ-01", "Rajkot APMC", "Gujarat", "Rajkot", 22.3039, 70.8022),
    ("GJ-GON-01", "Gondal APMC", "Gujarat", "Rajkot", 21.9612, 70.7939),
    ("GJ-UNJ-01", "Unjha APMC", "Gujarat", "Mehsana", 23.8037, 72.3912),
    ("GJ-AMD-01", "Ahmedabad APMC", "Gujarat", "Ahmedabad", 23.0225, 72.5714),
    ("GJ-SUR-01", "Surat APMC", "Gujarat", "Surat", 21.1702, 72.8311),
    ("MH-LAS-01", "Lasalgaon APMC", "Maharashtra", "Nashik", 20.1436, 74.2392),
    ("MH-PUN-01", "Pune APMC", "Maharashtra", "Pune", 18.5204, 73.8567),
    ("MH-NAS-01", "Nashik APMC", "Maharashtra", "Nashik", 19.9975, 73.7898),
    ("MH-NAG-01", "Nagpur APMC", "Maharashtra", "Nagpur", 21.1458, 79.0882),
    ("KA-BLR-01", "Bengaluru APMC", "Karnataka", "Bengaluru Urban", 12.9716, 77.5946),
    ("KA-HUB-01", "Hubballi APMC", "Karnataka", "Dharwad", 15.3647, 75.1240),
    ("KA-MYS-01", "Mysuru APMC", "Karnataka", "Mysuru", 12.2958, 76.6394),
    ("RJ-JAI-01", "Jaipur APMC", "Rajasthan", "Jaipur", 26.9124, 75.7873),
    ("RJ-KOT-01", "Kota APMC", "Rajasthan", "Kota", 25.2138, 75.8648),
    ("RJ-JOD-01", "Jodhpur APMC", "Rajasthan", "Jodhpur", 26.2389, 73.0243),
    ("MP-IND-01", "Indore APMC", "Madhya Pradesh", "Indore", 22.7196, 75.8577),
    ("MP-UJJ-01", "Ujjain APMC", "Madhya Pradesh", "Ujjain", 23.1765, 75.7885),
    ("MP-BHO-01", "Bhopal APMC", "Madhya Pradesh", "Bhopal", 23.2599, 77.4126),
    ("PB-LUD-01", "Ludhiana APMC", "Punjab", "Ludhiana", 30.9010, 75.8573),
    ("PB-AMR-01", "Amritsar APMC", "Punjab", "Amritsar", 31.6340, 74.8723),
    ("HR-KAR-01", "Karnal APMC", "Haryana", "Karnal", 29.6857, 76.9905),
    ("HR-HIS-01", "Hisar APMC", "Haryana", "Hisar", 29.1492, 75.7217),
    ("UP-AGR-01", "Agra APMC", "Uttar Pradesh", "Agra", 27.1767, 78.0081),
    ("UP-LKO-01", "Lucknow APMC", "Uttar Pradesh", "Lucknow", 26.8467, 80.9462),
    ("UP-KAN-01", "Kanpur APMC", "Uttar Pradesh", "Kanpur Nagar", 26.4499, 80.3319),
]

CATEGORIES_DATA: List[Tuple[str, str, str, str]] = [
    ("Cereals", "cereals", "Staple grain crops including wheat, rice, maize, and pearl millet.", "wheat"),
    ("Vegetables", "vegetables", "Perishable horticultural vegetables like onion, potato, tomato, and garlic.", "carrot"),
    ("Pulses", "pulses", "Protein-rich legumes including chickpea and pigeon pea.", "bean"),
    ("Spices", "spices", "High-value aromatic spices including cumin, turmeric, coriander, and chilli.", "flame"),
    ("Oilseeds", "oilseeds", "Oil-bearing crops including groundnut, soybean, mustard, sesame, and castor.", "droplet"),
    ("Commercial Crops", "commercial-crops", "Industrial and cash crops including raw cotton.", "package"),
]

# (code, name, category, base_price_inr_qtl, seasonal_amp, daily_vol, spoilage_pct_day, shelf_days, hindi, gujarati, varieties)
COMMODITIES_DATA: List[Tuple[Any, ...]] = [
    ("CMD-ONN", "Onion", "Vegetables", 2150.0, 0.24, 0.030, 1.4, 21, "प्याज", "ડુંગળી", ["Red", "Nasik Red", "White"]),
    ("CMD-POT", "Potato", "Vegetables", 1680.0, 0.18, 0.024, 0.9, 35, "आलू", "બટાકા", ["Jyoti", "Kufri", "Local"]),
    ("CMD-TOM", "Tomato", "Vegetables", 2450.0, 0.35, 0.048, 3.2, 7, "टमाटर", "ટામેટા", ["Hybrid", "Desi"]),
    ("CMD-WHT", "Wheat", "Cereals", 2480.0, 0.08, 0.011, 0.1, 180, "गेहूँ", "ઘઉં", ["Lokwan", "Sharbati", "GW-496"]),
    ("CMD-RIC", "Rice", "Cereals", 3650.0, 0.09, 0.012, 0.1, 180, "चावल", "ચોખા", ["Basmati", "Sona Masoori", "IR-64"]),
    ("CMD-COT", "Cotton", "Commercial Crops", 7150.0, 0.11, 0.016, 0.15, 150, "कपास", "કપાસ", ["Shankar-6", "MCU-5"]),
    ("CMD-GRD", "Groundnut", "Oilseeds", 6150.0, 0.12, 0.017, 0.25, 120, "मूंगफली", "મગફળી", ["G-20", "Bold", "Java"]),
    ("CMD-CUM", "Cumin", "Spices", 24800.0, 0.16, 0.025, 0.15, 180, "जीरा", "જીરું", ["Unjha Bold", "Singapore-99"]),
    ("CMD-SOY", "Soybean", "Oilseeds", 4650.0, 0.11, 0.016, 0.2, 150, "सोयाबीन", "સોયાબીન", ["Yellow", "JS-335"]),
    ("CMD-MAI", "Maize", "Cereals", 2180.0, 0.10, 0.014, 0.2, 120, "मक्का", "મકાઈ", ["Yellow", "Hybrid"]),
    ("CMD-BAJ", "Bajra", "Cereals", 2320.0, 0.09, 0.013, 0.15, 150, "बाजरा", "બાજરી", ["Desi", "Hybrid"]),
    ("CMD-MUS", "Mustard", "Oilseeds", 5650.0, 0.11, 0.015, 0.15, 180, "सरसों", "રાયડો", ["Black", "Pusa Bold"]),
    ("CMD-GAR", "Garlic", "Vegetables", 8900.0, 0.22, 0.028, 0.6, 60, "लहसुन", "લસણ", ["Desi", "Ooty"]),
    ("CMD-TUR", "Turmeric", "Spices", 13200.0, 0.14, 0.020, 0.15, 240, "हल्दी", "હળદર", ["Salem", "Rajapuri"]),
    ("CMD-COR", "Coriander", "Spices", 7450.0, 0.15, 0.021, 0.2, 180, "धनिया", "ધાણા", ["Eagle", "Badami"]),
    ("CMD-CHL", "Chilli", "Spices", 15600.0, 0.18, 0.026, 0.4, 90, "लाल मिर्च", "લાલ મરચું", ["Guntur Sannam", "Teja"]),
    ("CMD-CHK", "Chickpea", "Pulses", 5850.0, 0.10, 0.014, 0.15, 180, "चना", "ચણા", ["Desi", "Kabuli"]),
    ("CMD-SES", "Sesame", "Oilseeds", 12400.0, 0.12, 0.018, 0.2, 150, "तिल", "તલ", ["White", "Black"]),
    ("CMD-CAS", "Castor", "Oilseeds", 5950.0, 0.10, 0.015, 0.1, 200, "अरंडी", "એરંડા", ["GCH-7", "Hybrid"]),
    ("CMD-PIG", "Pigeon pea", "Pulses", 9400.0, 0.12, 0.017, 0.15, 180, "तूर/अरहर", "તુવેર", ["Red", "White"]),
]

GRADES_DATA: List[Tuple[str, str, str]] = [
    ("FAQ", "Fair Average Quality (FAQ)", "Standard market-accepted wholesale grade."),
    ("Grade-A", "Grade-A Premium", "Superior size, uniformity, and low moisture content."),
    ("Medium", "Medium Grade", "Standard mid-tier commercial sorting grade."),
]

TRANSPORT_RATES_DATA: List[Tuple[str, float, float, float, float, float, str]] = [
    ("Mini Truck (Tata Ace)", 15.0, 18.0, 16.0, 16.0, 120.0, "Illustrative regional short-haul rate."),
    ("Light Commercial Vehicle (LCV 407)", 40.0, 26.0, 15.0, 15.0, 160.0, "Illustrative intra-state mandi transport."),
    ("Medium Truck (6-Wheeler)", 90.0, 38.0, 14.0, 14.0, 220.0, "Illustrative inter-district wholesale haulage."),
    ("Heavy Truck (10-Wheeler)", 160.0, 52.0, 12.0, 12.0, 280.0, "Illustrative inter-state long-haul freight."),
    ("Multi-Axle Trailer", 250.0, 68.0, 11.0, 11.0, 340.0, "Illustrative bulk corridor freight rate."),
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_road_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Synthetic road detour factor (1.26x) on top of great-circle distance, labelled synthetic."""
    straight = haversine_km(lat1, lon1, lat2, lon2)
    return round(max(12.0, straight * 1.26), 1)


def seed_baseline_reference_tables(db: Session) -> None:
    """Seed baseline RBAC roles, default settings, and configured data sources."""
    roles = [
        ("farmer", "Farmer: market prices, comparisons, transport, arbitrage, volatility, forecasts, watchlist, alerts, reports."),
        ("trader", "Trader: includes farmer features plus bulk simulation, arbitrage matrix, arrival elasticity, and advanced comparisons."),
        ("admin", "Administrator: full system, user/role management, data ingestion, model training, audit logs, and settings."),
    ]
    for name, desc in roles:
        if not db.query(Role).filter(Role.name == name).first():
            db.add(Role(name=name, description=desc))

    default_settings = [
        ("arbitrage_threshold_pct", "12.0", "Academic opportunity threshold (%) for net arbitrage margin."),
        ("volatility_low_pct", "5.0", "Project-defined low 7-day rolling volatility upper bound (%)."),
        ("volatility_high_pct", "15.0", "Project-defined high 7-day rolling volatility lower bound (%)."),
        ("demo_mode", "true", "Indicates whether demonstration synthetic dataset is active."),
        ("scheduler_hour_ist", "18", "Daily automated ingestion hour (Asia/Kolkata)."),
        ("scheduler_minute_ist", "0", "Daily automated ingestion minute (Asia/Kolkata)."),
    ]
    for key, val, desc in default_settings:
        if not db.query(ApplicationSetting).filter(ApplicationSetting.key == key).first():
            db.add(ApplicationSetting(key=key, value=val, description=desc))

    default_sources = [
        (
            "AgriMandi Synthetic Demo Generator",
            "demo",
            "https://agmarknet.gov.in/",
            True,
            False,
            "demo",
            "never_run",
            "Reproducible synthetic demonstration dataset (seed=42).",
        ),
        (
            "AGMARKNET Portal",
            "html",
            "https://agmarknet.gov.in/",
            True,
            False,
            "real",
            "never_run",
            "Official Directorate of Marketing & Inspection agricultural price portal.",
        ),
        (
            "data.gov.in Open Government Data",
            "api",
            "https://api.data.gov.in/",
            False,
            True,
            "real",
            "never_run",
            "Requires DATA_GOV_API_KEY and DATA_GOV_RESOURCE_ID in .env.",
        ),
        (
            "CEDA Ashoka Agmarknet API",
            "api",
            "https://api.ceda.ashoka.edu.in/",
            False,
            True,
            "real",
            "never_run",
            "Ashoka University CEDA agricultural market API.",
        ),
        (
            "Regional APMC Bulletin Fixture",
            "html",
            "https://apmcrajkot.com/",
            True,
            False,
            "demo",
            "never_run",
            "Permitted regional APMC HTML scraping adapter & local fixture.",
        ),
    ]
    for name, stype, url, enabled, req_key, mode, status, notes in default_sources:
        if not db.query(DataSource).filter(DataSource.name == name).first():
            db.add(
                DataSource(
                    name=name,
                    source_type=stype,
                    base_url=url,
                    is_enabled=enabled,
                    requires_api_key=req_key,
                    data_mode=mode,
                    last_status=status,
                    notes=notes,
                )
            )

    db.commit()


def seed_market_reference_tables(db: Session) -> Dict[str, Any]:
    """Seed States, Districts, Mandis, Categories, Commodities, Grades, Transport Rates, Distances."""
    state_objs: Dict[str, State] = {s.name: s for s in db.query(State).all()}
    for name, code, region in STATES_DATA:
        if name not in state_objs:
            st = State(name=name, code=code, region=region)
            db.add(st)
            db.flush()
            state_objs[name] = st

    district_objs: Dict[Tuple[int, str], District] = {
        (d.state_id, d.name): d for d in db.query(District).all()
    }
    for _, _, state_name, dist_name, _, _ in MANDIS_DATA:
        st = state_objs[state_name]
        key = (st.id, dist_name)
        if key not in district_objs:
            d = District(state_id=st.id, name=dist_name)
            db.add(d)
            db.flush()
            district_objs[key] = d

    mandi_objs: Dict[str, Mandi] = {m.market_code: m for m in db.query(Mandi).all()}
    mandis_by_name: Dict[str, Mandi] = {m.name: m for m in mandi_objs.values()}
    for code, mname, sname, dname, lat, lon in MANDIS_DATA:
        if code not in mandi_objs:
            st = state_objs[sname]
            dist = district_objs[(st.id, dname)]
            m = Mandi(
                market_code=code,
                name=mname,
                state_id=st.id,
                district_id=dist.id,
                latitude=lat,
                longitude=lon,
                coordinates_verified=False,
                is_active=True,
                is_demo=True,
                notes="Demonstration APMC identity with approximate city-center coordinates.",
            )
            db.add(m)
            db.flush()
            mandi_objs[code] = m
            mandis_by_name[mname] = m

    cat_objs: Dict[str, CommodityCategory] = {c.name: c for c in db.query(CommodityCategory).all()}
    for cname, slug, desc, icon in CATEGORIES_DATA:
        if cname not in cat_objs:
            c = CommodityCategory(name=cname, slug=slug, description=desc, icon_name=icon)
            db.add(c)
            db.flush()
            cat_objs[cname] = c

    existing_grades = {g.code for g in db.query(CommodityGrade).all()}
    for gcode, gname, gdesc in GRADES_DATA:
        if gcode not in existing_grades:
            db.add(CommodityGrade(code=gcode, display_name=gname, description=gdesc))

    comm_objs: Dict[str, Commodity] = {c.name: c for c in db.query(Commodity).all()}
    existing_varieties = {(v.commodity_id, v.name) for v in db.query(CommodityVariety).all()}
    for ccode, cname, cat_name, _, _, _, spoil, shelf, hi, gu, varieties in COMMODITIES_DATA:
        cmd = comm_objs.get(cname)
        if not cmd:
            cmd = Commodity(
                commodity_code=ccode,
                name=cname,
                hindi_name=hi,
                gujarati_name=gu,
                category_id=cat_objs[cat_name].id,
                default_unit="Quintal",
                spoilage_risk_pct_per_day=spoil,
                shelf_life_days=shelf,
                image_path=f"/static/images/commodities/{cname.lower().replace(' ', '_')}.svg",
                description=f"Wholesale agricultural market coverage for {cname} ({hi} / {gu}).",
                is_active=True,
            )
            db.add(cmd)
            db.flush()
            comm_objs[cname] = cmd
        for vname in varieties:
            if (cmd.id, vname) not in existing_varieties:
                db.add(CommodityVariety(commodity_id=cmd.id, name=vname))
                existing_varieties.add((cmd.id, vname))

    existing_aliases = {a.alias_text for a in db.query(CommodityAlias).all()}
    for alias_txt, canonical_name in DEFAULT_COMMODITY_ALIASES.items():
        cmd = comm_objs.get(canonical_name)
        if cmd and alias_txt not in existing_aliases:
            db.add(CommodityAlias(commodity_id=cmd.id, alias_text=alias_txt, language="multi", is_regex=False))
            existing_aliases.add(alias_txt)

    existing_rates = {r.vehicle_type for r in db.query(TransportRate).all()}
    for vtype, cap, rate_km, load_c, unload_c, toll_100, note in TRANSPORT_RATES_DATA:
        if vtype not in existing_rates:
            db.add(
                TransportRate(
                    vehicle_type=vtype,
                    capacity_quintals=cap,
                    rate_per_km_inr=rate_km,
                    loading_charge_per_quintal=load_c,
                    unloading_charge_per_quintal=unload_c,
                    toll_estimate_per_100km=toll_100,
                    is_illustrative=True,
                    notes=note,
                )
            )

    existing_distances = {
        (d.source_mandi_id, d.destination_mandi_id)
        for d in db.query(MarketDistance.source_mandi_id, MarketDistance.destination_mandi_id).all()
    }
    mandi_list = list(mandis_by_name.values())
    dist_rows: List[Dict[str, Any]] = []
    for src in mandi_list:
        for dst in mandi_list:
            if src.id == dst.id or src.latitude is None or src.longitude is None or dst.latitude is None or dst.longitude is None:
                continue
            km = estimate_road_distance_km(src.latitude, src.longitude, dst.latitude, dst.longitude)
            hrs = round(km / 44.0, 2)
            dist_rows.append(
                {
                    "source_market_id": src.market_code,
                    "source_mandi": src.name,
                    "destination_market_id": dst.market_code,
                    "destination_mandi": dst.name,
                    "road_distance_km": km,
                    "estimated_hours": hrs,
                    "distance_source": "synthetic_road_estimate",
                }
            )
            if (src.id, dst.id) not in existing_distances:
                db.add(
                    MarketDistance(
                        source_mandi_id=src.id,
                        destination_mandi_id=dst.id,
                        road_distance_km=km,
                        estimated_hours=hrs,
                        distance_source="synthetic_road_estimate",
                    )
                )
                existing_distances.add((src.id, dst.id))

    db.commit()
    return {
        "mandi_objs": mandis_by_name,
        "comm_objs": comm_objs,
        "dist_rows": dist_rows,
    }


def seed_demo_operational_metadata(db: Session, parquet_record_count: int) -> None:
    """Populate baseline IngestionBatch, RejectedRecord fixtures, and walk-forward metrics if empty."""
    settings = get_settings()

    if db.query(IngestionBatch).count() == 0 and parquet_record_count > 0:
        db.add(
            IngestionBatch(
                batch_id="demo_seed_initial",
                source_name="AgriMandi Synthetic Demo Generator",
                data_mode="demo",
                raw_count=parquet_record_count,
                valid_count=parquet_record_count,
                duplicate_count=0,
                rejected_count=4,
                write_elapsed_sec=0.45,
                throughput_rec_per_sec=round(parquet_record_count / 0.45, 1),
                status="completed",
                triggered_by="startup_bootstrap",
            )
        )

    if db.query(RejectedRecord).count() == 0:
        rej_csv = settings.rejected_dir / "rejected_records.csv"
        if not rej_csv.exists():
            rej_csv = settings.sample_dir / "rejected_records.csv"
        if rej_csv.exists():
            try:
                rej_df = pd.read_csv(rej_csv)
                for _, row in rej_df.iterrows():
                    db.add(
                        RejectedRecord(
                            batch_id=str(row.get("batch_id") or "demo_validation_examples"),
                            source_name=str(row.get("source_name") or "Validation Fixture"),
                            raw_payload=str(row.get("raw_payload") or "{}"),
                            rejection_reason=str(row.get("rejection_reason") or "Validation rule violation"),
                            resolved=False,
                        )
                    )
            except Exception as exc:
                logger.warning("Could not load rejected_records fixture: %s", exc)

    if db.query(ForecastMetricRecord).count() == 0:
        metrics_path = settings.sample_dir / "forecast_metrics.json"
        if metrics_path.exists():
            try:
                payload = json.loads(metrics_path.read_text(encoding="utf-8"))
                now_utc = datetime.now(timezone.utc)
                for row in payload.get("walk_forward_metrics", []):
                    if not row.get("available"):
                        continue
                    mname = str(row["model_name"])
                    comm = str(row["commodity_name"])
                    mkt = str(row["market_name"])
                    db.add(
                        ForecastMetricRecord(
                            model_key=f"{mname}:{comm}:{mkt}",
                            model_name=mname,
                            commodity_name=comm,
                            market_name=mkt,
                            horizon_days=int(row.get("horizon_days", 1)),
                            mae=float(row["mae"]),
                            rmse=float(row["rmse"]),
                            mape=float(row["mape"]) if row.get("mape") is not None else None,
                            directional_accuracy_pct=float(row["directional_accuracy_pct"]),
                            evaluated_points=int(row["evaluated_points"]),
                            recorded_at=now_utc,
                        )
                    )
            except Exception as exc:
                logger.warning("Could not load sample forecast_metrics.json: %s", exc)

    db.commit()


def bootstrap_admin_from_env(db: Session) -> None:
    """Create initial administrator from environment variables if explicitly configured."""
    settings = get_settings()
    username = (os.environ.get("ADMIN_USERNAME") or settings.ADMIN_USERNAME).strip()
    email = (os.environ.get("ADMIN_EMAIL") or settings.ADMIN_EMAIL).strip().lower()
    password = os.environ.get("ADMIN_PASSWORD") or settings.ADMIN_PASSWORD
    full_name = (os.environ.get("ADMIN_FULL_NAME") or settings.ADMIN_FULL_NAME or "System Administrator").strip()

    if not (username and email and password):
        return
    if "@" not in email:
        logger.warning("Skipping ADMIN_* bootstrap: ADMIN_EMAIL is not a valid email address.")
        return

    ok, msg = validate_password_strength(password, settings.PASSWORD_MIN_LENGTH)
    if not ok:
        logger.warning("Skipping ADMIN_* bootstrap: ADMIN_PASSWORD does not meet strength policy (%s).", msg)
        return

    admin_role = db.query(Role).filter(Role.name == "admin").first()
    if not admin_role:
        return

    existing = db.query(User).filter((User.username == username) | (User.email == email)).first()
    if existing:
        has_admin = db.query(UserRole).filter(UserRole.user_id == existing.id, UserRole.role_id == admin_role.id).first()
        if not has_admin:
            db.add(UserRole(user_id=existing.id, role_id=admin_role.id))
            db.commit()
            logger.info("Granted admin role to existing user '%s' via ADMIN_* configuration.", existing.username)
        return

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=admin_role.id))
    db.add(Watchlist(user_id=user.id, name="Administrator Watchlist"))
    db.commit()
    logger.info("Bootstrapped administrator user '%s' from environment configuration.", username)


def ensure_database_initialized(bind_engine=None) -> None:
    """Create missing schema tables and seed reference/demo records idempotently on startup."""
    settings = get_settings()
    settings.ensure_directories()

    target_engine = bind_engine or engine
    lock = FileLock(str(settings.data_dir / ".db_init.lock"), timeout=30)
    with lock:
        Base.metadata.create_all(bind=target_engine)
        SessionFactory = (
            sessionmaker(bind=target_engine, autocommit=False, autoflush=False, expire_on_commit=False, class_=Session)
            if bind_engine is not None
            else SessionLocal
        )
        db = SessionFactory()
        try:
            seed_baseline_reference_tables(db)
            bootstrap_admin_from_env(db)
            needs_market_seed = (
                db.query(CommodityCategory).count() == 0
                or db.query(Commodity).count() == 0
                or db.query(Mandi).count() == 0
                or db.query(TransportRate).count() == 0
            )
            if settings.DEMO_MODE and needs_market_seed:
                logger.info("Empty market reference tables detected; bootstrapping demonstration reference data.")
                seed_market_reference_tables(db)
                store = MandiHistoryStore()
                stats = store.get_summary_stats(data_mode="demo")
                if stats["total_records"] < 1000:
                    from scripts.seed_demo_data import main as seed_demo_main

                    db.close()
                    seed_demo_main()
                    return
                seed_demo_operational_metadata(db, stats["total_records"])
        finally:
            db.close()
