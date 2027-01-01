"""My bookings: everything a customer ever booked, after logging in."""

from html import escape

import streamlit as st

from customer_site import api, booking_details, login_form, session, theme
from customer_site.formatting import clock, long_day, money
from customer_site.live import refresh_when_changed
from customer_site.pages import Pages
from customer_site.views import profile
from customer_site.wording import status_label

PAGE_SIZE = 10
MOST = 100  # the backend sends no more than this at once


def show(business: api.Business, pages: Pages) -> None:
    login = session.current()
    if login is None:
        login_form.show(pages)
        return
    if login.profile is None:
        profile.ask_new_customer(business)
        return
    try:
        if reference := st.session_state.get("account_open"):
            st.button("All bookings", icon=":material/arrow_back:", key="back", on_click=_close)
            booking_details.show(reference, api.my_bookings(login.token), business)
        else:
            _show_list(login, login.profile, business, pages)
    except api.ApiError as exc:
        if exc.status != 401:
            _close()
            st.error("We could not open this booking. Please go back to all bookings.")
            return
        session.end()
        st.session_state["login_ended"] = True
        st.rerun()


def _show_list(
    login: session.Login, details: api.Profile, business: api.Business, pages: Pages
) -> None:
    theme.hero(f"Hello, {details.name}", "Here are all your visits. Open one to change it.")
    limits = {
        period: st.session_state.get(f"account_limit_{period}", PAGE_SIZE)
        for period in ("upcoming", "past")
    }

    def load() -> dict[str, tuple[list[api.Booking], int]]:
        return {
            period: api.list_my_bookings(login.token, period, limit)
            for period, limit in limits.items()
        }

    visits = load()
    refresh_when_changed(load, visits)
    if any(booking.needs_new_time for booking in visits["upcoming"][0]):
        st.warning(
            "We can't come at the time of one of your visits. "
            "Please open it to see what you can do."
        )
    _section("upcoming", "Coming up", *visits["upcoming"], limits["upcoming"], business.currency)
    if not visits["upcoming"][0]:
        st.markdown("You have no visits planned.")
    with st.container(key="new-visit"):
        st.page_link(pages.book, label="Book a new visit", icon=":material/add:")
    if visits["past"][0]:
        _section("past", "Past and cancelled", *visits["past"], limits["past"], business.currency)


def _section(
    period: str, title: str, bookings: list[api.Booking], total: int, limit: int, currency: str
) -> None:
    st.subheader(f"{title} ({total})", anchor=False)
    for booking in bookings:
        _card(booking, currency)
    if total > limit and limit < MOST:
        st.button(
            "Show more", key=f"account_more_{period}", on_click=_show_more, args=(period, limit)
        )


def _card(booking: api.Booking, currency: str) -> None:
    start = booking.starts_at
    provider = f" with {booking.provider_name}" if booking_details.who_comes(booking) else ""
    css = "needs-new-time" if booking.needs_new_time else escape(booking.status)
    with st.container(key=f"card-booking-{booking.reference}"):
        st.html(
            f'<div class="visit"><div class="date"><span>{start:%b}</span><strong>{start.day}'
            f"</strong><span>{start:%Y}</span></div>"
            f'<div class="card"><span class="name">{escape(booking.service.name)}</span>'
            f'<span class="about">{long_day(start)}, {clock(start)}{escape(provider)}</span>'
            f'<span class="facts"><span class="status {css}">'
            f"{escape(status_label(booking))}</span>"
            f"<strong>{escape(money(booking.price, currency))}</strong></span></div>"
            f'<span class="go" aria-hidden="true">Open</span></div>'
        )
        # Invisible, and covers the whole card: its text is only read aloud.
        st.button(
            f"Open {booking.reference}",
            key=f"account_show_{booking.reference}",
            on_click=_open,
            args=(booking.reference,),
        )


def _open(reference: str) -> None:
    booking_details.close()
    st.session_state["account_open"] = reference


def _close() -> None:
    booking_details.close()
    st.session_state.pop("account_open", None)


def _show_more(period: str, limit: int) -> None:
    st.session_state[f"account_limit_{period}"] = min(limit + PAGE_SIZE, MOST)
