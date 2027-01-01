"""Answers every message of every customer. WhatsApp and the test chat both use only this."""

import logging
from collections.abc import Callable
from dataclasses import replace

import httpx

from assistant.agent import Agent
from assistant.backend import Backend, BackendUnavailable, NoAnswer
from assistant.booking import MY_BOOKINGS
from assistant.chats import Chats
from assistant.config import AiSettings
from assistant.context import Context
from assistant.desk import Desk
from assistant.gemini import Gemini
from assistant.login import Login
from assistant.logins import Logins
from assistant.replies import Choice, Reply

logger = logging.getLogger("uvicorn.error")

# Every reply costs money, so nobody gets them without end. Enough for many bookings.
MAX_MESSAGES = 200
TOO_MANY = "You have sent a lot of messages. Please wait an hour, then I can answer again."
SORRY = "Sorry, our booking system does not answer right now. Please try again in a few minutes."
NO_ANSWER = (
    "We did not get an answer, so I do not know whether it worked. "
    "Please look at My bookings before you try again."
)
# Actions that change a booking. Only after these, a missing answer leaves a doubt.
CHANGES = ("confirm|", "moveyes|", "cancelyes|")


class Conversation:
    def __init__(self, backend: Backend, agent: Agent, logins: Logins) -> None:
        self._backend = backend
        self._agent = agent
        self._logins = logins
        self._chats = Chats()

    def reply(
        self,
        customer: str,
        text: str,
        *,
        action: str = "",
        phone: str | None = None,
        on_thinking: Callable[[], None] = lambda: None,
    ) -> Reply | None:
        """`action` belongs to what the customer tapped; `text` is then its title.

        None means that this customer should get no reply.
        """
        chat = self._chats.get(customer)
        with chat.lock:
            received = chat.messages.count()
            if received > MAX_MESSAGES:
                return Reply(TOO_MANY) if received == MAX_MESSAGES + 1 else None
            backend = self._backend.for_one_message()
            login = Login(backend, self._logins, customer, chat)
            desk = None
            try:
                business = backend.get_business()
                context = Context(backend, business, chat, login, customer, phone)
                desk = Desk(context, self._agent, text, on_thinking)
                said, reply = (text, desk.tap(action)) if action else desk.read()
            except BackendUnavailable as exc:
                logger.error("The backend gave no answer. %s: %s", type(exc).__name__, exc)
                # What we asked before stays open. But an "ok" must not be taken for its "yes".
                chat.last = replace(chat.last, yes="", no="") if chat.last else None
                return _explain(exc, desk.doing if desk else action)
            chat.last = reply
            chat.remember(said, reply.note or reply.text)
            return reply


def _explain(exc: BackendUnavailable, action: str) -> Reply:
    if isinstance(exc, NoAnswer) and action.startswith(CHANGES):
        return Reply(NO_ANSWER, (MY_BOOKINGS,))
    return Reply(SORRY, (Choice(action, "Try again"),) if action else ())


def create_conversation(settings: AiSettings, logins: Logins) -> Conversation:
    backend = Backend(httpx.Client(base_url=settings.base_url, timeout=15))
    gemini = Gemini(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    return Conversation(backend, Agent(gemini), logins)
