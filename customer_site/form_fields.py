"""Form fields about a person, and the messages under them when something is wrong."""

from html import escape

import streamlit as st

from customer_site import api, checks

PERSON = ("name", "mobile_number", "address")
OPTIONS = {
    "name": {"label": "Full name", "autocomplete": "name"},
    "mobile_number": {
        "label": "Mobile number",
        "type": "phone",
        "icon": "",  # The styles show the country code there.
        "autocomplete": "tel",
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


def email_field(form: str) -> None:
    """Inside an `st.form`, which is only checked when it is sent."""
    # Not checked by Streamlit in the browser: it would keep a wrong value back without a word.
    st.text_input(key=f"{form}_email", validate="", persist_state="session", **OPTIONS["email"])


def text_field(form: str, name: str, business: api.Business) -> None:
    """One field, which says what is wrong as soon as the customer leaves it.

    Its text is kept in `st.session_state` as "{form}_{name}".
    """
    options = OPTIONS[name]
    if name == "mobile_number":
        options = {**options, "placeholder": f"{business.mobile_digits} digits"}
    st.text_input(
        key=f"{form}_{name}",
        validate="",
        persist_state="session",
        on_change=_leave,
        args=(form, name),
        **options,
    )
    _show_problem(form, name, business)


def text_box(form: str, name: str, business: api.Business, *, label: str, placeholder: str) -> None:
    """Like `text_field`, for longer texts."""
    st.text_area(
        label,
        key=f"{form}_{name}",
        placeholder=placeholder,
        persist_state="session",
        on_change=_leave,
        args=(form, name),
    )
    _show_problem(form, name, business)


def _leave(form: str, name: str) -> None:
    st.session_state[f"{form}_seen_{name}"] = True
    st.session_state.pop(f"{form}_problem", None)  # It was about what was there before.


def _show_problem(form: str, name: str, business: api.Business) -> None:
    # Always in the same place, also when it is empty. Otherwise a new message would push the fields
    # below to other places, and the browser would lose what the customer is typing there.
    place = st.empty()
    text = st.session_state.get(f"{form}_{name}") or ""
    seen = st.session_state.get(f"{form}_seen_{name}")
    problem = checks.find_problem(name, text, business) if seen else None
    refused = st.session_state.get(f"{form}_problem")
    if not problem and isinstance(refused, api.ApiError) and name in refused.fields:
        is_too_long = refused.fields[name] == "string_too_long"
        problem = checks.TOO_LONG if is_too_long else checks.hint(name, business)
    if problem:
        place.html(f'<div class="field-error">{escape(problem)}</div>')


def all_right(form: str, *names: str, business: api.Business) -> bool:
    """Call it before sending. From then on, all problems are shown."""
    for name in names:
        st.session_state[f"{form}_seen_{name}"] = True
    typed = read(form, *names)
    return not any(checks.find_problem(name, typed[name], business) for name in names)


def read(form: str, *names: str) -> dict[str, str]:
    return {name: (st.session_state.get(f"{form}_{name}") or "").strip() for name in names}


def read_person(form: str, business: api.Business) -> dict[str, str]:
    """The way the backend saves it: with the country code in front of the number."""
    details = read(form, *PERSON)
    number = checks.full_mobile(details["mobile_number"], business)
    return {**details, "mobile_number": number}


def fill_in(form: str, profile: api.Profile, business: api.Business) -> None:
    """Put the customer's own details into the fields that are still empty."""
    for name, value in profile:
        if not st.session_state.get(f"{form}_{name}"):
            is_mobile = name == "mobile_number"
            value = checks.mobile_digits(value, business) if is_mobile else value
            st.session_state[f"{form}_{name}"] = value


def sentence(message: str) -> str:
    """The backend's messages have no full stop."""
    return f"{message}.".replace("..", ".")


def forget(*prefixes: str) -> None:
    """Remove everything from `st.session_state` whose name starts like this."""
    for key in [key for key in st.session_state if str(key).startswith(prefixes)]:
        del st.session_state[key]
