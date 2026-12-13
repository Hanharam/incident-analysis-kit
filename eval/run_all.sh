#!/usr/bin/env bash
# 장애 1~5를 차례로 일으키고 키트 유무를 비교한다. 사람이 직접 실행한다.
# 데이터를 초기화하고 실제 claude를 30번 실행하므로 사용량이 든다. 장애 하나에 약 8분, 모두 약 40분 걸린다.
#
#   eval/run_all.sh            # 장애 1~5, 조건별 3회
#   eval/run_all.sh 2 3        # 지정한 장애만
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

scenarios=("${@:-1 2 3 4 5}")
for number in ${scenarios[*]}; do
  echo "===== 장애 $number ($(date '+%H:%M:%S')) ====="
  scripts/scenario.sh reset
  scripts/scenario.sh normal 2  # 비교 기준이 되는 정상 구간
  scripts/scenario.sh "$number"
  sleep 60  # 오류율과 지표가 쌓일 시간을 준다
  python3 eval/compare.py "$number"
done
scripts/scenario.sh reset
echo "완료: eval/results/results.csv"
