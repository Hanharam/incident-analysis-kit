"""실행 중인 장애와 앱 버전을 DB에서 주기적으로 읽는다.

이 모듈은 로그, 지표, 트레이스를 남기지 않는다. 장애 번호가 관측 데이터에 보이면
분석 결과를 검증할 수 없기 때문이다.
"""

import threading
import time
from dataclasses import dataclass

from app import db


@dataclass(frozen=True)
class State:
    scenario: int = 0
    app_version: str = "unknown"
    seats_sold: int = 0
    reservations_paid: int = 0


_state = State()
_stop = threading.Event()


def current() -> State:
    return _state


def _refresh(conn) -> None:
    global _state
    row = conn.execute(
        """SELECT scenario, app_version,
                  (SELECT count(*) FROM seats WHERE status = 'sold'),
                  (SELECT count(*) FROM reservations WHERE status = 'paid')
           FROM demo_state"""
    ).fetchone()
    if row:
        _state = State(*row)


def _loop() -> None:
    conn = None
    while not _stop.is_set():
        try:
            conn = conn or db.background_connection()
            _refresh(conn)
        except Exception:
            if conn:
                conn.close()
            conn = None
        _stop.wait(2)


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="state").start()
    deadline = time.monotonic() + 10
    while _state.app_version == "unknown" and time.monotonic() < deadline:
        time.sleep(0.1)


def stop() -> None:
    _stop.set()
