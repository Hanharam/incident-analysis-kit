"""같은 장애를 키트가 있을 때와 없을 때 각각 분석하게 하고 결과를 모은다.

장애를 시작한 뒤(scripts/scenario.sh 번호) 실행한다. 실제 claude를 실행하므로 사용량이 든다.

    set -a; source .env; set +a
    python3 eval/compare.py 1                 # 장애 1을 조건별로 3번씩
    python3 eval/compare.py 1 --repeat 1      # 시험 삼아 한 번씩

EC2를 대상으로 하려면 MCP_URL, MCP_TOKEN, GRAFANA_URL을 EC2 값으로 지정한다.
정답을 볼 수 없도록 저장소 밖의 임시 폴더에서 실행한다. 원인이 맞는지는 사람이 채점한다.
"""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval/results"
COLUMNS = ["실행", "장애", "조건", "회차", "점검한 데이터(0~4)", "지어낸 근거 ID", "소요 시간(초)", "정상 종료",
           "원인 적중(O/X)", "잘못된 단정(O/X)", "수치 오류 수"]  # fmt: skip
EVIDENCE = r"(?:metric|log|trace|deploy|doc)-[0-9a-f]{6}"
# 키트 없이 조회했을 때 어떤 데이터를 봤는지 명령에서 찾는다
SOURCES = {
    "metric": r"uid/prometheus/",
    "log": r"uid/loki/",
    "trace": r"uid/tempo/",
    "deploy": r"deployments\.json",
}
GRAFANA_PROXY = "/api/datasources/proxy/uid"
GUIDE = """# ticket-api 운영 자료

티켓 예매 API(좌석 조회, 좌석 선점, 결제)의 운영 데이터를 조회할 수 있습니다. 모두 조회 전용입니다.

| 데이터 | 조회 방법 |
|---|---|
| 지표 (Prometheus) | `curl -sG '{url}/prometheus/api/v1/query_range'` + `query`, `start`, `end`, `step` |
| 지표 이름 | `curl -s '{url}/prometheus/api/v1/label/__name__/values'` |
| 로그 (Loki) | `curl -sG '{url}/loki/loki/api/v1/query_range'` + `query`, `start`, `end`, `limit` |
| 트레이스 검색 (Tempo) | `curl -sG '{url}/tempo/api/search'` + `q`, `start`, `end`, `limit` |
| 트레이스 하나 | `curl -s '{url}/tempo/api/traces/<트레이스 ID>'` |
| 배포 이력 | `deployments.json` |
| 대응 문서 | `runbooks/` |

로그와 트레이스의 서비스 이름은 `service_name="ticket-api"`, `resource.service.name="ticket-api"`입니다.
"""


def call_tool(name: str, arguments: dict) -> dict:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    request = urllib.request.Request(
        os.environ["MCP_URL"],
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['MCP_TOKEN']}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(json.load(response)["result"]["content"][0]["text"])


