#!/usr/bin/env bash
# 장애를 시작하고 초기화한다. 사람이 직접 실행한다.
set -euo pipefail
cd "$(dirname "$0")/.."

usage() {
  cat <<'TXT'
사용법: scripts/scenario.sh <명령>
  normal [분]  가상 관객을 정상 상태로 실행해 비교 기준을 만든다 (기본 5분)
  1            장애 1을 시작하고 증상이 나타날 때까지 기다린다
  reset        예매와 관측 데이터를 모두 지우고 처음 상태로 되돌린다
TXT
  exit 1
}

sql() { docker compose exec -T postgres psql -U postgres -d tickets -v ON_ERROR_STOP=1 -qAtc "$1"; }

# PromQL 결과의 첫 값을 정수로 출력한다. 결과가 없으면 0.
metric() {
  docker compose exec -T otel-lgtm curl -sfG http://localhost:9090/api/v1/query --data-urlencode "query=$1" |
    sed -nE 's/.*"value":\[[0-9.]+,"([0-9]+)[^"]*"\].*/\1/p' | grep . || echo 0
}

errors_5xx() {
  metric "sum(increase(http_server_request_duration_seconds_count{http_response_status_code=~\"5..\"}[$1]))"
}

start_audience() { docker compose --profile audience up -d --wait --no-recreate audience 2>/dev/null; }

require_normal() {
  [ "$(sql 'SELECT scenario FROM demo_state')" = 0 ] ||
    { echo "이미 장애가 실행 중입니다. 먼저 scripts/scenario.sh reset을 실행하세요."; exit 1; }
}

# deploy <장애 번호> <버전> <배포 설명>
deploy() {
  sql "BEGIN;
       INSERT INTO deployments (service, version, description) VALUES ('ticket-api', '$2', '$3');
       UPDATE demo_state SET scenario = $1, app_version = '$2';
       COMMIT;"
}

# wait_symptom <설명> <현재 값을 출력하는 명령> <기준값>: 2분 안에 기준값에 도달해야 한다
wait_symptom() {
  local started=$SECONDS value
  while [ $((SECONDS - started)) -lt 120 ]; do
    value=$($2)
    if [ "$value" -ge "$3" ]; then
      echo "증상 확인: $1 ($value), 시작 후 $((SECONDS - started))초"
      return
    fi
    sleep 3
  done
  echo "실패: 2분 안에 증상이 나타나지 않았습니다: $1 (현재 $value)"
  exit 1
}

case "${1:-}" in
normal)
  minutes=${2:-5}
  [[ "$minutes" =~ ^[1-9][0-9]*$ ]] || usage
  require_normal
  docker compose up -d --wait 2>/dev/null
  start_audience
  echo "정상 상태로 ${minutes}분간 실행합니다. ($(date '+%H:%M:%S') 시작)"
  sleep $((minutes * 60))
  errors=$(errors_5xx "${minutes}m")
  [ "$errors" = 0 ] || { echo "실패: 정상 상태에서 5xx 응답이 ${errors}건 있습니다."; exit 1; }
  echo "완료: 5xx 응답 없음, 사용 중인 DB 연결 $(metric db_pool_in_use)개. 가상 관객은 계속 실행 중입니다."
  ;;
1)
  require_normal
  start_audience
  deploy 1 v1.5.0 '좌석 선점 응답 코드 정리'
  echo "장애 1을 시작했습니다. ($(date '+%H:%M:%S'))"
  in_use() { metric db_pool_in_use; }
  failed() { errors_5xx 1m; }
  wait_symptom "사용 중인 DB 연결 수" in_use 20
  wait_symptom "최근 1분간 5xx 응답 수" failed 1
  ;;
reset)
  docker compose --profile audience rm -sf audience 2>/dev/null
  docker compose stop ticket-api 2>/dev/null
  docker compose up -d --wait postgres 2>/dev/null
  sql 'CALL reset_demo()'
  docker compose up -d --wait --force-recreate otel-lgtm ticket-api 2>/dev/null
  echo "초기화했습니다."
  ;;
*) usage ;;
esac
