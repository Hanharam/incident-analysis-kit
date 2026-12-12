"""플러그인 구성과 외부 접속 설정 확인. 컨테이너 없이 실행된다.

    uv run --project services/mcp-server --with pytest pytest tests/test_plugin.py
"""

import json
import os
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
