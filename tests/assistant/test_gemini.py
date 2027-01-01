"""The requests to Google. No test talks to it: its answers are played."""

import json

import httpx
import pytest

from assistant import gemini
from assistant.gemini import AiFailed, Gemini, read_text, user_says

ANSWER = {"type": "model_output", "content": [{"type": "text", "text": "Hello!"}]}


class FakeGoogle:
    def __init__(self):
        self.answers = []
        self.requests = []

    def handle(self, request):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def waited(monkeypatch):
    seconds = []
    monkeypatch.setattr(gemini.time, "sleep", seconds.append)
    return seconds


@pytest.fixture
def ask(google, waited):
    http = httpx.Client(transport=httpx.MockTransport(google.handle))
    client = Gemini("only-for-tests-key", "test-model", http)
    return lambda *answers: (
        google.answers.extend(answers),
        client.next_steps("Be kind.", [user_says("Hi")], [{"name": "a_tool"}]),
    )[1]


def ok(*steps):
    return httpx.Response(200, json={"steps": list(steps)})


def problem(status, message):
    return httpx.Response(status, json={"error": {"message": message}})


def test_the_request(ask, google):
    assert ask(ok(ANSWER)) == [ANSWER]
    [request] = google.requests
    body = json.loads(request.content)
    assert request.headers["x-goog-api-key"] == "only-for-tests-key"
    assert body["model"] == "test-model"
    assert body["store"] is False  # Google does not keep the conversation.
    assert body["system_instruction"] == "Be kind."
    assert body["input"] == [{"type": "user_input", "content": [{"type": "text", "text": "Hi"}]}]


def test_only_the_answer_is_shown_and_not_the_thoughts():
    thought = {"type": "thought", "summary": [{"type": "text", "text": "He is angry"}]}
    assert read_text([thought, ANSWER]) == "Hello!"


def test_a_short_problem_is_tried_again(ask, waited):
    assert ask(problem(503, "overloaded"), httpx.ReadTimeout("slow"), ok(ANSWER)) == [ANSWER]
    assert waited == [1, 3]


def test_too_many_requests_wait_as_long_as_google_says(ask, waited):
    assert ask(problem(429, "Limit. Please retry in 7s."), ok(ANSWER)) == [ANSWER]
    assert waited == [7.5]


@pytest.mark.parametrize(
    ("answers", "reason"),
    [
        ([problem(429, "Please retry in 50s.")], "retry in 50s"),
        ([problem(429, "The quota of today is used up.")], "used up"),
        ([problem(500, "broken")] * 3, "500: broken"),
        ([httpx.ConnectError("no network")] * 3, "cannot be reached"),
        ([problem(400, "bad key")], "400: bad key"),
        ([httpx.Response(200, text="<html>")], "without steps"),
        ([httpx.Response(502, text="<html>")] * 3, "no reason given"),
    ],
)
def test_after_that_it_gives_up_and_says_why(ask, google, answers, reason):
    with pytest.raises(AiFailed, match=reason) as error:
        ask(*answers)
    assert google.answers == []
    assert "only-for-tests-key" not in str(error.value)
