"""모든 HTTP 요청의 Bearer 토큰을 검사한다."""

import hmac
import logging

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger("uvicorn.error")


class BearerTokenMiddleware:
    def __init__(self, app: ASGIApp, tokens: dict[str, str], public_paths: frozenset[str]) -> None:
        self._app = app
        self._tokens = {name: token.encode() for name, token in tokens.items()}
        self._public_paths = public_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or (scope["type"] == "http" and scope["path"] in self._public_paths):
            return await self._app(scope, receive, send)
        if scope["type"] != "http":
            return None

        user = self._authenticate(Headers(scope=scope).get("authorization", ""))
        if user is None:
            response = JSONResponse(
                {"error": "접속 토큰이 없거나 올바르지 않습니다"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            return await response(scope, receive, send)
        logger.info("인증됨: %s", user)
        return await self._app(scope, receive, send)

    def _authenticate(self, header: str) -> str | None:
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer":
            return None
        given = token.strip().encode()
        matched = None
        # 일치해도 끝까지 비교해 응답 시간으로 토큰을 추측하지 못하게 한다
        for name, expected in self._tokens.items():
            if hmac.compare_digest(given, expected):
                matched = name
        return matched
