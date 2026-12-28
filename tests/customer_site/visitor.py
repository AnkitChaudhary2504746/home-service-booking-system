"""What a visitor does on the Streamlit page, as small steps for the tests."""

import re
from datetime import datetime

from customer_site.formatting import long_day, short_day
from tests.helpers import ADMIN, MONDAY

EMAIL = "customer@example.com"


def text(page):
    """Everything the customer can read, in one string."""
    groups = (page.html, page.markdown, page.subheader, page.error, page.info, page.success)
    values = [str(element.value) for group in groups for element in group]
    return "\n".join(values + [button.label for button in page.button])


def links(page):
    return [link.value for link in page.page_link]


def click(page, label):
    [button] = [button for button in page.button if button.label.startswith(label)]
    button.click().run()
    assert not page.exception, page.exception


def go_to(page, label):
    """Click a link. Streamlit's test tool cannot do that, so take the address from the link."""
    [link, *_] = [link for link in page.page_link if link.value == label]
    page._page_hash = link.proto.page_script_hash
    page.run()
    assert not page.exception, page.exception


def choose_monday(page, time):
    """Go to the test Monday, which is always more than a week away, and pick a time."""
    while short_day(MONDAY) not in day_choice(page).options:
        click(page, "Later")
    day_choice(page).set_value(MONDAY).run()
    [times] = [pills for pills in page.pills if pills.label.endswith(long_day(MONDAY))]
    times.set_value(datetime.fromisoformat(f"{MONDAY}T{time}:00+05:30")).run()
    assert not page.exception, page.exception


def day_choice(page):
    [days] = [pills for pills in page.pills if pills.label == "Day"]
    return days


def fill_in(page, **changes):
    values = {
        "name": "Test Customer",
        "mobile_number": "+91 98765 00001",
        "address": "12 Example Street, Ahmedabad",
        **changes,
    }
    for name, value in values.items():
        page.text_input(key=f"book_{name}").set_value(value)
    page.text_area(key="book_issue_description").set_value("The tap is leaking.").run()


def book_visit(page, client):
    """A visitor without a login chooses first, and logs in on the same page."""
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    if "Log in" in links(page):
        enter_code(page, client)
    fill_in(page)
    click(page, "Book this visit")


def bookings(client):
    return client.get(f"{ADMIN}/bookings").json()["items"]


def emailed_code(client, kind="login_code"):
    emails = client.get(f"{ADMIN}/emails", params={"limit": 100}).json()["items"]
    body = next(email["body"] for email in emails if email["kind"] == kind)
    return re.search(r"\b\d{6}\b", body).group()


def log_in(page, client, email=EMAIL):
    """Ends on My bookings. After booking, a customer is logged in already."""
    if "My bookings" in links(page):
        go_to(page, "My bookings")
        return
    go_to(page, "Log in")
    enter_code(page, client, email)


def enter_code(page, client, email=EMAIL):
    """The two steps to log in, on whichever page they are."""
    page.text_input(key="login_email").set_value(email)
    click(page, "Email me a code")
    page.text_input(key="login_code").set_value(emailed_code(client))
    click(page, "Log in")
