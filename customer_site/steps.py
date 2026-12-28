"""The steps of the booking form: one is open, finished ones are folded into a single line."""

from collections.abc import Callable
from html import escape

import streamlit as st
from streamlit.delta_generator import DeltaGenerator


def finished(
    name: str, title: str, chosen: str, on_change: Callable[[], None], *, facts: str = ""
) -> None:
    line, _ = _step(name, "done", _head("✓", title, chosen, facts))
    line.button(f"Change {name}", key=f"step_change_{name}", type="tertiary", on_click=on_change)


def opened(name: str, number: int, title: str) -> DeltaGenerator:
    """Returns the box for its content."""
    _, body = _step(name, "open", _head(str(number), title))
    return body


def to_come(name: str, number: int, title: str) -> None:
    _step(name, "later", _head(str(number), title))


def _step(name: str, state: str, head: str) -> tuple[DeltaGenerator, DeltaGenerator]:
    """A step always has the same two boxes, whatever its state: its line, and its body.

    Streamlit keeps what was in a box until the whole page is sent. If the box itself turned from a
    list into a line, the old list would stand next to the new line for a moment. This way the old
    list stays in the body, and the styles hide the body of a step that is not open.
    """
    with st.container(key=f"step-{name}-{state}"):
        line = st.container(
            key=f"line-{name}",
            horizontal=True,
            horizontal_alignment="distribute",
            vertical_alignment="center",
        )
        line.html(head, width="stretch")
        body = st.container(key=f"body-{name}")
    return line, body


def _head(sign: str, title: str, chosen: str = "", facts: str = "") -> str:
    # The sign is only decoration: the words say the same to somebody who cannot see it.
    more = f" <span>{escape(facts)}</span>" if facts else ""
    line = f'<p class="chosen">{escape(chosen)}{more}</p>' if chosen else ""
    return (
        f'<div class="step"><span class="sign" aria-hidden="true">{sign}</span>'
        f"<div><h2>{escape(title)}</h2>{line}</div></div>"
    )
