import hashlib
import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx

from app.core.config import settings
from app.core.exceptions import BadRequestException


@dataclass(frozen=True)
class ProviderOrderResult:
    provider: str
    provider_order_id: str
    amount_paise: int
    currency: str
    status: str
    receipt: str


@dataclass(frozen=True)
class ProviderPaymentDetails:
    provider_payment_id: str
    provider_order_id: Optional[str]
    amount_paise: int
    currency: str
    status: str  # captured | authorized | failed | created
    method: str
    failure_reason: Optional[str] = None


@dataclass(frozen=True)
class ProviderRefundResult:
    provider_refund_id: str
    amount_paise: int
    currency: str
    status: str


class PaymentProvider(ABC):
    """Payment gateway abstraction supporting Razorpay test mode and future providers."""

    provider_name: str

    @abstractmethod
    async def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: Dict[str, Any],
    ) -> ProviderOrderResult:
        raise NotImplementedError

    @abstractmethod
    def verify_checkout_signature(
        self,
        *,
        provider_order_id: str,
        provider_payment_id: str,
        signature: str,
    ) -> bool:
        raise NotImplementedError

    @abstractmethod
    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature: str,
    ) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def fetch_payment_status(
        self,
        provider_payment_id: str,
        *,
        fallback_order_id: Optional[str] = None,
        fallback_amount_paise: Optional[int] = None,
    ) -> ProviderPaymentDetails:
        raise NotImplementedError

    @abstractmethod
    async def fetch_order_payments(
        self,
        provider_order_id: str,
    ) -> List[ProviderPaymentDetails]:
        raise NotImplementedError

    @abstractmethod
    async def create_refund(
        self,
        *,
        provider_payment_id: str,
        amount_paise: int,
        notes: Dict[str, Any],
    ) -> ProviderRefundResult:
        raise NotImplementedError


