"""트레이스 조회."""

import json
from typing import Any

from app.config import get_settings
from app.stores.http import get_json
from app.timerange import TimeRange, iso_from_ns

MAX_TRACES = 20
MAX_SPANS = 100
STORE = "Tempo(트레이스)"
SPAN_ATTRIBUTES = (
    "app_version",
    "http.request.method",
    "http.response.status_code",
    "url.path",
    "url.full",
    "db.statement",
    "error.type",
)


def search(
    service: str, period: TimeRange, min_duration_ms: int | None, errors_only: bool, limit: int
) -> list[dict[str, Any]]:
    conditions = [f"resource.service.name={json.dumps(service)}", "kind=server"]
    if min_duration_ms:
        conditions.append(f"duration>={int(min_duration_ms)}ms")
    if errors_only:
        conditions.append("status=error")
    body = get_json(
        STORE,
        f"{get_settings().tempo_url}/api/search",
        {
            "q": f"{{{' && '.join(conditions)}}} | select(span.http.response.status_code, status)",
            "start": int(period.start.timestamp()),
            "end": int(period.end.timestamp()) + 1,
            "limit": limit,
        },
    )
    traces = []
    for trace in body.get("traces") or []:
        span = trace["spanSets"][0]["spans"][0]
        attributes = _attributes(span)
        traces.append(
            {
                # Tempo는 앞자리 0을 떼고 주므로 로그의 trace_id와 같은 32자리로 맞춘다
                "trace_id": trace["traceID"].zfill(32),
                "request": trace.get("rootTraceName", ""),
                "time": iso_from_ns(span["startTimeUnixNano"]),
                "duration_ms": _ms(int(span["durationNanos"])),
                "status_code": attributes.get("http.response.status_code"),
                "error": attributes.get("status") == "error",
            }
        )
    return sorted(traces, key=lambda t: t["time"], reverse=True)


def get(trace_id: str) -> list[dict[str, Any]] | None:
    """구간을 시작 순서로 돌려준다. 트레이스가 없으면 None."""
    body = get_json(STORE, f"{get_settings().tempo_url}/api/traces/{trace_id}", missing_ok=True)
    if body is None:
        return None
    spans = sorted(
        (span for batch in body["batches"] for scope in batch["scopeSpans"] for span in scope["spans"]),
        key=lambda s: int(s["startTimeUnixNano"]),
    )
    if not spans:
        return None
    names = {s["spanId"]: s["name"] for s in spans}
    origin = int(spans[0]["startTimeUnixNano"])
    return [_span(s, origin, names) for s in spans]


def _span(span: dict[str, Any], origin: int, names: dict[str, str]) -> dict[str, Any]:
    start, end = int(span["startTimeUnixNano"]), int(span["endTimeUnixNano"])
    status = span.get("status") or {}
    attributes = _attributes(span)
    result = {
        "name": span["name"],
        "parent": names.get(span.get("parentSpanId", "")),
        "started_at": iso_from_ns(start),
        "offset_ms": _ms(start - origin),
        "duration_ms": _ms(end - start),
        "error": status.get("code") == "STATUS_CODE_ERROR",
        "attributes": {k: attributes[k] for k in SPAN_ATTRIBUTES if k in attributes},
    }
    if status.get("message"):
        result["error_message"] = status["message"]
    return result


def _attributes(item: dict[str, Any]) -> dict[str, Any]:
    return {a["key"]: next(iter(a["value"].values()), None) for a in item.get("attributes", [])}


def _ms(nanoseconds: int) -> float:
    return round(nanoseconds / 1e6, 1)
