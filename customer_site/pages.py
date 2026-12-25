"""The pages of the site, so that one can link to another."""

from dataclasses import dataclass

from streamlit.navigation.page import StreamlitPage


@dataclass(frozen=True)
class Pages:
    book: StreamlitPage
    bookings: StreamlitPage
    profile: StreamlitPage
    one_booking: StreamlitPage
