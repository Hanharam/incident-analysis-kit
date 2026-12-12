"""환경 변수 설정과 services.yml."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode

CATALOG_PATH = Path(__file__).resolve().parent.parent / "services.yml"


class Settings(BaseSettings):
    # "이름:토큰"을 쉼표로 잇는다. 사용자별로 발급하고 한 명만 폐기할 수 있다.
    mcp_tokens: Annotated[dict[str, SecretStr], NoDecode]
    database_url: SecretStr
    # localhost 외에 요청을 받을 "주소:포트". 쉼표로 잇는다
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = []
    loki_url: str = "http://otel-lgtm:3100"
    prometheus_url: str = "http://otel-lgtm:9090"
    tempo_url: str = "http://otel-lgtm:3200"
    # 비어 있으면 search_runbook만 오류를 돌려주고 나머지 도구는 동작한다
    kb_id: str = ""
    kb_region: str = "us-east-1"
    timezone: str = "Asia/Seoul"
    store_timeout_seconds: float = 10.0

    @field_validator("mcp_tokens", mode="before")
    @classmethod
    def _parse_tokens(cls, value: str) -> dict[str, str]:
        tokens = {}
        for entry in filter(None, (part.strip() for part in value.split(","))):
            name, _, token = entry.partition(":")
            if not name or len(token) < 16:
                raise ValueError("MCP_TOKENS는 '이름:토큰' 형식이고 토큰은 16자 이상이어야 합니다")
            if name in tokens:
                raise ValueError(f"MCP_TOKENS에 같은 이름이 있습니다: {name}")
            tokens[name] = token
        if not tokens:
            raise ValueError("MCP_TOKENS가 비어 있습니다")
        return tokens

    @field_validator("mcp_allowed_hosts", mode="before")
    @classmethod
    def _parse_hosts(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [host for part in value.split(",") if (host := part.strip())]
        return value


class Metric(BaseModel):
    description: str
    unit: str
    normal: str
    query: str


class Service(BaseModel):
    description: str
    metrics: dict[str, Metric]


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_catalog() -> dict[str, Service]:
    raw = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
    return {name: Service.model_validate(value) for name, value in raw.items()}
