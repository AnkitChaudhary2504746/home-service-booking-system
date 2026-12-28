"""Log in or register: both are the same two steps, an email address and the code sent to it."""

import streamlit as st

from customer_site import api, checks, code_form, session, theme
from customer_site.form_fields import email_field, forget, read
from customer_site.pages import Pages


def show(pages: Pages) -> None:
    if email := st.session_state.get("login_code_sent"):
        theme.hero(
            "Check your email.",
            f"We sent a code with 6 digits to {email}. It works for 10 minutes.",
        )
        steps()
        return

    theme.hero(
        "Log in or register.",
        "See all your bookings in one place. No password: we send a code to your email address.",
    )
    steps()
    st.page_link(
        pages.one_booking,
        label="Open one booking with its Booking ID instead",
        icon=":material/confirmation_number:",
    )


def steps() -> None:
    """The two steps without a headline, so that the booking form can contain them too."""
    if st.session_state.get("login_code_sent"):
        code_form.show(
            "login",
            button="Log in",
            on_submit=_log_in,
            on_resend=_send_code,
            on_restart=lambda: forget("login_"),
        )
        return
    if st.session_state.pop("login_ended", False):
        st.info("Your login has ended. Please log in again.")
    with st.container(width=480):
        with st.form("login_email_form"):
            email_field("login")
            st.form_submit_button(
                "Email me a code", type="primary", on_click=_send_code, width="stretch"
            )
        if problem := st.session_state.get("login_problem"):
            st.error(problem)
        st.markdown("New here? The same step creates your account.")


def _send_code() -> None:
    forget("login_problem")
    email = st.session_state.get("login_code_sent") or read("login", "email")["email"].lower()
    if not checks.is_email(email):
        st.session_state["login_problem"] = checks.WRONG_EMAIL
        return
    try:
        api.request_login_code(email)
    except api.ApiError as exc:
        st.session_state["login_problem"] = checks.WRONG_EMAIL if exc.fields else exc.message
    except api.Unavailable:
        st.session_state["login_problem"] = "We could not send a code. Please try again soon."
    else:
        st.session_state["login_code_sent"] = email


def _log_in() -> None:
    forget("login_problem")
    if not (code := code_form.read("login")):
        return
    try:
        session.start(api.log_in(st.session_state["login_code_sent"], code))
    except api.ApiError as exc:
        st.session_state["login_problem"] = code_form.explain(exc)
    except api.Unavailable:
        st.session_state["login_problem"] = "We could not check the code. Please try again soon."
    else:
        forget("login_")
