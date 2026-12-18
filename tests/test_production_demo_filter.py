import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.models
from app.core.config import settings
from app.models.users import User


class ProductionDemoFilterTests(unittest.TestCase):
    def test_demo_rows_are_hidden_only_in_production(self):
        previous_environment = settings.ENVIRONMENT
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        try:
            User.__table__.create(engine)
            with Session(engine) as db:
                db.add_all(
                    [
                        User(
                            user_id="demo-user",
                            full_name="Demo User",
                            email="demo@seed.example.com",
                            password_hash="not-used",
                            role="gym_user",
                            status="active",
                            is_demo=True,
                        ),
                        User(
                            user_id="real-user",
                            full_name="Real User",
                            email="real@example.com",
                            password_hash="not-used",
                            role="gym_user",
                            status="active",
                            is_demo=False,
                        ),
                    ]
                )
                db.commit()

                settings.ENVIRONMENT = "dev"
                self.assertEqual(db.query(User).count(), 2)

                settings.ENVIRONMENT = "prod"
                self.assertEqual(
                    [user.user_id for user in db.query(User).all()],
                    ["real-user"],
                )
        finally:
            settings.ENVIRONMENT = previous_environment
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
