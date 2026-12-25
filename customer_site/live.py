"""Keeps an open page up to date when an admin or somebody else changes something."""

from collections.abc import Callable

import streamlit as st

from customer_site import api

SECONDS = 15


@st.fragment(run_every=SECONDS)
def refresh_when_changed[T](load: Callable[[], T], shown: T) -> None:
    """Ask the backend again every few seconds, and redraw the page only if the answer changed.

    What the customer is typing stays, because Streamlit keeps the fields of a redrawn page.
    """
    try:
        if load() == shown:
            return
    except api.Unavailable:
        return  # The page stays readable. The next click shows the problem.
    except api.ApiError:
        pass  # Such as an ended login. Drawing the whole page explains it.
    st.rerun()
