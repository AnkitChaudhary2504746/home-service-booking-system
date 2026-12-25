"""The free-slot calculation. Plain Python: no database and no HTTP, so it is easy to test."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True, slots=True)
class TimeRange:
    """From `start` up to, but not including, `end`."""

    start: datetime
    end: datetime

    def overlaps(self, other: "TimeRange") -> bool:
        return self.start < other.end and other.start < self.end


def to_moment(day: date, clock: time, timezone: ZoneInfo) -> datetime:
    """Turn a local date and time into an exact moment.

    The result is in UTC because adding minutes there is always correct, even on a day
    when the local clocks change.
    """
    return datetime.combine(day, clock, tzinfo=timezone).astimezone(UTC)


def to_utc(value: datetime, timezone: ZoneInfo) -> datetime:
    """Read a time without a zone as local business time, then convert it to UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone)
    return value.astimezone(UTC)


def is_free(
    slot: TimeRange, working_periods: Iterable[TimeRange], busy: Iterable[TimeRange]
) -> bool:
    """Does the slot fit inside one working period without touching anything busy?"""
    fits = any(p.start <= slot.start and slot.end <= p.end for p in working_periods)
    return fits and not any(slot.overlaps(other) for other in busy)


def find_free_slots(
    *,
    working_periods: Iterable[TimeRange],
    busy: Iterable[TimeRange],
    duration: timedelta,
    interval: timedelta,
    not_before: datetime,
) -> list[TimeRange]:
    """Return every slot that fits inside a working period and touches nothing busy.

    Example: working 09:00-12:00, duration 60 minutes, interval 30 minutes, busy 10:00-10:30
    gives 09:00, 10:30 and 11:00.
    """
    busy = list(busy)
    free = []
    for period in working_periods:
        start = period.start
        while start + duration <= period.end:
            slot = TimeRange(start, start + duration)
            if start >= not_before and is_free(slot, [period], busy):
                free.append(slot)
            start += interval
    return free
