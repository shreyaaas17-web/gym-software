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
from app.models.leads import GymLead
from app.models.users import User
from app.models.verifications import VerificationApplication


class GymLeadTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(
            self.engine,
            tables=[
                User.__table__,
                Gym.__table__,
                VerificationApplication.__table__,
                GymLead.__table__,
            ],
        )
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.session_factory()
        self.owner = self.make_user("lead-owner", "gym_owner")
        self.other_owner = self.make_user("other-owner", "gym_owner")
        self.gym = self.make_gym("owner-gym", self.owner.user_id)
        self.other_gym = self.make_gym("other-gym", self.other_owner.user_id)
        self.db.add_all(
            [
                VerificationApplication(
                    applicant_type="gym_owner",
                    applicant_id=self.owner.user_id,
                    status="approved",
                ),
                VerificationApplication(
                    applicant_type="gym_owner",
                    applicant_id=self.other_owner.user_id,
                    status="approved",
                ),
            ]
        )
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

    def make_gym(self, gym_id, owner_id):
        gym = Gym(
            gym_id=gym_id,
            owner_id=owner_id,
            name=gym_id,
            address="Kolhapur",
            status="active",
            subscription_tier="basic",
        )
        self.db.add(gym)
        self.db.flush()
        return gym

    def test_public_enquiry_requires_contact_and_returns_no_personal_data(self):
        missing_contact = self.client.post(
            f"/api/v1/gyms/{self.gym.gym_id}/leads",
            json={"full_name": "Asha Patil"},
        )
        self.assertEqual(missing_contact.status_code, 422, missing_contact.text)

        response = self.client.post(
            f"/api/v1/gyms/{self.gym.gym_id}/leads",
            json={
                "full_name": "Asha Patil",
                "phone": "+919876543210",
                "message": "Please share membership details.",
            },
        )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json(), {"message": "Enquiry sent"})
        lead = self.db.query(GymLead).one()
        self.assertEqual(lead.source, "public_form")
        self.assertEqual(lead.phone, "+919876543210")

    def test_public_enquiry_hides_active_gym_without_approved_owner(self):
        unverified_owner = self.make_user("unverified-owner", "gym_owner")
        unverified_gym = self.make_gym("unverified-gym", unverified_owner.user_id)
        self.db.commit()

        response = self.client.post(
            f"/api/v1/gyms/{unverified_gym.gym_id}/leads",
            json={"full_name": "Asha Patil", "email": "asha@example.com"},
        )

        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(self.db.query(GymLead).count(), 0)

    def test_owner_leads_are_scoped_and_can_be_updated(self):
        public_response = self.client.post(
            f"/api/v1/gyms/{self.gym.gym_id}/leads",
            json={"full_name": "Asha Patil", "email": "asha@example.com"},
        )
        self.assertEqual(public_response.status_code, 201, public_response.text)
        lead_id = self.db.query(GymLead).one().lead_id

        self.current_user = self.other_owner
        forbidden = self.client.get(f"/api/v1/owner/gyms/{self.gym.gym_id}/leads")
        self.assertEqual(forbidden.status_code, 403, forbidden.text)

        self.current_user = self.owner
        response = self.client.get(f"/api/v1/owner/gyms/{self.gym.gym_id}/leads")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total"], 1)

        manual = self.client.post(
            f"/api/v1/owner/gyms/{self.gym.gym_id}/leads",
            json={"full_name": "Ravi Joshi", "phone": "+919876543210"},
        )
        self.assertEqual(manual.status_code, 201, manual.text)
        self.assertEqual(manual.json()["source"], "owner_manual")

        invalid_update = self.client.patch(
            f"/api/v1/owner/gyms/{self.gym.gym_id}/leads/{lead_id}",
            json={"status": None},
        )
        self.assertEqual(invalid_update.status_code, 422, invalid_update.text)

        updated = self.client.patch(
            f"/api/v1/owner/gyms/{self.gym.gym_id}/leads/{lead_id}",
            json={"status": "contacted", "notes": "Called on Tuesday"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["status"], "contacted")
        self.assertEqual(updated.json()["notes"], "Called on Tuesday")


if __name__ == "__main__":
    unittest.main()
