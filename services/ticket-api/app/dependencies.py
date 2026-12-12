"""라우터에 주입하는 객체."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.core.database import Database
from app.services.payment import PaymentClient
from app.services.reservations import ReservationService
from app.services.seats import SeatService


@lru_cache
def get_database() -> Database:
    return Database(get_settings())


@lru_cache
def get_payment_client() -> PaymentClient:
    return PaymentClient(get_settings())


async def get_seat_service(database: Annotated[Database, Depends(get_database)]) -> SeatService:
    return SeatService(database)


async def get_reservation_service(
    database: Annotated[Database, Depends(get_database)],
    payment: Annotated[PaymentClient, Depends(get_payment_client)],
) -> ReservationService:
    return ReservationService(database, payment)


SeatServiceDep = Annotated[SeatService, Depends(get_seat_service)]
ReservationServiceDep = Annotated[ReservationService, Depends(get_reservation_service)]
