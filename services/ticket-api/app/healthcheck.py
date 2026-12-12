"""컨테이너 상태 확인: 예매 API와 가짜 결제사가 모두 응답해야 정상이다."""

from urllib.request import urlopen

for port in (8000, 9000):
    urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2).close()
