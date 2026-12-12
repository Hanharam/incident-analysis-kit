"""1단계 확인. 컨테이너가 켜진 상태에서 실행한다.

    uv run --with pytest pytest tests/test_stage1.py            # 데이터를 지우지 않는 확인
    RUN_SCENARIO=1 uv run --with pytest pytest tests/test_stage1.py   # 초기화와 장애 1 재현까지 (약 5분)
"""

import json
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlencode

import pytest

ROOT = Path(__file__).resolve().parent.parent


def compose(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "compose", *args], cwd=ROOT, check=check, capture_output=True, text=True, timeout=60
    )


def lgtm(url: str, **params) -> dict:
    out = compose("exec", "-T", "otel-lgtm", "curl", "-sf", f"{url}?{urlencode(params)}").stdout
    return json.loads(out)


def metric(query: str) -> float:
    result = lgtm("http://localhost:9090/api/v1/query", query=query)["data"]["result"]
    return float(result[0]["value"][1]) if result else 0.0


def log_count(query: str) -> int:
    end = time.time_ns()
    data = lgtm(
        "http://localhost:3100/loki/api/v1/query_range", query=query, limit=5, start=end - 3600 * 10**9, end=end
    )
    return sum(len(s["values"]) for s in data["data"]["result"])


def trace_count(query: str) -> int:
    end = int(time.time())
    return len(lgtm("http://localhost:3200/api/search", q=query, start=end - 3600, end=end).get("traces") or [])


def reader(sql: str) -> subprocess.CompletedProcess:
    # 읽기 전용 기본값을 일부러 꺼서, 권한(GRANT)만으로도 막히는지 확인한다
    command = (
        'PGPASSWORD="$OPS_READER_PASSWORD" PGOPTIONS="-c default_transaction_read_only=off" '
        'psql -h 127.0.0.1 -U ops_reader -d tickets -v ON_ERROR_STOP=1 -Atc "$0"'
    )
    return compose("exec", "-T", "postgres", "sh", "-c", command, sql, check=False)


def test_reader_can_read_deployments():
    result = reader("SELECT count(*) FROM deployments")
    assert result.returncode == 0 and int(result.stdout) >= 2


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO deployments (service, version, description) VALUES ('x', 'x', 'x')",
        "UPDATE deployments SET version = 'x'",
        "DELETE FROM deployments",
        "TRUNCATE deployments",
        "DROP TABLE deployments",
        "CREATE TABLE x (i int)",
        "CREATE TEMP TABLE x (i int)",
        "CALL reset_demo()",
        "SELECT * FROM seats",
        "SELECT * FROM reservations",
        "SELECT * FROM demo_state",
    ],
)
def test_reader_is_denied(sql):
    result = reader(sql)
    assert result.returncode != 0
    assert "permission denied" in result.stderr or "must be owner" in result.stderr


def test_only_grafana_and_mcp_are_published():
    published = {}
    for line in compose("ps", "--format", "json").stdout.splitlines():
        container = json.loads(line)
        ports = {(p["URL"], p["PublishedPort"]) for p in container["Publishers"] or [] if p["PublishedPort"]}
        if ports:
            published[container["Service"]] = ports
    assert published == {"otel-lgtm": {("127.0.0.1", 3000)}, "mcp-server": {("127.0.0.1", 8100)}}


def test_stores_reachable_from_other_containers():
    """2단계의 mcp-server가 조회할 수 있어야 한다."""
    code = (
        "from urllib.request import urlopen\n"
        "for p in ('3100/ready', '9090/-/ready', '3200/ready'):\n"
        "    urlopen(f'http://otel-lgtm:{p}', timeout=5).close()"
    )
    compose("exec", "-T", "ticket-api", "python", "-c", code)


def test_scenario_is_not_visible_in_telemetry():
    # 데이터가 없어서 0건인 경우와 구분한다
    assert log_count('{service_name="ticket-api"}') > 0
    assert trace_count('{span.db.statement =~ ".*seats.*"}') > 0

    assert log_count('{service_name="ticket-api"} |~ "(?i)demo_state|scenario|장애"') == 0
    assert trace_count('{span.db.statement =~ ".*(demo_state|scenario).*"}') == 0
    names = lgtm("http://localhost:9090/api/v1/label/__name__/values")["data"]
    assert not [n for n in names if "scenario" in n or "demo" in n]


@pytest.mark.skipif(not os.environ.get("RUN_SCENARIO"), reason="데이터를 초기화하므로 RUN_SCENARIO=1일 때만 실행")
def test_scenario_1_appears_and_resets():
    def scenario(*args):
        result = subprocess.run(
            ["scripts/scenario.sh", *args], cwd=ROOT, capture_output=True, text=True, timeout=400
        )
        assert result.returncode == 0, result.stdout + result.stderr

    requests = "sum(rate(http_server_request_duration_seconds_count[1m]))"
    scenario("reset")
    try:
        scenario("normal", "2")
        assert metric("db_pool_in_use") < 10
        before = metric(requests)

        scenario("1")
        assert metric("db_pool_in_use") == 20
        assert metric(requests) == pytest.approx(before, rel=0.4), "요청 수는 그대로여야 한다"
        assert log_count('{service_name="ticket-api"} | severity_text="ERROR" | trace_id != ""') > 0
    finally:
        scenario("reset")
    scenario("normal", "1")
    assert metric("db_pool_in_use") < 10
