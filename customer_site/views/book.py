"""Book a visit: choose a service and a time, log in, leave your details, done.

One step is open at a time, so that even on a phone the next thing to do is always in view.
"""

from datetime import datetime
from html import escape

import streamlit as st

from customer_site import api, calendar_file, login_form, session, steps, theme
from customer_site.booking_details import who_comes
from customer_site.form_fields import (
    PERSON,
    all_right,
    fill_in,
    forget,
    read,
    read_person,
    text_box,
    text_field,
)
from customer_site.formatting import clock, day_and_time, duration, long_day, money, plain
from customer_site.live import refresh_when_changed
from customer_site.pages import Pages
from customer_site.time_picker import choose_time, chosen_time, suggest
from customer_site.wording import sentence, status_label

ALL = 0  # the category filter that shows everything
# The service and the time. They say nothing about the person who chose them.
CHOICE = ("book_category", "book_service", "book_week", "book_day", "book_starts_at")
NOT_OFFERED = "The service you chose is no longer offered. Please choose another one."
INCOMPLETE = "Almost there. Please correct the fields marked in the form."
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

    service = services.get(st.session_state.get("book_service"))
    starts_at = _still_free(service) if service else None
    step = _open_step(service, starts_at)
    form, summary = st.columns([1.9, 1], gap="large")
    with form:
        with st.container(key="steps"):
            if step == "service":
                with steps.opened("service", 1, "What do you need?"):
                    _show_problem(business.timezone)
                    _choose_service(services, service, business.currency)
            else:
                facts = f"{money(service.price, business.currency)}, {_length(service)}"
                steps.finished("service", "Service", service.name, _change_service, facts=facts)

            if step == "time":
                with steps.opened("time", 2, "When should we come?"):
                    _show_problem(business.timezone)
                    _choose_time(service, business)
            elif starts_at:
                steps.finished("time", "Date and time", day_and_time(starts_at), _change_time)
            else:
                steps.to_come("time", 2, "When should we come?")

            title = "Where, and who?" if login else "Log in or register"
            if step != "details":
                steps.to_come("details", 3, title)
            else:
                with steps.opened("details", 3, title):
                    if login:
                        _ask_details(login, business)
                    else:
                        _ask_login()
    with summary, st.container(key="summary"):
        with st.container(key="ticket"):
            theme.ticket(
                "Your job ticket",
                "Check it before you book",
                {
                    "Service": service.name if service else None,
                    "Date and time": day_and_time(starts_at) if starts_at else None,
                    "Takes about": _length(service) if service else None,
                },
                money(service.price, business.currency) if service else None,
            )
            if step == "details" and login:
                st.button(
                    "Book this visit",
                    key="book_submit",
                    width="stretch",
                    on_click=_submit,
                    args=(service, starts_at, login, business),
                )
                note = "You can move or cancel it later in My bookings."
            else:
                note = {
                    "service": "Choose a service to begin.",
                    "time": "Now choose a time that suits you.",
                    "details": "Log in or register to book this visit. We keep what you chose.",
                }[step]
            st.html(f'<div class="note">{note}</div>')
        if step == "details":
            _show_problem(business.timezone)


# Which step is open


def _open_step(service: api.Service | None, starts_at: datetime | None) -> str:
    """The first one that is not finished, or the one that the customer wants to change."""
    changing = st.session_state.get("book_changing")
    if service is None or changing == "service":
        return "service"
    if starts_at is None or changing == "time":
        return "time"
    return "details"


def _change_service() -> None:
    st.session_state["book_changing"] = "service"


def _change_time() -> None:
    st.session_state["book_changing"] = "time"


def _go_on() -> None:
    st.session_state.pop("book_changing", None)
    st.session_state.pop("book_problem", None)


# 1. The service


def _length(service: api.Service) -> str:
    return duration(service.duration_minutes)


def _choose_service(
    services: dict[int, api.Service], selected: api.Service | None, currency: str
) -> None:
    if st.session_state.get("book_service") and selected is None:
        st.warning(NOT_OFFERED)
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

    with st.container(key="services"):
        for service in shown:
            is_selected = service == selected
            # The button is invisible and covers the whole card, so its text is only read aloud.
            with st.container(key=f"service-{'chosen-' if is_selected else ''}{service.id}"):
                st.html(
                    f'<div class="service"><span class="name">{escape(service.name)}</span>'
                    f'<span class="price">{escape(money(service.price, currency))}</span>'
                    f'<span class="about">{escape(service.description)}</span>'
                    f'<span class="length">{_length(service)}</span>'
                    f'<span class="go" aria-hidden="true">{"Chosen" if is_selected else "Choose"}'
                    "</span></div>"
                )
                st.button(
                    f"{'Keep' if is_selected else 'Choose'} {plain(service.name)}",
                    key=f"book_choose_{service.id}",
                    on_click=_select_service,
                    args=(service.id,),
                )


def _select_service(service_id: int) -> None:
    if service_id != st.session_state.get("book_service"):
        st.session_state["book_service"] = service_id
        # Another service can take longer or be done by somebody else.
        forget("book_starts_at", "book_week", "book_day")
    _go_on()


