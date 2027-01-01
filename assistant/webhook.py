"""The address that Meta calls when a customer writes to us."""

import hmac
import json
import logging
from collections import OrderedDict
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from assistant.config import Settings, get_settings
from assistant.conversation import Conversation, create_conversation
from assistant.logins import DatabaseLogins
from assistant.replies import Reply
from assistant.whatsapp import (
    IncomingMessage,
    SendingFailed,
    WhatsAppClient,
    is_from_meta,
    read_messages,
)

# Uvicorn's own logger, so the messages look like the rest of its output.
logger = logging.getLogger("uvicorn.error")

router = APIRouter()

ONLY_TEXT = "Sorry, I can only read text messages. Please write to me."


class SeenMessages:
    """Meta sends a message again if it is not sure that we got it. Customers get one answer.

    Kept in memory, so a restart forgets it.
    """

    def __init__(self, limit: int = 10_000) -> None:
        self._ids: OrderedDict[str, None] = OrderedDict()
        self._limit = limit

    def is_new(self, message_id: str) -> bool:
        if message_id in self._ids:
            return False
        self._ids[message_id] = None
        if len(self._ids) > self._limit:
            self._ids.popitem(last=False)
        return True


@lru_cache
def get_seen_messages() -> SeenMessages:
    return SeenMessages()


@lru_cache
def get_whatsapp() -> WhatsAppClient:
    settings = get_settings()
    return WhatsAppClient(
        settings.whatsapp_token.get_secret_value(), settings.whatsapp_phone_number_id
    )


@lru_cache
def get_conversation() -> Conversation:
    return create_conversation(get_settings(), DatabaseLogins())


CurrentSettings = Annotated[Settings, Depends(get_settings)]


@router.get("/webhook")
def connect(
    settings: CurrentSettings,
    mode: Annotated[str, Query(alias="hub.mode")],
    verify_token: Annotated[str, Query(alias="hub.verify_token")],
    challenge: Annotated[str, Query(alias="hub.challenge")],
) -> PlainTextResponse:
    """Meta asks once, when the webhook is connected, whether this address belongs to us."""
    expected = settings.whatsapp_verify_token.get_secret_value()
    if mode != "subscribe" or not hmac.compare_digest(verify_token.encode(), expected.encode()):
        raise HTTPException(status_code=403)
    return PlainTextResponse(challenge)


@router.post("/webhook")
async def receive(
    request: Request,
    background: BackgroundTasks,
    settings: CurrentSettings,
    whatsapp: Annotated[WhatsAppClient, Depends(get_whatsapp)],
    conversation: Annotated[Conversation, Depends(get_conversation)],
    seen: Annotated[SeenMessages, Depends(get_seen_messages)],
    signature: Annotated[str, Header(alias="X-Hub-Signature-256")] = "",
) -> dict[str, str]:
    """Say "got it" at once and answer the customer afterwards, because Meta does not wait long."""
    body = await request.body()
    if not is_from_meta(body, signature, settings.whatsapp_app_secret.get_secret_value()):
        raise HTTPException(status_code=403)
    for message in read_messages(json.loads(body), settings.whatsapp_phone_number_id):
        if seen.is_new(message.id):
            background.add_task(answer, message, conversation, whatsapp)
    return {"status": "ok"}


def answer(message: IncomingMessage, conversation: Conversation, whatsapp: WhatsAppClient) -> None:
    """What customers write and their numbers are private, so neither is logged."""
    try:
        if message.text is None:
            reply = Reply(ONLY_TEXT)
        else:
            reply = conversation.reply(
                message.user_id or message.phone_number,
                message.text,
                action=message.action,
                phone=message.phone_number,
                on_thinking=lambda: whatsapp.show_typing(message),
            )
        if reply is None:
            return
        whatsapp.answer(message, reply)
    except SendingFailed as exc:
        logger.error("A WhatsApp message was not answered. %s", exc)
    except Exception as exc:  # One message that fails must not stop the others.
        logger.error("A WhatsApp message was not answered: %s", type(exc).__name__)
    else:
        logger.info("Answered a WhatsApp message")
