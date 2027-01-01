"""Everything that is special about WhatsApp: reading what Meta sends us, and sending messages."""

import hashlib
import hmac
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx

from assistant.replies import Choice, Reply, cut

API_URL = "https://graph.facebook.com/v25.0"
# The longest texts that Meta accepts.
TEXT = 4096
TEXT_WITH_BUTTONS = 1024
BUTTON = 20
ROW = 24
ROW_ABOUT = 72
SECTION = 24

# Something a customer sent on purpose, but that we cannot read. Everything else that is not text,
# such as an emoji reaction, needs no answer.
NOT_READABLE = {"audio", "contacts", "document", "image", "location", "sticker", "video"}


@dataclass(frozen=True)
class IncomingMessage:
    id: str
    # Meta's ID of this customer for our company. The phone number is missing if they hide it.
    user_id: str | None
    phone_number: str | None
    text: str | None  # None for a photo, a voice message and so on
    action: str = ""  # of what they tapped; the text is then its title


class SendingFailed(Exception):
    """Meta did not accept our message."""


def is_from_meta(body: bytes, signature: str, app_secret: str) -> bool:
    """Only Meta and we know the app secret, so nobody else can make the right signature."""
    expected = "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())


def read_messages(payload: dict[str, Any], phone_number_id: str) -> Iterator[IncomingMessage]:
    """The messages customers sent to our number. One request can contain several, or none:
    Meta also reports when our own messages were delivered and read."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            if value.get("metadata", {}).get("phone_number_id") != phone_number_id:
                continue
            for message in value.get("messages", []):
                if content := _read_content(message):
                    text, action = content
                    yield IncomingMessage(
                        id=message["id"],
                        user_id=message.get("from_user_id"),
                        phone_number=message.get("from"),
                        text=text,
                        action=action,
                    )


def _read_content(message: dict[str, Any]) -> tuple[str | None, str] | None:
    """The text and the action. None if the message needs no answer."""
    kind = message.get("type")
    if kind == "text":
        return message["text"]["body"], ""
    if kind == "interactive":
        content = message["interactive"]
        tapped = content.get("list_reply") or content.get("button_reply")
        return (tapped["title"], tapped["id"]) if tapped else (None, "")
    return (None, "") if kind in NOT_READABLE else None


class WhatsAppClient:
    def __init__(self, token: str, phone_number_id: str, http: httpx.Client | None = None) -> None:
        self._url = f"{API_URL}/{phone_number_id}/messages"
        self._headers = {"Authorization": f"Bearer {token}"}
        self._http = http or httpx.Client(timeout=15)

    def answer(self, message: IncomingMessage, reply: Reply) -> None:
        """Possible for 24 hours after the customer's last message."""
        if message.phone_number:
            receiver = {"to": message.phone_number}
        else:
            receiver = {"recipient": message.user_id}
        self._send({"recipient_type": "individual", **receiver, **_write_content(reply)})

    def show_typing(self, message: IncomingMessage) -> None:
        """Blue ticks and "typing…" until our reply arrives. Nothing is lost if this fails."""
        sign = {"status": "read", "message_id": message.id, "typing_indicator": {"type": "text"}}
        try:
            self._send(sign)
        except SendingFailed:
            pass

    def _send(self, content: dict[str, Any]) -> None:
        body = {"messaging_product": "whatsapp", **content}
        try:
            response = self._http.post(self._url, json=body, headers=self._headers)
        except httpx.HTTPError as exc:
            raise SendingFailed(f"Meta cannot be reached: {type(exc).__name__}") from exc
        if not response.is_success:
            raise SendingFailed(f"{response.status_code}: {_read_error(response)}")


def _write_content(reply: Reply) -> dict[str, Any]:
    if not reply.choices:
        return {"type": "text", "text": {"body": cut(reply.text, TEXT)}}
    # A list may have a longer text than buttons, so long texts get one.
    if reply.menu or len(reply.text) > TEXT_WITH_BUTTONS:
        content = {
            "type": "list",
            "body": {"text": cut(reply.text, TEXT)},
            "action": {
                "button": cut(reply.menu or "Choose", BUTTON),
                "sections": _write_sections(reply.choices),
            },
        }
    else:
        buttons = [
            {"type": "reply", "reply": {"id": choice.action, "title": cut(choice.title, BUTTON)}}
            for choice in reply.choices
        ]
        content = {
            "type": "button",
            "body": {"text": reply.text},
            "action": {"buttons": buttons},
        }
    return {"type": "interactive", "interactive": content}


def _write_sections(choices: tuple[Choice, ...]) -> list[dict[str, Any]]:
    sections: dict[str, list[dict[str, str]]] = {}
    for choice in choices:
        row = {"id": choice.action, "title": cut(choice.title, ROW)}
        if choice.about:
            row["description"] = cut(choice.about, ROW_ABOUT)
        sections.setdefault(cut(choice.section or "Please choose", SECTION), []).append(row)
    return [{"title": title, "rows": rows} for title, rows in sections.items()]


def _read_error(response: httpx.Response) -> str:
    """What Meta says, with its details: the message alone can be as short as "Access denied"."""
    try:
        error = response.json()["error"]
        details = (error.get("error_data") or {}).get("details")
        return f"{error['message']}. {details}" if details else error["message"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return "no reason given"
