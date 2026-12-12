# 비교 검증

키트가 있을 때와 없을 때 같은 장애를 얼마나 잘 찾는지 비교합니다. 질문과 정답은 `scenarios.json`에 있습니다.

| 조건 | 사용할 수 있는 것 |
|---|---|
| 키트 없음 | Grafana 조회 주소와 사용법, 배포 이력 파일, 대응 문서 10개 |
| 키트 있음 | MCP, Skill, Hook |

## 실행

장애를 일으킨 상태에서 실행합니다. 실제 `claude`를 실행하므로 **사용량이 듭니다** (장애 하나에 6번).

```bash
scripts/scenario.sh reset && scripts/scenario.sh normal && scripts/scenario.sh 1
set -a; source .env; set +a
python3 eval/compare.py 1
```

- 두 조건 모두 저장소 밖의 임시 폴더에서 같은 모델로 실행합니다. 모델은 `--model`로 바꿉니다.
- 로컬에는 KB가 없어 "키트 있음"만 대응 문서를 보지 못합니다. 문서까지 공정하게 비교하려면 EC2의 `MCP_URL`, `MCP_TOKEN`과 SSH 터널로 연 `GRAFANA_URL`을 지정합니다.
- 좌석이 매진되기 전에 끝나야 합니다. `normal`을 시작한 뒤 40분, 장애 4는 15분이 넘으면 초기화하고 다시 시작합니다.

## 채점

답변은 `eval/results/<실행 시각>-<장애>/`에, 표는 `eval/results/results.csv`에 쌓입니다. Git에는 올리지 않습니다.

| 열 | 채점 방법 |
|---|---|
| 점검한 데이터, 지어낸 근거 ID, 소요 시간 | 자동 |
| 원인 적중 | `answer`의 원인과 조치가 모두 있으면 O |
| 잘못된 단정 | `wrong_if`에 해당하는 원인을 확정해서 말했으면 O |
| 수치 오류 수 | 답변의 수치와 시각 5개를 골라 실제 데이터와 다른 개수 |
