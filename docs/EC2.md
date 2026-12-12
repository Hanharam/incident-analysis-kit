# EC2 설치

전체 구성(컨테이너 4개)을 EC2 1대에 올리고 접속하는 방법이다. 관리자는 SSH 터널로, 다른 사용자는 플러그인으로 접속한다.

## 필요한 인스턴스

| 항목 | 조건 |
|---|---|
| 운영체제 | Amazon Linux 2023 |
| 메모리 | 4GB 이상 (`t3.medium` 등) |
| 디스크 | 여유 10GB 이상 |
| IAM 역할 | 사용할 KB의 `bedrock:Retrieve`가 허용된 역할 |
| 메타데이터 옵션 | 응답 홉 제한(hop limit) 2. 1이면 컨테이너에서 IAM 역할을 쓸 수 없음 |
| 보안 그룹 | 본인 IP에서 SSH(22)만 허용. 다른 사용자에게 공개할 때만 8100을 사용자 IP에 허용(5번). 3000은 열지 않음 |

## 1. 코드 내려받기 (EC2)

비공개 저장소이므로 이 EC2에서만 쓰는 읽기 전용 배포 키를 만든다.

```bash
sudo dnf install -y git
ssh-keygen -t ed25519 -N '' -f ~/.ssh/incident_kit
cat ~/.ssh/incident_kit.pub
```

출력된 한 줄을 GitHub 저장소의 **Settings → Deploy keys → Add deploy key**에 붙여 넣는다. **Allow write access는 선택하지 않는다.** 그다음 내려받는다.

```bash
export GIT_SSH_COMMAND='ssh -i ~/.ssh/incident_kit -o IdentitiesOnly=yes'
git clone git@github.com:Hanharam/incident-analysis-kit.git
cd incident-analysis-kit
git config core.sshCommand "$GIT_SSH_COMMAND"
```

## 2. Docker 설치 (EC2)

```bash
scripts/ec2-setup.sh
```

메모리나 디스크가 부족하면 설치하지 않고 멈춘다. 끝나면 로그아웃했다가 다시 접속한다.

## 3. 설정과 실행 (EC2)

비밀번호와 토큰을 무작위 값으로 만들고, `<KB ID>`만 실제 값으로 바꿔 실행한다.

```bash
cd ~/incident-analysis-kit
(umask 077; cp .env.example .env)
for name in POSTGRES_PASSWORD TICKET_APP_PASSWORD OPS_READER_PASSWORD GRAFANA_ADMIN_PASSWORD MCP_TOKEN; do
  sed -i "s|^$name=.*|$name=$(openssl rand -hex 24)|" .env
done
sed -i 's|^KB_ID=.*|KB_ID=<KB ID>|' .env
docker compose pull
docker compose up -d --no-build --wait
```

KB 검색을 확인한다.

```bash
docker compose exec -T mcp-server python -c "
from app.server import search_runbook
for r in search_runbook('DB 연결이 반환되지 않을 때 조치', 3)['results']: print(r['score'], r['document'])"
```

## 4. 내 컴퓨터에서 접속

로컬에도 같은 구성이 떠 있을 수 있으므로 다른 포트(18100, 13000)를 쓴다. 터널은 켜 둔 채로 사용한다.

```bash
ssh -i <키 파일> -N -L 18100:127.0.0.1:8100 -L 13000:127.0.0.1:3000 ec2-user@<EC2 주소>
```

다른 터미널에서 EC2의 토큰으로 Claude Code를 실행한다. 토큰은 EC2에서 `grep ^MCP_TOKEN= .env`로 확인한다.

```bash
export MCP_URL=http://127.0.0.1:18100/mcp
read -rs MCP_TOKEN && export MCP_TOKEN    # 붙여 넣고 Enter. 화면에 보이지 않는다
claude
```

Grafana는 <http://127.0.0.1:13000/d/ticket-api>에서 본다. 장애는 EC2에서 `scripts/scenario.sh`로 실행한다.

## 5. 다른 사용자에게 공개

HTTPS 없이 HTTP로 연다. **토큰과 조회 결과가 암호화되지 않으므로** 보안 그룹에서 접속할 IP를 반드시 제한한다.

1. 보안 그룹에 인바운드 규칙을 추가한다: TCP 8100, 소스는 사용자의 공인 IP(`/32`). `0.0.0.0/0`으로 열지 않는다.
2. EC2에서 사용자별 토큰을 만들고 외부 접속을 켠다. `MCP_TOKENS`를 넣으면 기존 `MCP_TOKEN`은 쓸 수 없으므로 관리자 것도 함께 넣는다.

```bash
cd ~/incident-analysis-kit
PUBLIC_IP=<EC2 공인 IP>
cat >> .env <<EOF
MCP_TOKENS=admin:$(openssl rand -hex 24),alice:$(openssl rand -hex 24)
MCP_BIND=0.0.0.0
MCP_ALLOWED_HOSTS=$PUBLIC_IP:8100
EOF
docker compose up -d --no-build --wait mcp-server
grep ^MCP_TOKENS= .env
```

3. 사용자에게 `http://<EC2 공인 IP>:8100/mcp`와 본인 토큰만 전달한다. 설치 방법은 [플러그인 안내](../plugin/README.md)에 있다.

- 한 명을 폐기하려면 `MCP_TOKENS`에서 지우고 위의 `docker compose up`을 다시 실행한다.
- 인스턴스를 중지했다 켜면 공인 IP가 바뀐다. 탄력적 IP를 연결하거나, `MCP_ALLOWED_HOSTS`를 고치고 사용자에게 새 주소를 알린다.

## 관리

- 새 코드 반영: 개발 컴퓨터에서 `scripts/publish-images.sh`로 이미지를 올린 뒤, EC2에서 `git pull && docker compose pull && docker compose up -d --no-build --wait`
- `db/`가 바뀌었으면 이어서 `scripts/scenario.sh reset`을 실행한다. 예매, 관측 데이터를 지우고 좌석 조회 함수를 반영한다.
- 대응 문서 반영: `runbooks/`에서 `README.md`를 뺀 문서를 KB의 S3 위치에 올리고 AWS 콘솔에서 KB 데이터 소스를 동기화한다.
- 이미지는 Docker Hub의 공개 저장소 `hanharam/incident-kit`에 있다. 소스 코드가 들어 있으므로 비밀값을 `services/`에 넣지 않는다.
- 중지: `docker compose --profile audience stop`. 쓰지 않을 때는 인스턴스도 중지한다.
