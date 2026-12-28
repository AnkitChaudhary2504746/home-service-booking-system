"""The second step of both ways in: type the code from the email."""

import re
from collections.abc import Callable

import streamlit as st

from customer_site import api, checks


def show(
    name: str,
    *,
    button: str,
    on_submit: Callable[[], None],
    on_resend: Callable[[], None],
    on_restart: Callable[[], None],
) -> None:
    """`name` keeps the two forms apart in `st.session_state`."""
    with st.container(width=480):
        with st.form(f"{name}_code_form"):
            st.text_input("Code", key=f"{name}_code", autocomplete="one-time-code", max_chars=10)
            st.form_submit_button(button, type="primary", on_click=on_submit, width="stretch")
        if problem := st.session_state.get(f"{name}_problem"):
            st.error(problem)
        st.markdown("Nothing after a minute? Check your spam folder, or ask for a new code.")
        with st.container(horizontal=True):
            st.button("Send a new code", key=f"{name}_resend", on_click=on_resend)
            st.button("Use another email", key=f"{name}_restart", on_click=on_restart)


def read(name: str) -> str | None:
    """The code, or None after saying what is wrong with it. That costs none of the attempts."""
    code = re.sub(r"\s", "", st.session_state.get(f"{name}_code") or "")
    if re.fullmatch(rf"[0-9]{{{checks.CODE_DIGITS}}}", code):
        return code
    st.session_state[f"{name}_problem"] = checks.WRONG_CODE
    return None


def explain(refusal: api.ApiError) -> str:
    """Why the code was not accepted. After too many attempts, even the right one is refused."""
    too_many = refusal.status == 429
    return refusal.message if too_many else "This code is wrong or has expired."
