"""예매 처리용 연결 풀과, 지표·상태 조회용 별도 연결."""

import os
from contextlib import contextmanager

import psycopg
from opentelemetry import trace
from psycopg_pool import ConnectionPool

POOL_MAX = 20
POOL_TIMEOUT = 3.0

tracer = trace.get_tracer("ticket-api")

pool = ConnectionPool(
    os.environ["DATABASE_URL"],
    min_size=5,
    max_size=POOL_MAX,
    timeout=POOL_TIMEOUT,
    kwargs={"autocommit": True},
    open=False,
)


def acquire() -> psycopg.Connection:
    """풀에서 연결을 빌린다. 빌린 쪽이 release로 돌려줘야 한다."""
    with tracer.start_as_current_span("db.pool.acquire"):
        return pool.getconn()


def release(conn: psycopg.Connection) -> None:
    pool.putconn(conn)


@contextmanager
def connection():
    conn = acquire()
    try:
        yield conn
    finally:
        release(conn)


def in_use() -> int:
    stats = pool.get_stats()
    return stats["pool_size"] - stats["pool_available"]


def waiting() -> int:
    return pool.get_stats().get("requests_waiting", 0)


def background_connection() -> psycopg.Connection:
    """풀이 고갈돼도 지표를 낼 수 있도록 따로 쓰는 연결.

    기본 커서를 지정해 자동 계측에서 제외한다. 실행한 SQL이 트레이스에 남지 않는다.
    """
    conn = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, connect_timeout=3)
    conn.cursor_factory = psycopg.Cursor
    return conn
