"""The slot calculation on its own, without a database."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.modules.availability.slots import TimeRange, find_free_slots, to_moment


def at(clock: str) -> datetime:
    return datetime.combine(date(2027, 1, 4), time.fromisoformat(clock), tzinfo=UTC)


def free(periods, busy=(), duration=60, interval=30, not_before="00:00"):
    slots = find_free_slots(
        working_periods=[TimeRange(at(a), at(b)) for a, b in periods],
        busy=[TimeRange(at(a), at(b)) for a, b in busy],
        duration=timedelta(minutes=duration),
        interval=timedelta(minutes=interval),
        not_before=at(not_before),
    )
    assert all(slot.end - slot.start == timedelta(minutes=duration) for slot in slots)
    return [f"{slot.start:%H:%M}" for slot in slots]


def test_last_slot_must_finish_inside_working_hours():
    assert free([("09:00", "11:00")]) == ["09:00", "09:30", "10:00"]


def test_slot_never_runs_through_a_break():
    assert free([("09:00", "10:00"), ("11:00", "12:00")]) == ["09:00", "11:00"]


def test_period_shorter_than_the_service_has_no_slots():
    assert free([("09:00", "09:59")]) == []


def test_busy_time_blocks_only_slots_that_overlap_it():
    assert free([("09:00", "12:00")], busy=[("10:00", "10:30")]) == ["09:00", "10:30", "11:00"]


def test_busy_time_inside_a_long_slot_blocks_it():
    assert free([("09:00", "11:00")], busy=[("09:45", "10:00")], duration=120) == []


def test_slots_that_already_started_are_left_out():
    assert free([("09:00", "11:00")], not_before="09:30") == ["09:30", "10:00"]


def test_working_day_is_shorter_when_the_clocks_go_forward():
    # In London on 28 March 2027, 01:00 becomes 02:00, so 00:00-04:00 lasts three hours.
    london, day = ZoneInfo("Europe/London"), date(2027, 3, 28)
    period = TimeRange(to_moment(day, time(0), london), to_moment(day, time(4), london))

    slots = find_free_slots(
        working_periods=[period],
        busy=[],
        duration=timedelta(hours=1),
        interval=timedelta(hours=1),
        not_before=period.start,
    )

    assert [f"{s.start.astimezone(london):%H:%M}" for s in slots] == ["00:00", "02:00", "03:00"]
