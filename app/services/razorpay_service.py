import hashlib
import hmac
from decimal import Decimal
from typing import Any

import requests
from fastapi import HTTPException

from app.core.config import settings

RAZORPAY_BASE_URL = "https://api.razorpay.com/v1"


class RazorpayService:
    def __init__(self) -> None:
        self.key_id = settings.RAZORPAY_KEY_ID
        self.key_secret = settings.RAZORPAY_KEY_SECRET
        self.webhook_secret = settings.RAZORPAY_WEBHOOK_SECRET
        self.test_mode_only = settings.RAZORPAY_TEST_MODE_ONLY

    def _require_credentials(self) -> None:
        if not self.key_id or not self.key_secret:
            raise HTTPException(status_code=503, detail="Razorpay credentials are not configured.")
        if self.test_mode_only and not self.key_id.startswith("rzp_test_"):
            raise HTTPException(
                status_code=503,
                detail="Razorpay is test-only here; configure a Razorpay test key.",
            )

    def create_order(
        self,
        *,
        amount: Decimal,
        receipt: str,
        notes: dict[str, str],
    ) -> dict[str, Any]:
        self._require_credentials()
        amount_paise = int(amount * 100)
        if amount_paise <= 0:
            raise HTTPException(status_code=400, detail="Razorpay order amount must be positive.")
        try:
            response = requests.post(
                f"{RAZORPAY_BASE_URL}/orders",
                auth=(self.key_id, self.key_secret),
                json={
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": receipt,
                    "notes": notes,
                },
                timeout=30,
            )
        except requests.RequestException as error:
            raise HTTPException(status_code=502, detail="Failed to create Razorpay order.") from error
        if response.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail="Failed to create Razorpay order.")
        try:
            order = response.json()
        except ValueError as error:
            raise HTTPException(status_code=502, detail="Razorpay returned an invalid order.") from error
        if (
            not order.get("id")
            or order.get("amount") != amount_paise
            or str(order.get("currency", "")).upper() != "INR"
        ):
            raise HTTPException(status_code=502, detail="Razorpay returned an invalid order.")
        return order

    def verify_payment_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        self._require_credentials()
        expected = hmac.new(
            self.key_secret.encode("utf-8"),
            f"{order_id}|{payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        self._require_credentials()
        response = requests.get(
            f"{RAZORPAY_BASE_URL}/payments/{payment_id}",
            auth=(self.key_id, self.key_secret),
            timeout=30,
        )
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Failed to verify Razorpay payment.")
        payment = response.json()
        return {
            **payment,
            "status": "success" if payment.get("status") == "captured" else payment.get("status"),
            "fees": payment.get("fee", 0) or 0,
            "metadata": payment.get("notes") or {},
        }

    def fetch_order(self, order_id: str) -> dict[str, Any]:
        self._require_credentials()
        try:
            response = requests.get(
                f"{RAZORPAY_BASE_URL}/orders/{order_id}",
                auth=(self.key_id, self.key_secret),
                timeout=30,
            )
        except requests.RequestException as error:
            raise HTTPException(status_code=502, detail="Failed to check Razorpay order.") from error
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Failed to check Razorpay order.")
        try:
            order = response.json()
        except ValueError as error:
            raise HTTPException(status_code=502, detail="Razorpay returned an invalid order.") from error
        if not isinstance(order, dict):
            raise HTTPException(status_code=502, detail="Razorpay returned an invalid order.")
        return order

    def fetch_order_payments(self, order_id: str) -> list[dict[str, Any]]:
        self._require_credentials()
        try:
            response = requests.get(
                f"{RAZORPAY_BASE_URL}/orders/{order_id}/payments",
                auth=(self.key_id, self.key_secret),
                timeout=30,
            )
        except requests.RequestException as error:
            raise HTTPException(status_code=502, detail="Failed to check Razorpay payments.") from error
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="Failed to check Razorpay payments.")
        try:
            payload = response.json()
        except ValueError as error:
            raise HTTPException(
                status_code=502, detail="Razorpay returned invalid order payments."
            ) from error
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise HTTPException(status_code=502, detail="Razorpay returned invalid order payments.")
        return items

    def verify_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        if not self.webhook_secret or not signature:
            return False
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
