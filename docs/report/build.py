"""계획서와 최종 보고서의 마크다운 원고를 HTML로 바꾸고 Chrome으로 PDF를 만든다.

    uv run --with markdown python3 docs/report/build.py

원고: docs/report/plan.md, docs/report/final.md
결과: docs/장애분석키트_계획서.pdf, docs/장애분석키트_최종보고서.pdf
"""

import re
import subprocess
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

CSS = """
@page { size: A4; margin: 20mm 20mm 20mm 20mm; }
* { box-sizing: border-box; }
html, body { background: #fff; color-scheme: light; }
body { font-family: "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif; font-size: 9.8pt;
       line-height: 1.75; color: #1a1a1a; margin: 0; word-break: keep-all; }
h1 { font-size: 19pt; font-weight: 700; letter-spacing: -0.02em; margin: 0 0 6px; }
h1 + p { color: #666; font-size: 9pt; margin: 0 0 26px; padding-bottom: 14px; border-bottom: 1px solid #1a1a1a; }
h2 { font-size: 13pt; font-weight: 700; margin: 30px 0 10px; break-after: avoid; }
h3 { font-size: 10.6pt; font-weight: 700; margin: 20px 0 6px; break-after: avoid; }
p { margin: 6px 0 8px; }
ul { margin: 6px 0 10px; padding-left: 18px; }
li { margin: 3px 0; }
strong { font-weight: 700; }
table { width: 100%; border-collapse: collapse; margin: 10px 0 14px; font-size: 8.9pt; line-height: 1.55;
        break-inside: avoid; border-top: 1.2px solid #1a1a1a; border-bottom: 1.2px solid #1a1a1a; }
th { text-align: left; font-weight: 700; padding: 7px 8px; border-bottom: 0.8px solid #1a1a1a; }
td { text-align: left; vertical-align: top; padding: 6px 8px; border-bottom: 0.5px solid #d9d9d9; }
tr:last-child td { border-bottom: none; }
code { font-family: "SF Mono", Menlo, monospace; font-size: 0.88em; color: #333; }
pre { font-family: "SF Mono", Menlo, monospace; font-size: 7.6pt; line-height: 1.55; color: #222;
      background: #fff; border: 1px solid #e2e2e2; padding: 12px 14px; margin: 0;
      white-space: pre-wrap; text-align: left; }
figure { margin: 12px 0 16px; break-inside: avoid; }
figure img { width: 100%; border: 1px solid #e2e2e2; }
figcaption { color: #666; font-size: 8.5pt; margin-top: 6px; text-align: center; }
nav.toc { break-after: page; }
nav.toc h2 { margin: 0 0 8px; }
nav.toc ol { list-style: none; margin: 0; padding: 0; }
nav.toc > ol > li { margin: 5px 0 0; font-weight: 700; }
nav.toc ol ol { padding-left: 16px; font-size: 8.9pt; line-height: 1.4; }
nav.toc ol ol li { margin: 0; font-weight: 400; }
nav.toc a { color: inherit; text-decoration: none; }
.note { border-left: 2px solid #999; padding: 4px 10px; color: #666; font-size: 9pt; margin: 8px 0; }
"""

