"""A customer's phone and the AI, played by the tests. Our backend is the real one."""

from assistant.replies import Reply


class ScriptedAi:
    """Plays Gemini: does what the test wrote down in `script`, one entry for each request."""

    def __init__(self):
        self.script = []
        self.requests = []
        self.steps = []  # of the newest request

    def next_steps(self, instruction, steps, tools):
        assert self.script, f"The AI was asked, but the test did not expect it: {steps[-1]}"
        self.requests.append(f"{instruction}\n{steps}")
        self.steps = [*steps]
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    @property
    def seen(self) -> str:
        """Everything that was ever sent to the AI."""
        return "\n".join(self.requests)


def says(text):
    thought = {"type": "thought", "signature": "abc"}
    return [thought, {"type": "model_output", "content": [{"type": "text", "text": text}]}]


def calls(name, **arguments):
    call = {"type": "function_call", "id": f"id-{name}", "name": name, "arguments": arguments}
    return [{"type": "thought", "signature": "abc"}, call]


class Phone:
    """WhatsApp on the phone of one customer."""

    def __init__(self, conversation, customer="IN.1", number="919876500001"):
        self.conversation = conversation
        self.customer = customer
        self.number = number
        self.messages: list[Reply] = []  # everything we sent, the newest at the end

    @property
    def screen(self) -> Reply:
        return self.messages[-1]

    @property
    def titles(self) -> list[str]:
        return [choice.title for choice in self.screen.choices]

    def write(self, text: str) -> str:
        return self._send(text)

    def tap(self, title: str, message: Reply | None = None) -> str:
        """In the newest message, or in an older one: on a phone, all of them can be tapped."""
        for choice in (message or self.screen).choices:
            if choice.title == title:
                return self._send(title, choice.action)
        raise AssertionError(f'There is no "{title}", only {self.titles}')

    def _send(self, text, action=""):
        reply = self.conversation.reply(self.customer, text, action=action, phone=self.number)
        self.messages.append(reply)
        return reply.text
