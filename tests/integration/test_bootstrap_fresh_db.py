"""Regression tests verifying zero-state database creation and idempotent seeding for deployments."""

from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

from app.bootstrap import ensure_database_initialized
from app.config import Settings
from app.core.security import verify_password
from app.models.auth import Role, User
from app.models.market import Commodity, CommodityCategory, Mandi, MarketDistance, State, TransportRate
from app.models.operations import DataSource, ForecastMetricRecord, IngestionBatch


def test_fresh_sqlite_database_bootstraps_tables_and_demo_data(tmp_path: Path):
    db_file = tmp_path / "fresh_render.db"
    temp_engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)

    try:
        assert "commodity_categories" not in inspect(temp_engine).get_table_names()

        ensure_database_initialized(bind_engine=temp_engine)

        tables = set(inspect(temp_engine).get_table_names())
        for expected in (
            "commodity_categories",
            "commodities",
            "mandis",
            "states",
            "transport_rates",
            "market_distances",
            "roles",
            "users",
            "data_sources",
            "application_settings",
            "ingestion_batches",
            "forecast_metrics",
        ):
            assert expected in tables

        SessionTmp = sessionmaker(bind=temp_engine, class_=Session)
        with SessionTmp() as db:
            cat_count = db.query(CommodityCategory).count()
            comm_count = db.query(Commodity).count()
            mandi_count = db.query(Mandi).count()
            state_count = db.query(State).count()
            rate_count = db.query(TransportRate).count()
            dist_count = db.query(MarketDistance).count()
            role_count = db.query(Role).count()
            source_count = db.query(DataSource).count()
            batch_count = db.query(IngestionBatch).count()
            fc_count = db.query(ForecastMetricRecord).count()

        assert cat_count == 6
        assert comm_count == 20
        assert mandi_count == 25
        assert state_count == 8
        assert rate_count == 5
        assert dist_count == 25 * 24
        assert role_count == 3
        assert source_count >= 5
        assert batch_count >= 1
        assert fc_count > 0

        # Running bootstrap a second time must be completely idempotent
        ensure_database_initialized(bind_engine=temp_engine)
        with SessionTmp() as db:
            assert db.query(CommodityCategory).count() == cat_count
            assert db.query(Commodity).count() == comm_count
            assert db.query(Mandi).count() == mandi_count
            assert db.query(MarketDistance).count() == dist_count
            assert db.query(Role).count() == role_count
    finally:
        temp_engine.dispose()


def test_settings_normalizes_postgres_url_and_render_origin(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://agrimandi-app.onrender.com/")
    cfg = Settings(DATABASE_URL="postgres://user:pass@localhost:5432/agrimandi")
    assert cfg.DATABASE_URL == "postgresql://user:pass@localhost:5432/agrimandi"
    assert "https://agrimandi-app.onrender.com" in cfg.allowed_origins_list


def test_bootstrap_admin_from_env_idempotent(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "admin_boot.db"
    temp_engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    try:
        monkeypatch.setenv("ADMIN_USERNAME", "cloud_admin")
        monkeypatch.setenv("ADMIN_EMAIL", "admin@agrimandi.example")
        monkeypatch.setenv("ADMIN_PASSWORD", "CloudAdmin@2026")
        ensure_database_initialized(bind_engine=temp_engine)
        ensure_database_initialized(bind_engine=temp_engine)

        SessionTmp = sessionmaker(bind=temp_engine, class_=Session)
        with SessionTmp() as db:
            users = db.query(User).filter(User.username == "cloud_admin").all()
            assert len(users) == 1
            assert users[0].has_role("admin")
            assert verify_password("CloudAdmin@2026", users[0].password_hash)
    finally:
        temp_engine.dispose()
