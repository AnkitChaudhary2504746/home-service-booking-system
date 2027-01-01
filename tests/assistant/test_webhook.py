"""Messages from WhatsApp. No test talks to Meta: what we would send is collected instead."""

import hashlib
import hmac
import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from assistant.config import Settings, get_settings
from assistant.main import app
from assistant.replies import Choice, Reply
from assistant.webhook import SeenMessages, get_conversation, get_seen_messages, get_whatsapp
from assistant.whatsapp import WhatsAppClient

OUR_NUMBER = "1234567890"
APP_SECRET = "only-for-tests"
VERIFY_TOKEN = "only-for-tests-verify"
VALUES = {
    "whatsapp_token": "only-for-tests-token",
    "whatsapp_phone_number_id": OUR_NUMBER,
    "whatsapp_app_secret": APP_SECRET,
    "whatsapp_verify_token": VERIFY_TOKEN,
    "gemini_api_key": "only-for-tests-gemini",
}


class FakeConversation:
    """Repeats the message, and remembers what it was asked. `reply` replaces the next answer."""

    def __init__(self):
        self.asked = []
        self.next_reply = None
        self.thinks = False

    def reply(self, customer, text, *, action, phone, on_thinking):
        self.asked.append((customer, text, action, phone))
        if self.thinks:
            on_thinking()
        if text == "no answer":
            return None
        return self.next_reply or Reply(f"You wrote: {text}")


class FakeMeta:
    """Collects what we send. `answers` are its next answers; after that, everything works."""

    def __init__(self):
        self.requests = []
        self.answers = []

    def handle(self, request):
        self.requests.append(request)
        answer = self.answers.pop(0) if self.answers else httpx.Response(200, json={})
        if isinstance(answer, Exception):
            raise answer
        return answer

    @property
    def sent(self):
        return [json.loads(request.content) for request in self.requests]

    @property
    def texts(self):
        return [message["text"]["body"] for message in self.sent]


@pytest.fixture
def meta():
    return FakeMeta()


@pytest.fixture
def conversation():
    return FakeConversation()


@pytest.fixture
def webhook(meta, conversation):
    http = httpx.Client(transport=httpx.MockTransport(meta.handle))
    whatsapp = WhatsAppClient(VALUES["whatsapp_token"], OUR_NUMBER, http)
    seen = SeenMessages()
    app.dependency_overrides = {
        get_settings: lambda: Settings(_env_file=None, **VALUES),
        get_whatsapp: lambda: whatsapp,
        get_seen_messages: lambda: seen,
        get_conversation: lambda: conversation,
    }
    yield TestClient(app)
    app.dependency_overrides.clear()


def text_message(text="Hi", message_id="wamid.1", **overrides):
    message = {
        "from": "919876500001",
        "from_user_id": "IN.111",
        "id": message_id,
        "timestamp": "1798790000",
        "type": "text",
        "text": {"body": text},
        **overrides,
    }
    return {key: value for key, value in message.items() if value is not None}


def payload(*messages, number=OUR_NUMBER, **value):
    value = {"metadata": {"phone_number_id": number}, "messages": list(messages), **value}
    change = {"field": "messages", "value": value}
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [change]}]}


def sign(body, secret=APP_SECRET):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def deliver(webhook, data):
    body = json.dumps(data).encode()
    response = webhook.post("/webhook", content=body, headers={"X-Hub-Signature-256": sign(body)})
    assert response.status_code == 200, response.text


# Connecting the webhook


def connect(webhook, **overrides):
    params = {"mode": "subscribe", "verify_token": VERIFY_TOKEN, "challenge": "1158", **overrides}
    return webhook.get("/webhook", params={f"hub.{k}": v for k, v in params.items()})


def test_meta_can_connect_the_webhook(webhook):
    response = connect(webhook)
    assert (response.status_code, response.text) == (200, "1158")


@pytest.mark.parametrize("wrong", [{"verify_token": "wrong"}, {"mode": "other"}])
def test_nobody_else_can_connect_it(webhook, wrong):
    response = connect(webhook, **wrong)
    assert response.status_code == 403
    assert "1158" not in response.text


# Receiving and answering


