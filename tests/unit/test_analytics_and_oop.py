"""Unit tests for mandatory OOP classes, regex standardization, formulas, matrices, and Parquet storage."""

from datetime import date, timedelta
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.analytics.arbitrage_calculator import ArbitrageCalculator
from app.analytics.elasticity_analyzer import ElasticityAnalyzer
from app.analytics.transport_cost import TransportCostModel, TransportInput
from app.analytics.volatility_analyzer import VolatilityAnalyzer
from app.core.exceptions import DataValidationError
from app.crawlers.apmc_crawler import APMCCrawler
from app.crawlers.base_crawler import MandiPortalCrawler
from app.domain.entities import Commodity, MandiMarket
from app.forecasting.base_model import BaseForecastModel
from app.forecasting.model_evaluator import compute_directional_accuracy
from app.forecasting.naive_model import NaiveModel
from app.preprocessing.data_validator import DataValidator
from app.preprocessing.duplicate_handler import DuplicateHandler
from app.preprocessing.regex_cleaner import AgriRegexCleaner
from app.preprocessing.unit_converter import UnitConverter
from app.storage.mandi_history_store import MandiHistoryStore


def test_oop_abstraction_inheritance_encapsulation_composition(tmp_path: Path):
    # ABC enforcement
    assert issubclass(APMCCrawler, MandiPortalCrawler)
    assert issubclass(NaiveModel, BaseForecastModel)
    with pytest.raises(TypeError):
        MandiPortalCrawler()  # type: ignore[abstract]

    # Encapsulation & validation
    onion = Commodity("CMD-ONN", "Onion", "Vegetables", varieties=["Red"], grades=["FAQ", "Grade-A"], spoilage_risk_pct_per_day=1.5)
    assert onion.name == "Onion"
    onion.add_variety("Nasik Red")
    assert "Nasik Red" in onion.varieties
    assert onion.supports_grade("Grade-A")
    with pytest.raises(DataValidationError):
        onion.name = "   "
    with pytest.raises(DataValidationError):
        onion.spoilage_risk_pct_per_day = 80.0

    # Composition with MandiHistoryStore
    store = MandiHistoryStore(base_data_dir=tmp_path)
    store.append_records(
        [
            {
                "reporting_date": date(2026, 12, 1),
                "state": "Gujarat",
                "district": "Rajkot",
                "market_id": "GJ-RAJ-01",
                "market_name": "Rajkot APMC",
                "commodity_id": "CMD-ONN",
                "commodity_name": "Onion",
                "variety": "Red",
                "grade": "FAQ",
                "min_price": 1900.0,
                "max_price": 2300.0,
                "modal_price": 2100.0,
                "arrival_quantity": 500.0,
                "source_name": "UnitTest",
            }
        ],
        batch_id="oop_test_01",
        data_mode="demo",
    )
    mkt = MandiMarket("GJ-RAJ-01", "Rajkot APMC", "Gujarat", "Rajkot", 22.3, 70.8, history_store=store)
    assert mkt.get_latest_price("Onion", data_mode="demo") == 2100.0


def test_regex_cleaner_and_standardization_rate():
    cleaner = AgriRegexCleaner()
    assert cleaner.normalize_commodity("Ground Nut") == ("Groundnut", True)
    assert cleaner.normalize_commodity("Ground-Nut") == ("Groundnut", True)
    assert cleaner.normalize_commodity("SOYABEAN") == ("Soybean", True)
    assert cleaner.normalize_commodity("Jeera") == ("Cumin", True)
    assert cleaner.normalize_commodity("Kanda") == ("Onion", True)
    assert cleaner.normalize_commodity("UnknownExoticCrop123")[1] is False

    assert cleaner.normalize_grade("F.A.Q.") == "FAQ"
    assert cleaner.normalize_grade("Grade A") == "Grade-A"
    assert cleaner.parse_price("Rs. 2,500/-") == 2500.0
    assert cleaner.parse_price("₹2,500.50") == 2500.50
    assert cleaner.normalize_date("06/12/2026") == date(2026, 12, 6)
    assert cleaner.normalize_date("06-Dec-2026") == date(2026, 12, 6)

    rate = cleaner.compute_standardization_rate(["Ground Nut", "SOYABEAN", "Kanda", "UnknownCropXYZ"])
    assert rate["total_evaluated"] == 4
    assert rate["mapped_count"] == 3
    assert rate["standardization_rate_pct"] == 75.0


def test_unit_converter_and_separation():
    cleaner = AgriRegexCleaner()
    amt, unit_qty, unit_tok = cleaner.extract_price_and_unit("₹500 per 20 kilograms")
    assert amt == 500.0
    assert unit_qty == 20.0
    converted, ok = UnitConverter.price_to_per_quintal(amt, unit_qty, unit_tok)
    assert ok is True
    assert converted == 2500.0

    q_tonnes, ok_t = UnitConverter.quantity_to_quintals(4.5, "tonnes")
    assert ok_t is True
    assert q_tonnes == 45.0

    _, ok_bad = UnitConverter.price_to_per_quintal(100.0, 1.0, "baskets")
    assert ok_bad is False


