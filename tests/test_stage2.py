"""2단계 확인. 장애 1이 진행 중인 상태(scripts/scenario.sh 1)에서 실행한다.

    uv run --project services/mcp-server --with pytest pytest tests/test_stage2.py
"""

import asyncio
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parent.parent
ENV = dict(
    line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines() if "=" in line and not line.startswith("#")
)
URL, TOKEN = ENV["MCP_URL"], ENV["MCP_TOKEN"]


def with_client(action):
    async def run():
        headers = {"Authorization": f"Bearer {TOKEN}"}
        async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
            async with Client(streamable_http_client(URL, http_client=http)) as client:
                return await action(client)

    return asyncio.run(run())


def call_raw(tool: str, **arguments):
    return with_client(lambda client: client.call_tool(tool, arguments))


def call(tool: str, **arguments) -> dict:
    result = call_raw(tool, **arguments)
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


def error(tool: str, **arguments) -> str:
    result = call_raw(tool, **arguments)
    assert result.is_error
    return result.content[0].text


@pytest.mark.parametrize("header", [None, "Bearer wrong", "Bearer", TOKEN, f"Basic {TOKEN}", f"Bearer {TOKEN}x"])
def test_rejects_bad_token(header):
    headers = {"Authorization": header} if header else {}
    assert httpx2.post(URL, json={}, headers=headers).status_code == 401


def test_tools_are_read_only():
    tools = with_client(lambda client: client.list_tools()).tools
    assert {t.name for t in tools} == {
        "list_services", "get_metrics", "search_logs", "search_traces", "get_trace", "list_deploys", "search_runbook",
    }  # fmt: skip
    assert all(t.annotations.read_only_hint for t in tools)


def test_every_metric_returns_data():
    (service,) = call("list_services")["services"]
    names = [m["name"] for m in service["metrics"]]
    for i in range(0, len(names), 8):
        for metric in call("get_metrics", service="ticket-api", metrics=names[i : i + 8])["metrics"]:
            assert metric["series"], metric["name"]
            assert all(len(s["points"]) <= 30 for s in metric["series"])


def test_scenario_1_is_visible_in_all_four_sources():
    metric = call("get_metrics", service="ticket-api", metrics=["db_connections_in_use", "error_rate"])
    in_use, errors = (m["series"][0] for m in metric["metrics"])
    assert in_use["max"]["value"] == 20 and errors["max"]["value"] > 50

    logs = call("search_logs", service="ticket-api", level="ERROR", order="oldest", limit=5)
    assert logs["total"] > len(logs["logs"]) == 5
    assert [e["time"] for e in logs["logs"]] == sorted(e["time"] for e in logs["logs"])

    traces = call("search_traces", service="ticket-api", errors_only=True, min_duration_ms=1000)
    assert traces["count"] > 0 and all(t["error"] and t["duration_ms"] >= 1000 for t in traces["traces"])

    # 로그에서 트레이스로 이어지고, 오래 걸린 구간이 DB 연결 대기임을 볼 수 있다
    trace = call("get_trace", trace_id=logs["logs"][0]["trace_id"])
    acquire = next(s for s in trace["spans"] if s["name"] == "db.pool.acquire" and s["error"])
    assert acquire["duration_ms"] > 2900

    deploys = call("list_deploys", service="ticket-api")["deploys"]
    assert deploys[0]["version"] == "v1.5.0"
    first_error = datetime.fromisoformat(logs["logs"][0]["time"])
    assert timedelta(0) < first_error - datetime.fromisoformat(deploys[0]["deployed_at"]) < timedelta(minutes=3)

    ids = [r["evidence_id"] for r in (metric, logs, traces, trace)]
    assert len(set(ids)) == 4
    assert all(re.fullmatch(r"(metric|log|trace)-[0-9a-f]{6}", i) for i in ids)


def test_trace_ids_are_complete():
    for trace in call("search_traces", service="ticket-api")["traces"]:
        assert len(trace["trace_id"]) == 32
        assert call("get_trace", trace_id=trace["trace_id"])["found"]


def test_empty_results_have_evidence():
    past = {"start": "2026-01-01T00:00:00", "end": "2026-01-01T01:00:00"}
    logs = call("search_logs", service="ticket-api", text="없는 문자열")
    assert logs["total"] == 0 and logs["evidence_id"].startswith("log-")
    assert call("list_deploys", service="ticket-api", **past)["evidence_id"].startswith("deploy-")
    assert call("search_traces", service="ticket-api", **past)["count"] == 0
    missing = call("get_trace", trace_id="0" * 31 + "1")
    assert missing["found"] is False and missing["evidence_id"].startswith("trace-")
    metric = call("get_metrics", service="ticket-api", metrics=["request_rate"], **past)
    assert metric["metrics"][0]["series"] == [] and metric["evidence_id"].startswith("metric-")


def test_input_is_not_interpreted_as_a_query():
    for text in ['" or 1=1', '"} | json', "`", "\\", "한글"]:
        assert call("search_logs", service="ticket-api", text=text)["total"] == 0
        assert call("search_logs", service="ticket-api", feature=text)["total"] == 0


def test_bad_input_is_explained():
    assert "ticket-api" in error("search_logs", service="other")
    assert "request_rate" in error("get_metrics", service="ticket-api", metrics=["sum(up)"])
    assert "24시간" in error("search_logs", service="ticket-api", start="2026-01-01T00:00:00")
    assert "start" in error("search_logs", service="ticket-api", start="2100-01-01T00:00:00")
    error("get_trace", trace_id="../../status/config")


def test_scenario_is_not_exposed():
    outputs = [
        call("list_services"),
        call("list_deploys", service="ticket-api"),
        call("search_logs", service="ticket-api", limit=50),
    ]
    assert not re.search("scenario|demo|장애", json.dumps(outputs, ensure_ascii=False))


def test_unreachable_stores_are_errors_not_empty(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "services/mcp-server"))
    for name in ("LOKI_URL", "PROMETHEUS_URL", "TEMPO_URL"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://ops_reader:secret-pw@127.0.0.1:1/tickets")
    monkeypatch.setenv("MCP_TOKENS", "test:0123456789abcdef")
    from app.server import mcp

    async def run():
        async with Client(mcp) as client:
            return [
                await client.call_tool("get_metrics", {"service": "ticket-api", "metrics": ["request_rate"]}),
                await client.call_tool("search_logs", {"service": "ticket-api"}),
                await client.call_tool("search_traces", {"service": "ticket-api"}),
                await client.call_tool("get_trace", {"trace_id": "a" * 32}),
                await client.call_tool("list_deploys", {"service": "ticket-api"}),
            ]

    for result in asyncio.run(run()):
        text = result.content[0].text
        assert result.is_error and "0건이라는 뜻이 아니라" in text
        assert "secret-pw" not in text and "evidence_id" not in text
