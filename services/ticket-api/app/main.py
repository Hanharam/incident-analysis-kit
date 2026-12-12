"""티켓 예매 API: 좌석 조회, 선점, 결제."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import to_thread
from fastapi import FastAPI

from app import exceptions
from app.core import telemetry
from app.core.config import get_settings
from app.core.telemetry import logger
from app.dependencies import get_database, get_payment_client
from app.internal import demo
from app.routers import health, reservations, seats


def _log_started() -> None:
    logger.info("서비스 시작", extra={"feature": "startup"})


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    to_thread.current_default_thread_limiter().total_tokens = get_settings().worker_threads
    database = get_database()
    demo.start(database, on_deploy=_log_started)
    database.open()
    _log_started()
    yield
    demo.stop()
    database.close()
    get_payment_client().close()
    telemetry.shutdown()


app = FastAPI(title="ticket-api", lifespan=lifespan)
app.include_router(health.router)
app.include_router(seats.router)
app.include_router(reservations.router)
exceptions.register(app)
telemetry.setup(app, get_database())