def test_data_validator_and_duplicate_handler():
    validator = DataValidator()
    ok, _ = validator.validate_record(
        {
            "reporting_date": date(2026, 12, 5),
            "state": "Gujarat",
            "district": "Rajkot",
            "market_name": "Rajkot APMC",
            "commodity_name": "Onion",
            "min_price": 1800,
            "modal_price": 2000,
            "max_price": 2300,
            "arrival_quantity": 300,
        }
    )
    assert ok is True

    bad_order, reason = validator.validate_record(
        {
            "reporting_date": date(2026, 12, 5),
            "state": "Gujarat",
            "district": "Rajkot",
            "market_name": "Rajkot APMC",
            "commodity_name": "Onion",
            "min_price": 2500,
            "modal_price": 2000,
            "max_price": 2300,
        }
    )
    assert bad_order is False
    assert "ordering" in reason.lower()

    rec_a = {
        "reporting_date": "2026-12-05",
        "state": "Gujarat",
        "market_name": "Rajkot APMC",
        "commodity_name": "Onion",
        "variety": "Red",
        "grade": "FAQ",
        "modal_price": 2000.0,
        "source_name": "AgriMandi Synthetic Demo Generator",
        "data_mode": "demo",
    }
    rec_b = {**rec_a, "modal_price": 2050.0, "source_name": "AGMARKNET Portal"}
    deduped, dup_count = DuplicateHandler.deduplicate_records([rec_a, rec_b])
    assert dup_count == 1
    assert len(deduped) == 1
    assert deduped[0]["modal_price"] == 2050.0


def test_transport_and_arbitrage_academic_example():
    tr = TransportCostModel.calculate(
        TransportInput(quantity_quintals=50.0, distance_km=300.0, rate_per_km_inr=38.0, tolls_inr=1100.0)
    )
    # 300 * 38 + 1100 = 12500 -> / 50 = 250.0
    assert tr["total_freight_inr"] == 12500.0
    assert tr["freight_per_quintal_inr"] == 250.0

    # Compulsory academic test example:
    # Source=2000, Destination=2700, Freight=250 -> Net Advantage=450, Margin=22.5%
    calc = ArbitrageCalculator(opportunity_threshold_pct=12.0)
    res = calc.calculate_single(
        source_modal_price=2000.0,
        destination_modal_price=2700.0,
        freight_per_quintal=250.0,
        quantity_quintals=50.0,
    )
    assert res["net_advantage_per_quintal"] == 450.0
    assert res["net_margin_pct"] == 22.5
    assert res["classification"]["code"] == "above_threshold"
    assert res["break_even_destination_price"] == 2250.0


def test_numpy_arbitrage_matrix_missing_and_diagonal():
    calc = ArbitrageCalculator()
    markets = ["M1", "M2", "M3"]
    prices = np.array([2000.0, 2700.0, np.nan])
    freight = np.array(
        [
            [0.0, 250.0, 300.0],
            [250.0, 0.0, 200.0],
            [300.0, 200.0, 0.0],
        ]
    )
    res = calc.compute_profit_matrix(markets, prices, freight)
    mat_pct = res["net_margin_pct_matrix"]
    # Diagonals must be None (NaN)
    assert mat_pct[0][0] is None
    assert mat_pct[1][1] is None
    # M1 -> M2 = (2700 - 2000 - 250)/2000 * 100 = 22.5
    assert mat_pct[0][1] == 22.5
    # Missing M3 price must stay None (never converted to 0)
    assert mat_pct[0][2] is None
    assert mat_pct[2][0] is None


def test_rolling_volatility_and_elasticity():
    dates = [date(2026, 11, 1) + timedelta(days=i) for i in range(10)]
    prices = [1000, 1020, 1010, 1040, 1030, 1060, 1050, 1080, 1070, 1100]
    arrivals = [500, 480, 495, 450, 465, 420, 440, 390, 410, 370]
    df = pd.DataFrame({"reporting_date": dates, "modal_price": prices, "arrival_quantity": arrivals})

    vol = VolatilityAnalyzer()
    vres = vol.analyze_series(df, window=7)
    assert vres["available"] is True
    assert vres["latest_volatility_pct"] > 0

    insufficient = vol.analyze_series(df.head(5), window=7)
    assert insufficient["available"] is False

    elast = ElasticityAnalyzer().analyze(df)
    assert elast["available"] is True
    assert elast["academic_elasticity_slope"] < 0
    assert elast["correlation"] < 0


def test_directional_accuracy_formula():
    res = compute_directional_accuracy(
        origin_prices=[100.0, 100.0, 100.0, 100.0],
        actual_prices=[105.0, 95.0, 100.0, 110.0],
        predicted_prices=[102.0, 98.0, 100.0, 90.0],
    )
    # 3 out of 4 match direction (+1, -1, 0, mismatch)
    assert res["evaluated_points"] == 4
    assert res["correct_direction_count"] == 3
    assert res["directional_accuracy_pct"] == 75.0


def test_parquet_append_and_throughput(tmp_path: Path):
    store = MandiHistoryStore(base_data_dir=tmp_path)
    rows = [
        {
            "reporting_date": date(2026, 12, 1) + timedelta(days=i % 5),
            "state": "Gujarat",
            "district": "Rajkot",
            "market_id": f"M-{i % 3}",
            "market_name": f"Mandi {i % 3}",
            "commodity_id": "C-1",
            "commodity_name": "Onion",
            "variety": f"Var-{i}",
            "grade": "FAQ",
            "min_price": 1800.0,
            "max_price": 2200.0,
            "modal_price": 2000.0,
            "arrival_quantity": 250.0,
            "source_name": "Pytest",
        }
        for i in range(150)
    ]
    w1 = store.append_records(rows, batch_id="b1", data_mode="demo")
    assert w1["appended_count"] == 150
    assert w1["throughput_rec_per_sec"] > 0
    # Re-appending exact same records must be deduplicated to 0 new records
    w2 = store.append_records(rows, batch_id="b2", data_mode="demo")
    assert w2["appended_count"] == 0
    assert w2["duplicate_count"] == 150
