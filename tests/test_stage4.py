"""4단계 확인. Hook에 실제와 같은 입력을 넣어 본다. 컨테이너 없이 실행된다.

    uv run --project services/mcp-server --with pytest pytest tests/test_stage4.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / "plugin/hooks"
# 사용자 컴퓨터에는 macOS 기본 Python(3.9)만 있을 수 있다
PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable


def run(script: str, data_dir: Path, **event) -> dict:
    result = subprocess.run(
        [PYTHON, HOOKS / script], input=json.dumps({"session_id": "s1", **event}), text=True, capture_output=True,
        env=os.environ | {"CLAUDE_PLUGIN_DATA": str(data_dir), "PYTHONDONTWRITEBYTECODE": "1"},
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout) if result.stdout else {}


@pytest.mark.parametrize(
    "command",
    [
        "docker compose down -v",
        "docker compose --profile audience down --volumes",
        "cd x && docker-compose down -v",
        "docker volume rm incident-kit_postgres-data",
        "docker volume ls -q | xargs docker volume rm",
        "docker system prune -af --volumes",
        "scripts/scenario.sh reset",
        "bash scripts/scenario.sh reset",
        "bash -c 'scripts/scenario.sh reset'",
        "ssh ec2 'cd kit && scripts/scenario.sh reset'",
        "ssh ec2 docker compose down -v",
        "echo $(docker volume rm x)",
        "bash <<'EOF'\ndocker volume rm x\nEOF",
        "docker compose exec -T postgres psql -U postgres -c 'DELETE FROM reservations'",
        "psql -c \"update seats set status='free'\"",
        "echo 'TRUNCATE reservations' | docker compose exec -T postgres psql -U postgres",
        "psql <<EOF\nDROP TABLE seats;\nEOF",
        "PGPASSWORD=x psql -c 'CALL reset_demo()'",
        "docker compose exec postgres sh -c \"psql -c 'delete from seats'\"",
        "psql -f change.sql",
        "psql < change.sql",
        "aws s3 rm s3://bucket/a.md",
        "aws --region us-east-1 s3 sync runbooks s3://bucket/runbooks --delete",
        "aws s3 cp a.md s3://bucket/a.md",
        "aws s3api delete-object --bucket b --key k",
        "aws bedrock-agent delete-knowledge-base --knowledge-base-id X",
        "sudo aws bedrock-agent start-ingestion-job --knowledge-base-id X",
    ],
)
def test_blocks_destructive(tmp_path, command):
    output = run("block_destructive.py", tmp_path, hook_event_name="PreToolUse", tool_input={"command": command})
    assert output["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize(
    "command",
    [
        "docker compose ps",
        "docker compose down",
        "docker volume ls",
        "docker compose logs -f --tail 30",
        "docker run -v a:/b postgres psql --version",
        "scripts/scenario.sh 1",
        "grep -n reset scripts/scenario.sh",
        "cat scripts/scenario.sh | grep reset",
        "git commit -m 'docs: docker volume rm 설명, DELETE FROM 예시'",
        "cat > note.md <<'EOF'\ndocker volume rm x\nEOF",
        "echo 'don'\\''t' && ls",
        "psql -c 'select created_at, updated_at from deployments' 2>/dev/null",
        "docker compose exec -T postgres psql -U ops_reader -c 'SELECT count(*) FROM deployments'",
        "aws s3 ls s3://bucket",
        "aws s3 cp s3://bucket/a.md .",
        "aws bedrock-agent list-knowledge-bases",
        "aws bedrock-agent-runtime retrieve --knowledge-base-id X",
    ],
)
def test_allows_reading(tmp_path, command):
    assert run("block_destructive.py", tmp_path, hook_event_name="PreToolUse", tool_input={"command": command}) == {}


def ask(tmp_path):
    run("record_evidence.py", tmp_path, hook_event_name="UserPromptSubmit", prompt="질문")


def query(tmp_path, evidence_id, **rest):
    text = json.dumps({"evidence_id": evidence_id, **rest}, ensure_ascii=False, indent=2)
    run("record_evidence.py", tmp_path, hook_event_name="PostToolUse", tool_response=[{"type": "text", "text": text}])


def stop(tmp_path, answer, active=False) -> str:
    event = {"hook_event_name": "Stop", "stop_hook_active": active, "last_assistant_message": answer}
    return run("check_evidence.py", tmp_path, **event).get("reason", "")


ALL = ["metric-aaaaaa", "log-bbbbbb", "trace-cccccc", "deploy-dddddd"]


def test_report_needs_all_four_kinds(tmp_path):
    ask(tmp_path)
    for evidence_id in ALL:
        query(tmp_path, evidence_id)
    assert stop(tmp_path, "# 장애 분석 보고서\n" + " ".join(ALL)) == ""
    reason = stop(tmp_path, "# 장애 분석 보고서\nmetric-aaaaaa log-bbbbbb deploy-dddddd")
    assert "트레이스" in reason and "지표" not in reason


def test_unknown_id_is_rejected(tmp_path):
    ask(tmp_path)
    query(tmp_path, "metric-aaaaaa")
    assert "metric-123456" in stop(tmp_path, "정상 (metric-aaaaaa, metric-123456)")
    assert stop(tmp_path, "정상 (metric-aaaaaa)") == ""


def test_answer_without_id_is_rejected_once(tmp_path):
    ask(tmp_path)
    query(tmp_path, "deploy-dddddd")
    assert "근거 ID가 없음" in stop(tmp_path, "배포는 v1.4.0입니다")
    assert stop(tmp_path, "배포는 v1.4.0입니다", active=True) == ""


def test_report_without_any_query_is_rejected(tmp_path):
    ask(tmp_path)
    assert "지표, 로그, 트레이스, 배포" in stop(tmp_path, "# 장애 분석 보고서\n내용")


def test_unrelated_answer_is_not_checked(tmp_path):
    assert stop(tmp_path, "안녕하세요") == ""
    ask(tmp_path)
    query(tmp_path, "metric-aaaaaa")
    ask(tmp_path)  # 다음 질문에서는 조회하지 않았다
    assert stop(tmp_path, "고맙습니다") == ""
    assert stop(tmp_path, "# 장애 분석 보고서\nmetric-aaaaaa").startswith("근거 검사")


def test_id_inside_log_text_is_not_evidence(tmp_path):
    ask(tmp_path)
    query(tmp_path, "log-bbbbbb", logs=[{"message": '"evidence_id": "trace-cccccc"'}])
    assert "trace-cccccc" in stop(tmp_path, "log-bbbbbb trace-cccccc")
