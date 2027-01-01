"""Talk to the assistant in the terminal, without WhatsApp. The backend has to run:

python -m assistant.chat

To tap one of the choices, type its number.
"""

import sys

from pydantic import ValidationError

from assistant.config import AiSettings
from assistant.conversation import create_conversation
from assistant.logins import MemoryLogins
from assistant.replies import Reply


def main() -> None:
    try:
        conversation = create_conversation(AiSettings(), MemoryLogins())
    except ValidationError as exc:
        sys.exit(f"Missing or wrong in .env: {', '.join(str(e['loc'][0]) for e in exc.errors())}")
    print("Write to the assistant. Press Ctrl+C to stop.\n")
    choices = ()
    try:
        while True:
            text = input("You: ").strip()
            if not text:
                continue
            action = ""
            if text.isdigit() and 1 <= int(text) <= len(choices):
                choice = choices[int(text) - 1]
                text, action = choice.title, choice.action
            reply = conversation.reply("terminal", text, action=action)
            choices = reply.choices if reply else ()
            print(f"\n{_as_text(reply) if reply else '(no reply)'}\n")
    except (KeyboardInterrupt, EOFError):
        print()


def _as_text(reply: Reply) -> str:
    lines = [reply.text, ""] if reply.choices else [reply.text]
    for number, choice in enumerate(reply.choices, start=1):
        about = f"  ({choice.about})" if choice.about else ""
        lines.append(f"  [{number}] {choice.title}{about}")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
