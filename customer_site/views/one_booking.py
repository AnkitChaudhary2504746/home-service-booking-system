"""Open one booking with its Booking ID and an emailed code, without logging in."""

import re

import streamlit as st

from customer_site import api, booking_details, checks, code_form, theme
from customer_site.form_fields import email_field, forget, read

REFERENCE = re.compile(r"BK-\d{4}-\d{5,10}")


def show(business: api.Business) -> None:
    if access := st.session_state.get("one_access"):
        _show_booking(st.session_state["one_opened"], access, business)
    elif sent := st.session_state.get("one_code_sent"):
        _ask_code(*sent)
    else:
        _ask_booking()


def _ask_booking() -> None:
    theme.hero(
        "Open one booking.",
        "We send a code to the email address you booked with, so only you can open it.",
    )
    with st.container(width=480):
        with st.form("one_find"):
            st.text_input("Booking ID", key="one_reference", placeholder="BK-2026-00125")
            email_field("one")
            st.form_submit_button(
                "Email me a code", type="primary", on_click=_send_code, width="stretch"
            )
        if problem := st.session_state.get("one_problem"):
            st.error(problem)


def _send_code() -> None:
    forget("one_problem")
    if not (details := st.session_state.get("one_code_sent")):
        details = tuple(read("one", "reference", "email").values())
        details = (details[0].upper(), details[1])
        if not REFERENCE.fullmatch(details[0]):
            st.session_state["one_problem"] = (
                "A Booking ID looks like BK-2026-00125. You find it in your confirmation email."
            )
            return
        if not checks.is_email(details[1]):
            st.session_state["one_problem"] = checks.WRONG_EMAIL
            return
    try:
        api.request_booking_code(*details)
    except api.ApiError as exc:
        st.session_state["one_problem"] = checks.WRONG_EMAIL if exc.fields else exc.message
    except api.Unavailable:
        st.session_state["one_problem"] = "We could not send a code. Please try again soon."
    else:
        st.session_state["one_code_sent"] = details


def _ask_code(reference: str, email: str) -> None:
    theme.hero(
        "Check your email.",
        f"If {reference} was booked with {email}, a code with 6 digits is on its way. "
        "It works for 10 minutes.",
    )
    code_form.show(
        "one",
        button="Open my booking",
        on_submit=_open_booking,
        on_resend=_send_code,
        on_restart=_close,
    )


def _open_booking() -> None:
    forget("one_problem")
    if not (code := code_form.read("one")):
        return
    reference, email = st.session_state["one_code_sent"]
    try:
        access = api.open_booking(reference, email, code)
    except api.ApiError as exc:
        st.session_state["one_problem"] = code_form.explain(exc)
    except api.Unavailable:
        st.session_state["one_problem"] = "We could not check the code. Please try again soon."
    else:
        _close()
        st.session_state["one_opened"] = reference
        st.session_state["one_access"] = access


def _show_booking(reference: str, access: api.BookingAccess, business: api.Business) -> None:
    try:
        booking_details.show(reference, access, business)
    except api.ApiError:
        _close()
        st.session_state["one_problem"] = "Your access has ended. Please ask for a new code."
        st.rerun()
    st.button("Close this page", key="one_close", icon=":material/lock:", on_click=_close)


def _close() -> None:
    forget("one_")
    booking_details.close()
