"""배포 이력 조회. deployments만 읽을 수 있는 ops_reader 계정을 쓴다."""

from typing import Any

import psycopg

from app.config import get_settings
from app.stores.http import unavailable
from app.timerange import TimeRange, iso

MAX_DEPLOYS = 50


def query(service: str, period: TimeRange) -> list[dict[str, Any]]:
    try:
        with psycopg.connect(
            get_settings().database_url.get_secret_value(),
            connect_timeout=5,
            options="-c statement_timeout=5000",
        ) as conn:
            rows = conn.execute(
                """SELECT version, deployed_at, description FROM deployments
                   WHERE service = %s AND deployed_at BETWEEN %s AND %s
                   ORDER BY deployed_at DESC LIMIT %s""",
                (service, period.start, period.end, MAX_DEPLOYS),
            ).fetchall()
    except psycopg.Error as exc:
        raise unavailable("PostgreSQL(배포 이력)") from exc
    return [{"version": v, "deployed_at": iso(at), "description": d} for v, at, d in rows]
