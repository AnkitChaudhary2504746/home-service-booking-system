"""Telling Meta our public address. Meta and ngrok are played by the tests."""

from urllib.parse import parse_qsl

import httpx
import pytest

from assistant import connect as module
from assistant.config import Settings
from assistant.connect import NotConnected, connect
from tests.assistant.test_webhook import OUR_NUMBER, VALUES, VERIFY_TOKEN

ADDRESS = "https://new.example.app"
EXPIRED = {"error": {"code": 190, "message": "Session has expired"}}


class FakeInternet:
    def __init__(self):
        self.tunnels = [{"public_url": "http://new.example.app"}, {"public_url": ADDRESS}]
        self.saved = []
        self.changes = []
        self.errors = {}  # path -> what Meta answers instead

    def handle(self, request):
        if request.url.port == 4040:
            return httpx.Response(200, json={"tunnels": self.tunnels})
        path = request.url.path.removeprefix("/v25.0/")
        token = request.headers["Authorization"].removeprefix("Bearer ")
        if path in self.errors:
            return httpx.Response(400, json=self.errors[path])
        if path == "app":
            return httpx.Response(200, json={"id": "42"})
        if path == OUR_NUMBER:
            return httpx.Response(200, json={"display_phone_number": "+1 555"})
        assert (path, token) == ("42/subscriptions", "42|only-for-tests")
        if request.method == "GET":
            return httpx.Response(200, json={"data": self.saved})
        self.changes.append(dict(parse_qsl(request.content.decode())))
        return httpx.Response(200, json={"success": True})


@pytest.fixture
def internet():
    return FakeInternet()


@pytest.fixture
def run(internet, monkeypatch):
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    http = httpx.Client(transport=httpx.MockTransport(internet.handle))
    return lambda: connect(Settings(_env_file=None, **VALUES), http)


def saved(**overrides):
    return {
        "object": "whatsapp_business_account",
        "callback_url": f"{ADDRESS}/webhook",
        "active": True,
        "fields": [{"name": "messages"}],
        **overrides,
    }


def test_meta_gets_the_new_address(run, internet):
    internet.saved = [saved(callback_url="https://old.example.app/webhook")]
    assert run() == "+1 555"
    assert internet.changes == [
        {
            "object": "whatsapp_business_account",
            "callback_url": f"{ADDRESS}/webhook",
            "fields": "messages",
            "verify_token": VERIFY_TOKEN,
        }
    ]


def test_nothing_changes_if_meta_already_knows_it(run, internet):
    internet.saved = [saved()]
    assert run() == "+1 555"
    assert internet.changes == []


@pytest.mark.parametrize("wrong", [{"active": False}, {"fields": []}, {"object": "page"}])
def test_an_incomplete_connection_is_repaired(run, internet, wrong):
    internet.saved = [saved(**wrong)]
    run()
    assert len(internet.changes) == 1


def test_an_expired_token_is_explained(run, internet):
    internet.errors = {"app": EXPIRED}
    with pytest.raises(NotConnected, match="token has expired.*WHATSAPP_TOKEN"):
        run()


def test_other_problems_name_the_reason_of_meta(run, internet):
    internet.errors = {"42/subscriptions": {"error": {"code": 1, "message": "Wrong secret"}}}
    with pytest.raises(NotConnected, match="Wrong secret"):
        run()


def test_no_public_address_is_explained(run, internet):
    internet.tunnels = []
    with pytest.raises(NotConnected, match="no public address"):
        run()
