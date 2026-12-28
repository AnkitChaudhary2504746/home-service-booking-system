"""Choose a day and a free time. Used for a new booking and for moving one."""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st

from customer_site import api
from customer_site.formatting import clock, day_and_time, long_day, short_day

WEEK = timedelta(days=7)


def choose_time(
    name: str,
    service_id: int,
    business: api.Business,
    load: Callable[[date], list[datetime]],
) -> datetime | None:
    """`name` keeps the choices of two pickers apart. `load` returns the free times of a day."""
    today = _today(business.timezone)
    last_day = today + timedelta(days=business.booking_days_ahead)
    last_week = business.booking_days_ahead // WEEK.days
    # An admin can shorten the period while the page is open.
    week = min(st.session_state.get(f"{name}_week", 0), last_week)
    first_day = today + WEEK * week
    end = min(first_day + WEEK - timedelta(days=1), last_day)
    _week_buttons(name, week, last_week, f"{short_day(first_day)} to {short_day(end)}")

    free = {}
    for number in range((end - first_day).days + 1):
        day = first_day + timedelta(days=number)
        if times := load(day):
            free[day] = times
    if not free:
        if week < last_week:
            st.info("No free times on these days. Try later days.")
        else:
            st.info(f"No free times on these days. You can book until {long_day(last_day)}.")
        return None

    day = st.pills(
        "Day",
        list(free),
        default=next(iter(free)),
        required=True,
        format_func=short_day,
        key=_day_key(name, service_id, first_day),
        persist_state="session",
        wrap=True,
    )
    if day not in free:  # its last free time was taken a moment ago
        day = next(iter(free))
    return st.pills(
        f"Free times on {long_day(day)}",
        free[day],
        format_func=clock,
        key=_time_key(name, service_id, day),
        persist_state="session",
        wrap=True,
    )


def suggest(
    name: str, service_id: int, timezone: str, times: list[datetime], *, problem_key: str
) -> None:
    """Buttons for the times that the backend offers when the chosen one is taken.

    A click also removes the message about it, which is kept under `problem_key`.
    """
    with st.container(horizontal=True):
        for moment in times:
            st.button(
                day_and_time(moment),
                key=f"{name}_suggestion_{moment.isoformat()}",
                on_click=_select,
                args=(name, service_id, timezone, moment, problem_key),
            )


def _select(name: str, service_id: int, timezone: str, moment: datetime, problem_key: str) -> None:
    today = _today(timezone)
    week = (moment.date() - today).days // WEEK.days
    st.session_state[f"{name}_week"] = week
    st.session_state[_day_key(name, service_id, today + WEEK * week)] = moment.date()
    st.session_state[_time_key(name, service_id, moment.date())] = moment
    st.session_state.pop(problem_key, None)


def _week_buttons(name: str, week: int, last_week: int, days: str) -> None:
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button(
            "Earlier",
            key=f"{name}_earlier",
            icon=":material/chevron_left:",
            disabled=week == 0,
            on_click=_go_to_week,
            args=(name, week - 1),
        )
        st.button(
            "Later",
            key=f"{name}_later",
            icon=":material/chevron_right:",
            icon_position="right",
            disabled=week == last_week,
            on_click=_go_to_week,
            args=(name, week + 1),
        )
        st.markdown(days)


def _go_to_week(name: str, week: int) -> None:
    st.session_state[f"{name}_week"] = week


def _today(timezone: str) -> date:
    return datetime.now(ZoneInfo(timezone)).date()


def _day_key(name: str, service_id: int, first_day: date) -> str:
    return f"{name}_day_{service_id}_{first_day}"


def _time_key(name: str, service_id: int, day: date) -> str:
    return f"{name}_time_{service_id}_{day}"
