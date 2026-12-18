import unittest

from pydantic import ValidationError

from app.core.config import Settings


class ProductionSettingsTests(unittest.TestCase):
    def settings_values(self, database_url):
        return {
            "DATABASE_URL": database_url,
            "SECRET_KEY": "test-secret",
            "JWT_SECRET": "test-jwt-secret",
            "CLOUDINARY_CLOUD_NAME": "test",
            "CLOUDINARY_API_KEY": "test",
            "CLOUDINARY_API_SECRET": "test",
            "FACE_API_SECRET": "test",
            "FACE_API_KEY": "test",
            "PAYSTACK_SECRET_KEY": "test",
            "PAYSTACK_PUBLIC_KEY": "test",
            "ENVIRONMENT": "prod",
            "CORS_ORIGINS": ["https://app.example.test"],
            "ALLOWED_HOSTS": ["app.example.test"],
        }

    def test_production_accepts_postgresql_and_rejects_other_database_schemes(self):
        valid = Settings(**self.settings_values("postgresql://db.example.test/app"))
        self.assertEqual(valid.ENVIRONMENT, "prod")

        for database_url in ("sqlite:///./gym_local.db", "mysql://db.example.test/app"):
            with self.subTest(database_url=database_url):
                with self.assertRaises(ValidationError):
                    Settings(**self.settings_values(database_url))


if __name__ == "__main__":
    unittest.main()
