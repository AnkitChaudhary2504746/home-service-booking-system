"""The look of the page: styles, header and the job ticket."""

from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path

import streamlit as st
from streamlit.navigation.page import StreamlitPage

from customer_site.api import Business

STYLES = Path(__file__).with_name("theme.css")
SCRIPTS = [Path(__file__).with_name(name) for name in ("smooth.js", "fields.js")]


def apply(business: Business | None = None) -> None:
    st.html(STYLES)
    if business:
        # For the styles and for fields.js. The backend only accepts "+" and digits here.
        st.html(
            f'<style>:root {{ --country-code: "{escape(business.country_code)}"; '
            f"--mobile-digits: {business.mobile_digits}; }}</style>"
        )
    with st.container(key="scripts"):
        for script in SCRIPTS:
            # The browser runs it once. It is our own file: nothing in it comes from a customer.
            st.html(f"<script>{script.read_text()}</script>", unsafe_allow_javascript=True)


def header(company: str, pages: Mapping[StreamlitPage, str], current: StreamlitPage) -> None:
    """`pages` gives each link its icon."""
    with st.container(
        key="header",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        st.html(f'<div class="company">{escape(company)}</div>', width="content")
        # On a phone, the styles put these links at the bottom of the screen, near the thumb.
        with st.container(key="menu", horizontal=True, width="content", gap="xsmall"):
            for page, icon in pages.items():
                key = "current" if page.url_path == current.url_path else f"link-{page.url_path}"
                with st.container(key=key, width="content"):
                    st.page_link(page, icon=icon)


def footer(business: Business) -> None:
    """How to reach the company, if the admin entered it."""
    links = []
    if phone := business.contact_phone:
        number = "".join(character for character in phone if character in "+0123456789")
        links.append(f'<a href="tel:{number}">{escape(phone)}</a>')
    if email := business.contact_email:
        links.append(f'<a href="mailto:{escape(email)}">{escape(email)}</a>')
    if links:
        st.html(f'<div class="footer">Need help? Contact us: {" or ".join(links)}</div>')


def hero(title: str, text: str) -> None:
    st.html(f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(text)}</p></div>')


def ticket(
    title: str,
    note: str,
    facts: Mapping[str, str | None],
    price: str | None,
    *,
    reference: str = "",
) -> None:
    """The green job ticket. None means: not chosen yet.

    Every text is escaped: customers and admins typed them.
    """
    number = f'<div class="reference">{escape(reference)}</div>' if reference else ""
    rows = "".join(
        f"<div><dt>{escape(name)}</dt>{_fact(value)}</div>" for name, value in facts.items()
    )
    st.html(
        f'<div class="ticket"><h2>{escape(title)}</h2>{number}'
        f'<div class="note">{escape(note)}</div><div class="tear"></div>'
        f'<dl>{rows}<div class="price"><dt>Price</dt>{_fact(price, "–")}</div></dl></div>'
    )


def _fact(value: str | None, missing: str = "Not chosen yet") -> str:
    return f'<dd class="missing">{missing}</dd>' if value is None else f"<dd>{escape(value)}</dd>"


def success(title: str, text: str) -> None:
    st.html(
        '<div class="hero success"><span class="check" aria-hidden="true"></span>'
        f"<div><h1>{escape(title)}</h1><p>{escape(text)}</p></div></div>"
    )


def what_next(points: Sequence[str]) -> None:
    items = "".join(f"<li>{escape(point)}</li>" for point in points)
    st.html(f'<div class="next"><h2>What happens next</h2><ol>{items}</ol></div>')
