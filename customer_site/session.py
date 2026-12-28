"""Who is logged in. Streamlit keeps `st.session_state` on the server, for each browser tab."""

from dataclasses import dataclass, replace

import streamlit as st

from customer_site import api, login_cookie


@dataclass(frozen=True)
class Login:
    token: str
    email: str
    profile: api.Profile | None  # None until a new customer has filled in their details


def current() -> Login | None:
    if "me" not in st.session_state:
        token = login_cookie.read()
        st.session_state["me"] = _load(token) if token else None
    return st.session_state["me"]


def start(token: str) -> None:
    st.session_state["me"] = _load(token)
    st.session_state["me_new_cookie"] = token


def update(account: api.Account) -> None:
    """Remember the customer's details after they changed."""
    st.session_state["me"] = replace(current(), profile=account.profile)


def end() -> None:
    """Forget everything, because somebody else may use this computer next."""
    if login := current():
        try:
            api.log_out(login.token)
        except (api.ApiError, api.Unavailable):
            pass  # The browser forgets the login in any case.
    for key in list(st.session_state):
        del st.session_state[key]
    st.session_state["me"] = None
    st.session_state["me_new_cookie"] = None


def expire(*, keep: tuple[str, ...]) -> None:
    """The backend ended this login. Somebody else may log in next, in the same tab.

    So everything is forgotten, except what is listed in `keep` by the start of its name. Listing
    what to forget instead would miss whatever is added later.
    """
    for key in [key for key in st.session_state if not str(key).startswith(keep)]:
        del st.session_state[key]
    st.session_state["me"] = None
    st.session_state["me_new_cookie"] = None
    st.session_state["login_ended"] = True


def save_cookie() -> None:
    """After logging in or out, bring the browser up to date, once."""
    if "me_new_cookie" in st.session_state:
        login_cookie.write(st.session_state.pop("me_new_cookie"))


def _load(token: str) -> Login | None:
    try:
        account = api.get_account(token)
    except api.ApiError:
        return None  # the login has ended
    return Login(token=token, email=account.email, profile=account.profile)
