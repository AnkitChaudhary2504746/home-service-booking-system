"""Calls to Gemini, the AI of Google. The only file that knows how its API looks."""

import re
import time
from typing import Any

import httpx

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
# Google keeps this version of the API the same, whatever it changes later.
API_REVISION = "2026-05-20"
# Google has a problem that often ends by itself.
TRY_AGAIN = {500, 502, 503, 504}
WAIT_SECONDS = (1, 3)
# Too many requests in one minute. Google says how long to wait, but a customer waits only so long.
TOO_MANY_REQUESTS = 429
MAX_WAIT_SECONDS = 20

Step = dict[str, Any]


class AiFailed(Exception):
    """Gemini gave no usable answer."""


class Gemini:
    def __init__(self, api_key: str, model: str, http: httpx.Client | None = None) -> None:
        self._headers = {"x-goog-api-key": api_key, "Api-Revision": API_REVISION}
        self._model = model
        self._http = http or httpx.Client(timeout=40)

    def next_steps(self, instruction: str, steps: list[Step], tools: list[Step]) -> list[Step]:
        """What the AI does next: it asks for tools, or it writes its answer."""
        body = {
            "model": self._model,
            # Google does not keep the conversation. We send what it needs each time.
            "store": False,
            "system_instruction": instruction,
            "input": steps,
            "tools": tools,
            # Quick answers: looking something up and passing it on needs little thought.
            "generation_config": {"thinking_level": "low"},
        }
        response = self._send(body)
        if not response.is_success:
            raise AiFailed(f"{response.status_code}: {_read_error(response)}")
        try:
            return response.json()["steps"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AiFailed("an answer without steps") from exc

    def _send(self, body: dict[str, Any]) -> httpx.Response:
        for wait in (*WAIT_SECONDS, None):
            try:
                response = self._http.post(URL, json=body, headers=self._headers)
            except httpx.HTTPError as exc:
                if wait is None:
                    raise AiFailed(f"Gemini cannot be reached: {type(exc).__name__}") from exc
            else:
                if response.status_code == TOO_MANY_REQUESTS:
                    wait = _read_wait(response) if wait is not None else None
                elif response.status_code not in TRY_AGAIN:
                    return response
                if wait is None:
                    return response
            time.sleep(wait)
        raise AssertionError("the last try always returns or raises")


def user_says(text: str) -> Step:
    return {"type": "user_input", "content": [{"type": "text", "text": text}]}


def ai_said(text: str) -> Step:
    return {"type": "model_output", "content": [{"type": "text", "text": text}]}


def tool_result(call: Step, result: str) -> Step:
    return {
        "type": "function_result",
        "name": call["name"],
        "call_id": call["id"],
        "result": [{"type": "text", "text": result}],
    }


def read_text(steps: list[Step]) -> str:
    """The answer for the customer. What the AI thought on the way stays out."""
    parts = [
        part.get("text", "")
        for step in steps
        if step.get("type") == "model_output"
        for part in step.get("content") or []
        if part.get("type") == "text"
    ]
    return "".join(parts).strip()


def _read_wait(response: httpx.Response) -> float | None:
    """How long Google wants us to wait, or None if that is too long for a customer."""
    found = re.search(r"retry in (\d+(?:\.\d+)?)\s*s", _read_error(response))
    seconds = float(found[1]) + 0.5 if found else None
    return seconds if seconds and seconds <= MAX_WAIT_SECONDS else None


def _read_error(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return "no reason given"
