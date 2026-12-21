import json
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.api.v1 import fitness as fitness_api
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.main import app
from app.models.fitness_ai import (
    AIConversation,
    AIMessage,
    FitnessPlan,
    FitnessProfile,
)
from app.models.workout_history import WorkoutHistory
from app.models.goals import Exercise
from app.models.users import User
from app.services import ai_provider


class FitnessAITests(unittest.TestCase):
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
        self.user = User(
            user_id="fitness-test-user",
            full_name="Fitness Test",
            email="fitness-test@example.com",
            password_hash="not-used",
            role="gym_user",
            status="active",
        )
        self.db.add(self.user)
        self.db.commit()

        def override_db():
            yield self.db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def save_profile(self, **overrides):
        payload = {
            "goal": "general",
            "experience_level": "beginner",
            "days_per_week": 3,
            "session_minutes": 60,
            "location": "gym",
            "equipment": [],
            "injuries": [],
            "dietary_preferences": [],
            "allergies": [],
            "ai_data_sharing_consent": False,
        }
        payload.update(overrides)
        return self.client.put("/api/v1/fitness/profile", json=payload)

    def test_profile_and_deterministic_workout_plan_are_saved(self):
        response = self.save_profile(goal="strength", days_per_week=4)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["goal"], "strength")

        plan_response = self.client.post("/api/v1/fitness/workouts", json={})
        self.assertEqual(plan_response.status_code, 200, plan_response.text)
        self.assertEqual(plan_response.json()["plan_type"], "workout")
        self.assertEqual(plan_response.json()["plan_data"]["summary"]["days_per_week"], 4)

        plans_response = self.client.get("/api/v1/fitness/plans")
        self.assertEqual(plans_response.status_code, 200, plans_response.text)
        self.assertEqual(len(plans_response.json()), 1)

    def test_workout_plans_support_all_experience_levels(self):
        self.save_profile()
        for level in ("beginner", "intermediate", "advanced"):
            response = self.client.post(
                "/api/v1/fitness/workouts",
                json={"experience_level": level},
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["plan_data"]["summary"]["experience"], level)

    def test_workout_history_is_saved_and_scoped_to_the_member(self):
        response = self.client.post(
            "/api/v1/fitness/workout-history",
            json={
                "title": "  Upper body  ",
                "experience_level": "intermediate",
                "duration_minutes": 50,
                "notes": "  Felt good  ",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["title"], "Upper body")
        self.assertEqual(response.json()["notes"], "Felt good")

        other = User(
            user_id="fitness-history-other",
            full_name="Other member",
            email="fitness-history-other@example.com",
            password_hash="not-used",
            role="gym_user",
            status="active",
        )
        self.db.add(other)
        self.db.add(
            WorkoutHistory(
                user_id=other.user_id,
                title="Private session",
                experience_level="beginner",
                duration_minutes=30,
            )
        )
        self.db.commit()
        history = self.client.get("/api/v1/fitness/workout-history")
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual([item["history_id"] for item in history.json()], [response.json()["history_id"]])

    def test_workout_history_rejects_invalid_duration_and_blank_title(self):
        for payload in (
            {
                "title": "Session",
                "experience_level": "beginner",
                "duration_minutes": 0,
            },
            {
                "title": "  ",
                "experience_level": "beginner",
                "duration_minutes": 30,
            },
        ):
            response = self.client.post("/api/v1/fitness/workout-history", json=payload)
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.db.query(WorkoutHistory).count(), 0)

    def test_ai_message_requires_member_consent_before_provider_call(self):
        self.save_profile()
        conversation = self.client.post(
            "/api/v1/fitness/conversations",
            json={"title": "Test"},
        ).json()

        with patch.object(fitness_api, "complete_chat") as provider:
            response = self.client.post(
                f"/api/v1/fitness/conversations/{conversation['conversation_id']}/messages",
                json={"content": "Help me plan my week"},
            )

        self.assertEqual(response.status_code, 403, response.text)
        provider.assert_not_called()
        self.assertEqual(self.db.query(AIMessage).count(), 0)

    def test_ai_provider_failure_does_not_store_partial_conversation_turn(self):
        self.save_profile(ai_data_sharing_consent=True)
        conversation = self.client.post(
            "/api/v1/fitness/conversations",
            json={"title": "Test"},
        ).json()

        with patch.object(fitness_api.settings, "AI_API_BASE_URL", "http://localhost:8080/v1"), \
             patch.object(fitness_api.settings, "AI_MODEL", "test-model"), \
             patch.object(
                 fitness_api,
                 "complete_chat",
                 side_effect=ai_provider.AIProviderError("provider unavailable"),
             ):
            response = self.client.post(
                f"/api/v1/fitness/conversations/{conversation['conversation_id']}/messages",
                json={"content": "Help me plan my week"},
            )

        self.assertEqual(response.status_code, 502, response.text)
        self.assertEqual(self.db.query(AIMessage).count(), 0)

    def test_ai_chat_persists_messages_after_successful_provider_response(self):
        self.save_profile(ai_data_sharing_consent=True)
        conversation = self.client.post(
            "/api/v1/fitness/conversations",
            json={"title": "Test"},
        ).json()

        with patch.object(fitness_api.settings, "AI_API_BASE_URL", "http://localhost:8080/v1"), \
             patch.object(fitness_api.settings, "AI_MODEL", "test-model"), \
             patch.object(fitness_api, "complete_chat", return_value="Start with two easy sessions.") as provider:
            response = self.client.post(
                f"/api/v1/fitness/conversations/{conversation['conversation_id']}/messages",
                json={"content": "How do I start?"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.query(AIMessage).count(), 2)
        self.assertEqual(response.json()["assistant_message"]["content"], "Start with two easy sessions.")
        prompt_messages = provider.call_args.args[0]
        self.assertTrue(all("fitness-test@example.com" not in item["content"] for item in prompt_messages))

    def test_diet_plan_with_listed_allergen_is_not_saved(self):
        self.save_profile(allergies=["peanuts"], ai_data_sharing_consent=True)
        unsafe_plan = {
            "title": "Meal ideas",
            "summary": "Balanced meal ideas.",
            "meals": [
                {"meal": "breakfast", "options": ["Peanut butter toast"]},
                {"meal": "lunch", "options": ["Rice and vegetables"]},
                {"meal": "dinner", "options": ["Dal and rice"]},
            ],
            "hydration_tip": "Drink water regularly.",
            "safety_note": "Ask a dietitian for medical needs.",
        }

        with patch.object(fitness_api.settings, "AI_API_BASE_URL", "http://localhost:8080/v1"), \
             patch.object(fitness_api.settings, "AI_MODEL", "test-model"), \
             patch.object(fitness_api, "complete_chat", return_value=json.dumps(unsafe_plan)):
            response = self.client.post(
                "/api/v1/fitness/diet-plans",
                json={"additional_preferences": ""},
            )

        self.assertEqual(response.status_code, 502, response.text)
        self.assertEqual(self.db.query(FitnessPlan).count(), 0)


class AIProviderTests(unittest.TestCase):
    def test_provider_is_disabled_without_base_url_and_model(self):
        with (
            patch.object(ai_provider.settings, "AI_API_BASE_URL", None),
            patch.object(ai_provider.settings, "AI_MODEL", None),
        ):
            with self.assertRaises(ai_provider.AIProviderNotConfigured):
                ai_provider.complete_chat([{"role": "user", "content": "hello"}])

    def test_provider_extracts_chat_content(self):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": "  A useful answer.  "}}]
        }
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.post.return_value = response

        with (
            patch.object(ai_provider.settings, "AI_API_BASE_URL", "https://example.test/v1"),
            patch.object(ai_provider.settings, "AI_MODEL", "test-model"),
            patch("app.services.ai_provider.httpx.Client", return_value=client),
        ):
            result = ai_provider.complete_chat([{"role": "user", "content": "hello"}])

        self.assertEqual(result, "A useful answer.")
        client.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
