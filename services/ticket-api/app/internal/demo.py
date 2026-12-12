"""실행 중인 장애와 앱 버전을 DB에서 주기적으로 읽는다.

이 모듈은 로그, 지표, 트레이스를 남기지 않는다. 장애 번호가 관측 데이터에 보이면
분석 결과를 검증할 수 없기 때문이다.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import psycopg

from app.core.database import Database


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


def _refresh(conn: psycopg.Connection, on_deploy: Callable[[], None]) -> None:
    global _state
    row = conn.execute(
        """SELECT scenario, app_version,
                  (SELECT count(*) FROM seats WHERE status = 'sold'),
                  (SELECT count(*) FROM reservations WHERE status = 'paid')
           FROM demo_state"""
    ).fetchone()
    if row:
        deployed = _state.app_version not in ("unknown", row[1])
        _state = State(*row)
        if deployed:
            on_deploy()


def _loop(database: Database, on_deploy: Callable[[], None]) -> None:
    conn = None
    while not _stop.is_set():
        try:
            conn = conn or database.untraced_connection()
            _refresh(conn, on_deploy)
        except Exception:
            if conn:
                conn.close()
            conn = None
        _stop.wait(2)


def start(database: Database, on_deploy: Callable[[], None]) -> None:
    """상태를 읽기 시작한다. 앱 버전이 바뀌면 on_deploy를 호출한다."""
    threading.Thread(target=_loop, args=(database, on_deploy), daemon=True, name="state").start()
    deadline = time.monotonic() + 10
    while _state.app_version == "unknown" and time.monotonic() < deadline:
        time.sleep(0.1)


def stop() -> None:
    _stop.set()
