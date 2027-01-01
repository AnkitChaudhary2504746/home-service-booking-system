"""Lists to choose a day and a time from. Used for a new visit and for moving one."""

from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from assistant.backend import Business
from assistant.replies import MAX_ROWS, Choice, Reply
from customer_site.formatting import clock, day_and_time, long_day, short_day
from customer_site.wording import PARTS_OF_DAY

ONE_DAY = timedelta(days=1)
WHICH_DAY = "On which day should we come?"


class NothingFree(Exception):
    """There is no free time up to the last day that can be booked."""


class TimePicker:
    def __init__(
        self,
        business: Business,
        load_days: Callable[[date, int], list[tuple[date, int]]],
        load_times: Callable[[date], list[datetime]],
        action: str,
    ) -> None:
        """`load_days` returns so many days from a first one on, each with its number of free times.
        `load_times` returns the free times of one day. `action` begins every action of the lists.
        """
        self._business = business
        self._load_days = load_days
        self._load_times = load_times
        self._action = action

    def pick(self, steps: list[str], intro: str = "") -> Reply | datetime:
        """The list for the next step, or the free time that the customer has chosen."""
        match steps:
            case []:
                return self._show_days(self._business.today, intro)
            case ["days", first]:
                return self._show_days(date.fromisoformat(first), intro)
            case ["day", day]:
                return self._show_times(date.fromisoformat(day), 0, intro)
            case ["day", day, start]:
                return self._show_times(date.fromisoformat(day), int(start), intro)
            case ["time", moment]:
                return self._take(datetime.fromisoformat(moment), intro)
        raise ValueError("no such step")

    def _show_days(self, first: date, intro: str) -> Reply:
        """Only days with free times. One more than fits is enough to know that there are more."""
        free = self._load_days(max(first, self._business.today), MAX_ROWS + 1)
        if not free:
            raise NothingFree
        shown, next_one = _page(free)
        choices = [
            Choice(
                f"{self._action}|day|{day}",
                self._name(day),
                f"{count} free time{'s' * (count != 1)}",
            )
            for day, count in shown
        ]
        if next_one:
            choices.append(Choice(f"{self._action}|days|{next_one[0]}", "Later days"))
        return Reply(
            WHICH_DAY,
            tuple(choices),
            menu="Choose a day",
            repeat=WHICH_DAY,
            note="(The next free days were shown in a list to choose from.)",
        ).after(intro)

    def _show_times(self, day: date, start: int, intro: str) -> Reply:
        times = self._load_times(day)
        if not times:
            nothing = f"There are no free times on {long_day(day)}."
            return self._show_days(self._business.today, _join(intro, nothing))
        shown, next_one = _page(times[start:] or times)
        choices = [
            Choice(
                f"{self._action}|time|{time.isoformat()}", plain_clock(time), section=_part(time)
            )
            for time in shown
        ]
        if next_one:
            action = f"{self._action}|day|{day}|{times.index(next_one)}"
            choices.append(Choice(action, "Later times", section="More"))
        question = f"At what time on {long_day(day)}?"
        return Reply(
            question,
            tuple(choices),
            menu="Choose a time",
            repeat=question,
            note=f"(The free times on {long_day(day)} were shown in a list to choose from.)",
        ).after(intro)

    def _take(self, moment: datetime, intro: str) -> Reply | datetime:
        """Lists stay in the chat for ever, so the time may be long gone."""
        timezone = ZoneInfo(self._business.timezone)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone)
        moment = moment.astimezone(timezone)
        times = self._load_times(moment.date())
        if moment in times:
            return moment
        # If nothing at all is free on this day, the list says so itself.
        taken = f"{plain_clock(moment)} is not free." if times else ""
        return self._show_times(moment.date(), 0, _join(intro, taken))

    def _name(self, day: date) -> str:
        names = {
            self._business.today: "Today, ",
            self._business.today + ONE_DAY: "Tomorrow, ",
        }
        return f"{names.get(day, '')}{short_day(day)}"


def suggest(times: Iterable[datetime], action: str) -> Reply:
    """The times that the backend offers when somebody else was faster."""
    choices = [Choice(f"{action}|time|{time.isoformat()}", day_and_time(time)) for time in times]
    return Reply(
        "Somebody just took this time. These are free:",
        (*choices[: MAX_ROWS - 1], Choice(action, "Another day")),
        menu="Choose a time",
        repeat="Which of the free times suits you?",
        note="(The chosen time was taken. Other free times were shown in a list.)",
    )


def plain_clock(moment: datetime) -> str:
    """ "10:00 AM" with a normal space, as people and the AI type it."""
    return clock(moment).replace("\N{NO-BREAK SPACE}", " ")


def day_and_clock(moment: datetime) -> str:
    """ "Monday, 4 January 2027 at 10:00 AM" """
    return f"{long_day(moment)} {moment.year} at {plain_clock(moment)}"


def _page[ItemT](items: list[ItemT]) -> tuple[list[ItemT], ItemT | None]:
    """As many as fit into one list, and the first one that does not."""
    if len(items) <= MAX_ROWS:
        return items, None
    return items[: MAX_ROWS - 1], items[MAX_ROWS - 1]


def _part(moment: datetime) -> str:
    return next(part for part, end in PARTS_OF_DAY.items() if moment.hour < end)


def _join(*texts: str) -> str:
    return "\n\n".join(text for text in texts if text)