def test_a_message_is_answered(webhook, meta):
    deliver(webhook, payload(text_message("My tap is leaking")))
    request = meta.requests[0]
    assert request.url == f"https://graph.facebook.com/v25.0/{OUR_NUMBER}/messages"
    assert request.headers["Authorization"] == "Bearer only-for-tests-token"
    assert meta.sent == [
        {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": "919876500001",
            "type": "text",
            "text": {"body": "You wrote: My tap is leaking"},
        }
    ]


def test_customers_who_hide_their_number_get_an_answer_too(webhook, meta):
    deliver(webhook, payload(text_message(**{"from": None})))
    assert meta.sent[0]["recipient"] == "IN.111"
    assert "to" not in meta.sent[0]


def test_customers_are_told_apart_by_the_id_that_meta_always_sends(webhook, conversation):
    deliver(webhook, payload(text_message()))
    deliver(webhook, payload(text_message(message_id="wamid.2", **{"from": None})))
    deliver(webhook, payload(text_message(message_id="wamid.3", from_user_id="IN.222")))
    assert conversation.asked == [
        ("IN.111", "Hi", "", "919876500001"),
        ("IN.111", "Hi", "", None),
        ("IN.222", "Hi", "", "919876500001"),
    ]


def test_it_can_decide_to_stay_silent(webhook, meta):
    deliver(webhook, payload(text_message("no answer")))
    assert meta.sent == []


def test_all_messages_of_one_request_are_answered(webhook, meta):
    deliver(webhook, payload(text_message("One"), text_message("Two", "wamid.2")))
    assert meta.texts == ["You wrote: One", "You wrote: Two"]


def test_a_message_that_comes_twice_gets_one_answer(webhook, meta):
    for _ in range(2):
        deliver(webhook, payload(text_message()))
    assert len(meta.sent) == 1


def test_a_photo_or_voice_message_gets_an_explanation(webhook, meta):
    deliver(webhook, payload(text_message(type="audio", text=None, audio={"id": "5"})))
    assert "only read text" in meta.texts[0]


def test_what_needs_no_answer_gets_none(webhook, meta):
    deliver(webhook, payload(text_message(type="reaction", text=None, reaction={"emoji": "👍"})))
    deliver(webhook, payload(statuses=[{"id": "wamid.9", "status": "delivered"}]))
    deliver(webhook, payload(text_message(), number="999"))
    assert meta.sent == []


def test_a_very_long_answer_is_cut_to_what_whatsapp_allows(webhook, meta):
    deliver(webhook, payload(text_message("x" * 4096)))
    assert len(meta.texts[0]) == 4096


def test_while_the_ai_thinks_the_customer_sees_that_we_are_typing(webhook, meta, conversation):
    conversation.thinks = True
    deliver(webhook, payload(text_message()))
    assert meta.sent[0] == {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": "wamid.1",
        "typing_indicator": {"type": "text"},
    }
    assert meta.sent[1]["text"]["body"] == "You wrote: Hi"


def test_an_answer_comes_even_if_the_typing_sign_fails(webhook, meta, conversation):
    conversation.thinks = True
    meta.answers = [httpx.Response(400, json={"error": {"message": "No"}})]
    deliver(webhook, payload(text_message()))
    assert meta.sent[1]["text"]["body"] == "You wrote: Hi"


# Things to tap


@pytest.mark.parametrize("kind", ["button_reply", "list_reply"])
def test_what_the_customer_tapped(webhook, conversation, kind):
    tapped = {"type": kind, kind: {"id": "book|7", "title": "Tap repair"}}
    message = text_message(type="interactive", text=None, interactive=tapped)
    deliver(webhook, payload(message))
    assert conversation.asked == [("IN.111", "Tap repair", "book|7", "919876500001")]


def send(webhook, meta, conversation, reply):
    conversation.next_reply = reply
    deliver(webhook, payload(text_message()))
    [message] = meta.sent
    assert message["type"] == "interactive"
    return message["interactive"]


def test_buttons(webhook, meta, conversation):
    choices = (Choice("yes|1", "Book this visit"), Choice("stop", "A title that is much too long"))
    assert send(webhook, meta, conversation, Reply("Sure?", choices)) == {
        "type": "button",
        "body": {"text": "Sure?"},
        "action": {
            "buttons": [
                {"type": "reply", "reply": {"id": "yes|1", "title": "Book this visit"}},
                {"type": "reply", "reply": {"id": "stop", "title": "A title that is muc…"}},
            ]
        },
    }


