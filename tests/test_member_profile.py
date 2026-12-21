import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.member_profiles import MemberProfile
from app.models.users import User

URL = "/api/v1/member/profile"


@pytest.fixture
def make_client():
    resources = []

    def _make(role: str = "gym_user") -> TestClient:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine, tables=[User.__table__, MemberProfile.__table__])
        db = sessionmaker(bind=engine, autoflush=False)()
        user = User(
            user_id=f"profile-test-{role}",
            full_name="Profile Test",
            email=f"profile-{role}@example.com",
            password_hash="not-used",
            role=role,
            status="active",
        )
        db.add(user)
        db.commit()

        def override_db():
            yield db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: user
        resources.append((db, engine))
        return TestClient(app)

    yield _make
    app.dependency_overrides.clear()
    for db, engine in resources:
        db.close()
        engine.dispose()


def test_new_member_has_no_profile_and_everything_missing(make_client):
    body = make_client().get(URL).json()
    assert body["profile"] is None
    assert body["onboarding"]["complete"] is False
    assert set(body["onboarding"]["missing"]) == {
        "phone",
        "emergency_contact_name",
        "emergency_contact_phone",
        "terms",
    }


def test_onboarding_completes_once_required_details_and_terms_are_saved(make_client):
    client = make_client()

    partial = client.put(URL, json={"phone": "+91 98765 43210"})
    assert partial.status_code == 200, partial.text
    assert partial.json()["onboarding"]["complete"] is False
    assert "phone" not in partial.json()["onboarding"]["missing"]

    done = client.put(
        URL,
        json={
            "emergency_contact_name": "Asha Patil",
            "emergency_contact_phone": "9876501234",
            "date_of_birth": "1995-04-12",
            "accept_terms": True,
        },
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["onboarding"] == {"complete": True, "missing": []}
    assert body["profile"]["phone"] == "+91 98765 43210"
    assert body["profile"]["terms_accepted_at"] is not None
    assert body["profile"]["onboarding_completed_at"] is not None

    # Editing one field later must not undo onboarding.
    again = client.put(URL, json={"phone": "9000000000"}).json()
    assert again["onboarding"]["complete"] is True
    assert again["profile"]["phone"] == "9000000000"


def test_invalid_phone_and_future_birth_date_are_rejected(make_client):
    client = make_client()
    assert client.put(URL, json={"phone": "not a phone"}).status_code == 422
    assert client.put(URL, json={"date_of_birth": "2999-01-01"}).status_code == 422


def test_only_members_can_use_the_member_profile(make_client):
    assert make_client("gym_owner").get(URL).status_code == 403
