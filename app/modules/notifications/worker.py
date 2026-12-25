"""The background worker: sends waiting emails while the server runs."""

import logging
import threading

from app.core.database import SessionLocal
from app.modules.notifications.sender import Sender
from app.modules.notifications.service import NotificationService

logger = logging.getLogger("uvicorn.error")

CHECK_EVERY_SECONDS = 2
PAUSE_AFTER_ERROR_SECONDS = 30


class EmailWorker:
    def __init__(self, send: Sender) -> None:
        self._send = send
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="email-worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Finish the current email, then stop. Waiting emails stay safe in the database."""
        self._stopping.set()
        self._thread.join(timeout=15)

    def _run(self) -> None:
        pause = CHECK_EVERY_SECONDS
        while not self._stopping.wait(pause):
            try:
                self._send_waiting_emails()
                pause = CHECK_EVERY_SECONDS
            except Exception as exc:  # For example, the database is restarting.
                pause = PAUSE_AFTER_ERROR_SECONDS
                logger.warning(
                    "Email worker will try again in %s seconds: %s",
                    pause,
                    str(exc).partition("\n")[0],
                )

    def _send_waiting_emails(self) -> None:
        more = True
        while more and not self._stopping.is_set():
            with SessionLocal() as db:
                more = NotificationService(db).deliver_next(self._send)
