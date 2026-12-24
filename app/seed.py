from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.security import hash_password

DEMO_USERS = [
    {"email": "alice@example.com", "password": "demo1234"},
    {"email": "bob@example.com", "password": "demo1234"},
]


def seed_demo_users(db: Session) -> list[User]:
    """Idempotently create the demo accounts. Returns all demo users."""
    created: list[User] = []
    for entry in DEMO_USERS:
        existing = db.scalar(select(User).where(User.email == entry["email"]))
        if existing is None:
            existing = User(
                email=entry["email"], hashed_password=hash_password(entry["password"])
            )
            db.add(existing)
            created.append(existing)
        else:
            created.append(existing)
    db.commit()
    for user in created:
        db.refresh(user)
    return created
