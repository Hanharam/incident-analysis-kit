"""관측 저장소 공통 조회. GET만 사용한다."""

from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from app.config import get_settings


def unavailable(store: str) -> ToolError:
    return ToolError(
        f"{store} 조회에 실패했습니다. 데이터가 0건이라는 뜻이 아니라 확인하지 못했다는 뜻입니다. "
        "잠시 후 다시 시도하고, 계속 실패하면 보고서에 '확인하지 못함'으로 적으세요."
    )


def get_json(store: str, url: str, params: dict[str, Any] | None = None, missing_ok: bool = False) -> Any:
    """missing_ok이면 404일 때 None을 돌려준다."""
    try:
        response = httpx.get(url, params=params, timeout=get_settings().store_timeout_seconds)
        if missing_ok and response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise unavailable(store) from exc
