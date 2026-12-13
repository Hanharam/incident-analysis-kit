# incident-kit 플러그인

Claude Code에 "예매가 왜 안 돼?"라고 물으면 공용 서버의 지표, 로그, 트레이스, 배포 이력을 조회해 원인을 찾고 보고서를 씁니다. Docker나 SSH는 필요하지 않습니다.

## 설치

관리자에게 **서버 주소**와 **개인 토큰**을 받은 뒤 Claude Code에서 실행합니다.

```
/plugin marketplace add Hanharam/incident-kit-plugin
/plugin install incident-kit@incident-kit
/plugin configure incident-kit@incident-kit
```

서버 주소와 토큰을 입력하고 Claude Code를 다시 시작합니다. `/mcp`에서 `incident-kit`이 연결됐는지 확인하고 질문하세요. 보고서는 작업 폴더의 `reports/`에 저장됩니다.

## Skill

| Skill | 실행 방법 | 하는 일 |
|---|---|---|
| `incident-analysis` | "예매가 왜 안 돼?"처럼 원인을 물으면 자동 실행 | 지표, 로그, 트레이스, 배포를 모두 확인하고 대응 문서를 찾아 6항목 보고서를 씁니다 |
| `create-analysis-skill` | "결제 장애만 보는 분석 스킬 만들어줘" 또는 `/incident-kit:create-analysis-skill` | 업무 규칙, 중요 지표, 보고서 독자와 양식을 물어 팀에 맞춘 분석 Skill을 만듭니다. 실제 지표 이름을 서버에서 확인해 쓰고, 근거 ID와 조회 전용 규칙은 그대로 둡니다 |

만든 Skill은 작업 폴더의 `.claude/skills/`(팀 공유) 또는 `~/.claude/skills/`(개인)에 저장됩니다. `.claude` 폴더는 보호 경로라 저장할 때 Claude Code가 허용을 물으니 승인하세요. 다시 시작하면 적용됩니다.

## 함께 설치되는 기능

| 기능 | 하는 일 |
|---|---|
| 근거 검사 | 조회 결과를 쓴 답변에 실제 근거 ID가 있는지, 보고서에 지표, 로그, 트레이스, 배포가 모두 있는지 확인하고 빠지면 한 번 보완하게 합니다 |
| 변경 명령 차단 | Claude가 Docker 볼륨 삭제, DB 변경, S3와 KB 변경 명령을 실행하지 못하게 합니다 |

차단은 장애 분석과 관계없는 작업에도 적용됩니다. **분석용 폴더를 따로 만들고 설치 범위를 그 폴더(local)로 선택하세요.** 두 기능에는 `python3`가 필요합니다. 없으면 검사 없이 분석만 동작합니다.

## 주의

- 서버와는 암호화되지 않은 HTTP로 통신합니다. 공용 와이파이에서는 쓰지 말고, 토큰을 다른 곳의 비밀번호로 쓰지 마세요.
- 연결되지 않으면 관리자에게 본인의 공인 IP가 허용됐는지 확인하세요.
