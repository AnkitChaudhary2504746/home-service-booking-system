"""The page itself: runs from top to bottom for every visitor and every click."""

import logging

import streamlit as st

from customer_site import api, session, theme
from customer_site.pages import Pages
from customer_site.views import account, book, one_booking, profile

logger = logging.getLogger(__name__)


def main() -> None:
    try:
        business = api.get_business()
        login = session.current()
    except api.Unavailable:
        st.set_page_config(page_title="Book a visit", layout="wide")
        theme.apply()
        st.error("We can't show this page right now. Please try again in a few minutes.")
        st.button("Try again")
        return

    st.set_page_config(
        page_title=business.company_name, page_icon=":material/home_repair_service:", layout="wide"
    )
    theme.apply(business)

    # The views get all pages, so that each can send the customer to another one.
    pages = Pages(
        book=st.Page(lambda: book.show(business, pages), title="Book a visit", default=True),
        bookings=st.Page(
            lambda: account.show(business, pages),
            title="My bookings" if login else "Log in",
            url_path="my-bookings",
        ),
        profile=st.Page(
            lambda: profile.show(business, pages), title="My details", url_path="my-details"
        ),
        one_booking=st.Page(
            lambda: one_booking.show(business), title="Open one booking", url_path="booking"
        ),
    )
    page = st.navigation(
        [pages.book, pages.bookings, pages.profile, pages.one_booking], position="hidden"
    )
    links = {
        pages.book: ":material/calendar_add_on:",
        pages.bookings: ":material/event_note:" if login else ":material/login:",
        **({pages.profile: ":material/person:"} if login else {}),
    }
    theme.header(business.company_name, links, current=page)
    # In a place of its own that is always there. Otherwise everything below would move up on the
    # next click, and the browser would lose what the customer is typing.
    with st.empty():
        session.save_cookie()
    try:
        page.run()
    except api.Unavailable:
        st.error("Our booking system does not answer right now. Please try again in a few minutes.")
    except api.ApiError:
        # The views explain the refusals they expect. This one is new, so keep the details.
        logger.exception("The backend refused a request")
        st.error("Something on this page just changed.")
        st.button("Show the current page")
    theme.footer(business)


main()
