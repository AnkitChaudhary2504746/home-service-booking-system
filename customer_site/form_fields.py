"""Form fields about a person, and the messages under them when something is wrong."""

import streamlit as st

from customer_site import api

# The backend decides what is valid; these are its answers in the customer's words.
HINTS = {
    "name": "Please enter your full name.",
    "mobile_number": "Please enter a phone number with 7 to 15 digits.",
    "email": "Please enter a valid email address, such as you@example.com.",
    "address": "Please enter the full address.",
    "issue_description": "Please tell us in a few words what is wrong.",
}

OPTIONS = {
    "name": {"label": "Full name", "autocomplete": "name"},
    "mobile_number": {
        "label": "Mobile number",
        "type": "phone",
        "autocomplete": "tel",
        "placeholder": "Your number",
    },
    "email": {
        "label": "Email",
        "type": "email",
        "autocomplete": "email",
        "placeholder": "you@example.com",
    },
    "address": {
        "label": "Address",
        "autocomplete": "street-address",
        "placeholder": "House, street, area, city",
    },
}


def text_field(form: str, name: str, problem: object = None, **changes: str) -> None:
    """One field. Its text is kept in `st.session_state` as "{form}_{name}"."""
    # The backend checks the input. A check in the browser would hold a wrong value back.
    st.text_input(
        key=f"{form}_{name}", validate="", persist_state="session", **{**OPTIONS[name], **changes}
    )
    show_field_error(name, problem)


def show_field_error(name: str, problem: object) -> None:
    if isinstance(problem, api.ApiError) and name in problem.fields:
        too_long = problem.fields[name] == "string_too_long"
        message = "This is too long. Please shorten it." if too_long else HINTS[name]
        st.html(f'<div class="field-error">{message}</div>')


def read(form: str, *names: str) -> dict[str, str]:
    return {name: (st.session_state.get(f"{form}_{name}") or "").strip() for name in names}


def sentence(message: str) -> str:
    """The backend's messages have no full stop."""
    return f"{message}.".replace("..", ".")


def forget(*prefixes: str) -> None:
    """Remove everything from `st.session_state` whose name starts like this."""
    for key in [key for key in st.session_state if str(key).startswith(prefixes)]:
        del st.session_state[key]
