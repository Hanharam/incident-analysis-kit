# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

이 파일은 `incident-analysis` Skill로 장애를 분석하는 세션에도 자동으로 읽힌다. **재현하는 장애의 원인, 정답, 해당 코드 위치를 여기에 적지 않는다.** 장애를 분석해 달라는 질문을 받으면 아래 개발 안내가 아니라 Skill을 따르고, `services/`, `scripts/`, `db/`, `eval/`, `tests/`, `docs/`를 열지 않는다.

## 개요

Claude Code에 "예매가 왜 안 돼?"라고 물으면 운영 데이터를 조회해 근거가 붙은 보고서를 쓰는 키트다. 조회 전용 MCP 서버, Skill, Hook과, 분석할 장애를 실제로 일으키는 예매 API로 이루어진다. 설계와 단계별 완료 기준은 `docs/PLAN.md`가 기준이다. 문서, 주석, 커밋 메시지는 한국어로 쓴다.

## 명령

```bash
cp .env.example .env                       # 처음 한 번. 비밀번호는 컨테이너를 만들기 전에 바꾼다
docker compose up -d --build --wait        # 로컬 코드로 빌드해 실행
scripts/scenario.sh normal [분]            # 가상 관객으로 정상 기준 만들기 (기본 5분)
scripts/scenario.sh 1                      # 장애 시작 (1~5), 증상이 나타날 때까지 대기
scripts/scenario.sh reset                  # 예매, 관측 데이터 삭제 후 초기화

# 린트 (저장소에 설정 파일이 없어 옵션으로 지정)
uvx -q ruff check --line-length 120 --select E,F,I,UP,B services tests scripts plugin eval

# 테스트: 저장소 루트에서, 컨테이너가 켜진 상태로 실행
uv run --project services/mcp-server --with pytest pytest tests
uv run --project services/mcp-server --with pytest pytest tests/test_stage2.py::test_rejects_bad_token
```

테스트는 단위 테스트가 아니라 실행 중인 컨테이너를 확인한다.

- 일부는 **장애 1이 진행 중이어야** 통과한다. 초기화 직후에는 데이터가 없어 실패하고, 증상이 나온 직후에는 오류율이 아직 낮아 실패할 수 있으니 1분 넘게 기다린다.
- `test_stage4.py`(Hook)와 `test_plugin.py`는 컨테이너 없이 실행된다.
- `RUN_SCENARIO=1`은 데이터를 초기화하고 장애를 재현한다(1단계 약 5분, 5단계 약 20분). `RUN_CLAUDE=1`은 실제 `claude`를 실행해 사용량이 든다. 실제 KB 검색은 `.env`에 `KB_ID`가 있을 때만 시험한다.

Claude Code는 `.env`를 읽지 않는다. MCP를 쓰려면 `set -a; source .env; set +a` 후 `claude`를 실행한다.

## 구조

```
가상 관객 → ticket-api ─┬─ OTLP ─→ otel-lgtm (Loki, Prometheus, Tempo, Grafana)
                       └─ SQL ──→ postgres
Claude Code ─ HTTP + Bearer → mcp-server ─→ otel-lgtm, postgres(deployments만), Bedrock KB
```

- **장애 전환:** `scenario.sh`가 DB의 `demo_state`를 바꾸면 `ticket-api`가 2초마다 읽어 동작을 바꾼다. 컨테이너를 다시 시작하지 않는다.
- **MCP 도구:** `services/mcp-server/app/server.py`에 도구가, `app/stores/`에 저장소별 조회 코드가 있다. 지표 이름, 정상 범위, PromQL은 `services.yml`에 있어 지표는 코드 수정 없이 추가한다.
- **KB 검색:** AWS 액세스 키 없이 EC2의 IAM 역할로만 동작한다. 로컬에서 `search_runbook`이 오류를 내는 것은 정상이며 나머지 도구 6개는 동작한다. `runbooks/`를 고치면 S3에 올리고 KB를 동기화해야 반영된다.
- **두 서비스는 별도 uv 프로젝트**(Python 3.11)이며 각자 `pyproject.toml`과 `uv.lock`을 가진다.

## 지켜야 할 설계 규칙

- **정답 유출 금지:** 장애 번호를 로그, 지표, 트레이스, MCP 결과에 남기지 않는다. `demo_state` 조회는 계측에서 제외한 별도 연결을 쓴다. 배포 설명과 `runbooks/`에도 원인을 바로 알 수 있는 문장을 쓰지 않는다.
- **MCP 서버는 사실만 반환한다.** 원인을 답하는 도구나 SQL, PromQL을 그대로 받는 입력을 만들지 않는다. DB는 `ops_reader`, KB는 `Retrieve`만 쓴다.
- **근거 ID:** `list_services`를 뺀 모든 도구는 결과가 0건이어도 `evidence_id`를 붙인다.
- **조회 실패는 빈 결과가 아니라 `ToolError`로 알린다.** AWS 오류 원문에는 계정 정보가 있으므로 오류 코드만 전달한다.
- **포트:** Grafana(3000)와 MCP(8100)만 `127.0.0.1`에 연다. 공용 서버에서만 `MCP_BIND`로 8100을 외부에 열고 보안 그룹으로 IP를 제한한다. Loki, Prometheus, Tempo는 인증이 없어 Docker 밖으로 열지 않는다.
- 예매 API와 `db/init.sql`에는 장애 재현을 위해 일부러 둔 부분이 있다. 결함처럼 보여도 주석과 `docs/PLAN.md`를 확인하기 전에 고치지 않는다.

## 배포

- `scripts/publish-images.sh`는 `services/`의 이미지를 x86, ARM용으로 빌드해 Docker Hub `hanharam/incident-kit`에 올린다. **공개 저장소이고 이미지에 소스가 들어 있다.**
- `docker-compose.yml`은 로컬 빌드와 허브 이미지에 같은 이름을 쓴다. `docker compose pull`을 하면 로컬에서 빌드한 이미지 대신 허브 이미지가 쓰인다.
- **Hook:** 원본은 `plugin/hooks/`이고 `.claude/hooks`는 링크다. 이 저장소의 Claude Code에도 적용되어 `scenario.sh reset`, 볼륨 삭제, DB와 S3 변경이 차단된다. 사용자의 `python3`로 실행되므로 표준 라이브러리만 쓰고 Python 3.9에서도 동작해야 한다.
- `plugin/`은 사용자에게 배포하는 플러그인이다. 공개되므로 장애의 정답이나 재현 코드를 넣지 않는다. `.claude/skills/`의 `incident-analysis`와 `create-analysis-skill`은 이 폴더를 가리키는 링크다. 고치면 `plugin.json`의 버전을 올리고 공개 저장소 `Hanharam/incident-kit-plugin`에도 반영한다.
- EC2 설치와 갱신, SSH 터널 접속, 외부 공개는 `docs/EC2.md`를 따른다.
