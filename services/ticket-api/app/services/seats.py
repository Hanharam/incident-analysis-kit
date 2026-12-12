"""좌석 조회와 선점."""

from psycopg.rows import class_row

from app.core.database import Database
from app.core.telemetry import logger
from app.exceptions import SeatUnavailable
from app.internal import demo
from app.schemas import Hold, Seat


class SeatService:
    def __init__(self, database: Database) -> None:
        self._database = database

    def find(self, offset: int, limit: int) -> list[Seat]:
        with self._database.connection() as conn:
            return (
                conn.cursor(row_factory=class_row(Seat))
                .execute("SELECT id, seat_no, status FROM seats WHERE id > %s ORDER BY id LIMIT %s", (offset, limit))
                .fetchall()
            )

    def hold(self, seat_id: int) -> Hold:
        conn = self._database.acquire()
        leaked = False
        try:
            held = conn.execute(
                "UPDATE seats SET status = 'held' WHERE id = %s AND status = 'available' RETURNING id", (seat_id,)
            ).fetchone()
            if not held:
                logger.info("이미 선점된 좌석 요청: seat_id=%s", seat_id, extra={"feature": "hold_seat"})
                # 장애 1: 새 버전의 이 경로는 빌린 연결을 돌려주지 않는다
                leaked = demo.current().scenario == 1
                raise SeatUnavailable
            (reservation_id,) = conn.execute(
                "INSERT INTO reservations (seat_id) VALUES (%s) RETURNING id", (seat_id,)
            ).fetchone()
            return Hold(reservation_id=reservation_id, seat_id=seat_id)
        finally:
            if not leaked:
                self._database.release(conn)