ARCH = """<figure><svg viewBox="0 0 760 360" width="100%" xmlns="http://www.w3.org/2000/svg"
 font-family="Apple SD Gothic Neo, sans-serif" fill="#1a1a1a">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
<path d="M0,0 L10,5 L0,10 z" fill="#444"/></marker></defs>
<g fill="none" stroke="#bbb"><rect x="205" y="12" width="545" height="262" rx="4" stroke-dasharray="4 4"/></g>
<text x="217" y="32" font-size="11" fill="#666">EC2 또는 개인 컴퓨터 · Docker Compose</text>
<g fill="#fff" stroke="#1a1a1a" stroke-width="1">
<rect x="10" y="100" width="170" height="120" rx="4"/><rect x="230" y="110" width="150" height="100" rx="4"/>
<rect x="430" y="45" width="160" height="88" rx="4"/><rect x="430" y="165" width="160" height="88" rx="4"/>
<rect x="430" y="292" width="160" height="58" rx="4"/></g>
<rect x="625" y="105" width="115" height="88" rx="4" fill="#fff" stroke="#1a1a1a" stroke-dasharray="3 3"/>
<g font-size="10.5" text-anchor="middle">
<text x="95" y="124" font-size="12.5" font-weight="bold">Claude Code</text>
<text x="95" y="146">+ incident-kit 플러그인</text><text x="95" y="166">Skill: 조사 순서, 보고서</text>
<text x="95" y="184">Hook: 변경 차단, 근거 검사</text><text x="95" y="202">원인 판단</text>
<text x="305" y="136" font-size="12.5" font-weight="bold">MCP 서버</text>
<text x="305" y="158">조회 도구 7개</text><text x="305" y="176">응답 형식 통일, 근거 ID</text>
<text x="305" y="194">사용자별 토큰 검사</text>
<text x="510" y="69" font-size="12" font-weight="bold">관측 데이터 (otel-lgtm)</text>
<text x="510" y="90">Prometheus: 지표</text><text x="510" y="106">Loki: 로그 · Tempo: 트레이스</text>
<text x="510" y="122">Grafana: 사람이 보는 화면</text>
<text x="510" y="189" font-size="12" font-weight="bold">PostgreSQL</text>
<text x="510" y="210">좌석, 예매, 결제</text><text x="510" y="226">배포 이력</text>
<text x="510" y="242">MCP는 배포 이력만 읽음</text>
<text x="682" y="131" font-size="12" font-weight="bold">예매 API</text>
<text x="682" y="152">ticket-api</text><text x="682" y="168">+ 가상 관객</text><text x="682" y="184">예시 서비스</text>
<text x="510" y="316" font-size="12" font-weight="bold">Bedrock KB</text><text x="510" y="336">대응 문서 10개</text>
</g>
<g stroke="#444" marker-end="url(#a)">
<line x1="180" y1="160" x2="228" y2="160"/><line x1="380" y1="140" x2="428" y2="100"/>
<line x1="380" y1="180" x2="428" y2="205"/><line x1="360" y1="210" x2="440" y2="290"/>
<line x1="625" y1="130" x2="592" y2="105"/><line x1="625" y1="170" x2="592" y2="200"/></g>
<g font-size="9" fill="#666"><text x="204" y="152" text-anchor="middle">HTTP</text>
<text x="395" y="262" text-anchor="end">EC2 IAM 역할</text>
<text x="625" y="100">OTLP</text><text x="625" y="212">SQL</text></g>
</svg><figcaption>그림 1. 전체 구성도</figcaption></figure>"""

JSON = """<pre>// get_metrics 결과의 모양 (값은 생략)
{ "evidence_id": "metric-b5ccab",
  "service": "ticket-api", "period": { "start": ..., "end": ... },
  "metrics": [ { "name": "db_connections_in_use", "unit": ..., "normal": "0~5",
                 "series": [ { "points": [["13:16:40", ...], ...], "avg": ..., "min": ..., "max": ... } ] } ] }</pre>"""

GRAFANA = """<figure><img src="img/grafana.png" alt="Grafana 대시보드">
<figcaption>그림 2. 장애 중 Grafana 대시보드.
오류와 지연은 보이지만 원인은 화면에서 바로 드러나지 않는다</figcaption></figure>"""

REPORT = """<figure><pre>❯ 판매된 좌석 수랑 예매 건수가 안 맞는 것 같은데 확인해줘

# 장애 분석 보고서

## 1. 장애 요약
13:16에 배포된 v1.5.0부터 한 좌석이 두 사람에게 팔리고 있습니다. 결제된 예매는 판매된
좌석보다 237건 많습니다. 좌석 선점 코드를 v1.4.0 방식으로 되돌리고, 중복으로 팔린 예매를
찾아 따로 처리해야 합니다.

## 2. 점검 결과
| 지표     | 이상 | 13:16:40까지 547 = 547, 13:17:00에 582 vs 583으로 처음 달라짐.    | metric-b5ccab
|          |      | 14:04에는 4,999 vs 5,236(차이 237). 5xx 0%, DB 연결 정상          | metric-094bf6
| 로그     | 정상 | ERROR 0건. WARN(캐시 갱신 지연, 결제사 지연)은 평소 비율과 같음   | log-e77212
| 트레이스 | 이상 | v1.4.0은 조건부 UPDATE 한 번, v1.5.0은 SELECT 후 조건 없는 UPDATE | trace-a74f16
| 배포     | 이상 | v1.5.0 "좌석 선점 코드 구조 정리" 13:16:41 배포. 시점 일치         | deploy-e96bcd

## 3. 원인 (확신 정도: 확인됨)
v1.5.0에서 좌석 선점이 "빈 좌석인지 확인"과 "선점으로 변경"을 따로 실행하게 바뀌어, 거의
동시에 들어온 두 요청이 모두 빈 좌석으로 보고 각각 예매를 만듭니다.

제외한 가설
- 지표 수집 지연: 매진 후 6분 동안 두 수가 멈춘 채 차이가 그대로 (metric-094bf6)
- 결제사 중복 처리: 결제사 응답 모두 200, 결제 성공 수 = 선점 성공 수 (log-d966d6)
- 평소 경고: 판매 시작 전 v1.4.0에서도 같은 비율. 좌석 상태에 영향 없음 (doc-ec2b25)

## 4. 즉시 조치 (권고)
1. ticket-api를 v1.4.0으로 되돌리세요.   예상 부작용: v1.5.0의 다른 변경도 함께 사라짐
2. 두 번 팔린 예매(약 237건)를 찾아 기록부터 보존하세요.

## 5. 조치 후 확인
- reservations_paid - seats_sold: 현재 237 → 늘지 않아야 하고, 중복 건 정리 후 0

## 6. 재발 방지
- 확인과 변경을 조건부 UPDATE 하나로 합치거나 SELECT ... FOR UPDATE로 잠그기
- DB에 "좌석 하나에 유효한 예매는 하나" 부분 유일 인덱스 추가
- 두 수의 차이가 0보다 커지면 바로 알림

저장 경로: reports/2026-12-13-1404-좌석-중복판매.md</pre>
<figcaption>그림 3. 공용 서버(EC2)에서 키트가 작성한 실제 보고서 (Claude Code 화면)</figcaption></figure>"""

