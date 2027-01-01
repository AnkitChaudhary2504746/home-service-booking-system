"""What we send to a customer: a text, and often something to tap instead of typing."""

from dataclasses import dataclass, replace
from typing import Self

# What WhatsApp allows in one message.
MAX_BUTTONS = 3
MAX_ROWS = 10


@dataclass(frozen=True)
class Choice:
    """Something to tap. `action` comes back to us then, also days later from an old message."""

    action: str
    title: str
    about: str = ""  # a second line, only in lists
    section: str = ""  # the heading above it, only in lists


@dataclass(frozen=True)
class Reply:
    text: str
    choices: tuple[Choice, ...] = ()
    menu: str = ""  # the button that opens the choices as a list; without it, they are buttons
    asks: str = ""  # what the next message that the customer types will be, such as "email"
    yes: str = ""  # the action if the customer simply types "yes"
    no: str = ""  # the action if they type "no"
    repeat: str = ""  # how to ask again, after the customer asked something else in between
    note: str = ""  # what the AI learns about it, if the text is private

    def __post_init__(self) -> None:
        if len(self.choices) > (MAX_ROWS if self.menu else MAX_BUTTONS):
            raise ValueError("WhatsApp does not allow so many choices")

    @property
    def is_open(self) -> bool:
        """Does it wait for an answer that should not get lost?"""
        return bool(self.asks or self.repeat)

    def after(self, text: str) -> Self:
        """The same reply, with something said before it."""
        return replace(self, text=f"{text}\n\n{self.text}") if text else self

    def again(self, answer: str) -> Self:
        """Ask the same once more, after something else was answered."""
        note = f"{answer} {self.note}" if self.note else ""
        return replace(self, text=f"{answer}\n\n{self.repeat or self.text}", note=note)


def cut(text: str, length: int) -> str:
    """WhatsApp refuses a whole message if one of its texts is too long."""
    return text if len(text) <= length else f"{text[: length - 1].rstrip()}…"


def one_line(text: str, length: int = 200) -> str:
    """For a text that a customer typed, inside one of ours."""
    return cut(" ".join(text.split()), length)
