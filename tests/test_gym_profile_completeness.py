import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.gyms import Gym
from app.models.users import User


class GymProfileCompletenessTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(
            self.engine,
            tables=[User.__table__, Gym.__table__],
        )
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.owner = self.make_user("profile-owner", "gym_owner")
        self.other_owner = self.make_user("other-profile-owner", "gym_owner")
        self.incomplete_gym = Gym(
            gym_id="incomplete-gym",
            owner_id=self.owner.user_id,
            name="Local Gym",
            address="Kolhapur",
            status="draft",
            subscription_tier="basic",
        )
        self.complete_gym = Gym(
            gym_id="complete-gym",
            owner_id=self.owner.user_id,
            name="Complete Gym",
            address="Kolhapur",
            contact_email="hello@example.test",
            description="A well-equipped local gym.",
            capacity=100,
            equipment=["Weights"],
            facilities=["Changing rooms"],
            status="active",
            subscription_tier="basic",
        )
        self.other_gym = Gym(
            gym_id="other-gym",
            owner_id=self.other_owner.user_id,
            name="Other Gym",
            address="Kolhapur",
            status="draft",
            subscription_tier="basic",
        )
        self.db.add_all([self.incomplete_gym, self.complete_gym, self.other_gym])
        self.db.commit()
        self.current_user = self.owner

        def override_db():
            yield self.db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current_user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def make_user(self, user_id, role):
        user = User(
            user_id=user_id,
            full_name=user_id,
            email=f"{user_id}@example.test",
            password_hash="not-used",
            role=role,
            status="active",
        )
        self.db.add(user)
        self.db.flush()
        return user

    def test_owner_gets_completeness_for_only_their_gyms(self):
        response = self.client.get("/api/v1/owner/gyms/profile-completeness")

        self.assertEqual(response.status_code, 200, response.text)
        rows = {row["gym_id"]: row for row in response.json()}
        self.assertEqual(set(rows), {"incomplete-gym", "complete-gym"})
        self.assertEqual(
            rows["incomplete-gym"]["missing"],
            ["contact", "description", "capacity", "equipment", "facilities"],
        )
        self.assertEqual(rows["incomplete-gym"]["percentage"], 29)
        self.assertTrue(rows["complete-gym"]["complete"])
        self.assertEqual(rows["complete-gym"]["percentage"], 100)

        self.current_user = self.other_owner
        other_response = self.client.get("/api/v1/owner/gyms/profile-completeness")
        self.assertEqual(other_response.status_code, 200, other_response.text)
        self.assertEqual([row["gym_id"] for row in other_response.json()], ["other-gym"])

    def test_non_owner_cannot_read_gym_profile_completeness(self):
        self.current_user = self.make_user("member-profile-reader", "gym_user")

        response = self.client.get("/api/v1/owner/gyms/profile-completeness")

        self.assertEqual(response.status_code, 403, response.text)


if __name__ == "__main__":
    unittest.main()
