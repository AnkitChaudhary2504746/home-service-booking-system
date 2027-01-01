"""When providers work and when they are busy. Plain Python: no database and no HTTP."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from app.modules.availability.models import Weekday, WorkingHours
from app.modules.availability.slots import TimeRange, to_moment


class BusyTime(Protocol):
    """A booking or time off."""

    provider_id: int
    starts_at: datetime
    ends_at: datetime


class Calendar:
    """Knows several providers on many days. It gets everything at once, so looking at many days
    needs no more database queries than looking at one."""

    def __init__(
        self, timezone: ZoneInfo, hours: Iterable[WorkingHours], busy: Iterable[BusyTime] = ()
    ) -> None:
        self._timezone = timezone
        self._hours: dict[tuple[int, Weekday], list[WorkingHours]] = defaultdict(list)
        for item in hours:
            self._hours[item.provider_id, item.weekday].append(item)
        self._busy: dict[int, list[TimeRange]] = defaultdict(list)
        for item in busy:
            self._busy[item.provider_id].append(TimeRange(item.starts_at, item.ends_at))

    def working(self, provider_id: int, day: date) -> list[TimeRange]:
        """The working periods on one local day."""
        return [
            TimeRange(
                to_moment(day, hours.start_time, self._timezone),
                to_moment(day, hours.end_time, self._timezone),
            )
            for hours in self._hours.get((provider_id, Weekday.of(day)), ())
        ]

    def busy(self, provider_id: int, day: date) -> list[TimeRange]:
        """Everything that touches this local day."""
        whole_day = limits_of_days(day, day, self._timezone)
        return [item for item in self._busy.get(provider_id, ()) if item.overlaps(whole_day)]


def limits_of_days(first: date, last: date, timezone: ZoneInfo) -> TimeRange:
    """From midnight to midnight. Both days are included."""
    return TimeRange(
        to_moment(first, time.min, timezone),
        to_moment(last + timedelta(days=1), time.min, timezone),
    )
