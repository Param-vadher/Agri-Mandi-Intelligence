"""Shared pytest fixtures for unit, integration, and defensive security tests."""

from pathlib import Path
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.core.rate_limiter import rate_limiter
from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.auth import Role, User, UserRole
from app.models.workspace import Watchlist


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.clear_all()
    yield
    rate_limiter.clear_all()


@pytest.fixture
def client():
    with TestClient(app) as c:
        # Hit /health first to obtain CSRF cookie automatically
        c.get("/health")
        yield c


def csrf_headers(client: TestClient) -> dict:
    token = client.cookies.get("agrimandi_csrf", "")
    return {"X-CSRF-Token": token}


@pytest.fixture
def db_session():
    db = SessionLocal()
    created_ids = []
    db._created_test_user_ids = created_ids  # type: ignore[attr-defined]
    try:
        yield db
    finally:
        if created_ids:
            db.query(User).filter(User.id.in_(created_ids)).delete(synchronize_session=False)
            db.commit()
        db.close()


def create_test_user(db, role_name: str = "farmer") -> tuple[User, str]:
    uid = uuid.uuid4().hex[:8]
    username = f"test_{role_name}_{uid}"
    email = f"{username}@example.com"
    raw_pwd = f"TestPass@{uid}"

    role = db.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(name=role_name, description=f"{role_name} role")
        db.add(role)
        db.flush()

    user = User(
        username=username,
        email=email,
        full_name=f"Test {role_name.title()}",
        password_hash=hash_password(raw_pwd),
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.add(Watchlist(user_id=user.id, name="Test Watchlist"))
    db.commit()
    db.refresh(user)
    if hasattr(db, "_created_test_user_ids"):
        db._created_test_user_ids.append(user.id)
    return user, raw_pwd


def login_client(client: TestClient, identifier: str, password: str) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password, "remember_me": False},
        headers=csrf_headers(client),
    )
    assert resp.status_code == 200, resp.text