# 2. The time


def _still_free(service: api.Service) -> datetime | None:
    try:
        return chosen_time("book", lambda day: api.list_free_times(service.id, day))
    except api.ApiError:  # Switched off a moment ago. Choosing a time explains it.
        return None


def _choose_time(service: api.Service, business: api.Business) -> None:
    try:
        choose_time("book", business, lambda day: api.list_free_times(service.id, day), _go_on)
    except api.ApiError:  # An admin switched it off in the moment since the list was loaded.
        st.info(NOT_OFFERED)


# 3. The customer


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


def _ask_details(login: session.Login, business: api.Business) -> None:
    if login.profile and not st.session_state.get("book_filled_in"):
        # Once: after that, what they type counts.
        fill_in("book", login.profile, business)
        st.session_state["book_filled_in"] = True
        if not all_right("book", *PERSON, business=business):
            _edit_person()  # Such as a mobile number from before it needed its exact length.
    with st.container(key="details"):
        if login.profile and not st.session_state.get("book_edit_person"):
            _show_person(business)
        else:
            left, right = st.columns(2)
            with left:
                text_field("book", "name", business)
            with right:
                text_field("book", "mobile_number", business)
            text_field("book", "address", business)
        st.html(f'<p class="hint">We send your Booking ID to {escape(login.email)}.</p>')
        text_box(
            "book",
            "issue_description",
            business,
            label="What is the problem?",
            placeholder="Tell us what is wrong, and where.",
        )


def _show_person(business: api.Business) -> None:
    """Customers who were here before only check their details, instead of reading a form."""
    details = {name: escape(text) for name, text in read_person("book", business).items()}
    with st.container(
        key="person",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        st.html(
            f'<div class="person"><strong>{details["name"]}</strong>'
            f"<span>{details['address']}</span><span>{details['mobile_number']}</span></div>",
            width="stretch",
        )
        st.button(
            "Change details", key="step_change_person", type="tertiary", on_click=_edit_person
        )


def _edit_person() -> None:
    st.session_state["book_edit_person"] = True


def _submit(
    service: api.Service, starts_at: datetime, login: session.Login, business: api.Business
) -> None:
    """Runs before the page is drawn again, so a second click finds the booking already made."""
    if st.session_state.get("booked"):
        return
    st.session_state.pop("book_problem", None)
    if not all_right("book", *PERSON, "issue_description", business=business):
        st.session_state["book_problem"] = INCOMPLETE
        return
    details = {**read_person("book", business), **read("book", "issue_description")}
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
            return
        st.session_state["book_problem"] = exc
        if isinstance(exc, api.ApiError) and exc.suggested_times:
            st.session_state.pop("book_starts_at", None)  # Somebody else has it.
        if isinstance(exc, api.ApiError) and set(exc.fields) & set(PERSON):
            _edit_person()
        return
    # Forget the form: the next person at this computer should not see it.
    forget("book_")
    st.session_state["booked"] = booked
    if login.profile is None:
        # The first booking also registered them.
        profile = api.Profile(**{name: details[name] for name in PERSON})
        session.update(api.Account(email=login.email, profile=profile))


def _show_problem(timezone: str) -> None:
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
        st.error(INCOMPLETE)
    elif problem.status == 404:
        st.error(NOT_OFFERED)
    elif problem.suggested_times:
        st.error("Somebody just took this time. These are free:")
        suggest(
            "book",
            timezone,
            problem.suggested_times,
            problem_key="book_problem",
            on_choose=_go_on,
        )
    else:
        st.error(sentence(problem.message))


def _show_confirmation(
    booked: api.Booking, email: str, business: api.Business, pages: Pages
) -> None:
    with st.container(key="steps"):
        theme.success("Your visit is confirmed.", f"We sent the details to {email}.")
        ticket, next_steps = st.columns([1.15, 1], gap="large")
    with ticket, st.container(key="ticket-booked"):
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
    with next_steps, st.container(key="next"):
        theme.what_next(_what_next(booked, business))
        st.download_button(
            "Add to my calendar",
            calendar_file.create(booked, business.company_name),
            file_name=f"{booked.reference}.ics",
            mime="text/calendar",
            key="book_calendar",
            icon=":material/calendar_add_on:",
            type="primary",
            width="stretch",
            on_click="ignore",
        )
        if st.button("See my bookings", key="to_my_bookings", width="stretch"):
            _start_again()
            st.switch_page(pages.bookings)
        st.button("Book another visit", key="book_again", on_click=_start_again, width="stretch")


def _what_next(booked: api.Booking, business: api.Business) -> list[str]:
    who = booked.provider_name or "Somebody from our team"
    notice = business.customer_change_notice_minutes
    until = f"until {duration(notice)} before it starts" if notice else "until it starts"
    return [
        f"{who} comes on {long_day(booked.starts_at)} at {clock(booked.starts_at)}.",
        f"Plans change? Move or cancel the visit in My bookings, {until}.",
        "You get an email if anything changes on our side.",
    ]


def _start_again() -> None:
    forget("booked")
