"""PreToolUse: 데이터를 지우거나 바꾸는 터미널 명령을 막는다.

명령 문자열 검사는 우회할 수 있으므로 보조 장치다. 실제 차단은 조회 전용 계정과 네트워크 격리가 맡는다.
사용자 컴퓨터의 python3로 실행되므로 표준 라이브러리만 쓰고 3.9에서도 동작해야 한다.
"""

import json
import re
import shlex
import sys

SHELLS = {"bash", "sh", "zsh", "eval"}
PROGRAMS = SHELLS | {"docker", "docker-compose", "psql", "aws", "ssh", "scenario.sh"}
# 뒤에 실행할 명령이 이어지는 프로그램
WRAPPERS = {"sudo", "env", "time", "nohup", "xargs", "exec", "command", "timeout", "then", "do", "else", "if", "!"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)^\s*\2\s*$", re.S | re.M)
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
WRITE_SQL = re.compile(
    r"\b(insert\s+into|update\s+[\w.\"]+\s+(as\s+\w+\s+)?set|delete\s+from|merge\s+into|truncate|call\s+\w+"
    r"|(drop|alter|create)\s+(or\s+replace\s+)?\w+|grant\s+\w+|revoke\s+\w+|copy\s+[\w.\"]+\s*(\([^)]*\))?\s*from)\b",
    re.I,
)
AWS_READ = re.compile(r"(get|list|head|describe|retrieve|wait)\b")


def name(word: str) -> str:
    return word.rsplit("/", 1)[-1]


def split(command: str) -> "list[list[str]]":
    """명령을 ;, &&, |, 줄바꿈으로 나눈다. 따옴표 안의 글자는 나누지 않는다."""
    lexer = shlex.shlex(command.replace("\\\n", " "), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    parts: list[list[str]] = [[]]
    try:
        for word in lexer:
            if word and not word.strip(";&|()\n"):
                parts.append([])
            else:
                parts[-1].append(word)
    except ValueError:  # 따옴표가 맞지 않으면 공백으로만 나눈다
        return [re.split(r"[\s'\"]+", part) for part in re.split(r"[;&|\n]+", command)]
    return [part for part in parts if part]


def strip_prefix(words: "list[str]") -> "list[str]":
    """환경 변수 지정과 sudo, xargs 같은 앞부분을 떼어 낸다."""
    while words and (re.match(r"\w+=", words[0]) or words[0] == "{"):
        words = words[1:]
    if words and name(words[0]) in WRAPPERS:
        return next((words[i:] for i, word in enumerate(words) if name(word) in PROGRAMS), [])
    return words


def check_psql(words: "list[str]", whole: str) -> "str | None":
    if WRITE_SQL.search(whole):
        return "DB의 데이터를 바꾸는 psql 명령"
    if any(re.match(r"(-f|--file)", word) for word in words) or re.search(r"(?<!<)<\s*[\w./~$\"']", whole):
        return "내용을 확인할 수 없는 SQL 파일 실행"
    return None


def check_docker(words: "list[str]") -> "str | None":
    args = words[1:]
    if "volume" in args[:3] and {"rm", "remove", "prune"} & set(args):
        return "Docker 볼륨 삭제"
    if "down" in args and any(re.match(r"-[a-z]*v[a-z]*$|--volumes", word) for word in args):
        return "Docker 볼륨 삭제"
    if "prune" in args and "--volumes" in args:
        return "Docker 볼륨 삭제"
    return None


def check_aws(words: "list[str]") -> "str | None":
    for service in ("s3", "s3api", "s3vectors", "bedrock-agent"):
        if service in words:
            args = words[words.index(service) + 1 :]
            break
    else:
        return None
    action = args[0] if args else ""
    if service != "s3":
        changes = bool(action) and not AWS_READ.match(action) and action != "help"
    elif action in ("cp", "sync"):
        paths = [word for word in args[1:] if not word.startswith("-")]
        changes = len(paths) > 1 and paths[1].startswith("s3://")
    else:
        changes = action in ("rm", "rb", "mb", "mv", "website")
    return "S3 파일이나 KB의 삭제, 변경" if changes else None


def find_problem(command: str, depth: int = 0) -> "str | None":
    if depth > 4:
        return None
    nested = []
    outer = command
    for match in HEREDOC.finditer(command):
        # 본문은 셸에 넘길 때만 명령이다. 파일에 쓰는 글이면 검사하지 않는다.
        line = command[command.rfind("\n", 0, match.start()) + 1 : match.start()] + match.group(3)
        if any(name(word) in SHELLS | {"ssh"} for word in re.split(r"[\s|;&]+", line)):
            nested.append(match.group(4))
        outer = outer.replace(match.group(0), match.group(3) + "\n")
    # 작은따옴표 안의 $()는 실행되지 않는다
    nested += [a or b for a, b in SUBSTITUTION.findall(re.sub(r"'[^']*'", "''", outer))]

    for part in split(outer):
        words = strip_prefix(part)
        if not words:
            continue
        program = name(words[0])
        if program in SHELLS | {"ssh"}:
            # bash -c "명령", ssh 서버 "명령"
            nested += [word for word in words[1:] if " " in word]
            if program == "ssh" or (program != "eval" and "-c" not in words):
                rest = [i for i, word in enumerate(words) if i and name(word) in PROGRAMS]
                words = words[rest[0] :] if rest else words
                program = name(words[0])
        problem = None
        if program in ("docker", "docker-compose"):
            problem = check_docker(words)
            inner = [i for i, word in enumerate(words) if name(word) in SHELLS]
            if inner:
                nested += [word for word in words[inner[0] :] if " " in word]
        elif program == "aws":
            problem = check_aws(words)
        elif program == "scenario.sh" and "reset" in words:
            problem = "장애 데이터 초기화"
        if not problem and (program == "psql" or (program == "docker" and "psql" in map(name, words))):
            problem = check_psql(words, command)
        if problem:
            return problem
    for inner_command in nested:
        problem = find_problem(inner_command, depth + 1)
        if problem:
            return problem
    return None


def main() -> None:
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    problem = find_problem(command)
    if problem:
        reason = (
            f"차단됨: {problem}. 이 키트는 조회만 합니다. 다른 방법으로 다시 시도하지 말고, "
            "필요한 조치라면 보고서의 '즉시 조치'에 권고로 적거나 사용자에게 직접 실행해 달라고 안내하세요."
        )
        output = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}
        print(json.dumps({"hookSpecificOutput": output}))


if __name__ == "__main__":
    main()
