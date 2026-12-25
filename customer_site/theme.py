"""The look of the page: styles, header and the job ticket."""

from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path

import streamlit as st
from streamlit.navigation.page import StreamlitPage

from customer_site.api import Business

STYLES = Path(__file__).with_name("theme.css")


def apply() -> None:
    st.html(STYLES)


def header(company: str, pages: Sequence[StreamlitPage], current: StreamlitPage) -> None:
    with st.container(
        key="header",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        st.html(f'<div class="company">{escape(company)}</div>', width="content")
        with st.container(horizontal=True, width="content", gap="xsmall"):
            for page in pages:
                key = "current" if page.url_path == current.url_path else f"link-{page.url_path}"
                with st.container(key=key, width="content"):
                    st.page_link(page)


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
    facts: Mapping[str, str],
    price: str,
    *,
    reference: str = "",
) -> None:
    """The green job ticket. Every text is escaped: customers and admins typed them."""
    number = f'<div class="reference">{escape(reference)}</div>' if reference else ""
    rows = "".join(
        f"<div><dt>{escape(name)}</dt><dd>{escape(value)}</dd></div>"
        for name, value in facts.items()
    )
    st.html(
        f'<div class="ticket"><h2>{escape(title)}</h2>{number}'
        f'<div class="note">{escape(note)}</div><div class="tear"></div>'
        f'<dl>{rows}<div class="price"><dt>Price</dt><dd>{escape(price)}</dd></div></dl></div>'
    )
