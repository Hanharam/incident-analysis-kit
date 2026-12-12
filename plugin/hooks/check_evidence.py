"""Stop: 답변에 실제로 조회한 근거가 있는지 검사한다. 원인이 맞는지는 판단하지 않는다."""

import json
import re
import sys

import evidence_store

REPORT = re.compile(r"^# 장애 분석 보고서", re.M)
KINDS = {"metric": "지표", "log": "로그", "trace": "트레이스", "deploy": "배포"}


def find_problems(answer: str, issued: "set[str]", this_question: "set[str]") -> "list[str]":
    is_report = bool(REPORT.search(answer))
    if not is_report and not this_question:
        return []
    cited = set(re.findall(rf"\b{evidence_store.ID}\b", answer))
    valid = cited & issued
    problems = []
    if cited - issued:
        problems.append(f"이 세션에서 조회한 적 없는 근거 ID: {', '.join(sorted(cited - issued))}")
    if is_report:
        missing = [label for kind, label in KINDS.items() if not any(i.startswith(kind + "-") for i in valid)]
        if missing:
            problems.append(f"근거 ID가 없는 점검 항목: {', '.join(missing)}")
    elif not valid:
        problems.append("조회 결과를 쓴 답변에 근거 ID가 없음")
    return problems


def main() -> None:
    event = json.load(sys.stdin)
    # 한 번 보완하게 한 뒤에는 막지 않는다. 저장소가 꺼져 근거를 얻을 수 없는 경우에도 답변은 끝나야 한다.
    if event.get("stop_hook_active"):
        return
    issued, this_question = evidence_store.load(event["session_id"])
    problems = find_problems(event.get("last_assistant_message") or "", issued, this_question)
    if problems:
        reason = (
            "근거 검사를 통과하지 못했습니다.\n- " + "\n- ".join(problems) + "\n"
            "빠진 데이터는 incident-kit 도구로 조회하고, 결과의 evidence_id를 붙여 답변 전체를 다시 쓰세요. "
            "ID를 지어내지 마세요. 조회에 실패했다면 '확인하지 못함'이라고 적으세요. "
            "저장한 보고서 파일이 있으면 같은 내용으로 고치세요."
        )
        print(json.dumps({"decision": "block", "reason": reason}))


if __name__ == "__main__":
    main()
