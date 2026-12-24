from sqlalchemy import func, select

from app.models import User
from app.seed import seed_demo_users


def test_login_success(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "demo1234"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]


def test_login_wrong_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "wrong"},
    )
    assert response.status_code == 401


def test_login_unknown_user(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "demo1234"},
    )
    assert response.status_code == 401


def test_protected_route_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_protected_route_accepts_token(client, alice_headers):
    response = client.get("/api/auth/me", headers=alice_headers)
    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"


def test_invalid_token_rejected(client):
    response = client.get(
        "/api/auth/me", headers={"Authorization": "Bearer not-a-token"}
    )
    assert response.status_code == 401


def test_seeding_is_idempotent(db):
    seed_demo_users(db)
    seed_demo_users(db)
    count = db.scalar(select(func.count()).select_from(User))
    assert count == 2
