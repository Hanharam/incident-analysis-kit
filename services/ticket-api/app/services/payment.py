"""외부 결제사 호출."""

import time

import httpx
from opentelemetry import metrics

from app.core.config import Settings
from app.core.telemetry import logger

payment_duration = metrics.get_meter("ticket-api").create_histogram(
    "payment_duration",
    unit="s",
    description="결제사 응답 시간",
    explicit_bucket_boundaries_advisory=[0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1, 2, 3, 5, 10],
)


class PaymentClient:
    def __init__(self, settings: Settings) -> None:
        self._slow_seconds = settings.payment_slow_seconds
        self._client = httpx.Client(
            base_url=settings.payment_url,
            timeout=settings.payment_timeout_seconds,
            headers={"Authorization": f"Bearer {settings.payment_api_key}"},
        )

    def close(self) -> None:
        self._client.close()

    def charge(self, reservation_id: int) -> bool:
        """결제를 요청하고 승인 여부를 돌려준다."""
        started = time.monotonic()
        outcome = "error"
        try:
            response = self._client.post("/v1/charges", json={"reservation_id": reservation_id})
            outcome = str(response.status_code)
            if response.is_error:
                message = f"결제 실패: 결제사 응답 {response.status_code} {response.text[:200]}"
                logger.error(message, extra={"feature": "pay_reservation"})
            return response.is_success
        except httpx.HTTPError as exc:
            logger.error("결제 실패: %s", exc, extra={"feature": "pay_reservation"})
            return False
        finally:
            elapsed = time.monotonic() - started
            payment_duration.record(elapsed, {"outcome": outcome})
            if elapsed > self._slow_seconds:
                logger.warning("결제사 응답 지연: %.2f초", elapsed, extra={"feature": "pay_reservation"})
