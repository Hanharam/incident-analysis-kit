"""MCP 서버를 Streamable HTTP로 제공한다."""

from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.auth import BearerTokenMiddleware
from app.config import get_catalog, get_settings
from app.server import mcp

# 잘못된 services.yml은 첫 요청이 아니라 시작할 때 드러나게 한다
get_catalog()


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_request: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


app = BearerTokenMiddleware(
    mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=["127.0.0.1:*", "localhost:*", *get_settings().mcp_allowed_hosts],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*"],
        ),
    ),
    tokens={name: token.get_secret_value() for name, token in get_settings().mcp_tokens.items()},
    public_paths=frozenset({"/healthz"}),
)
