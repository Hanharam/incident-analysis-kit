"""PostToolUse: 조회 결과의 근거 ID를 기록한다. UserPromptSubmit: 새 질문이 시작됐음을 기록한다."""

import json
import re
import sys

import evidence_store

# 응답은 JSON 문자열이 한 번 더 감싸져 올 수 있어 따옴표 앞의 역슬래시를 허용한다
ISSUED = re.compile(r'\\*"evidence_id\\*"\s*:\s*\\*"(' + evidence_store.ID + r')\\*"')


def main() -> None:
    event = json.load(sys.stdin)
    session = event["session_id"]
    if event["hook_event_name"] == "UserPromptSubmit":
        evidence_store.remove_old(session)
        evidence_store.append(session, evidence_store.NEW_QUESTION)
        return
    # 도구는 호출마다 ID를 하나만, 결과의 맨 앞에 붙인다. 뒤에 나오는 것은 로그나 문서의 내용이다.
    found = ISSUED.search(json.dumps(event.get("tool_response"), ensure_ascii=False))
    if found:
        evidence_store.append(session, found.group(1))


if __name__ == "__main__":
    main()
