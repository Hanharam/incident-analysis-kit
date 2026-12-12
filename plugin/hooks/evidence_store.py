"""세션별로 조회한 근거 ID를 기록한다. 한 줄에 ID 하나이고, 새 질문이 시작되면 구분선을 넣는다."""

import os
import re
import time
from pathlib import Path

ID = r"(?:metric|log|trace|deploy|doc)-[0-9a-f]{6}"
NEW_QUESTION = "---"
KEEP_DAYS = 7


def _file(session: str) -> Path:
    root = os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".cache" / "incident-kit"
    return Path(root) / "evidence" / (re.sub(r"[^\w-]", "", session) + ".txt")


def append(session: str, line: str) -> None:
    path = _file(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 도구가 동시에 끝나도 줄이 섞이지 않게 한 번에 덧붙인다
    with path.open("a", encoding="utf-8") as file:
        file.write(line + "\n")


def load(session: str) -> "tuple[set[str], set[str]]":
    """(세션 전체의 ID, 이번 질문에서 조회한 ID)"""
    try:
        lines = _file(session).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return set(), set()
    start = max((i for i, line in enumerate(lines) if line == NEW_QUESTION), default=-1)
    return set(lines) - {NEW_QUESTION}, set(lines[start + 1 :])


def remove_old(session: str) -> None:
    limit = time.time() - KEEP_DAYS * 86400
    for path in _file(session).parent.glob("*.txt"):
        if path.stat().st_mtime < limit:
            path.unlink()
