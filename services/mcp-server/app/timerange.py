"""조회 기간."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from mcp.server.mcpserver.exceptions import ToolError

from app.config import get_settings


def zone() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def now() -> datetime:
    return datetime.now(zone())


def iso(value: datetime) -> str:
    return value.astimezone(zone()).isoformat(timespec="seconds")


def iso_from_ns(value: int | str) -> str:
    return datetime.fromtimestamp(int(value) / 1e9, zone()).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class TimeRange:
    start: datetime
    end: datetime

    @classmethod
    def parse(cls, start: datetime | None, end: datetime | None, default: timedelta, limit: timedelta) -> "TimeRange":
        """시간대가 없는 값은 설정한 시간대로 본다."""
        current = now()
        end = min(_localize(end) or current, current)
        start = _localize(start) or end - default
        if start >= end:
            raise ToolError(f"start는 end보다 앞서야 합니다. 현재 시각은 {iso(current)}입니다.")
        if end - start > limit:
            raise ToolError(f"조회 기간은 최대 {limit / timedelta(hours=1):g}시간입니다.")
        return cls(start, end)

    @property
    def seconds(self) -> int:
        return max(1, round((self.end - self.start).total_seconds()))

    def as_dict(self) -> dict[str, str]:
        return {"start": iso(self.start), "end": iso(self.end)}


def _localize(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=zone()) if value.tzinfo is None else value.astimezone(zone())
