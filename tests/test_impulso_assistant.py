import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.v1 import fitness as fitness_api
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.checkins import Checkin
from app.models.fitness_ai import AIConversation, AIMessage, FitnessPlan, FitnessProfile
from app.models.goals import Exercise
from app.models.leads import GymLead
from app.models.gyms import Gym
from app.models.memberships import GymMembership, GymPlan
from app.models.offers import GymCampaign, GymOffer
from app.models.users import User
from app.models.workout_history import WorkoutHistory


class ImpulsoAssistantTests(unittest.TestCase):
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
                GymPlan.__table__,
                GymLead.__table__,
                Checkin.__table__,
                GymCampaign.__table__,
                GymOffer.__table__,
                GymMembership.__table__,
                FitnessProfile.__table__,
                AIConversation.__table__,
                AIMessage.__table__,
                FitnessPlan.__table__,
                WorkoutHistory.__table__,
                Exercise.__table__,
            ],
        )
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.session_factory()
        self.current_user = self._make_user("imp-member", "gym_user")
        self.db.add(self.current_user)
        self.db.commit()

        def override_db():
            yield self.db

        def override_user():
            return self.current_user

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = override_user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def _make_user(user_id: str, role: str) -> User:
        return User(
            user_id=user_id,
            full_name=f"Test {role}",
            email=f"{user_id}@example.com",
            password_hash="not-used",
            role=role,
            status="active",
            email_verified=True,
        )

    def _set_profile(self, user_id: str, *, consent: bool):
        self.db.add(
            FitnessProfile(
                user_id=user_id,
                goal="strength",
                experience_level="beginner",
                days_per_week=3,
                session_minutes=45,
                location="gym",
                equipment=["barbell"],
                injuries=[],
                dietary_preferences=["vegetarian"],
                allergies=[],
                ai_data_sharing_consent=consent,
            )
        )
        self.db.commit()

    def test_ai_status_reports_impulso_and_modes(self):
        res = self.client.get("/api/v1/fitness/ai/status")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["assistant_name"], "IMPULSO")
        self.assertIn("AI coach", body["assistant_label"])
        self.assertEqual(body["modes"], ["lobby", "kitchen", "squat_rack", "reception"])
        self.assertTrue(body["sharing_consent_required"])

    def test_unified_chat_blocks_without_consent_before_provider(self):
        self._set_profile(self.current_user.user_id, consent=False)
        with (
            patch.object(settings, "AI_API_BASE_URL", "https://example.invalid/v1"),
            patch.object(settings, "AI_MODEL", "test-model"),
            patch.object(fitness_api, "complete_chat") as mock_call,
        ):
            res = self.client.post(
                "/api/v1/fitness/chat",
                json={"mode": "lobby", "content": "Suggest a routine"},
            )
        self.assertEqual(res.status_code, 403)
        mock_call.assert_not_called()

    def test_unified_chat_blocks_when_ai_unconfigured_before_provider(self):
        self._set_profile(self.current_user.user_id, consent=True)
        with (
            patch.object(settings, "AI_API_BASE_URL", ""),
            patch.object(settings, "AI_MODEL", ""),
            patch.object(fitness_api, "complete_chat") as mock_call,
        ):
            res = self.client.post(
                "/api/v1/fitness/chat",
                json={"mode": "kitchen", "content": "High-protein veg lunch?"},
            )
        self.assertEqual(res.status_code, 503)
        mock_call.assert_not_called()

    def test_unified_chat_member_modes_and_read_only_tools(self):
        self._set_profile(self.current_user.user_id, consent=True)
        with (
            patch.object(settings, "AI_API_BASE_URL", "https://example.invalid/v1"),
            patch.object(settings, "AI_MODEL", "test-model"),
            patch.object(fitness_api, "complete_chat", return_value="Coach reply"),
        ):
            first = self.client.post(
                "/api/v1/fitness/chat",
                json={"mode": "squat_rack", "content": "Help me progress squats"},
            )
            self.assertEqual(first.status_code, 200)
            data = first.json()
            self.assertEqual(data["assistant_name"], "IMPULSO")
            self.assertIn("AI coach", data["assistant_label"])
            self.assertEqual(data["mode"], "squat_rack")
            self.assertEqual(data["role_scope"], "gym_user")
            self.assertTrue(data["read_only"])
            self.assertIn("workout_history", data["available_tools"])
            self.assertTrue(
                all(
                    not t.startswith("owner_") and not t.startswith("admin_")
                    for t in data["available_tools"]
                )
            )

            # Switch mode on the same conversation
            second = self.client.post(
                "/api/v1/fitness/chat",
                json={
                    "mode": "reception",
                    "conversation_id": data["conversation_id"],
                    "content": "How do renewals work?",
                },
            )
            self.assertEqual(second.status_code, 200)
            self.assertEqual(second.json()["mode"], "reception")
            self.assertIn("renewals", second.json()["available_tools"])

    def test_member_cannot_access_owner_gym_scope(self):
        self._set_profile(self.current_user.user_id, consent=True)
        res = self.client.post(
            "/api/v1/fitness/chat",
            json={"mode": "lobby", "gym_id": "some-gym-id", "content": "Show revenue"},
        )
        self.assertEqual(res.status_code, 403)

    def test_owner_scope_isolation_and_read_only_response(self):
        owner_a = self._make_user("imp-owner-a", "gym_owner")
        owner_b = self._make_user("imp-owner-b", "gym_owner")
        gym_a = Gym(
            gym_id="gym-a",
            owner_id=owner_a.user_id,
            name="Alpha Strength",
            address="Kolhapur",
            status="active",
        )
        gym_b = Gym(
            gym_id="gym-b",
            owner_id=owner_b.user_id,
            name="Beta Barbell",
            address="Kolhapur",
            status="active",
        )
        self.db.add_all([owner_a, owner_b, gym_a, gym_b])
        self.db.commit()
        self._set_profile(owner_a.user_id, consent=True)

        self.current_user = owner_a
        # Owner A cannot query Owner B's gym
        denied = self.client.post(
            "/api/v1/fitness/chat",
            json={"mode": "reception", "gym_id": gym_b.gym_id, "content": "Show revenue"},
        )
        self.assertEqual(denied.status_code, 403)

        # Owner A querying own gym succeeds read-only with real context
        with (
            patch.object(settings, "AI_API_BASE_URL", "https://example.invalid/v1"),
            patch.object(settings, "AI_MODEL", "test-model"),
            patch.object(fitness_api, "complete_chat", return_value="Check-in summary"),
        ):
            ok = self.client.post(
                "/api/v1/fitness/chat",
                json={"mode": "reception", "gym_id": gym_a.gym_id, "content": "Summarise 7-day check-ins"},
            )
        self.assertEqual(ok.status_code, 200)
        body = ok.json()
        self.assertEqual(body["role_scope"], "gym_owner")
        self.assertEqual(body["gym_id"], gym_a.gym_id)
        self.assertTrue(body["read_only"])
        self.assertTrue(body["requires_confirmation_for_changes"])
        self.assertIn("owner_checkin_summary", body["available_tools"])

    def test_admin_platform_scope_read_only(self):
        admin = self._make_user("imp-admin", "admin")
        self.db.add(admin)
        self.db.commit()
        self._set_profile(admin.user_id, consent=True)

        self.current_user = admin
        with (
            patch.object(settings, "AI_API_BASE_URL", "https://example.invalid/v1"),
            patch.object(settings, "AI_MODEL", "test-model"),
            patch.object(fitness_api, "complete_chat", return_value="Admin overview"),
        ):
            res = self.client.post(
                "/api/v1/fitness/chat",
                json={"mode": "reception", "content": "Platform overview"},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["role_scope"], "admin")
        self.assertTrue(body["read_only"])
        self.assertTrue(body["requires_confirmation_for_changes"])
        self.assertIn("admin_platform_stats", body["available_tools"])
