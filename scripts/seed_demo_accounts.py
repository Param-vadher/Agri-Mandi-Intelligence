"""Optional local script to create Farmer and Trader demo accounts with generated passwords."""

from pathlib import Path
import secrets
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.core.security import hash_password
from app.database import SessionLocal
from app.models.auth import Role, User, UserRole
from app.models.workspace import Watchlist


def create_demo_user(db, username: str, email: str, full_name: str, role_name: str) -> None:
    if db.query(User).filter(User.username == username).first():
        print(f"User '{username}' already exists (skipping).")
        return

    raw_password = f"Agri@{secrets.token_urlsafe(9)}"
    role = db.query(Role).filter(Role.name == role_name).first()
    if not role:
        raise RuntimeError(f"Role '{role_name}' missing. Run scripts/setup_database.py first.")

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        password_hash=hash_password(raw_password),
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.add(Watchlist(user_id=user.id, name=f"{full_name} Watchlist"))
    db.commit()
    print(f"Created {role_name} account -> username: {username} | email: {email} | password: {raw_password}")


def main() -> None:
    db = SessionLocal()
    try:
        create_demo_user(db, "demo_farmer", "farmer@agrimandi.local", "Ramesh Patel (Demo Farmer)", "farmer")
        create_demo_user(db, "demo_trader", "trader@agrimandi.local", "Vikram Desai (Demo Trader)", "trader")
    finally:
        db.close()


if __name__ == "__main__":
    main()