def test_a_list(webhook, meta, conversation):
    choices = (
        Choice("book|1", "Tap repair", "₹499 · " + "x" * 80, "Plumbing"),
        Choice("book|2", "A service with a very long name", section="Plumbing"),
        Choice("more", "More"),
    )
    sent = send(webhook, meta, conversation, Reply("What?", choices, menu="Choose a service"))
    assert (sent["type"], sent["action"]["button"]) == ("list", "Choose a service")
    plumbing, other = sent["action"]["sections"]
    assert (plumbing["title"], other["title"]) == ("Plumbing", "Please choose")
    assert [len(row["title"]) <= 24 for row in plumbing["rows"]] == [True, True]
    assert len(plumbing["rows"][0]["description"]) == 72
    assert other["rows"] == [{"id": "more", "title": "More"}]


def test_a_text_too_long_for_buttons_gets_a_list(webhook, meta, conversation):
    reply = Reply("x" * 2000, (Choice("book|1", "Book this visit"),))
    sent = send(webhook, meta, conversation, reply)
    assert (sent["type"], len(sent["body"]["text"])) == ("list", 2000)


@pytest.mark.parametrize(("menu", "most"), [("", 3), ("Choose", 10)])
def test_more_choices_than_whatsapp_allows_are_a_mistake_of_ours(menu, most):
    choices = tuple(Choice(str(number), str(number)) for number in range(most + 1))
    Reply("Text", choices[:most], menu=menu)
    with pytest.raises(ValueError, match="so many choices"):
        Reply("Text", choices, menu=menu)


# Strangers


@pytest.mark.parametrize("signature", ["", "sha256=", "sha256=é", "wrong", None])
def test_a_request_that_is_not_from_meta_is_refused(webhook, meta, signature):
    body = json.dumps(payload(text_message())).encode()
    signature = sign(body, "another-secret") if signature is None else signature
    headers = {"X-Hub-Signature-256": signature.encode()}
    assert webhook.post("/webhook", content=body, headers=headers).status_code == 403
    assert meta.sent == []


def test_a_changed_message_is_refused(webhook, meta):
    body = json.dumps(payload(text_message("Hi"))).encode()
    headers = {"X-Hub-Signature-256": sign(body)}
    changed = body.replace(b"Hi", b"Ho")
    assert webhook.post("/webhook", content=changed, headers=headers).status_code == 403
    assert meta.sent == []


def test_only_the_webhook_is_public(webhook):
    for path in ("/docs", "/redoc", "/openapi.json", "/admin", "/api/v1/services"):
        assert webhook.get(path).status_code == 404


# Problems


@pytest.mark.parametrize(
    ("problem", "logged"),
    [
        (httpx.Response(401, json={"error": {"message": "Token expired"}}), "401: Token expired"),
        (
            httpx.Response(
                403, json={"error": {"message": "No", "error_data": {"details": "Why"}}}
            ),
            "403: No. Why",
        ),
        (httpx.Response(502, text="<html>"), "502: no reason given"),
        (httpx.ConnectError("no network"), "Meta cannot be reached"),
    ],
)
def test_one_failure_does_not_stop_the_other_answers(webhook, meta, caplog, problem, logged):
    meta.answers = [problem]
    with caplog.at_level(logging.INFO, "uvicorn.error"):
        deliver(webhook, payload(text_message("Secret"), text_message("Two", "wamid.2")))
    assert meta.texts == ["You wrote: Secret", "You wrote: Two"]
    assert logged in caplog.text
    for private in ("Secret", "919876500001", "only-for-tests-token"):
        assert private not in caplog.text


def test_old_message_ids_are_forgotten():
    seen = SeenMessages(limit=2)
    assert all(seen.is_new(message_id) for message_id in ("1", "2", "3"))
    assert not seen.is_new("3")
    assert seen.is_new("1")


@pytest.mark.parametrize("name", VALUES)
def test_a_missing_setting_is_named_without_showing_any_secret(name):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **{**VALUES, name: ""})
    assert name in str(error.value)
    assert "only-for-tests" not in str(error.value)
