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

## 주의

- 서버와는 암호화되지 않은 HTTP로 통신합니다. 공용 와이파이에서는 쓰지 말고, 토큰을 다른 곳의 비밀번호로 쓰지 마세요.
- 연결되지 않으면 관리자에게 본인의 공인 IP가 허용됐는지 확인하세요.
