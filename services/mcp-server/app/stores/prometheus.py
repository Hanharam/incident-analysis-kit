"""지표 조회."""

import math
from typing import Any

from app.config import Metric, get_settings
from app.stores.http import get_json
from app.timerange import TimeRange, iso_from_ns

EXPORT_INTERVAL_SECONDS = 10
MAX_SAMPLES = 2000
MAX_POINTS = 30


def query(metric: Metric, period: TimeRange) -> list[dict[str, Any]]:
    """계열마다 통계와 시간별 값을 돌려준다.

    통계는 촘촘하게 조회한 전체 값으로 계산하고, 시간별 값만 최대 30개로 줄인다.
    """
    step = max(EXPORT_INTERVAL_SECONDS, math.ceil(period.seconds / MAX_SAMPLES))
    body = get_json(
        "Prometheus(지표)",
        f"{get_settings().prometheus_url}/api/v1/query_range",
        {"query": metric.query, "start": period.start.timestamp(), "end": period.end.timestamp(), "step": step},
    )
    series = []
    for result in body["data"]["result"]:
        samples = [(t, float(v)) for t, v in result["values"] if math.isfinite(float(v))]
        if samples:
            series.append({"labels": result["metric"], **_summarize(samples)})
    return series


def _summarize(samples: list[tuple[float, float]]) -> dict[str, Any]:
    low = min(samples, key=lambda s: s[1])
    high = max(samples, key=lambda s: s[1])
    stride = math.ceil(len(samples) / MAX_POINTS)
    # 마지막 값이 항상 들어가도록 뒤에서부터 고른다
    points = samples[::-1][::stride][::-1]
    return {
        "average": _round(sum(v for _, v in samples) / len(samples)),
        "min": _point(low),
        "max": _point(high),
        # 개수가 많으므로 [시:분:초, 값]으로 짧게 적는다
        "points": [[_time(t)[11:], _round(v)] for t, v in points],
    }


def _point(sample: tuple[float, float]) -> dict[str, Any]:
    return {"time": _time(sample[0]), "value": _round(sample[1])}


def _time(seconds: float) -> str:
    return iso_from_ns(int(seconds) * 10**9)[:19]


def _round(value: float) -> float:
    return float(f"{value:.4g}") if abs(value) < 1000 else round(value, 1)
