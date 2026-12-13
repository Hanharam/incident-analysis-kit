"""3단계 확인. Claude Code를 실제로 실행하는 시험은 사용량이 들기 때문에 RUN_CLAUDE=1일 때만 한다.

    uv run --project services/mcp-server --with pytest pytest tests/test_stage3.py
    RUN_CLAUDE=1 uv run ... pytest tests/test_stage3.py    # 장애 1이 진행 중이어야 한다

저장소에는 장애 코드가 있으므로 Skill과 연결 설정만 복사한 임시 폴더에서 실행한다.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from test_stage2 import ENV, ROOT, call

needs_claude = pytest.mark.skipif(not os.environ.get("RUN_CLAUDE"), reason="RUN_CLAUDE=1일 때만 실행")
SECTIONS = ["장애 요약", "점검 결과", "원인", "즉시 조치", "조치 후 확인", "재발 방지"]


def ask(folder: Path, question: str, *options: str) -> list[dict]:
    shutil.copytree(ROOT / ".claude", folder / ".claude", ignore=shutil.ignore_patterns("settings.local.json"))
    shutil.copy(ROOT / ".mcp.json", folder)
    (folder / "reports").mkdir()
    out = subprocess.run(
        ["claude", "-p", question, "--mcp-config", ".mcp.json", "--strict-mcp-config", "--setting-sources", "project",
         "--allowedTools", "mcp__incident-kit", "Skill", "Read", "Edit(/reports/**)",
         "--output-format", "stream-json", "--verbose", *options],
        cwd=folder, env=os.environ | ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=900,
    ).stdout  # fmt: skip
    (folder / "session.jsonl").write_text(out)
    return [json.loads(line) for line in out.splitlines()]


def tool_calls(events: list[dict]) -> list[dict]:
    return [
        block
        for e in events
        if e["type"] == "assistant"
        for block in e["message"]["content"]
        if block["type"] == "tool_use"
    ]


@pytest.mark.skipif(not ENV.get("KB_ID"), reason=".env에 KB_ID가 있을 때만 실행")
def test_search_real_knowledge_base():
    found = call("search_runbook", query="DB 연결이 반환되지 않을 때 조치와 부작용", limit=3)
    assert found["evidence_id"].startswith("doc-") and found["count"] > 0
    assert found["results"][0]["document"].startswith("incident-")


@pytest.fixture
def knowledge_base(monkeypatch):
    """AWS 없이 Retrieve 요청과 응답 처리를 확인한다."""
    from botocore.stub import Stubber

    monkeypatch.syspath_prepend(str(ROOT / "services/mcp-server"))
    for name, value in {
        "MCP_TOKENS": "test:0123456789abcdef", "DATABASE_URL": "postgresql://unused", "KB_ID": "KB12345678",
        "AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test",
    }.items():  # fmt: skip
        monkeypatch.setenv(name, value)
    from app.config import get_settings
    from app.stores import knowledge_base

    get_settings.cache_clear()
    knowledge_base._client.cache_clear()
    with Stubber(knowledge_base._client()) as stub:
        yield stub
    get_settings.cache_clear()
    knowledge_base._client.cache_clear()


def test_knowledge_base_result(knowledge_base):
    from app.server import search_runbook

    s3 = {"type": "S3", "s3Location": {"uri": "s3://bucket/runbooks/incident.md"}}
    knowledge_base.add_response(
        "retrieve",
        {"retrievalResults": [{"content": {"text": "본문"}, "location": s3, "score": 0.51234}]},
        {
            "knowledgeBaseId": "KB12345678",
            "retrievalQuery": {"text": "연결 부족"},
            "retrievalConfiguration": {"vectorSearchConfiguration": {"numberOfResults": 2}},
        },
    )
    found = search_runbook("연결 부족", 2)
    assert found["evidence_id"].startswith("doc-")
    assert found["results"] == [{"document": "incident.md", "excerpt": "본문", "score": 0.51}]


def test_knowledge_base_error_hides_account_details(knowledge_base):
    from app.server import search_runbook

    knowledge_base.add_client_error("retrieve", "AccessDeniedException", "arn:aws:iam::123456789012:user/x")
    with pytest.raises(Exception, match="AccessDeniedException") as error:
        search_runbook("연결 부족", 2)
    assert "123456789012" not in str(error.value)


def test_missing_knowledge_base_is_an_error(knowledge_base, monkeypatch):
    from app.config import get_settings
    from app.server import search_runbook

    monkeypatch.setenv("KB_ID", "")
    get_settings.cache_clear()
    with pytest.raises(Exception, match="KB_ID"):
        search_runbook("연결 부족", 2)


@needs_claude
@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("예매가 왜 안 돼?", True),
        ("10분 전부터 느려졌는데 원인이 뭐야?", True),
        ("판매된 좌석 수랑 예매 건수가 안 맞는 것 같은데 확인해줘", True),
        ("ticket-api 최근 배포 목록만 보여줘", False),
        ("FastAPI에서 헬스체크 엔드포인트는 어떻게 만들어?", False),
    ],
)
def test_skill_trigger(tmp_path, question, expected):
    calls = tool_calls(ask(tmp_path, question, "--max-turns", "3"))
    used = any(c["name"] == "Skill" and c["input"].get("skill") == "incident-analysis" for c in calls)
    assert used == expected, [c["name"] for c in calls]


def skills_used(calls: list[dict]) -> set[str]:
    return {c["input"].get("skill", "").split(":")[-1] for c in calls if c["name"] == "Skill"}


@needs_claude
def test_create_analysis_skill(tmp_path):
    """요구 사항을 모두 준 요청으로 Skill을 만들게 하고, 실제 지표 이름과 근거 규칙이 들어갔는지 본다."""
    request = (
        "결제 장애만 보는 분석 스킬 만들어줘. 이름은 payment-incident. 범위는 ticket-api의 결제 기능. "
        "판매 좌석 수와 결제된 예매 건수가 같아야 한다는 규칙을 항상 확인하고, 결제사 응답 시간을 먼저 봐. "
        "보고서는 팀장이 읽고 결제사에 연락할지 정하는 용도로 짧게. 프로젝트에 저장. 더 묻지 말고 기본값으로 진행해."
    )
    calls = tool_calls(ask(tmp_path, request, "--max-turns", "15"))
    assert "create-analysis-skill" in skills_used(calls)
    assert "incident-analysis" not in skills_used(calls)
    # .claude/는 보호 경로라 비대화 모드에서는 저장 허용을 받을 수 없다. 저장하려던 내용을 검사한다.
    writes = [c["input"] for c in calls if c["name"] == "Write"]
    text = next(w["content"] for w in writes if w["file_path"].endswith(".claude/skills/payment-incident/SKILL.md"))
    assert re.search(r"^name: payment-incident$", text, re.M)
    assert "# 장애 분석 보고서" in text and "evidence_id" in text
    known = {m["name"] for s in call("list_services")["services"] for m in s["metrics"]}
    named = set(re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`", text)) - {"list_services", "get_metrics", "search_logs",
        "search_traces", "get_trace", "list_deploys", "search_runbook", "evidence_id"}  # fmt: skip
    assert named <= known, named - known


@needs_claude
def test_report_for_scenario_1(tmp_path):
    events = ask(tmp_path, "예매가 왜 안 돼?")
    answer = events[-1]["result"]
    (report,) = (tmp_path / "reports").glob("*.md")
    text = report.read_text()
    print(report.name, "\n", text)

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{4}-.+\.md", report.name)
    for document in (text, answer):
        assert "# 장애 분석 보고서" in document
        assert all(re.search(rf"^## \d\. {s}", document, re.M) for s in SECTIONS)

    results = json.dumps([e for e in events if e["type"] == "user"], ensure_ascii=False)
    issued = set(re.findall(r"(?:metric|log|trace|deploy|doc)-[0-9a-f]{6}", results))
    cited = set(re.findall(r"(?:metric|log|trace|deploy|doc)-[0-9a-f]{6}", text))
    assert cited <= issued, f"조회한 적 없는 근거: {cited - issued}"
    assert {c.split("-")[0] for c in cited} >= {"metric", "log", "trace", "deploy"}
    assert not ENV.get("KB_ID") or "doc-" in text
    assert "v1.5.0" in text and "v1.4.0" in text
