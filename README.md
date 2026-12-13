# 장애 분석 키트

Claude Code에 "예매가 왜 안 돼?"라고 물으면 지표, 로그, 트레이스, 배포 이력을 조회해 원인을 찾고, 근거가 붙은 조치 보고서를 작성하는 키트입니다.

> **현재 상태:** 장애 5개, MCP 조회 도구 7개, Skill 2개, Hook 3종, 대응 문서 10개, 비교 도구를 구현했습니다. 키트 유무 비교 결과는 아직 없습니다. 대응 문서 검색은 EC2의 IAM 역할로 Bedrock KB에 접근하므로 EC2에서만 동작합니다.

## 주요 기능

- **질문 하나로 전체 점검:** 지표에서 시작 시각을 찾고, 같은 시간대의 배포, 로그, 트레이스를 모두 확인한 뒤 가설을 비교합니다.
- **근거가 붙은 보고서:** 모든 수치와 시각에 실제 조회 결과의 근거 ID(`metric-a13c9f` 등)가 붙고, 빠지거나 지어낸 ID가 있으면 Hook이 보완을 요구합니다.
- **경험이 적은 개발자를 위한 6항목 보고서:** 요약, 점검 결과, 원인과 제외한 가설, 즉시 조치와 부작용, 조치 후 확인할 지표, 재발 방지
- **조회 전용:** 변경하는 도구가 없고, Claude가 DB, 볼륨, S3를 바꾸는 명령을 실행하면 Hook이 막습니다.
- **팀에 맞춘 Skill 만들기:** 요구 사항을 물어 업무 규칙과 보고서 양식을 바꾼 분석 Skill을 생성합니다.
- **플러그인 배포:** 사용자는 Docker나 SSH 없이 플러그인만 설치해 공용 서버에 접속합니다.

## 기존 도구와의 차별점

Datadog Bits Investigation, HolmesGPT, Grafana MCP 같은 범용 분석 도구보다 기능이 많은 것이 아니라, **범위를 예매 서비스 하나로 좁혀 그 서비스에 맞췄습니다.**

| | 범용 도구 | 이 키트 |
|---|---|---|
| 대상 | 여러 종류의 인프라와 서비스 | 티켓 예매 서비스 하나 |
| 점검 기준 | 어느 서비스에나 쓰는 일반 기준 | 서비스의 정상 범위와 업무 규칙. 예: 판매 좌석 수와 결제된 예매 건수가 같은지 |
| 조회 방법 | PromQL, LogQL, SQL을 작성해 폭넓게 조회 | 미리 정한 도구 7개와 지표 이름으로만 조회. 결과에 정상 범위가 함께 옴 |
| 변경 작업 | 설정에 따라 변경 기능도 사용 | 변경 기능을 만들지 않고 Hook으로 한 번 더 차단 |
| 결과물 | 도구마다 다른 형식 | 6항목 보고서, 근거 누락 자동 검사 |
| 확장 | 설정 화면, 조회문 작성 | `services.yml`에 지표 추가, `create-analysis-skill`로 팀별 Skill 생성 |

범위를 좁혀서 볼 지표와 순서가 분명하고, 오류 없이 데이터만 어긋나는 장애처럼 서비스 규칙을 알아야 찾는 이상도 점검합니다. 다른 서비스에 쓰려면 `services.yml`, KB 문서, Skill을 바꿔야 합니다.

## 구성

```
가상 관객 → ticket-api ─┬─ OTLP ─→ otel-lgtm (Loki, Prometheus, Tempo, Grafana)
                       └─ SQL ──→ postgres
Claude Code + 플러그인 ─ HTTP + Bearer → mcp-server ─→ otel-lgtm, postgres(배포 이력만), Bedrock KB
```

### MCP 도구 (조회 전용)

| 도구 | 입력 | 결과 |
|---|---|---|
| `list_services` | 없음 | 현재 시각, 서비스, 지표 이름과 정상 범위 |
| `get_metrics` | 서비스, 지표 이름, 기간 | 시간별 값, 평균, 최댓값, 정상 범위 |
| `search_logs` | 서비스, 기간, 수준, 기능, 검색어 | 전체 개수와 로그 최대 50개(앱 버전, 트레이스 ID 포함) |
| `search_traces` | 서비스, 기간, 최소 소요 시간, 오류 여부 | 요청 목록 최대 20개 |
| `get_trace` | 트레이스 ID | 구간별 소요 시간과 오류. DB 대기, SQL, 결제사 호출 구분 |
| `list_deploys` | 서비스, 기간 | 배포 시각, 버전, 설명 |
| `search_runbook` | 증상 설명 | 대응 문서의 제목과 발췌 (Bedrock KB) |

- `list_services`를 뺀 모든 결과에 근거 ID가 붙습니다. 결과가 0건이어도 붙어서 "오류 로그 없음"도 근거가 됩니다.
- 조회문을 직접 받지 않고, 원인을 대신 답하는 도구도 없습니다. DB는 배포 이력만 읽는 계정, KB는 검색 권한만 씁니다.
- 조회에 실패하면 빈 결과가 아니라 오류를 돌려줘 "이상 없음"과 구분됩니다.

### Skill

| Skill | 실행 | 하는 일 |
|---|---|---|
| `incident-analysis` | 원인을 묻는 질문에 자동 실행 | 시작 시각 → 배포, 로그, 트레이스 → 가설 2개 이상 비교 → 대응 문서 → 보고서를 `reports/`에 저장 |
| `create-analysis-skill` | "결제 장애만 보는 분석 스킬 만들어줘" 또는 `/incident-kit:create-analysis-skill` | 업무 규칙, 중요 지표, 독자, 양식을 물어 팀용 분석 Skill 생성. 지표 이름은 서버에서 확인하고 근거와 조회 전용 규칙은 유지 |

### Hook

| 시점 | 하는 일 |
|---|---|
| 명령 실행 전 | Docker 볼륨 삭제, `scenario.sh reset`, 데이터를 바꾸는 `psql`, S3와 KB 변경을 차단 |
| 질문할 때, 도구 호출 후 | 이번 세션에서 받은 근거 ID를 기록 |
| 답변을 마칠 때 | 조회하지 않은 ID가 있거나, 보고서에 지표, 로그, 트레이스, 배포 근거가 빠지면 한 번 보완 요청 |

Hook은 원인이 맞는지 판단하지 않고 근거가 있는지만 봅니다. 명령 문자열 검사는 우회될 수 있어 보조 장치이며, 실제 차단은 조회 전용 계정과 권한이 맡습니다.

### 검증용 예매 서비스

분석할 장애를 실제로 일으키는 티켓 예매 API입니다. 가상 관객이 계속 예매를 시도하고, `scenario.sh`로 장애 5개를 컨테이너 재시작 없이 켭니다. 장애 번호와 원인은 로그, 지표, MCP 결과 어디에도 남지 않습니다.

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
