"""업무 오류와 HTTP 응답의 연결."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from app.core.telemetry import logger


class TicketError(Exception):
    status_code = 500
    detail = "처리하지 못했습니다"


class SeatUnavailable(TicketError):
    status_code = 409
    detail = "이미 선점된 좌석입니다"


class ReservationNotFound(TicketError):
    status_code = 404
    detail = "결제할 예매가 없습니다"


class PaymentFailed(TicketError):
    status_code = 502
    detail = "결제에 실패했습니다"


async def _ticket_error(_request: Request, exc: TicketError) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


async def _pool_timeout(request: Request, exc: PoolTimeout) -> JSONResponse:
    feature = getattr(request.scope.get("route"), "name", "unknown")
    logger.error("DB 연결을 얻지 못함: %s", exc, extra={"feature": feature})
    return JSONResponse({"detail": "일시적으로 처리할 수 없습니다"}, status_code=503)


def register(app: FastAPI) -> None:
    app.add_exception_handler(TicketError, _ticket_error)
    app.add_exception_handler(PoolTimeout, _pool_timeout)
