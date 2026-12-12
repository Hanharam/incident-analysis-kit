from fastapi import APIRouter

from app.dependencies import ReservationServiceDep
from app.schemas import Payment

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("/{reservation_id}/pay")
def pay_reservation(reservation_id: int, service: ReservationServiceDep) -> Payment:
    return service.pay(reservation_id)
