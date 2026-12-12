#!/usr/bin/env bash
# Amazon Linux 2023 EC2에 Docker, Compose, Buildx를 설치하고 실행 조건을 확인한다.
# 여러 번 실행해도 된다.
set -euo pipefail

COMPOSE_VERSION=v5.8.1
BUILDX_VERSION=v0.39.1
PLUGINS=/usr/local/lib/docker/cli-plugins

fail() { echo "실패: $*" >&2; exit 1; }

memory_mb=$(awk '/^MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
disk_gb=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
[ "$memory_mb" -ge 3500 ] || fail "메모리가 ${memory_mb}MB입니다. 4GB 이상인 인스턴스(t3.medium 등)가 필요합니다."
[ "$disk_gb" -ge 10 ] || fail "디스크 여유가 ${disk_gb}GB입니다. 10GB 이상 필요합니다."

case "$(uname -m)" in
  x86_64) compose_arch=x86_64 buildx_arch=amd64 ;;
  aarch64) compose_arch=aarch64 buildx_arch=arm64 ;;
  *) fail "지원하지 않는 CPU입니다: $(uname -m)" ;;
esac

sudo dnf install -y -q docker git
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

# download <저장소> <버전> <파일> <설치 이름>: 체크섬이 맞을 때만 설치한다
download() {
  local url="https://github.com/docker/$1/releases/download/$2" dir
  dir=$(mktemp -d)
  curl -fsSL -o "$dir/$3" "$url/$3"
  curl -fsSL "$url/checksums.txt" | grep -E " \*?$3\$" > "$dir/sum" || fail "$3의 체크섬을 찾을 수 없습니다."
  (cd "$dir" && sha256sum -c --quiet sum) || fail "$3의 체크섬이 다릅니다."
  sudo install -D -m 755 "$dir/$3" "$PLUGINS/$4"
  rm -r "$dir"
}
download compose "$COMPOSE_VERSION" "docker-compose-linux-$compose_arch" docker-compose
download buildx "$BUILDX_VERSION" "buildx-$BUILDX_VERSION.linux-$buildx_arch" docker-buildx

sudo docker compose version
sudo docker buildx version

# MCP 컨테이너가 IAM 역할을 쓰려면 컨테이너 안에서 인스턴스 메타데이터에 접근해야 한다
status=$(sudo docker run --rm curlimages/curl:8.11.1 -s -m 3 -o /dev/null -w '%{http_code}' -X PUT \
  http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' || true)
if [ "$status" = 200 ]; then
  echo "확인: 컨테이너에서 인스턴스 메타데이터에 접근할 수 있습니다."
else
  echo "주의: 컨테이너에서 인스턴스 메타데이터에 접근할 수 없어 KB 검색이 되지 않습니다."
  echo "      인스턴스 메타데이터 옵션의 응답 홉 제한(hop limit)을 2로 바꿔야 합니다."
fi
echo "설치를 마쳤습니다. 로그아웃했다가 다시 접속하면 sudo 없이 docker를 쓸 수 있습니다."