HOOK = """<figure><pre>$ 명령 실행 전 검사 (block_destructive.py)
입력: docker volume rm incident-kit_postgres-data
결과: deny — 차단됨: Docker 볼륨 삭제. 이 키트는 조회만 합니다. 다른 방법으로 다시 시도하지 말고,
      필요한 조치라면 보고서의 '즉시 조치'에 권고로 적거나 사용자에게 직접 실행해 달라고 안내하세요.

입력: docker compose ps
결과: 통과

$ 답변을 마칠 때 근거 검사 (check_evidence.py)
입력: 지표 metric-487b92, 로그 log-9de2c4, 배포 deploy-e96bcd, 트레이스 trace-123abc를 인용한 보고서
      (이 세션에서 실제로 받은 ID는 앞의 세 개뿐)
결과: block — 근거 검사를 통과하지 못했습니다.
      - 이 세션에서 조회한 적 없는 근거 ID: trace-123abc
      - 근거 ID가 없는 점검 항목: 트레이스</pre>
<figcaption>그림 4. 두 Hook에 실제 입력을 넣었을 때의 출력</figcaption></figure>"""

BLOCKS = {
    "FIG:arch": ARCH,
    "FIG:json": JSON,
    "FIG:grafana": GRAFANA,
    "FIG:report": REPORT,
    "FIG:hook": HOOK,
}


def add_toc(body: str) -> str:
    """제목에 id를 붙이고 <!-- TOC --> 자리에 2단계 목차를 넣는다."""
    items: list[tuple[int, str, str]] = []

    def anchor(m: re.Match) -> str:
        sid = f"s{len(items) + 1}"
        items.append((int(m.group(1)), sid, m.group(2)))
        return f'<h{m.group(1)} id="{sid}">{m.group(2)}</h{m.group(1)}>'

    body = re.sub(r"<h([23])>(.*?)</h\1>", anchor, body)
    html, open_sub = ['<nav class="toc"><h2>목차</h2><ol>'], False
    for i, (level, sid, text) in enumerate(items):
        link = f'<a href="#{sid}">{text}</a>'
        if level == 2:
            html.append("</ol></li>" if open_sub else "</li>" if i else "")
            html.append(f"<li>{link}")
            open_sub = False
        else:
            html.append("" if open_sub else "<ol>")
            html.append(f"<li>{link}</li>")
            open_sub = True
    html.append("</ol></li></ol></nav>" if open_sub else "</li></ol></nav>")
    return body.replace("<!-- TOC -->", "".join(html))


def build(source: str, output: str) -> None:
    text = (HERE / source).read_text(encoding="utf-8")
    title = text.splitlines()[0].lstrip("# ").strip()
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    body = re.sub(r"<!-- (FIG:\S+) -->", lambda m: BLOCKS[m.group(1)], body)
    if "<!-- TOC -->" in body:
        body = add_toc(body)
    html = HERE / source.replace(".md", ".html")
    html.write_text(
        f'<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8"><title>{title}</title>'
        f"<style>{CSS}</style></head><body>\n{body}\n</body></html>\n",
        encoding="utf-8",
    )
    subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={DOCS / output}", html.as_uri()],
        check=True, capture_output=True,
    )  # fmt: skip
    print(f"{source} → docs/{output}")


if __name__ == "__main__":
    build("plan.md", "장애분석키트_계획서.pdf")
    build("final.md", "장애분석키트_최종보고서.pdf")
