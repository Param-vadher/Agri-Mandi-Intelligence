"""Reproducible synthetic demonstration data generator (fixed seed=42)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
import uuid

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.bootstrap import (
    CATEGORIES_DATA,
    COMMODITIES_DATA,
    GRADES_DATA,
    MANDIS_DATA,
    STATES_DATA,
    TRANSPORT_RATES_DATA,
    seed_market_reference_tables,
)
from app.config import get_settings
from app.crawlers.apmc_crawler import APMCCrawler
from app.database import SessionLocal
from app.models.operations import IngestionBatch, RejectedRecord
from app.preprocessing.data_validator import DataValidator
from app.preprocessing.regex_cleaner import AgriRegexCleaner, DEFAULT_COMMODITY_ALIASES
from app.preprocessing.unit_converter import UnitConverter
from app.storage.mandi_history_store import MandiHistoryStore
from scripts.setup_database import main as setup_db_main


def generate_sample_raw_fixtures(sample_dir: Path) -> None:
    """Create raw_mandi_prices.json and raw_apmc_bulletin.html for regex/scraper demos."""
    raw_examples = [
        {
            "reporting_date": "06/12/2026",
            "state": "Gujarat",
            "district": "Rajkot",
            "market_name": "Rajkot APMC",
            "commodity_name": "Ground Nut",
            "variety": "G-20",
            "grade": "F.A.Q.",
            "min_price": "Rs. 5,900/-",
            "max_price": "₹6,450.00",
            "modal_price": "Rs. 6,210/-",
            "arrival_quantity": "840 Quintals",
        },
        {
            "reporting_date": "06-Dec-2026",
            "state": "Gujarat",
            "district": "Rajkot",
            "market_name": "Gondal APMC",
            "commodity_name": "Ground-Nut",
            "variety": "Bold",
            "grade": "Grade A",
            "min_price": "₹1,220 per 20 kg",
            "max_price": "₹1,310 per 20 kg",
            "modal_price": "₹1,260 per 20 kg",
            "arrival_quantity": "42 Tonnes",
        },
        {
            "reporting_date": "2026-12-06",
            "state": "Madhya Pradesh",
            "district": "Indore",
            "market_name": "Indore APMC",
            "commodity_name": "SOYABEAN",
            "variety": "Yellow",
            "grade": "F.A.Q.",
            "min_price": "Rs. 4,480.50/-",
            "max_price": "Rs. 4,820.00/-",
            "modal_price": "₹4,675.00",
            "arrival_quantity": "1250 qtl",
        },
        {
            "reporting_date": "06/12/2026",
            "state": "Maharashtra",
            "district": "Nashik",
            "market_name": "Lasalgaon APMC",
            "commodity_name": "Kanda",
            "variety": "Nasik Red",
            "grade": "Grade A",
            "min_price": "₹1,850",
            "max_price": "₹2,420",
            "modal_price": "₹2,180",
            "arrival_quantity": "3,450 Quintal",
        },
        {
            "reporting_date": "06/12/2026",
            "state": "Gujarat",
            "district": "Mehsana",
            "market_name": "Unjha APMC",
            "commodity_name": "Jeera",
            "variety": "Unjha Bold",
            "grade": "Grade-A",
            "min_price": "Rs. 23,500/-",
            "max_price": "Rs. 26,400/-",
            "modal_price": "Rs. 25,150/-",
            "arrival_quantity": "310 qtls",
        },
        {
            "reporting_date": "06/12/2026",
            "state": "Rajasthan",
            "district": "Jaipur",
            "market_name": "Jaipur APMC",
            "commodity_name": "Sarson",
            "variety": "Black",
            "grade": "F.A.Q.",
            "min_price": "₹5,420",
            "max_price": "₹5,890",
            "modal_price": "₹5,660",
            "arrival_quantity": "690 qtl",
        },
        {
            "reporting_date": "06/12/2026",
            "state": "Punjab",
            "district": "Ludhiana",
            "market_name": "Ludhiana APMC",
            "commodity_name": "Gehu",
            "variety": "Lokwan",
            "grade": "FAQ",
            "min_price": "₹2,410",
            "max_price": "₹2,590",
            "modal_price": "₹2,510",
            "arrival_quantity": "22000 kg",
        },
        {
            "reporting_date": "06/12/2026",
            "state": "Gujarat",
            "district": "Ahmedabad",
            "market_name": "Ahmedabad APMC",
            "commodity_name": "Dungri",
            "variety": "Red",
            "grade": "Medium",
            "min_price": "₹500 per 20 kg",
            "max_price": "₹560 per 20 kg",
            "modal_price": "₹530 per 20 kg",
            "arrival_quantity": "1500 Quintals",
        },
    ]
    (sample_dir / "raw_mandi_prices.json").write_text(json.dumps(raw_examples, indent=2, ensure_ascii=False), encoding="utf-8")

    html_fixture = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="apmc-state" content="Gujarat">
  <meta name="apmc-district" content="Rajkot">
  <meta name="apmc-market" content="Rajkot APMC">
  <title>Synthetic Regional APMC Daily Price Bulletin (Demo Fixture)</title>
</head>
<body>
  <h1>Regional APMC Daily Wholesale Price Bulletin (Synthetic Demo Fixture)</h1>
  <table class="apmc-price-table">
    <thead>
      <tr>
        <th>Date</th><th>Mandi</th><th>Commodity</th><th>Variety</th><th>Grade</th>
        <th>Min Price</th><th>Max Price</th><th>Modal Price</th><th>Arrivals</th>
      </tr>
    </thead>
    <tbody>
      <tr><td>06/12/2026</td><td>Rajkot APMC</td><td>Ground Nut</td><td>G-20</td><td>F.A.Q.</td><td>Rs. 5,920/-</td><td>Rs. 6,410/-</td><td>Rs. 6,190/-</td><td>910 qtl</td></tr>
      <tr><td>06/12/2026</td><td>Rajkot APMC</td><td>Kapas</td><td>Shankar-6</td><td>Grade A</td><td>₹6,950</td><td>₹7,450</td><td>₹7,220</td><td>1,240 Quintals</td></tr>
      <tr><td>06/12/2026</td><td>Gondal APMC</td><td>Dungri</td><td>Red</td><td>F.A.Q.</td><td>₹1,820</td><td>₹2,380</td><td>₹2,110</td><td>1,650 qtl</td></tr>
      <tr><td>06/12/2026</td><td>Unjha APMC</td><td>Jeera</td><td>Unjha Bold</td><td>Grade A</td><td>Rs. 24,100/-</td><td>Rs. 26,300/-</td><td>Rs. 25,200/-</td><td>380 qtl</td></tr>
    </tbody>
  </table>
</body>
</html>
"""
    (sample_dir / "raw_apmc_bulletin.html").write_text(html_fixture, encoding="utf-8")


