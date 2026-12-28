"""Choose a day and a free time. Used for a new booking and for moving one.

What the customer does is kept in `st.session_state`: "{name}_week" and "{name}_day" are what they
look at, and "{name}_starts_at" is the time they chose. `name` keeps two pickers apart.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import cache
from zoneinfo import ZoneInfo

import streamlit as st

from customer_site import api
from customer_site.formatting import clock, day_and_time, long_day, short_day

WEEK = timedelta(days=7)
# Until which hour each part of the day lasts.
PARTS_OF_DAY = {"Morning": 12, "Afternoon": 17, "Evening": 24}

type FreeTimes = Callable[[date], list[datetime]]


def chosen_time(name: str, load: FreeTimes) -> datetime | None:
    """The time the customer chose, if it is still free."""
    chosen = st.session_state.get(f"{name}_starts_at")
    if chosen and chosen not in load(chosen.date()):
        del st.session_state[f"{name}_starts_at"]
        st.session_state[f"{name}_taken"] = True
        return None
    return chosen


def choose_time(
    name: str,
    business: api.Business,
    load: FreeTimes,
    on_choose: Callable[[], None] | None = None,
) -> datetime | None:
    """`load` returns the free times of a day. `on_choose` runs when the customer clicks one."""
    load = cache(load)
    chosen = chosen_time(name, load)
    if st.session_state.pop(f"{name}_taken", False):
        st.warning("The time you chose was just taken. Please choose another one.")

    today = datetime.now(ZoneInfo(business.timezone)).date()
    last_day = today + timedelta(days=business.booking_days_ahead)
    last_week = business.booking_days_ahead // WEEK.days
    # An admin can shorten the period while the page is open.
    week = min(st.session_state.get(f"{name}_week", 0), last_week)
    first_day = today + WEEK * week
    days = [day for n in range(WEEK.days) if (day := first_day + timedelta(days=n)) <= last_day]
    free = [day for day in days if load(day)]
    shown = st.session_state.get(f"{name}_day")
    if shown not in free:
        shown = free[0] if free else None

    _week_buttons(name, week, last_week, f"{short_day(days[0])} to {short_day(days[-1])}")
    with st.container(key=f"days-{name}"):
        for day in days:
            # The number is bold, so that the styles can write it larger, below the weekday.
            st.button(
                f"{'Today' if day == today else f'{day:%a}'} **{day.day}** {day:%b}",
                key=f"{name}_tile_{day}",
                type="primary" if day == shown else "secondary",
                disabled=day not in free,
                width="stretch",
                on_click=_show_day,
                args=(name, day),
            )
    if shown is None:
        if week < last_week:
            st.info("No free times on these days. Try later days.")
        else:
            st.info(f"No free times on these days. You can book until {long_day(last_day)}.")
        return chosen

    st.html(f'<p class="times-of">Free times on <strong>{long_day(shown)}</strong></p>')
    start = 0
    for part, end in PARTS_OF_DAY.items():
        times = [time for time in load(shown) if start <= time.hour < end]
        start = end
        if not times:
            continue
        st.html(f'<h4 class="part-of-day">{part}</h4>')
        with st.container(key=f"times-{name}-{part}"):
            for time in times:
                st.button(
                    clock(time),
                    key=f"{name}_time_{time.isoformat()}",
                    type="primary" if time == chosen else "secondary",
                    width="stretch",
                    on_click=_choose,
                    args=(name, time, on_choose),
                )
    return chosen


def suggest(
    name: str,
    timezone: str,
    times: list[datetime],
    *,
    problem_key: str,
    on_choose: Callable[[], None] | None = None,
) -> None:
    """Buttons for the times that the backend offers when the chosen one is taken.

    A click also removes the message about it, which is kept under `problem_key`.
    """

    def choose(moment: datetime) -> None:
        today = datetime.now(ZoneInfo(timezone)).date()
        st.session_state[f"{name}_week"] = (moment.date() - today).days // WEEK.days
        st.session_state.pop(problem_key, None)
        _choose(name, moment, on_choose)

    with st.container(horizontal=True):
        for moment in times:
            st.button(
                day_and_time(moment),
                key=f"{name}_suggestion_{moment.isoformat()}",
                on_click=choose,
                args=(moment,),
            )


def _choose(name: str, moment: datetime, on_choose: Callable[[], None] | None) -> None:
    st.session_state[f"{name}_day"] = moment.date()
    st.session_state[f"{name}_starts_at"] = moment
    if on_choose:
        on_choose()


def _show_day(name: str, day: date) -> None:
    st.session_state[f"{name}_day"] = day


def _week_buttons(name: str, week: int, last_week: int, days: str) -> None:
    with st.container(
        key=f"week-{name}",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        st.button(
            "Earlier",
            key=f"{name}_earlier",
            icon=":material/chevron_left:",
            disabled=week == 0,
            on_click=_go_to_week,
            args=(name, week - 1),
        )
        st.html(f'<div class="week">{days}</div>', width="content")
        st.button(
            "Later",
            key=f"{name}_later",
            icon=":material/chevron_right:",
            icon_position="right",
            disabled=week == last_week,
            on_click=_go_to_week,
            args=(name, week + 1),
        )


def _go_to_week(name: str, week: int) -> None:
    st.session_state[f"{name}_week"] = week
