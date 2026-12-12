from typing import Annotated

from fastapi import APIRouter, Query, status

from app.dependencies import SeatServiceDep
from app.schemas import Hold, Seat

router = APIRouter(prefix="/seats", tags=["seats"])


@router.get("")
def list_seats(
    service: SeatServiceDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Seat]:
    return service.find(offset, limit)


@router.post("/{seat_id}/hold", status_code=status.HTTP_201_CREATED)
def hold_seat(seat_id: int, service: SeatServiceDep) -> Hold:
    return service.hold(seat_id)
