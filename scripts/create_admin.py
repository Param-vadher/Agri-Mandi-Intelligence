"""Interactive CLI script to securely create an Administrator account."""

from getpass import getpass
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.core.security import hash_password, validate_password_strength
from app.database import SessionLocal
from app.models.auth import Role, User, UserRole
from app.models.workspace import Watchlist


def main() -> None:
    print("=== AgriMandi Intelligence: Create Administrator Account ===")
    username = input("Admin username: ").strip()
    email = input("Admin email: ").strip().lower()
    full_name = input("Full name: ").strip() or "System Administrator"

    if not username or "@" not in email:
        print("Error: valid username and email are required.")
        sys.exit(1)

    password = getpass("Password (min 8 chars, or 14+ char passphrase): ")
    confirm = getpass("Confirm password: ")
    if password != confirm:
        print("Error: passwords do not match.")
        sys.exit(1)

    ok, msg = validate_password_strength(password)
    if not ok:
        print(f"Error: {msg}")
        sys.exit(1)

    db = SessionLocal()
    try:
        if db.query(User).filter((User.username == username) | (User.email == email)).first():
            print("Error: a user with that username or email already exists.")
            sys.exit(1)

        admin_role = db.query(Role).filter(Role.name == "admin").first()
        if not admin_role:
            admin_role = Role(name="admin", description="Administrator role")
            db.add(admin_role)
            db.flush()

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
        print(f"Administrator '{username}' created successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
