"""Tells Meta the public address of this computer, so that WhatsApp messages arrive here.

run.sh calls this at every start, because the address that ngrok gives us can change:

python -m assistant.connect
"""

import sys
import time

import httpx
from pydantic import ValidationError

from assistant.config import Settings
from assistant.whatsapp import API_URL

NGROK_URL = "http://127.0.0.1:4040/api/tunnels"
TOPIC = "whatsapp_business_account"
FIELD = "messages"


class NotConnected(Exception):
    """Says what is wrong, in words for the person who starts everything."""


def connect(settings: Settings, http: httpx.Client) -> str:
    """Returns the phone number customers write to."""
    address = f"{_find_public_address(http)}/webhook"
    token = settings.whatsapp_token.get_secret_value()
    app_id = _call(http, "GET", "app", token)["id"]
    number = _call(http, "GET", settings.whatsapp_phone_number_id, token)["display_phone_number"]

    # Only the app itself may change where its messages go.
    app_token = f"{app_id}|{settings.whatsapp_app_secret.get_secret_value()}"
    current = _call(http, "GET", f"{app_id}/subscriptions", app_token).get("data", [])
    if not any(_is_ours(subscription, address) for subscription in current):
        # Meta calls the address at once, so the assistant must already be running.
        verify_token = settings.whatsapp_verify_token.get_secret_value()
        _call(
            http,
            "POST",
            f"{app_id}/subscriptions",
            app_token,
            {
                "object": TOPIC,
                "callback_url": address,
                "fields": FIELD,
                "verify_token": verify_token,
            },
        )
    return number


def _is_ours(subscription: dict, address: str) -> bool:
    return (
        subscription.get("object") == TOPIC
        and subscription.get("callback_url") == address
        and bool(subscription.get("active"))
        and FIELD in [field.get("name") for field in subscription.get("fields", [])]
    )


def _find_public_address(http: httpx.Client) -> str:
    for _ in range(40):
        try:
            tunnels = http.get(NGROK_URL).json()["tunnels"]
        except (httpx.HTTPError, ValueError, KeyError):
            tunnels = []
        for tunnel in tunnels:
            if tunnel["public_url"].startswith("https://"):
                return tunnel["public_url"]
        time.sleep(0.5)
    raise NotConnected("ngrok gave us no public address. Is this computer online?")


def _call(
    http: httpx.Client, method: str, path: str, token: str, data: dict[str, str] | None = None
) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    try:
        response = http.request(method, f"{API_URL}/{path}", headers=headers, data=data)
        answer = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise NotConnected("Meta cannot be reached. Is this computer online?") from exc
    if response.is_success:
        return answer
    error = answer.get("error", {})
    if error.get("code") == 190:  # Meta's number for a token that does not work any more
        raise NotConnected(
            "The WhatsApp token has expired. Create a new one on your app's page at Meta and put "
            "it into .env as WHATSAPP_TOKEN."
        )
    raise NotConnected(f"Meta refused: {error.get('message', response.status_code)}")


def main() -> None:
    try:
        with httpx.Client(timeout=20) as http:
            number = connect(Settings(), http)
    except ValidationError as exc:
        names = ", ".join(str(error["loc"][0]).upper() for error in exc.errors())
        sys.exit(f"  WhatsApp      not connected. Missing or wrong in .env: {names}")
    except NotConnected as exc:
        sys.exit(f"  WhatsApp      not connected. {exc}")
    print(f"  WhatsApp      write to {number}")


if __name__ == "__main__":
    main()
