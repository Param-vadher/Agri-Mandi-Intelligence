"""Create a timestamped backup archive of SQLite database and metadata."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest_dir = settings.backups_dir / f"backup_{ts}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    db_file = settings.data_dir / "app.db"
    if db_file.exists():
        shutil.copy2(db_file, dest_dir / "app.db")
    if settings.metadata_dir.exists():
        shutil.copytree(settings.metadata_dir, dest_dir / "metadata", dirs_exist_ok=True)
    print(f"Backup created at: {dest_dir}")


if __name__ == "__main__":
    main()
