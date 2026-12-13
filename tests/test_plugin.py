"""플러그인 구성과 외부 접속 설정 확인. 컨테이너 없이 실행된다.

    uv run --project services/mcp-server --with pytest pytest tests/test_plugin.py
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "0123456789abcdef"
REQUEST = f"""
from starlette.testclient import TestClient
from app.main import app
body = {{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {{}}}}
headers = {{"Authorization": "Bearer {TOKEN}", "Accept": "application/json, text/event-stream"}}
with TestClient(app, base_url="http://203.0.113.10:8100") as client:
    print(client.post("/mcp", json=body, headers=headers).status_code)
"""


@pytest.mark.parametrize(("allowed", "status"), [("", "421"), ("203.0.113.10:8100", "200")])
def test_public_address_must_be_allowed(allowed, status):
    env = os.environ | {
        "MCP_TOKENS": f"test:{TOKEN}", "DATABASE_URL": "postgresql://unused", "MCP_ALLOWED_HOSTS": allowed,
    }  # fmt: skip
    result = subprocess.run(
        [sys.executable, "-c", REQUEST], cwd=ROOT / "services/mcp-server", env=env, capture_output=True, text=True
    )
    assert result.stdout.strip() == status, result.stderr


def test_plugin_has_no_secrets_or_reproduction_files():
    plugin = ROOT / "plugin"
    manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_text())
    assert manifest["userConfig"]["token"]["sensitive"] is True
    assert {p.name for p in plugin.iterdir()} <= {".claude-plugin", "skills", "hooks", "README.md"}


def _frontmatter(path: Path) -> dict[str, str]:
    head = path.read_text().split("---")[1]
    return dict(line.split(": ", 1) for line in head.strip().splitlines())


@pytest.mark.parametrize("skill", ["incident-analysis", "create-analysis-skill"])
def test_skill_frontmatter_and_links(skill):
    folder = ROOT / "plugin/skills" / skill
    meta = _frontmatter(folder / "SKILL.md")
    assert meta["name"] == skill
    assert len(meta["description"]) <= 1024
    for link in re.findall(r"\]\(([^)#]+\.md)\)", (folder / "SKILL.md").read_text()):
        assert (folder / link).is_file(), link
    assert (ROOT / ".claude/skills" / skill / "SKILL.md").is_file()


def test_skill_template_passes_evidence_check():
    """만든 Skill의 보고서도 근거 검사 Hook이 보고서로 알아보고 네 가지 근거를 검사해야 한다."""
    sys.path.insert(0, str(ROOT / "plugin/hooks"))
    import check_evidence

    template = (ROOT / "plugin/skills/create-analysis-skill/references/skill-template.md").read_text()
    report = template[template.index("# 장애 분석 보고서"):]
    assert check_evidence.REPORT.search(report)
    for kind in check_evidence.KINDS:
        assert f"[{kind}-...]" in report
    assert "evidence_id" in template and "/mcp" in template
