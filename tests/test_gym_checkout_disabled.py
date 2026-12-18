import unittest

from fastapi import HTTPException

from app.api.v1.gymflow import join_gym


class DisabledGymCheckoutTests(unittest.TestCase):
    def test_join_does_not_create_membership_or_fake_payment(self):
        with self.assertRaises(HTTPException) as raised:
            join_gym()

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("No payment has been processed", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
