"""What every step needs while one message is being answered."""

from dataclasses import dataclass

from assistant.backend import Backend, Business
from assistant.chats import Chat
from assistant.login import Login


@dataclass(frozen=True)
class Context:
    backend: Backend
    business: Business
    chat: Chat
    login: Login
    customer: str  # their WhatsApp ID
    phone: str | None  # the number they write from; missing if they hide it
