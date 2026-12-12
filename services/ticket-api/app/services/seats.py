"""좌석 조회와 선점."""

import random

import psycopg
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
            seats = (
                conn.cursor(row_factory=class_row(Seat))
                .execute("SELECT id, seat_no, status FROM seat_list(%s, %s)", (offset, limit))
                .fetchall()
            )
        # 장애와 무관하게 평소에도 남는 경고
        if random.random() < 0.005:
            logger.warning("좌석 배치도 캐시 갱신 지연, 이전 값을 사용함", extra={"feature": "list_seats"})
        return seats

    def hold(self, seat_id: int) -> Hold:
        conn = self._database.acquire()
        leaked = False
        try:
            if not self._take(conn, seat_id):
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

    @staticmethod
    def _take(conn: psycopg.Connection, seat_id: int) -> bool:
        """빈 좌석이면 선점 상태로 바꾼다."""
        if demo.current().scenario == 2:
            # 장애 2: 새 버전은 확인과 변경을 나눠 실행해 동시에 온 요청이 모두 성공할 수 있다
            row = conn.execute("SELECT status FROM seats WHERE id = %s", (seat_id,)).fetchone()
            if not row or row[0] != "available":
                return False
            conn.execute("UPDATE seats SET status = 'held' WHERE id = %s", (seat_id,))
            return True
        held = conn.execute(
            "UPDATE seats SET status = 'held' WHERE id = %s AND status = 'available' RETURNING id", (seat_id,)
        ).fetchone()
        return held is not None