def main() -> None:
    setup_db_main()
    settings = get_settings()
    settings.ensure_directories()

    rng = np.random.default_rng(42)
    db = SessionLocal()
    try:
        # 1-5. Seed States, Districts, Mandis, Categories, Grades, Commodities, Transport Rates, Distances
        seed_res = seed_market_reference_tables(db)
        dist_rows = seed_res["dist_rows"]

        # 6. Export SQLite reference tables to data/sample/*.csv and json
        sample_dir = settings.sample_dir
        pd.DataFrame([{"name": s[0], "code": s[1], "region": s[2]} for s in STATES_DATA]).to_csv(
            sample_dir / "states.csv", index=False
        )
        pd.DataFrame(
            [{"state": sname, "district": dname} for _, _, sname, dname, _, _ in MANDIS_DATA]
        ).drop_duplicates().to_csv(sample_dir / "districts.csv", index=False)
        pd.DataFrame(
            [
                {
                    "market_id": code,
                    "market_name": mname,
                    "state": sname,
                    "district": dname,
                    "latitude": lat,
                    "longitude": lon,
                    "coordinates_verified": False,
                    "is_demo": True,
                }
                for code, mname, sname, dname, lat, lon in MANDIS_DATA
            ]
        ).to_csv(sample_dir / "mandis.csv", index=False)
        pd.DataFrame(
            [{"name": c[0], "slug": c[1], "description": c[2]} for c in CATEGORIES_DATA]
        ).to_csv(sample_dir / "commodity_categories.csv", index=False)
        pd.DataFrame(
            [
                {
                    "commodity_id": c[0],
                    "commodity_name": c[1],
                    "category": c[2],
                    "default_unit": "Quintal",
                    "spoilage_risk_pct_per_day": c[6],
                    "shelf_life_days": c[7],
                    "hindi_name": c[8],
                    "gujarati_name": c[9],
                }
                for c in COMMODITIES_DATA
            ]
        ).to_csv(sample_dir / "commodities.csv", index=False)
        pd.DataFrame(
            [{"commodity_name": c[1], "variety": v} for c in COMMODITIES_DATA for v in c[10]]
        ).to_csv(sample_dir / "commodity_varieties.csv", index=False)
        pd.DataFrame(
            [{"code": g[0], "display_name": g[1], "description": g[2]} for g in GRADES_DATA]
        ).to_csv(sample_dir / "commodity_grades.csv", index=False)
        (sample_dir / "commodity_aliases.json").write_text(
            json.dumps({"aliases": DEFAULT_COMMODITY_ALIASES}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        pd.DataFrame(
            [
                {
                    "vehicle_type": t[0],
                    "capacity_quintals": t[1],
                    "rate_per_km_inr": t[2],
                    "loading_per_qtl_inr": t[3],
                    "unloading_per_qtl_inr": t[4],
                    "toll_per_100km_inr": t[5],
                    "is_illustrative": True,
                    "notes": t[6],
                }
                for t in TRANSPORT_RATES_DATA
            ]
        ).to_csv(sample_dir / "transport_rates.csv", index=False)
        pd.DataFrame(dist_rows).to_csv(sample_dir / "market_distances.csv", index=False)

        generate_sample_raw_fixtures(sample_dir)

        # Deterministic arbitrage scenarios file (including exact academic test case)
        scenarios = [
            {
                "scenario_name": "Academic Unit Test Baseline",
                "commodity": "Onion",
                "source_mandi": "Lasalgaon APMC",
                "destination_mandi": "Ahmedabad APMC",
                "source_modal_price_inr": 2000.0,
                "destination_modal_price_inr": 2700.0,
                "freight_per_quintal_inr": 250.0,
                "expected_net_advantage_inr": 450.0,
                "expected_net_margin_pct": 22.5,
                "classification": "Above academic opportunity threshold (>12%)",
            },
            {
                "scenario_name": "Positive Below Threshold",
                "commodity": "Wheat",
                "source_mandi": "Indore APMC",
                "destination_mandi": "Pune APMC",
                "source_modal_price_inr": 2400.0,
                "destination_modal_price_inr": 2800.0,
                "freight_per_quintal_inr": 220.0,
                "expected_net_advantage_inr": 180.0,
                "expected_net_margin_pct": 7.5,
                "classification": "Positive margin below threshold (0% - 12%)",
            },
            {
                "scenario_name": "Break-Even Scenario",
                "commodity": "Potato",
                "source_mandi": "Agra APMC",
                "destination_mandi": "Jaipur APMC",
                "source_modal_price_inr": 1600.0,
                "destination_modal_price_inr": 1800.0,
                "freight_per_quintal_inr": 200.0,
                "expected_net_advantage_inr": 0.0,
                "expected_net_margin_pct": 0.0,
                "classification": "Break-even (0%)",
            },
            {
                "scenario_name": "Negative Spread After Freight",
                "commodity": "Soybean",
                "source_mandi": "Ujjain APMC",
                "destination_mandi": "Bengaluru APMC",
                "source_modal_price_inr": 4600.0,
                "destination_modal_price_inr": 4850.0,
                "freight_per_quintal_inr": 420.0,
                "expected_net_advantage_inr": -170.0,
                "expected_net_margin_pct": -3.7,
                "classification": "Negative estimated margin (<0%)",
            },
        ]
        pd.DataFrame(scenarios).to_csv(sample_dir / "arbitrage_scenarios.csv", index=False)

        # 7. Generate 365 days of synthetic historical records (~65,000 records)
        store = MandiHistoryStore()
        existing_demo = store.get_summary_stats(data_mode="demo")
        if existing_demo["total_records"] < 10000:
            end_d = date(2026, 12, 6)
            num_days = 365
            start_d = end_d - timedelta(days=num_days - 1)
            dates = [start_d + timedelta(days=i) for i in range(num_days)]

            # Assign 8 commodities per mandi deterministically (plus core Onion/Potato/Tomato/Wheat everywhere)
            core_commodities = COMMODITIES_DATA[:4]
            other_commodities = COMMODITIES_DATA[4:]

            records = []
            collected_ts = datetime.now(timezone.utc).isoformat()
            batch_id = f"demo_seed_{uuid.uuid4().hex[:10]}"

            for m_idx, (mcode, mname, sname, dname, _, _) in enumerate(MANDIS_DATA):
                # State/market regional price factor (creates genuine spatial spreads for arbitrage!)
                market_bias = -0.14 + 0.013 * m_idx + rng.normal(0, 0.03)
                chosen_others = [other_commodities[(m_idx * 3 + k) % len(other_commodities)] for k in range(5)]
                mandi_comms = core_commodities + chosen_others

                for c_tuple in mandi_comms:
                    ccode, cname, _, base_p, seas_amp, daily_vol, _, _, _, _, varieties = c_tuple
                    variety = varieties[m_idx % len(varieties)]
                    grade = "FAQ" if (m_idx % 3 != 1) else "Grade-A"
                    grade_mult = 1.07 if grade == "Grade-A" else 1.0

                    # Generate autocorrelated AR(1) log-price path + seasonal wave + supply shock
                    price = base_p * (1.0 + market_bias) * grade_mult
                    phase = rng.uniform(0, 2 * math.pi)
                    base_arrival = rng.uniform(220.0, 1450.0)

                    for day_idx, rep_d in enumerate(dates):
                        # ~4% realistic missing market holiday / non-reporting days
                        if rep_d.weekday() == 6 and rng.random() < 0.72:
                            continue
                        if rng.random() < 0.03:
                            continue

                        seasonal = 1.0 + seas_amp * math.sin(2.0 * math.pi * (day_idx / 365.0) + phase)
                        # Arrival fluctuates inversely with price shock
                        arrival_shock = rng.normal(0, 0.22)
                        arrival_qty = max(25.0, round(base_arrival * seasonal * (1.0 + arrival_shock), 1))

                        # Supply-price inverse link + random walk + occasional spike
                        spike = 0.0
                        if rng.random() < 0.012:
                            spike = rng.choice([-0.09, 0.11])

                        ret = -0.18 * arrival_shock * daily_vol + rng.normal(0.0002, daily_vol) + spike
                        target_anchor = base_p * (1.0 + market_bias) * grade_mult * seasonal
                        # Mean-reverting log adjustment
                        price = price * math.exp(ret) * 0.88 + target_anchor * 0.12
                        modal_p = round(max(150.0, price), 2)
                        spread_low = rng.uniform(0.03, 0.08)
                        spread_high = rng.uniform(0.03, 0.09)
                        min_p = round(modal_p * (1.0 - spread_low), 2)
                        max_p = round(modal_p * (1.0 + spread_high), 2)

                        records.append(
                            {
                                "reporting_date": rep_d,
                                "state": sname,
                                "district": dname,
                                "market_id": mcode,
                                "market_name": mname,
                                "commodity_id": ccode,
                                "commodity_name": cname,
                                "variety": variety,
                                "grade": grade,
                                "min_price": min_p,
                                "max_price": max_p,
                                "modal_price": modal_p,
                                "price_unit": "INR/Quintal",
                                "arrival_quantity": arrival_qty,
                                "arrival_unit": "Quintal",
                                "source_name": "AgriMandi Synthetic Demo Generator",
                                "source_url": "https://agmarknet.gov.in/",
                                "collected_at": collected_ts,
                            }
                        )

            # Validate & append in bounded chunks
            validator = DataValidator()
            valid_recs, rejected_recs = validator.validate_batch(records)
            write_res = store.append_records(valid_recs, batch_id=batch_id, data_mode="demo")

            db.add(
                IngestionBatch(
                    batch_id=batch_id,
                    source_name="AgriMandi Synthetic Demo Generator",
                    data_mode="demo",
                    raw_count=len(records),
                    valid_count=write_res["appended_count"],
                    duplicate_count=write_res["duplicate_count"],
                    rejected_count=len(rejected_recs),
                    write_elapsed_sec=write_res["write_elapsed_sec"],
                    throughput_rec_per_sec=write_res["throughput_rec_per_sec"],
                    status="completed",
                    triggered_by="seed_demo_data",
                )
            )
            db.commit()
            print(
                f"Generated {write_res['appended_count']} synthetic historical records in "
                f"{write_res['write_elapsed_sec']:.3f}s ({write_res['throughput_rec_per_sec']:.1f} rec/s)."
            )
        else:
            print(f"Demo Parquet store already populated with {existing_demo['total_records']} records.")

        # 8. Export consolidated mandi_prices.parquet, mandi_prices.csv, mandi_arrivals.csv
        full_df = store.query_prices(data_mode="demo")
        full_df.to_csv(sample_dir / "mandi_prices.csv", index=False)
        full_df[
            ["reporting_date", "state", "district", "market_name", "commodity_name", "arrival_quantity", "arrival_unit"]
        ].to_csv(sample_dir / "mandi_arrivals.csv", index=False)
        store.export_consolidated_parquet(sample_dir / "mandi_prices.parquet", data_mode="demo")

        # 9. Process raw messy JSON & HTML fixture via AgriRegexCleaner + APMCCrawler + DataValidator
        cleaner = AgriRegexCleaner()
        raw_items = json.loads((sample_dir / "raw_mandi_prices.json").read_text(encoding="utf-8"))
        apmc_items = APMCCrawler().fetch_records(html_fixture_path=sample_dir / "raw_apmc_bulletin.html")
        combined_raw = raw_items + apmc_items
        cleaned_fixture_records = []
        for r in combined_raw:
            cname, _ = cleaner.normalize_commodity(r.get("commodity_name"))
            grade = cleaner.normalize_grade(r.get("grade"))
            variety = cleaner.normalize_variety(r.get("variety"))
            rep_d = cleaner.normalize_date(r.get("reporting_date"))
            min_amt, min_uq, min_u = cleaner.extract_price_and_unit(r.get("min_price"))
            max_amt, max_uq, max_u = cleaner.extract_price_and_unit(r.get("max_price"))
            mod_amt, mod_uq, mod_u = cleaner.extract_price_and_unit(r.get("modal_price"))
            min_p, ok_u1 = UnitConverter.price_to_per_quintal(min_amt, min_uq, min_u)
            max_p, ok_u2 = UnitConverter.price_to_per_quintal(max_amt, max_uq, max_u)
            mod_p, ok_u3 = UnitConverter.price_to_per_quintal(mod_amt, mod_uq, mod_u)
            arr_qty, arr_u = cleaner.parse_quantity_and_unit(r.get("arrival_quantity"))
            arr_qtl, ok_au = UnitConverter.quantity_to_quintals(arr_qty, arr_u)
            cleaned_fixture_records.append(
                {
                    "reporting_date": rep_d,
                    "state": r.get("state"),
                    "district": r.get("district"),
                    "market_id": "FIXTURE",
                    "market_name": r.get("market_name"),
                    "commodity_id": "FIXTURE",
                    "commodity_name": cname,
                    "variety": variety,
                    "grade": grade,
                    "min_price": min_p,
                    "max_price": max_p,
                    "modal_price": mod_p,
                    "arrival_quantity": arr_qtl,
                    "source_name": r.get("source_name", "Regional APMC Bulletin"),
                    "source_url": r.get("source_url", "https://apmcrajkot.com/"),
                    "unknown_unit_flagged": not (ok_u1 and ok_u2 and ok_u3 and ok_au),
                }
            )
        fixture_valid, _ = DataValidator().validate_batch(cleaned_fixture_records)
        if fixture_valid:
            store.append_records(fixture_valid, batch_id="demo_fixture_001", data_mode="demo")

        # 10. Create explicit rejected_records.csv examples & DB rows
        bad_examples = [
            {
                "reporting_date": "2026-12-06",
                "state": "Gujarat",
                "district": "Rajkot",
                "market_name": "Rajkot APMC",
                "commodity_name": "Onion",
                "min_price": 2600.0,
                "modal_price": 2100.0,
                "max_price": 2400.0,
                "arrival_quantity": 500.0,
            },
            {
                "reporting_date": "2026-12-06",
                "state": "Maharashtra",
                "district": "Nashik",
                "market_name": "Lasalgaon APMC",
                "commodity_name": "Tomato",
                "min_price": -150.0,
                "modal_price": 1200.0,
                "max_price": 1400.0,
                "arrival_quantity": 200.0,
            },
            {
                "reporting_date": "2026-12-06",
                "state": "Punjab",
                "district": "Ludhiana",
                "market_name": "",
                "commodity_name": "Wheat",
                "min_price": 2300.0,
                "modal_price": 2450.0,
                "max_price": 2550.0,
                "arrival_quantity": 900.0,
            },
            {
                "reporting_date": "2026-12-06",
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "market_name": "Bengaluru APMC",
                "commodity_name": "Potato",
                "min_price": 1500.0,
                "modal_price": 1700.0,
                "max_price": 1900.0,
                "arrival_quantity": -40.0,
            },
        ]
        _, rejected_examples = DataValidator().validate_batch(bad_examples)
        rej_rows = []
        for idx, rej in enumerate(rejected_examples):
            rej_rows.append(
                {
                    "batch_id": "demo_validation_examples",
                    "source_name": "Validation Fixture",
                    "rejection_reason": rej["rejection_reason"],
                    "raw_payload": json.dumps(rej["raw_payload"]),
                }
            )
            if db.query(RejectedRecord).filter(RejectedRecord.batch_id == "demo_validation_examples").count() < len(rejected_examples):
                db.add(
                    RejectedRecord(
                        batch_id="demo_validation_examples",
                        source_name="Validation Fixture",
                        raw_payload=json.dumps(rej["raw_payload"]),
                        rejection_reason=rej["rejection_reason"],
                        resolved=False,
                    )
                )
        db.commit()
        pd.DataFrame(rej_rows).to_csv(sample_dir / "rejected_records.csv", index=False)
        pd.DataFrame(rej_rows).to_csv(settings.rejected_dir / "rejected_records.csv", index=False)

        # 11. Write dataset_manifest.json and data_sources.json
        stats = store.get_summary_stats(data_mode="demo")
        manifest = {
            "project": "AgriMandi Intelligence",
            "data_mode": "demo",
            "synthetic_seed": 42,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "All historical prices, arrivals, and road distance estimates in demo mode are synthetic and generated solely for educational demonstration.",
            "summary": stats,
        }
        (settings.metadata_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (sample_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        sources_doc = {
            "configured_sources": [
                {
                    "name": "AgriMandi Synthetic Demo Generator",
                    "type": "demo",
                    "url": "https://agmarknet.gov.in/",
                    "notes": "Reproducible synthetic dataset (seed=42) covering 25 mandis, 20 commodities, 8 states.",
                },
                {
                    "name": "AGMARKNET Portal",
                    "type": "html",
                    "url": "https://agmarknet.gov.in/",
                    "notes": "Official agricultural marketing information portal.",
                },
                {
                    "name": "data.gov.in Open Government Data",
                    "type": "api",
                    "url": "https://www.data.gov.in/",
                    "notes": "Requires DATA_GOV_API_KEY and DATA_GOV_RESOURCE_ID.",
                },
                {
                    "name": "CEDA Ashoka Agmarknet API",
                    "type": "api",
                    "url": "https://api.ceda.ashoka.edu.in/documentation/",
                    "notes": "Requires CEDA_API_KEY.",
                },
                {
                    "name": "e-NAM",
                    "type": "reference",
                    "url": "https://www.enam.gov.in/",
                    "notes": "National Agriculture Market portal reference.",
                },
            ]
        }
        (settings.metadata_dir / "data_sources.json").write_text(json.dumps(sources_doc, indent=2), encoding="utf-8")
        (sample_dir / "data_sources.json").write_text(json.dumps(sources_doc, indent=2), encoding="utf-8")
        print("All demonstration datasets and sample files generated successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
