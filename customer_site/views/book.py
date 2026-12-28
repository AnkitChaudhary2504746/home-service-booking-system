"""Book a visit: choose a service and a time, log in, leave your details, done."""

from datetime import datetime
from html import escape

import streamlit as st

from customer_site import api, login_form, session, theme
from customer_site.booking_details import status_label, who_comes
from customer_site.form_fields import forget, read, sentence, show_field_error, text_field
from customer_site.formatting import clock, day_and_time, duration, long_day, money, plain
from customer_site.live import refresh_when_changed
from customer_site.pages import Pages
from customer_site.time_picker import choose_time, suggest

ALL = 0  # the category filter that shows everything
PERSON = ("name", "mobile_number", "address")
# The service and the time. They say nothing about the person who chose them.
CHOICE = ("book_category", "book_service", "book_week", "book_day_", "book_time_")
NOT_OFFERED = "The service you chose is no longer offered. Please choose another one."
CHANGED = "This service was just changed. Nothing was booked. Please check your ticket."


def show(business: api.Business, pages: Pages) -> None:
    login = session.current()
    if login and (booked := st.session_state.get("booked")):
        _show_confirmation(booked, login.email, business, pages)
        return

    theme.hero(business.booking_headline, business.booking_intro)
    offered = api.list_services()
    refresh_when_changed(lambda: (api.get_business(), api.list_services()), (business, offered))
    services = {service.id: service for service in offered}
    if not services:
        st.info("There is nothing to book at the moment. Please come back later.")
        return

    form, summary = st.columns([1.9, 1], gap="large")
    with form:
        service = _choose_service(services, business.currency)
        st.subheader("2. When should we come?", anchor=False)
        if service:
            starts_at = _choose_time(service, business)
        else:
            starts_at = None
            st.markdown("Choose a service first, and you see its free times here.")
        if login:
            st.subheader("3. Where, and who?", anchor=False)
            _ask_details(login)
        else:
            st.subheader("3. Log in or register", anchor=False)
            _ask_login()
    with summary, st.container(key="summary"):
        with st.container(key="ticket"):
            theme.ticket(
                "Your job ticket",
                "Check it before you book",
                {
                    "Service": service.name if service else "Not chosen yet",
                    "Date and time": day_and_time(starts_at) if starts_at else "Not chosen yet",
                    "Takes about": duration(service.duration_minutes) if service else "–",
                },
                money(service.price, business.currency) if service else "–",
            )
            if login:
                st.button(
                    "Book this visit",
                    key="book_submit",
                    width="stretch",
                    on_click=_submit,
                    args=(service, starts_at, login),
                )
                note = "You can move or cancel it later in My bookings."
            else:
                note = "Log in or register to book this visit. We keep what you chose."
            st.html(f'<div class="note">{note}</div>')
        _show_problem(service, business.timezone)


def _choose_time(service: api.Service, business: api.Business) -> datetime | None:
    try:
        return choose_time(
            "book", service.id, business, lambda day: api.list_free_times(service.id, day)
        )
    except api.ApiError:  # An admin switched it off in the moment since the list was loaded.
        st.info(NOT_OFFERED)
        return None


def _choose_service(services: dict[int, api.Service], currency: str) -> api.Service | None:
    st.subheader("1. What do you need?", anchor=False)
    categories = {service.category.id: service.category.name for service in services.values()}
    shown = list(services.values())
    if len(categories) > 1:
        chosen = st.pills(
            "Category",
            [ALL, *categories],
            default=ALL,
            required=True,
            format_func=lambda id: plain(categories[id]) if id in categories else "All",
            key="book_category",
            label_visibility="collapsed",
            persist_state="session",
            wrap=True,
        )
        shown = [s for s in shown if s.category.id == chosen or chosen not in categories]

    chosen_id = st.session_state.get("book_service")
    selected = services.get(chosen_id)
    if chosen_id and selected is None:
        st.warning(NOT_OFFERED)
    columns = st.columns(2)
    for number, service in enumerate(shown):
        is_selected = service == selected
        key = f"card-chosen-{service.id}" if is_selected else f"card-{service.id}"
        with columns[number % 2], st.container(key=key):
            st.html(
                f'<div class="card"><span class="name">{escape(service.name)}</span>'
                f'<span class="about">{escape(service.description)}</span>'
                f'<span class="facts"><strong>{escape(money(service.price, currency))}</strong>'
                f"{duration(service.duration_minutes)}</span></div>"
            )
            st.button(
                "Selected" if is_selected else f"Choose {plain(service.name)}",
                key=f"book_choose_{service.id}",
                type="primary" if is_selected else "secondary",
                icon=":material/check:" if is_selected else None,
                on_click=_select_service,
                args=(service.id,),
            )
    return selected


