"""선점한 좌석의 결제."""

from app.core.database import Database
from app.exceptions import PaymentFailed, ReservationNotFound
from app.schemas import Payment
from app.services.payment import PaymentClient


class ReservationService:
    def __init__(self, database: Database, payment: PaymentClient) -> None:
        self._database = database
        self._payment = payment

    def pay(self, reservation_id: int) -> Payment:
        with self._database.connection() as conn:
            row = conn.execute(
                "SELECT seat_id FROM reservations WHERE id = %s AND status = 'pending'", (reservation_id,)
            ).fetchone()
        if not row:
            raise ReservationNotFound

        # 결제사를 기다리는 동안에는 DB 연결을 잡고 있지 않는다
        approved = self._payment.charge(reservation_id)
        reservation_status, seat_status = ("paid", "sold") if approved else ("failed", "available")

        with self._database.connection() as conn, conn.transaction():
            conn.execute("UPDATE reservations SET status = %s WHERE id = %s", (reservation_status, reservation_id))
            conn.execute("UPDATE seats SET status = %s WHERE id = %s", (seat_status, row[0]))
        if not approved:
            raise PaymentFailed
        return Payment(reservation_id=reservation_id, status="paid")
