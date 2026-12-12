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


def test_search_runbook():
    found = call("search_runbook", query="DB 연결을 얻지 못하고 503 응답이 난다", limit=3)
    assert found["evidence_id"].startswith("doc-") and found["count"] == 3
    assert found["results"][0]["document"] == "symptom-db-connection-shortage.md"
    assert not any("README" in r["document"] for r in found["results"])

    nothing = call("search_runbook", query="커피 추천")
    assert nothing["count"] == 0 and nothing["evidence_id"].startswith("doc-")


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
    assert {c.split("-")[0] for c in cited} == {"metric", "log", "trace", "deploy", "doc"}
    assert "v1.5.0" in text and "v1.4.0" in text
