"""My details: filled in once by new customers, and changed whenever they like."""

import streamlit as st

from customer_site import api, login_form, session, theme
from customer_site.form_fields import (
    PERSON,
    all_right,
    fill_in,
    forget,
    read_person,
    text_field,
)
from customer_site.pages import Pages
from customer_site.wording import sentence

INCOMPLETE = "Please correct the marked fields."


def show(business: api.Business, pages: Pages) -> None:
    login = session.current()
    if login is None:
        login_form.show(pages)
        return
    if login.profile is None:
        ask_new_customer(business)
        return
    theme.hero("My details", "We fill these in for you when you book a visit.")
    if st.session_state.pop("profile_saved", False):
        st.success("Your details are saved. Visits you already booked keep their address.")
    _form(login, business, "Save")
    st.button("Log out", key="log_out", icon=":material/logout:", on_click=session.end)


def ask_new_customer(business: api.Business) -> None:
    theme.hero("Welcome! Who are you?", "One time only, and booking goes faster from now on.")
    _form(session.current(), business, "Create my account")


def _form(login: session.Login, business: api.Business, button: str) -> None:
    if login.profile and "profile_name" not in st.session_state:
        fill_in("profile", login.profile, business)
    with st.container(width=560):
        with st.container(key="profile"):
            st.text_input("Email", value=login.email, disabled=True, key="profile_login")
            for name in PERSON:
                text_field("profile", name, business)
            st.button(
                button, key="profile_save", type="primary", on_click=_save, args=(login, business)
            )
        problem = st.session_state.get("profile_problem")
        if isinstance(problem, api.ApiError):
            st.error(INCOMPLETE if problem.fields else sentence(problem.message))
        elif problem:
            st.error(problem)


def _save(login: session.Login, business: api.Business) -> None:
    forget("profile_problem")
    if not all_right("profile", *PERSON, business=business):
        st.session_state["profile_problem"] = INCOMPLETE
        return
    try:
        session.update(api.save_profile(login.token, read_person("profile", business)))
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
        outdated = [f"book_{name}" for name in (*PERSON, "filled_in", "edit_person")]
        forget("profile_", *outdated)
        st.session_state["profile_saved"] = True
