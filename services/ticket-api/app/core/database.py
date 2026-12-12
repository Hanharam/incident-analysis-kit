"""예매 처리용 DB 연결 풀."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from opentelemetry import trace
from psycopg_pool import ConnectionPool

from app.core.config import Settings

tracer = trace.get_tracer("ticket-api")


class Database:
    def __init__(self, settings: Settings) -> None:
        self._url = settings.database_url
        self.pool_max = settings.db_pool_max
        self._pool = ConnectionPool(
            settings.database_url,
            min_size=settings.db_pool_min,
            max_size=settings.db_pool_max,
            timeout=settings.db_pool_timeout_seconds,
            kwargs={"autocommit": True},
            open=False,
        )

    def open(self) -> None:
        self._pool.open(wait=True, timeout=15)

    def close(self) -> None:
        self._pool.close()

    def acquire(self) -> psycopg.Connection:
        """풀에서 연결을 빌린다. 빌린 쪽이 release로 돌려줘야 한다."""
        with tracer.start_as_current_span("db.pool.acquire"):
            return self._pool.getconn()

    def release(self, conn: psycopg.Connection) -> None:
        self._pool.putconn(conn)

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        conn = self.acquire()
        try:
            yield conn
        finally:
            self.release(conn)

    def in_use(self) -> int:
        stats = self._pool.get_stats()
        return stats["pool_size"] - stats["pool_available"]

    def waiting(self) -> int:
        return self._pool.get_stats().get("requests_waiting", 0)

    def untraced_connection(self) -> psycopg.Connection:
        """풀이 고갈돼도 쓸 수 있는 별도 연결.

        기본 커서를 지정해 자동 계측에서 제외하므로 실행한 SQL이 트레이스에 남지 않는다.
        """
        conn = psycopg.connect(self._url, autocommit=True, connect_timeout=3)
        conn.cursor_factory = psycopg.Cursor
        return conn
