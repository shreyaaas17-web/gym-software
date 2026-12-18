# app/services/email_service.py
"""
Email sender using Brevo's HTTPS API (works on hosts that block SMTP ports).

Set these in .env:
    BREVO_API_KEY=your_brevo_api_key
    EMAIL_FROM=your_verified_sender@example.com

If they are not set, or sending fails, the email is printed in the server
console in dev mode so you can still test the signup flow.
"""
import logging

import requests

from app.core.config import settings

logger = logging.getLogger(__name__)

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _print_dev(to_email: str, subject: str, body: str) -> None:
    if settings.ENVIRONMENT == "dev":
        print("\n" + "=" * 60)
        print("[DEV] Email not sent. Message was:")
        print(f"To: {to_email}\nSubject: {subject}\n\n{body}")
        print("=" * 60 + "\n")


def send_email(to_email: str, subject: str, body: str) -> bool:
    """Send a plain-text email. Returns True if Brevo accepted it, False otherwise."""
    if not (settings.BREVO_API_KEY and settings.EMAIL_FROM):
        logger.warning("Brevo is not configured - email NOT sent to %s", to_email)
        _print_dev(to_email, subject, body)
        return False

    try:
        response = requests.post(
            BREVO_URL,
            headers={"api-key": settings.BREVO_API_KEY},
            json={
                "sender": {"name": "IMPULSO", "email": settings.EMAIL_FROM},
                "to": [{"email": to_email}],
                "subject": subject,
                "textContent": body,
            },
            timeout=20,
        )
        response.raise_for_status()
        logger.info("Email accepted by Brevo for %s", to_email)
        return True
    except requests.RequestException as e:
        detail = e.response.text if e.response is not None else str(e)
        logger.error("Failed to send email to %s: %s", to_email, detail)
        _print_dev(to_email, subject, body)
        return False


def send_verification_email(to_email: str, code: str) -> bool:
    return send_email(
        to_email=to_email,
        subject="Verify your IMPULSO email",
        body=(
            f"Your IMPULSO verification code is: {code}\n\n"
            f"It expires in {settings.OTP_EXPIRE_MINUTES} minutes.\n"
            "If you didn't create an account, you can ignore this email."
        ),
    )
