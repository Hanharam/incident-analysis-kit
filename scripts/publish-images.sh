#!/usr/bin/env bash
# 이미지를 x86, ARM용으로 빌드해 Docker Hub의 공개 저장소에 올린다.
# 이미지에는 소스 코드가 들어가므로 커밋하지 않은 변경이 있으면 멈춘다.
set -euo pipefail
cd "$(dirname "$0")/.."

REPO=hanharam/incident-kit

[ -z "$(git status --porcelain -- services)" ] || { echo "실패: services에 커밋하지 않은 변경이 있습니다." >&2; exit 1; }
for service in ticket-api mcp-server; do
  docker buildx build --platform linux/amd64,linux/arm64 --push -t "$REPO:$service" "services/$service"
done
