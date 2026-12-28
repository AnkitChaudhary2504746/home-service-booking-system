"""One booking with its ticket, and the ways to move or cancel it."""

from collections.abc import Callable

import streamlit as st

from customer_site import api, theme
from customer_site.form_fields import forget, sentence
from customer_site.formatting import clock, day_and_time, duration, long_day, money
from customer_site.live import refresh_when_changed
from customer_site.time_picker import choose_time, suggest

# The same words as on the admin page, so that both sides talk about the same thing.
STATUS = {
    "pending": "Pending",
    "confirmed": "Confirmed",
    "assigned": "Confirmed",
    "in_progress": "In progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
}
ENDED = {"completed", "cancelled"}
CHOOSE_NEW_TIME = (
    "We are sorry: we can't come at this time any more. "
    "Please choose a new time that suits you, or cancel the visit."
)
NOBODY_LEFT = (
    "We are sorry: we can't come at this time any more, and we have nobody else for this service "
    "at the moment. You don't need to do anything: we will contact you. "
    "If you don't want to wait, you can cancel the visit."
)


def status_label(booking: api.Booking) -> str:
    if booking.needs_new_time:
        return "New time needed" if booking.can_move else "On hold"
    return STATUS.get(booking.status, booking.status)


def who_comes(booking: api.Booking) -> dict[str, str]:
    """A line for the job ticket, unless nobody comes."""
    if booking.provider_name is None or booking.status == "cancelled":
        return {}
    return {"Provider": booking.provider_name}


def show(reference: str, access: api.BookingAccess, business: api.Business) -> None:
    booking = access.get(reference)
    theme.hero(booking.service.name, f"{long_day(booking.starts_at)}, {clock(booking.starts_at)}")
    with st.container(key="one-visit"):
        ticket, actions = st.columns([1, 1.2], gap="large")
    with ticket, st.container(key="ticket-mine"):
        theme.ticket(
            "Booking ID",
            status_label(booking),
            {
                "Service": booking.service.name,
                "Date and time": f"{long_day(booking.starts_at)}, {clock(booking.starts_at)}",
                "Takes about": duration(booking.ends_at - booking.starts_at),
                **who_comes(booking),
                "Address": booking.address,
                "Problem": booking.issue_description,
            },
            money(booking.price, business.currency),
            reference=booking.reference,
        )
    refresh_when_changed(lambda: access.get(reference), booking)
    with actions:
        if notice := st.session_state.pop("change_notice", None):
            st.success(notice)
        _show_actions(booking, access, business)


def close() -> None:
    """Forget unfinished changes before another booking is shown."""
    forget("change_", "move_")


def _show_actions(booking: api.Booking, access: api.BookingAccess, business: api.Business) -> None:
    if booking.status in ENDED:
        st.markdown(f"This booking is {status_label(booking).lower()}.")
        return
    if not booking.can_change:
        st.info("It is too late to change this visit here. Please contact us.")
        return

    if booking.needs_new_time:
        st.warning(CHOOSE_NEW_TIME if booking.can_move else NOBODY_LEFT)
        # Open the free times for them, but only once: they may prefer to cancel.
        if booking.can_move and not st.session_state.get("change_opened"):
            st.session_state["change_opened"] = True
            st.session_state["change_kind"] = "move"
    if not booking.can_move and st.session_state.get("change_kind") == "move":
        st.session_state["change_kind"] = None  # It was still possible a moment ago.
    if booking.can_move:
        st.subheader(
            "When should we come instead?" if booking.needs_new_time else "Do your plans change?",
            anchor=False,
        )
    notice = business.customer_change_notice_minutes
    if notice and not booking.needs_new_time:
        st.markdown(f"You can move or cancel your visit until {duration(notice)} before it starts.")
    change = st.pills(
        "What do you want to do?",
        ["move", "cancel"] if booking.can_move else ["cancel"],
        format_func={"move": "Move it", "cancel": "Cancel it"}.get,
        key="change_kind",
        on_change=lambda: forget("change_problem"),
        label_visibility="collapsed",
    )
    if change == "move":
        _move(booking, access, business)
    elif change == "cancel":
        _cancel(booking, access)
    problem = st.session_state.get("change_problem")
    if isinstance(problem, str):
        st.error(problem)
    elif isinstance(problem, api.ApiError) and not problem.suggested_times:
        st.error(sentence(problem.message))


def _move(booking: api.Booking, access: api.BookingAccess, business: api.Business) -> None:
    starts_at = choose_time(
        "move",
        business,
        lambda day: access.list_free_times(booking.reference, day),
    )
    st.button(
        f"Move to {day_and_time(starts_at)}" if starts_at else "Choose a new time",
        key="change_move",
        type="primary",
        disabled=starts_at is None,
        on_click=_save,
        args=(
            lambda: access.move(booking.reference, starts_at),
            "Your visit is moved. We sent you an email with the new time.",
        ),
    )
    problem = st.session_state.get("change_problem")
    if isinstance(problem, api.ApiError) and problem.suggested_times:
        st.error("Somebody just took this time. These are free:")
        suggest(
            "move",
            business.timezone,
            problem.suggested_times,
            problem_key="change_problem",
        )


def _cancel(booking: api.Booking, access: api.BookingAccess) -> None:
    st.text_area("Why do you cancel? (optional)", key="change_reason", max_chars=400)
    st.markdown("Your time becomes free for others. This cannot be undone.")
    # The reason is read on the click, because the page may have been drawn before it was typed.
    st.button(
        "Cancel my visit",
        key="change_cancel",
        type="primary",
        on_click=_save,
        args=(
            lambda: access.cancel(booking.reference, st.session_state.get("change_reason") or ""),
            "Your visit is cancelled. We sent you an email to confirm it.",
        ),
    )


def _save(change: Callable[[], api.Booking], success: str) -> None:
    forget("change_problem")
    try:
        change()
    except api.ApiError as exc:
        st.session_state["change_problem"] = exc
        if exc.suggested_times:
            st.session_state.pop("move_starts_at", None)  # Somebody else has it.
    except api.Unavailable:
        st.session_state["change_problem"] = (
            "We did not get an answer. Check the date on your ticket before you try again."
        )
    else:
        forget("change_reason", "move_")
        # Set, not removed: only a new value also clears the choice in the browser.
        st.session_state["change_kind"] = None
        st.session_state["change_opened"] = False
        st.session_state["change_notice"] = success
