from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.database import Base, get_db
from app.core.dependencies import get_current_session, get_current_user
from app.core.time import utc_now
from app.main import app
from app.models.auth import Session as AuthSession
from app.models.notifications import DeviceToken
from app.models.users import User


def test_device_registration_response_includes_token_id():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, AuthSession.__table__, DeviceToken.__table__],
    )
    db = sessionmaker(bind=engine, autoflush=False)()
    user = User(
        user_id="notification-api-user",
        full_name="Notification API User",
        email="notification-api@example.test",
        password_hash="unused",
        role="gym_user",
        status="active",
    )
    db.add(user)
    db.flush()
    session = AuthSession(
        user_id=user.user_id,
        access_token="notification-api-token",
        expires_at=utc_now() + timedelta(days=1),
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_session] = lambda: session
    try:
        response = TestClient(app).post(
            "/api/v1/notifications/register",
            json={"fcm_token": "registered-fcm-token"},
        )
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()

    assert response.status_code == 200, response.text
    assert response.json()["token_id"]
