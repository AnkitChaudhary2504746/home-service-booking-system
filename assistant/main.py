"""Starts the WhatsApp assistant, next to the backend:

uvicorn assistant.main:app --port 8002

It is an app of its own, because Meta has to reach it from the internet. That way only the webhook
is public, and never the backend or the admin page.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from assistant.config import get_settings
from assistant.webhook import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()  # Stop at once if something is missing in .env, not at the first message.
    yield


# Everybody on the internet can open this address, so it has no API docs.
app = FastAPI(title="WhatsApp assistant", lifespan=lifespan, openapi_url=None)
app.include_router(router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
