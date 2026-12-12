"""환경 변수로 받는 설정. OpenTelemetry 설정은 SDK가 OTEL_* 변수를 직접 읽는다."""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    payment_url: str
    db_pool_min: int = 5
    db_pool_max: int = 20
    db_pool_timeout_seconds: float = 3.0
    payment_timeout_seconds: float = 10.0
    payment_slow_seconds: float = 1.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
