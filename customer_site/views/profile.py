"""My details: filled in once by new customers, and changed whenever they like."""

import streamlit as st

from customer_site import api, login_form, session, theme
from customer_site.form_fields import forget, read, sentence, text_field
from customer_site.pages import Pages

FIELDS = ("name", "mobile_number", "address")


def show(pages: Pages) -> None:
    login = session.current()
    if login is None:
        login_form.show(pages)
        return
    if login.profile is None:
        ask_new_customer()
        return
    theme.hero("My details", "We fill these in for you when you book a visit.")
    if st.session_state.pop("profile_saved", False):
        st.success("Your details are saved. Visits you already booked keep their address.")
    _form(login, "Save")
    st.button("Log out", key="log_out", icon=":material/logout:", on_click=session.end)


def ask_new_customer() -> None:
    theme.hero("Welcome! Who are you?", "One time only, and booking goes faster from now on.")
    _form(session.current(), "Create my account")


def _form(login: session.Login, button: str) -> None:
    if login.profile and "profile_name" not in st.session_state:
        for name in FIELDS:
            st.session_state[f"profile_{name}"] = getattr(login.profile, name)
    problem = st.session_state.get("profile_problem")
    with st.container(width=560):
        with st.form("profile_form"):
            st.text_input("Email", value=login.email, disabled=True, key="profile_login")
            for name in FIELDS:
                text_field("profile", name, problem)
            st.form_submit_button(button, type="primary", on_click=_save, args=(login,))
        if isinstance(problem, api.ApiError):
            st.error(
                "Please correct the marked fields." if problem.fields else sentence(problem.message)
            )
        elif problem:
            st.error(problem)


def _save(login: session.Login) -> None:
    forget("profile_problem")
    try:
        session.update(api.save_profile(login.token, read("profile", *FIELDS)))
    except api.ApiError as exc:
        if exc.status == 401:
            session.end()
            st.session_state["login_ended"] = True
        else:
            st.session_state["profile_problem"] = exc
    except api.Unavailable:
        st.session_state["profile_problem"] = "We could not save this. Please try again soon."
    else:
        # The booking form starts with the new details.
        forget("profile_", "book_filled_in", *(f"book_{name}" for name in FIELDS))
        st.session_state["profile_saved"] = True
