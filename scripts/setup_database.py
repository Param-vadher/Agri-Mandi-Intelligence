"""Initialize .env (if missing), database schema, and baseline reference rows."""

from pathlib import Path
import secrets
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from alembic import command
from alembic.config import Config

from app.config import get_settings
from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.auth import Role
from app.models.operations import ApplicationSetting, DataSource


def ensure_env_file() -> None:
    env_path = BASE_DIR / ".env"
    example_path = BASE_DIR / ".env.example"
    if env_path.exists():
        return
    if example_path.exists():
        content = example_path.read_text(encoding="utf-8")
        content = content.replace(
            "CHANGE_ME_GENERATE_SECURE_RANDOM_SECRET_KEY_AT_LEAST_32_CHARS",
            secrets.token_hex(32),
        )
        env_path.write_text(content, encoding="utf-8")
        print("Created .env with a generated random SECRET_KEY.")


def run_migrations() -> None:
    alembic_ini = BASE_DIR / "alembic.ini"
    versions_dir = BASE_DIR / "migrations" / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    if any(versions_dir.glob("*.py")):
        cfg = Config(str(alembic_ini))
        command.upgrade(cfg, "head")
    else:
        Base.metadata.create_all(bind=engine)


def seed_reference_tables() -> None:
    db = SessionLocal()
    try:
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
    finally:
        db.close()


def main() -> None:
    ensure_env_file()
    settings = get_settings()
    settings.ensure_directories()
    run_migrations()
    seed_reference_tables()
    print("Database and baseline reference tables initialized successfully.")


if __name__ == "__main__":
    main()
