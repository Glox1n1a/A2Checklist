"""Aware calendar schedules, independent of Qt and the PC's display timezone."""
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo


BRASILIA = "America/Sao_Paulo"


def as_utc(instant: datetime) -> datetime:
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("An instant must include timezone information.")
    return instant.astimezone(UTC)


def stamp(instant: datetime) -> str:
    return as_utc(instant).isoformat(timespec="microseconds")


def parse_stamp(value: str) -> datetime:
    return as_utc(datetime.fromisoformat(value))


@dataclass(frozen=True)
class Schedule:
    hours: tuple[int, ...]
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    timezone: str = BRASILIA

    def __post_init__(self):
        if not self.hours or tuple(sorted(set(self.hours))) != self.hours or any(not 0 <= hour <= 23 for hour in self.hours):
            raise ValueError("Schedule hours must be unique, ordered and between 0 and 23.")
        if not self.weekdays or any(not 0 <= day <= 6 for day in self.weekdays):
            raise ValueError("A schedule needs at least one valid weekday.")

    def next_after(self, instant: datetime) -> datetime:
        """Strictly after the anchor, so a manual edit never receives earlier credits."""
        instant = as_utc(instant)
        zone = ZoneInfo(self.timezone)
        local_date = instant.astimezone(zone).date()
        for offset in range(8):
            date = local_date + timedelta(days=offset)
            if date.weekday() not in self.weekdays:
                continue
            for hour in self.hours:
                candidate = datetime.combine(date, time(hour), zone).astimezone(UTC)
                if candidate > instant:
                    return candidate
        raise RuntimeError("No next event in a complete calendar week.")

    def last_at_or_before(self, instant: datetime) -> datetime:
        instant = as_utc(instant)
        zone = ZoneInfo(self.timezone)
        local_date = instant.astimezone(zone).date()
        for offset in range(8):
            date = local_date - timedelta(days=offset)
            if date.weekday() not in self.weekdays:
                continue
            for hour in reversed(self.hours):
                candidate = datetime.combine(date, time(hour), zone).astimezone(UTC)
                if candidate <= instant:
                    return candidate
        raise RuntimeError("No previous event in a complete calendar week.")

    def next_occurrences(self, instant, count):
        result = []
        for _ in range(count):
            instant = self.next_after(instant)
            result.append(instant)
        return result


class RuleMode(StrEnum):
    CREDIT = "credit"
    RESET = "reset"


@dataclass(frozen=True)
class TemporalRule:
    schedule: Schedule
    mode: RuleMode
    credit: int = 0
    cap: int = 0
    pause_at_cap: bool = False