def _select_service(service_id: int) -> None:
    st.session_state["book_service"] = service_id
    st.session_state.pop("book_problem", None)


def _ask_login() -> None:
    if email := st.session_state.get("login_code_sent"):
        # Not as Markdown, which would turn the address into a link.
        st.html(
            f"We sent a code with 6 digits to <strong>{escape(email)}</strong>. "
            "It works for 10 minutes. What you chose above stays."
        )
    else:
        st.markdown(
            "You need an account to book. There is no password: "
            "we send a code to your email address."
        )
    login_form.steps()


def _ask_details(login: session.Login) -> None:
    _fill_in(login)
    problem = st.session_state.get("book_problem")
    with st.container(key="details"):
        left, right = st.columns(2)
        with left:
            text_field("book", "name", problem)
        with right:
            text_field("book", "mobile_number", problem)
        label = "Email (we send your Booking ID here)"
        st.text_input(label, value=login.email, disabled=True, key="book_login")
        text_field("book", "address", problem)
        st.text_area(
            "What is the problem?",
            key="book_issue_description",
            placeholder="Tell us what is wrong, and where.",
            persist_state="session",
        )
        show_field_error("issue_description", problem)


def _fill_in(login: session.Login) -> None:
    """Start with the customer's own details, once: after that, what they type counts."""
    if login.profile is None or st.session_state.get("book_filled_in"):
        return
    for name, value in login.profile:
        if not st.session_state.get(f"book_{name}"):
            st.session_state[f"book_{name}"] = value
    st.session_state["book_filled_in"] = True


def _submit(service: api.Service | None, starts_at: datetime | None, login: session.Login) -> None:
    """Runs before the page is drawn again, so a second click finds the booking already made."""
    if st.session_state.get("booked"):
        return
    st.session_state.pop("book_problem", None)
    if service is None or starts_at is None:
        missing = "a service" if service is None else "a time"
        st.session_state["book_problem"] = f"Please choose {missing} first."
        return
    details = read("book", *PERSON, "issue_description")
    try:
        # The customer agrees to the price on the ticket, so it must still be the right one.
        if service not in api.list_services():
            st.session_state["book_problem"] = CHANGED
            return
        booked = api.create_booking(
            login.token,
            {**details, "service_id": service.id, "starts_at": starts_at.isoformat()},
        )
    except (api.ApiError, api.Unavailable) as exc:
        if isinstance(exc, api.ApiError) and exc.status == 401:
            session.expire(keep=CHOICE)
        else:
            st.session_state["book_problem"] = exc
        return
    # Forget the form: the next person at this computer should not see it.
    forget("book_")
    st.session_state["booked"] = booked
    if login.profile is None:
        # The first booking also registered them.
        profile = api.Profile(**{name: details[name] for name in PERSON})
        session.update(api.Account(email=login.email, profile=profile))


def _show_problem(service: api.Service | None, timezone: str) -> None:
    problem = st.session_state.get("book_problem")
    if problem is None:
        return
    if isinstance(problem, str):
        st.error(problem)
    elif isinstance(problem, api.NoAnswer):
        st.error(
            "We did not get an answer, so your visit may or may not be booked. "
            "Please check your email before you try again."
        )
    elif isinstance(problem, api.Unavailable):
        st.error("We can't reach our booking system. Nothing was booked. Please try again soon.")
    elif problem.fields:
        st.error("Almost there. Please correct the fields marked in the form.")
    elif problem.status == 404:
        st.error(NOT_OFFERED)
    elif problem.suggested_times and service:
        st.error("Somebody just took this time. These are free:")
        suggest("book", service.id, timezone, problem.suggested_times, problem_key="book_problem")
    else:
        st.error(sentence(problem.message))


def _show_confirmation(
    booked: api.Booking, email: str, business: api.Business, pages: Pages
) -> None:
    theme.hero(
        "Your visit is confirmed.", f"We sent the details to {email}. Keep your Booking ID safe."
    )
    with st.container(width=560):
        with st.container(key="ticket-booked"):
            theme.ticket(
                "Booking ID",
                f"{long_day(booked.starts_at)} at {clock(booked.starts_at)}",
                {
                    "Status": status_label(booked),
                    "Service": booked.service.name,
                    **who_comes(booked),
                    "Takes about": duration(booked.ends_at - booked.starts_at),
                    "Address": booked.address,
                },
                money(booked.price, business.currency),
                reference=booked.reference,
            )
        with st.container(horizontal=True):
            if st.button("See my bookings", key="to_my_bookings", type="primary"):
                _start_again()
                st.switch_page(pages.bookings)
            st.button("Book another visit", key="book_again", on_click=_start_again)


def _start_again() -> None:
    forget("booked")
