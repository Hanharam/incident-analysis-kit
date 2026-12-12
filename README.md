# 장애 분석 키트

Claude Code에 "예매가 왜 안 돼?"라고 물으면 지표, 로그, 트레이스, 배포 이력을 조회해 원인을 찾고, 근거가 붙은 조치 보고서를 작성하는 키트입니다.

> **현재 상태:** 장애 5개, MCP 조회 도구 7개, 분석 Skill, Hook, 대응 문서 10개, 비교 도구를 구현했습니다. 키트 유무 비교 결과는 아직 없습니다. 대응 문서 검색은 EC2의 IAM 역할로 Bedrock KB에 접근하므로 EC2에서만 동작합니다.

## 구성

| 요소 | 역할 |
|---|---|
| MCP 서버 | 운영 데이터와 대응 문서를 조회하는 도구 제공 |
| Skill | 조사 순서와 보고서 양식 |
| Hook | 삭제·변경 명령 차단, 보고서의 근거 검사 |
| 예매 API | 분석할 장애를 일으키는 검증용 서비스 |

조회와 분석만 하며, 롤백이나 설정 변경은 하지 않습니다.

## 사용 방식

| 방식 | 필요한 것 | 용도 |
|---|---|---|
| 공용 서버 연결 | Claude Code, [플러그인](plugin/README.md), 접속 토큰 | EC2의 MCP 서버를 함께 사용 |
| 로컬 설치 | Claude Code, Docker | 내 컴퓨터에서 실행. 문서 검색을 뺀 도구 6개 사용 |

## 로컬에서 장애 재현하기

Docker가 필요합니다. 디스크 약 4.5GB와 실행 중 메모리 약 1.5GB를 사용합니다.

```bash
cp .env.example .env          # 비밀번호와 MCP_TOKEN을 바꾼 뒤 시작하세요
docker compose up -d --build --wait
scripts/scenario.sh normal    # 정상 상태로 5분 실행
scripts/scenario.sh 1         # 장애 시작 (1~5). 증상이 나타날 때까지 기다림
scripts/scenario.sh reset     # 예매와 관측 데이터 초기화
```

지표, 로그, 트레이스는 <http://127.0.0.1:3000/d/ticket-api>에서 로그인 없이 볼 수 있습니다. 가상 관객은 `reset`을 실행할 때까지 계속 요청을 보냅니다. 다른 장애를 시작하려면 먼저 `reset`과 `normal`을 실행합니다.

## Claude Code에서 질문하기

이 폴더에서 환경 변수를 불러온 뒤 Claude Code를 실행합니다. 처음 한 번은 `.mcp.json`의 `incident-kit` 서버를 사용할지 묻습니다.

```bash
set -a; source .env; set +a
claude
```

`/mcp`에서 `incident-kit`이 연결됐는지 확인하고 "예매가 왜 안 돼?"처럼 질문하세요. 조사가 끝나면 보고서가 `reports/`에 저장됩니다.

Hook은 `python3`로 실행됩니다. 이 폴더의 Claude Code에서는 `scenario.sh reset`, 볼륨 삭제, DB와 S3 변경 명령이 차단되므로 필요하면 터미널에서 직접 실행하세요.

## 폴더

| 폴더 | 내용 |
|---|---|
| [`docs/`](docs/) | 제출용 계획서와 상세 설계 |
| [`services/ticket-api/`](services/ticket-api/) | 예매 API와 장애 동작 |
| [`services/mcp-server/`](services/mcp-server/) | 조회 전용 MCP 서버 |
| [`plugin/`](plugin/) | 사용자에게 배포할 플러그인(MCP 연결, Skill, Hook) |
| [`db/`](db/) | 테이블과 계정 설정 |
| [`runbooks/`](runbooks/) | KB에 올릴 대응 문서 원본 |
| [`grafana/`](grafana/) | 대시보드 |
| [`scripts/`](scripts/) | 장애 실행, 가상 관객 |
| [`tests/`](tests/) | 단계별 자동 확인 |
| [`eval/`](eval/) | 비교 질문, 정답, 결과 |
| [`reports/`](reports/) | 생성된 보고서 (Git 제외) |

## 문서

- [상세 설계](docs/PLAN.md)
- [EC2 설치](docs/EC2.md)
- [제출용 계획서 PDF](docs/장애분석키트_계획서.pdf) · [Word](docs/장애분석키트_계획서.docx)
