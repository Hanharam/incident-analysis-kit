"""로그 조회."""

import json
from typing import Any, Literal

from app.config import get_settings
from app.stores.http import get_json
from app.timerange import TimeRange, iso_from_ns

MAX_LOGS = 50
Level = Literal["INFO", "WARN", "ERROR"]


def search(
    service: str,
    period: TimeRange,
    level: Level | None,
    feature: str | None,
    text: str | None,
    oldest_first: bool,
    limit: int,
) -> dict[str, Any]:
    selector = _selector(service, level, feature, text)
    base = f"{get_settings().loki_url}/loki/api/v1"
    counts = get_json(
        "Loki(로그)",
        f"{base}/query",
        {
            "query": f"sum by (severity_text, feature) (count_over_time({selector} [{period.seconds}s]))",
            "time": _ns(period.end.timestamp()),
        },
    )["data"]["result"]
    streams = get_json(
        "Loki(로그)",
        f"{base}/query_range",
        {
            "query": selector,
            "start": _ns(period.start.timestamp()),
            "end": _ns(period.end.timestamp()),
            "limit": limit,
            "direction": "forward" if oldest_first else "backward",
        },
    )["data"]["result"]

    entries = sorted(
        ((int(ns), stream["stream"], message) for stream in streams for ns, message in stream["values"]),
        key=lambda e: e[0],
        reverse=not oldest_first,
    )[:limit]
    groups = [
        {
            "level": r["metric"].get("severity_text", ""),
            "feature": r["metric"].get("feature", ""),
            "count": int(float(r["value"][1])),
        }
        for r in counts
    ]
    return {
        "total": sum(g["count"] for g in groups),
        "counts": sorted(groups, key=lambda g: -g["count"]),
        "logs": [
            {
                "time": iso_from_ns(ns),
                "level": labels.get("severity_text", ""),
                "feature": labels.get("feature", ""),
                "app_version": labels.get("app_version", ""),
                "message": message,
                "trace_id": labels.get("trace_id"),
            }
            for ns, labels, message in entries
        ],
    }


def _selector(service: str, level: str | None, feature: str | None, text: str | None) -> str:
    query = f"{{service_name={_quote(service)}}}"
    if text:
        query += f" |= {_quote(text)}"
    if level:
        query += f" | severity_text={_quote(level)}"
    if feature:
        query += f" | feature={_quote(feature)}"
    return query


def _quote(value: str) -> str:
    """LogQL 문자열로 감싼다. 입력이 조회문으로 해석되지 않게 한다."""
    return json.dumps(value, ensure_ascii=False)


def _ns(seconds: float) -> int:
    return int(seconds * 1000) * 10**6
