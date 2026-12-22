import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.notifications import NotificationPreference
from app.models.users import User


@pytest.fixture
def preferences_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, NotificationPreference.__table__],
    )
    db = sessionmaker(bind=engine, autoflush=False)()
    users = [
        User(
            user_id=f"preferences-user-{index}",
            full_name=f"Preferences User {index}",
            email=f"preferences-{index}@example.test",
            password_hash="unused",
            role="gym_user",
            status="active",
        )
        for index in range(2)
    ]
    db.add_all(users)
    db.commit()
    current = {"user": users[0]}

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    client = TestClient(app)
    yield client, db, users, current
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_preferences_default_to_enabled_and_update_only_current_user(preferences_client):
    client, db, users, current = preferences_client
    endpoint = "/api/v1/notifications/preferences"

    initial = client.get(endpoint)
    assert initial.status_code == 200
    assert initial.json() == {"push_enabled": True, "email_enabled": True}

    updated = client.put(
        endpoint,
        json={"push_enabled": False, "email_enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json() == {"push_enabled": False, "email_enabled": False}
    assert db.get(NotificationPreference, users[0].user_id).push_enabled is False
    assert db.get(NotificationPreference, users[1].user_id) is None

    current["user"] = users[1]
    other_user_preferences = client.get(endpoint)
    assert other_user_preferences.status_code == 200
    assert other_user_preferences.json() == {"push_enabled": True, "email_enabled": True}


def test_preferences_endpoints_reject_unauthenticated_requests(preferences_client):
    client, db, _users, current = preferences_client
    override = app.dependency_overrides.pop(get_current_user)
    try:
        get_response = client.get("/api/v1/notifications/preferences")
        put_response = client.put(
            "/api/v1/notifications/preferences",
            json={"push_enabled": False, "email_enabled": False},
        )
    finally:
        app.dependency_overrides[get_current_user] = override

    assert get_response.status_code in {401, 403}
    assert put_response.status_code in {401, 403}
    assert db.query(NotificationPreference).count() == 0
    assert current["user"] is not None


def test_preferences_put_cannot_change_another_users_row(preferences_client):
    client, db, users, _current = preferences_client
    other_preferences = NotificationPreference(
        user_id=users[1].user_id,
        push_enabled=True,
        email_enabled=False,
    )
    db.add(other_preferences)
    db.commit()

    response = client.put(
        "/api/v1/notifications/preferences",
        json={
            "push_enabled": False,
            "email_enabled": False,
            "user_id": users[1].user_id,
        },
    )

    assert response.status_code == 200
    db.refresh(other_preferences)
    assert other_preferences.push_enabled is True
    assert other_preferences.email_enabled is False


def test_preferences_migration_preserves_existing_database_rows(tmp_path):
    database_path = tmp_path / "existing-users.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE users (user_id VARCHAR PRIMARY KEY)")
        connection.execute("CREATE TABLE gyms (gym_id VARCHAR PRIMARY KEY)")
        connection.execute(
            "CREATE TABLE payments (payment_id VARCHAR PRIMARY KEY, user_id VARCHAR, "
            "gym_id VARCHAR, amount NUMERIC, status VARCHAR)"
        )
        connection.execute(
            "CREATE TABLE gym_memberships (membership_id VARCHAR PRIMARY KEY, user_id VARCHAR, "
            "gym_id VARCHAR, payment_id VARCHAR, status VARCHAR)"
        )
        connection.execute(
            "CREATE TABLE ai_conversations ("
            "conversation_id VARCHAR PRIMARY KEY, user_id VARCHAR NOT NULL, "
            "title VARCHAR(120) NOT NULL DEFAULT 'New conversation', "
            "created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "assistant VARCHAR(20) NOT NULL DEFAULT 'general', "
            "CONSTRAINT ck_ai_conversations_assistant "
            "CHECK (assistant IN ('general', 'diet', 'fitness', 'enquiries')))"
        )
        connection.execute(
            "INSERT INTO users (user_id) VALUES (?)",
            ("existing-user-before-preferences",),
        )
        connection.execute("INSERT INTO gyms (gym_id) VALUES (?)", ("existing-gym",))
        connection.execute(
            "INSERT INTO payments (payment_id, user_id, gym_id, amount, status) "
            "VALUES (?, ?, ?, ?, ?)",
            ("existing-payment", "existing-user-before-preferences", "existing-gym", 1500, "succeeded"),
        )
        connection.execute(
            "INSERT INTO gym_memberships (membership_id, user_id, gym_id, payment_id, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                "existing-membership",
                "existing-user-before-preferences",
                "existing-gym",
                "existing-payment",
                "active",
            ),
        )
        connection.execute(
            "INSERT INTO ai_conversations (conversation_id, user_id, assistant) VALUES (?, ?, ?)",
            ("existing-conversation", "existing-user-before-preferences", "general"),
        )
        connection.execute(
            "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
        )
        connection.execute(
            "INSERT INTO alembic_version (version_num) VALUES (?)",
            ("e7b6c4a9d2f1",),
        )

    environment = os.environ.copy()
    environment["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
    project_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=project_root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    with sqlite3.connect(database_path) as connection:
        assert connection.execute(
            "SELECT user_id FROM users"
        ).fetchone() == ("existing-user-before-preferences",)
        assert connection.execute(
            "SELECT payment_id, amount, status FROM payments"
        ).fetchone() == ("existing-payment", 1500, "succeeded")
        assert connection.execute(
            "SELECT membership_id, payment_id, status FROM gym_memberships"
        ).fetchone() == ("existing-membership", "existing-payment", "active")
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone() == ("f3b9c1d4e7a2",)
        assert connection.execute(
            "SELECT assistant, role_scope, gym_id FROM ai_conversations"
        ).fetchone() == ("general", "gym_user", None)
        assert connection.execute(
            "SELECT COUNT(*) FROM notification_preferences"
        ).fetchone() == (0,)
        for table_name in ("gym_campaigns", "gym_offers", "gym_offer_redemptions"):
            assert connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table_name,),
            ).fetchone() == (table_name,)
