"""Keeps a customer logged in when they reload the page or come back tomorrow.

The cookie is "HttpOnly": scripts in the browser cannot read it. A script cannot set such a
cookie either, so the page asks these two small addresses on its own server to do it.
"""

import json
from datetime import timedelta
from urllib.parse import urlsplit

import streamlit as st
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

NAME = "customer_login"
ADDRESS = "/login-cookie"
# The backend decides how long a login really lasts.
KEEP_FOR = timedelta(days=30)


async def _set(request: Request) -> Response:
    if not _is_from_this_site(request):
        return Response(status_code=403)
    token = (await request.body()).decode("ascii", errors="ignore")
    if not 20 <= len(token) <= 200:
        return Response(status_code=422)
    response = Response(status_code=204)
    response.set_cookie(
        NAME,
        token,
        max_age=int(KEEP_FOR.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return response


async def _delete(request: Request) -> Response:
    if not _is_from_this_site(request):
        return Response(status_code=403)
    response = Response(status_code=204)
    response.delete_cookie(NAME, httponly=True, samesite="strict")
    return response


def _is_from_this_site(request: Request) -> bool:
    """Another website must not be able to log its visitors in or out here."""
    return urlsplit(request.headers.get("origin", "")).netloc == request.headers.get("host")


routes = [
    Route(ADDRESS, _set, methods=["POST"]),
    Route(ADDRESS, _delete, methods=["DELETE"]),
]


def read() -> str | None:
    return st.context.cookies.get(NAME)


def write(token: str | None) -> None:
    """Runs in the browser, and leaves no trace there. Without a token, the cookie is removed."""
    request = {"method": "POST", "body": token} if token else {"method": "DELETE"}
    st.html(
        f"<script id='login-cookie'>fetch({json.dumps(ADDRESS)}, {json.dumps(request)});"
        "document.getElementById('login-cookie')?.remove();</script>",
        unsafe_allow_javascript=True,
    )
