"""Initialize .env (if missing), database schema, and baseline reference rows."""

import os
from pathlib import Path
import secrets
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from alembic import command
from alembic.config import Config

from app.bootstrap import seed_baseline_reference_tables
from app.config import get_settings
from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401


def ensure_env_file() -> None:
    if os.environ.get("RENDER"):
        return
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
    Base.metadata.create_all(bind=engine)
    alembic_ini = BASE_DIR / "alembic.ini"
    versions_dir = BASE_DIR / "migrations" / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    if any(versions_dir.glob("*.py")):
        cfg = Config(str(alembic_ini))
        command.upgrade(cfg, "head")


def seed_reference_tables() -> None:
    db = SessionLocal()
    try:
        seed_baseline_reference_tables(db)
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
