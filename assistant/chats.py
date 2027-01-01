"""What we know of each chat: what was said, and what the customer is in the middle of.

Kept in memory only, so a restart forgets it. Who is logged in survives: see logins.py.
"""

import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime

from assistant.backend import Service
from assistant.gemini import Step, ai_said, user_says
from assistant.replies import Reply

FORGET_AFTER_SECONDS = 24 * 60 * 60
MAX_CHATS = 5_000
# How much the AI still remembers: messages of the customer, each with our reply.
MAX_TURNS = 12
ONE_HOUR = 60 * 60


class Counter:
    """How often something happened within the last hour."""

    def __init__(self) -> None:
        self._moments: deque[float] = deque()

    def count(self) -> int:
        """Count it once more. Returns how often it happened, with this time."""
        now = time.monotonic()
        while self._moments and self._moments[0] <= now - ONE_HOUR:
            self._moments.popleft()
        self._moments.append(now)
        return len(self._moments)


@dataclass
class Visit:
    """A visit that the customer is booking. Nothing of it is saved until they confirm it."""

    service: Service
    starts_at: datetime | None = None
    person: dict[str, str] = field(default_factory=dict)  # name, mobile number and address
    email: str = ""
    problem: str = ""
    key: str = ""  # belongs to the buttons under the newest summary


@dataclass
class Change:
    """Moving or cancelling a booked visit, until the customer confirms it."""

    key: str  # belongs to the buttons under the question
    reference: str
    starts_at: datetime | None = None  # the new time; None means cancel
    reason: str = ""


@dataclass
class Chat:
    # Messages of one customer are answered one after the other.
    lock: threading.Lock = field(default_factory=threading.Lock)
    last_used: float = 0
    # What the customer saw last. It says what their next message means.
    last: Reply | None = None
    visit: Visit | None = None
    change: Change | None = None
    # What is wrong at home, if the customer already told it, and the service that solves it.
    problem: tuple[int, str] | None = None
    # Changes to the customer's own details that are not complete yet.
    person: dict[str, str] = field(default_factory=dict)
    login_email: str = ""  # where the login code went
    after_login: str = ""  # what the customer wanted when they had to log in
    messages: Counter = field(default_factory=Counter)
    questions: Counter = field(default_factory=Counter)  # the ones that the AI had to answer
    _turns: deque[tuple[str, str]] = field(default_factory=lambda: deque(maxlen=MAX_TURNS))

    @property
    def steps(self) -> list[Step]:
        """Only what was said. Old results of tools are left out on purpose: prices and free times
        change, so the AI has to look them up again."""
        return [step for said, reply in self._turns for step in (user_says(said), ai_said(reply))]

    def remember(self, said: str, reply: str) -> None:
        self._turns.append((said, reply))


class Chats:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._chats: OrderedDict[str, Chat] = OrderedDict()  # the one used last is at the end

    def get(self, customer: str) -> Chat:
        now = time.monotonic()
        with self._lock:
            while self._chats:
                oldest = next(iter(self._chats.values()))
                too_old = oldest.last_used <= now - FORGET_AFTER_SECONDS
                if not too_old and len(self._chats) <= MAX_CHATS:
                    break
                self._chats.popitem(last=False)
            chat = self._chats.setdefault(customer, Chat())
            chat.last_used = now
            self._chats.move_to_end(customer)
            return chat