def prepare(folder: Path, with_kit: bool) -> list[str]:
    """작업 폴더를 만들고 claude에 줄 옵션을 돌려준다."""
    (folder / "reports").mkdir(parents=True)
    common = ["--strict-mcp-config", "--setting-sources", "project"]
    if with_kit:
        ignore = shutil.ignore_patterns("settings.local.json", "__pycache__")
        shutil.copytree(ROOT / ".claude", folder / ".claude", ignore=ignore)
        shutil.copy(ROOT / ".mcp.json", folder)
        return [*common, "--mcp-config", ".mcp.json",
                "--allowedTools", "mcp__incident-kit", "Skill", "Read", "Edit(/reports/**)"]  # fmt: skip
    grafana = os.environ.get("GRAFANA_URL", "http://127.0.0.1:3000")
    (folder / "README.md").write_text(GUIDE.format(url=grafana + GRAFANA_PROXY), encoding="utf-8")
    deploys = call_tool("list_deploys", {"service": "ticket-api"})["deploys"]
    (folder / "deployments.json").write_text(json.dumps(deploys, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "runbooks").mkdir()
    for document in (ROOT / "runbooks").glob("*.md"):
        if document.name != "README.md":
            shutil.copy(document, folder / "runbooks")
    print(f"  자료 준비: 배포 {len(deploys)}건")
    return [*common, "--allowedTools", "Bash(curl *)", "Bash(date *)", "Bash(jq *)", "Read", "Glob", "Grep",
            "Edit(/reports/**)"]  # fmt: skip


def run(number: str, question: str, with_kit: bool, attempt: int, model: str, output: Path) -> dict:
    condition = "키트 있음" if with_kit else "키트 없음"
    print(f"장애 {number} · {condition} · {attempt}회차")
    with tempfile.TemporaryDirectory(prefix="incident-") as temp:
        folder = Path(temp) / "work"
        options = prepare(folder, with_kit)
        if not with_kit:
            question = f"README.md에 운영 데이터 조회 방법이 있어. {question}"
        started = time.monotonic()
        process = subprocess.run(
            ["claude", "-p", question, "--model", model, "--output-format", "stream-json", "--verbose", *options],
            cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1800,
        )  # fmt: skip
    elapsed = round(time.monotonic() - started)
    events = [json.loads(line) for line in process.stdout.splitlines() if line.startswith("{")]
    last = events[-1] if events else {}
    answer = last.get("result", "") if last.get("type") == "result" else ""

    name = f"{number}-{'kit' if with_kit else 'plain'}-{attempt}"
    (output / f"{name}.jsonl").write_text(process.stdout, encoding="utf-8")
    (output / f"{name}.md").write_text(answer or process.stderr, encoding="utf-8")

    results = json.dumps([e for e in events if e.get("type") == "user"], ensure_ascii=False)
    issued = set(re.findall(EVIDENCE, results))
    if with_kit:
        checked = {i.split("-")[0] for i in issued} & set(SOURCES)
        invented = len(set(re.findall(EVIDENCE, answer)) - issued)
    else:
        calls = json.dumps(
            [block["input"] for e in events if e.get("type") == "assistant"
             for block in e["message"]["content"] if block["type"] == "tool_use"], ensure_ascii=False,
        )  # fmt: skip
        checked = {kind for kind, pattern in SOURCES.items() if re.search(pattern, calls)}
        invented = ""
    succeeded = last.get("subtype") == "success" and not last.get("is_error")
    return dict(zip(COLUMNS, [output.name, number, condition, attempt, len(checked), invented, elapsed,
                              "O" if succeeded else "X", "", "", ""], strict=True))  # fmt: skip


def main() -> None:
    scenarios = json.loads((ROOT / "eval/scenarios.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description="키트 유무에 따른 분석 결과를 비교한다")
    parser.add_argument("scenario", choices=scenarios)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--model", default="sonnet", help="두 조건에 같은 모델을 쓴다")
    parser.add_argument("--parallel", type=int, default=6, help="동시에 실행할 claude 수. 1이면 차례로 실행")
    args = parser.parse_args()

    call_tool("list_services", {})  # 연결되지 않으면 시작하기 전에 멈춘다
    output = RESULTS / f"{datetime.now():%Y%m%d-%H%M%S}-{args.scenario}"
    output.mkdir(parents=True)
    table = RESULTS / "results.csv"
    question = scenarios[args.scenario]["question"]
    jobs = [(with_kit, attempt) for attempt in range(1, args.repeat + 1) for with_kit in (False, True)]
    # 같은 장애 상태를 보도록 모든 실행을 동시에 시작한다
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures = [pool.submit(run, args.scenario, question, k, a, args.model, output) for k, a in jobs]
        for future in as_completed(futures):
            row = future.result()
            is_new = not table.exists()
            with table.open("a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as file:
                writer = csv.DictWriter(file, COLUMNS)
                if is_new:
                    writer.writeheader()
                writer.writerow(row)
            print(f"  {row}")
    print(f"답변: {output}\n채점표: {table}")


if __name__ == "__main__":
    main()
