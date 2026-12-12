"""5단계 확인. 장애 2~5를 차례로 재현하고 MCP 도구로 핵심 단서가 보이는지 확인한다.

    RUN_SCENARIO=1 uv run --project services/mcp-server --with pytest pytest tests/test_stage5.py   # 약 20분

로컬의 예매, 관측 데이터를 초기화한다.
"""

import os
import subprocess
import time

import pytest
from test_stage2 import ROOT, call

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_SCENARIO"), reason="RUN_SCENARIO=1일 때만 실행")


def scenario(*args):
    result = subprocess.run(["scripts/scenario.sh", *args], cwd=ROOT, capture_output=True, text=True, timeout=400)
    assert result.returncode == 0, result.stdout + result.stderr
    print(result.stdout)


@pytest.fixture
def start():
    """정상 상태로 2분 실행한 뒤 장애를 시작하고, 끝나면 초기화한다."""

    def run(number: int) -> None:
        scenario("reset")
        scenario("normal", "2")
        scenario(str(number))
        time.sleep(45)

    yield run
    scenario("reset")


def metrics(*names: str) -> dict[str, dict]:
    """지표 이름별 시계열."""
    found = call("get_metrics", service="ticket-api", metrics=list(names))["metrics"]
    for metric in found:
        print(metric["name"], metric["series"])
    return {m["name"]: m["series"] for m in found}


def latest(series: list[dict]) -> float:
    return series[0]["points"][-1][1]


def errors() -> list[dict]:
    return call("search_logs", service="ticket-api", level="ERROR", limit=20)["logs"]


def test_duplicate_sale_has_no_errors(start):
    start(2)
    found = metrics("seats_sold", "reservations_paid", "error_rate")
    assert latest(found["reservations_paid"]) - latest(found["seats_sold"]) >= 3
    assert found["error_rate"][0]["max"]["value"] == 0
    assert errors() == []
    assert call("list_deploys", service="ticket-api")["deploys"][0]["version"] == "v1.5.0"


def test_slow_payment_provider(start):
    start(3)
    found = metrics("payment_latency_p50", "db_connections_in_use", "error_rate")
    assert latest(found["payment_latency_p50"]) > 2
    assert found["db_connections_in_use"][0]["max"]["value"] < 12
    traces = call("search_traces", service="ticket-api", min_duration_ms=2500)["traces"]
    spans = call("get_trace", trace_id=traces[0]["trace_id"])["spans"]
    charge = next(s for s in spans if "payment-gateway" in str(s["attributes"].get("url.full", "")))
    assert charge["duration_ms"] > 2500
    assert charge["duration_ms"] > 0.95 * traces[0]["duration_ms"]


def test_traffic_surge(start):
    start(4)
    found = metrics("request_rate", "db_connections_in_use", "error_rate")
    assert found["request_rate"][0]["max"]["value"] > 80
    assert found["db_connections_in_use"][0]["max"]["value"] == 20
    assert found["error_rate"][0]["max"]["value"] > 5
    assert any("DB 연결을 얻지 못함" in e["message"] for e in errors())
    # 새 배포가 없어야 장애 1과 구분된다
    assert call("list_deploys", service="ticket-api")["deploys"][0]["version"] == "v1.4.0"


def test_rejected_payment_key(start):
    start(5)
    found = metrics("payment_latency_p50", "payment_rate_by_outcome")
    assert latest(found["payment_latency_p50"]) < 0.2
    logs = errors()
    assert logs and all("401" in e["message"] for e in logs)
    assert all("demo-payment-key" not in e["message"] for e in logs)