class RazorpayTestProvider(PaymentProvider):
    """
    Razorpay Test-Mode Payment Provider.

    - Strictly blocks live `rzp_live_` keys when `ALLOW_LIVE_PAYMENTS` is False.
    - Uses genuine Razorpay HMAC-SHA256 signatures for checkout and webhooks.
    - Supports `sandbox_local` (deterministic local test mode) and `razorpay_test_api`
      (live calls against api.razorpay.com with `rzp_test_` credentials).
    """

    provider_name = "RAZORPAY"

    def __init__(self) -> None:
        if settings.RAZORPAY_KEY_ID.startswith("rzp_live_") and not settings.ALLOW_LIVE_PAYMENTS:
            raise RuntimeError("Live Razorpay credentials are disabled in non-live environments")
        self.key_id = settings.RAZORPAY_KEY_ID
        self.key_secret = settings.RAZORPAY_KEY_SECRET
        self.webhook_secret = settings.RAZORPAY_WEBHOOK_SECRET
        self.mode = settings.RAZORPAY_MODE
        # In-memory test ledger used in `sandbox_local` mode for reconciliation testing
        self._sandbox_payments: Dict[str, ProviderPaymentDetails] = {}

    def register_sandbox_payment(self, details: ProviderPaymentDetails) -> None:
        self._sandbox_payments[details.provider_payment_id] = details

    def sign_checkout_payload(self, provider_order_id: str, provider_payment_id: str) -> str:
        message = f"{provider_order_id}|{provider_payment_id}".encode("utf-8")
        return hmac.new(self.key_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()

    def sign_webhook_payload(self, raw_body: bytes) -> str:
        return hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

    async def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: Dict[str, Any],
    ) -> ProviderOrderResult:
        if self.mode == "razorpay_test_api":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.razorpay.com/v1/orders",
                    auth=(self.key_id, self.key_secret),
                    json={
                        "amount": amount_paise,
                        "currency": currency,
                        "receipt": receipt[:40],
                        "notes": {k: str(v) for k, v in notes.items()},
                    },
                )
            if resp.status_code >= 400:
                raise BadRequestException(
                    message="Failed to create Razorpay test order",
                    detail=resp.text,
                )
            data = resp.json()
            return ProviderOrderResult(
                provider=self.provider_name,
                provider_order_id=data["id"],
                amount_paise=int(data["amount"]),
                currency=data["currency"],
                status=data.get("status", "created").upper(),
                receipt=data.get("receipt", receipt),
            )

        order_id = f"order_test_{uuid4().hex[:14]}"
        return ProviderOrderResult(
            provider=self.provider_name,
            provider_order_id=order_id,
            amount_paise=amount_paise,
            currency=currency,
            status="CREATED",
            receipt=receipt,
        )

    def verify_checkout_signature(
        self,
        *,
        provider_order_id: str,
        provider_payment_id: str,
        signature: str,
    ) -> bool:
        expected = self.sign_checkout_payload(provider_order_id, provider_payment_id)
        return hmac.compare_digest(expected, signature.strip())

    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature: str,
    ) -> bool:
        if not signature:
            return False
        expected = self.sign_webhook_payload(raw_body)
        return hmac.compare_digest(expected, signature.strip())

    async def fetch_payment_status(
        self,
        provider_payment_id: str,
        *,
        fallback_order_id: Optional[str] = None,
        fallback_amount_paise: Optional[int] = None,
    ) -> ProviderPaymentDetails:
        if self.mode == "razorpay_test_api":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"https://api.razorpay.com/v1/payments/{provider_payment_id}",
                    auth=(self.key_id, self.key_secret),
                )
            if resp.status_code >= 400:
                raise BadRequestException(message="Unable to verify payment status with Razorpay")
            data = resp.json()
            return ProviderPaymentDetails(
                provider_payment_id=data["id"],
                provider_order_id=data.get("order_id"),
                amount_paise=int(data["amount"]),
                currency=data.get("currency", "INR"),
                status=data.get("status", "created").lower(),
                method=(data.get("method") or "ONLINE").upper(),
                failure_reason=data.get("error_description"),
            )

        if provider_payment_id in self._sandbox_payments:
            return self._sandbox_payments[provider_payment_id]

        # Deterministic failure simulation when test ID indicates failure
        if "fail" in provider_payment_id.lower():
            return ProviderPaymentDetails(
                provider_payment_id=provider_payment_id,
                provider_order_id=fallback_order_id,
                amount_paise=fallback_amount_paise or 0,
                currency="INR",
                status="failed",
                method="CARD",
                failure_reason="Simulated test-mode payment failure",
            )

        return ProviderPaymentDetails(
            provider_payment_id=provider_payment_id,
            provider_order_id=fallback_order_id,
            amount_paise=fallback_amount_paise or 0,
            currency="INR",
            status="captured",
            method="UPI",
        )

    async def fetch_order_payments(
        self,
        provider_order_id: str,
    ) -> List[ProviderPaymentDetails]:
        if self.mode == "razorpay_test_api":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"https://api.razorpay.com/v1/orders/{provider_order_id}/payments",
                    auth=(self.key_id, self.key_secret),
                )
            if resp.status_code >= 400:
                return []
            items = resp.json().get("items", [])
            return [
                ProviderPaymentDetails(
                    provider_payment_id=p["id"],
                    provider_order_id=p.get("order_id", provider_order_id),
                    amount_paise=int(p["amount"]),
                    currency=p.get("currency", "INR"),
                    status=p.get("status", "created").lower(),
                    method=(p.get("method") or "ONLINE").upper(),
                    failure_reason=p.get("error_description"),
                )
                for p in items
            ]

        return [
            details
            for details in self._sandbox_payments.values()
            if details.provider_order_id == provider_order_id
        ]

    async def create_refund(
        self,
        *,
        provider_payment_id: str,
        amount_paise: int,
        notes: Dict[str, Any],
    ) -> ProviderRefundResult:
        if self.mode == "razorpay_test_api":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"https://api.razorpay.com/v1/payments/{provider_payment_id}/refund",
                    auth=(self.key_id, self.key_secret),
                    json={"amount": amount_paise, "notes": {k: str(v) for k, v in notes.items()}},
                )
            if resp.status_code >= 400:
                raise BadRequestException(message="Razorpay refund failed", detail=resp.text)
            data = resp.json()
            return ProviderRefundResult(
                provider_refund_id=data["id"],
                amount_paise=int(data["amount"]),
                currency=data.get("currency", "INR"),
                status="PROCESSED",
            )

        return ProviderRefundResult(
            provider_refund_id=f"rfnd_test_{uuid4().hex[:14]}",
            amount_paise=amount_paise,
            currency="INR",
            status="PROCESSED",
        )


_provider_singleton: Optional[RazorpayTestProvider] = None


def get_payment_provider() -> RazorpayTestProvider:
    global _provider_singleton
    if _provider_singleton is None:
        _provider_singleton = RazorpayTestProvider()
    return _provider_singleton
