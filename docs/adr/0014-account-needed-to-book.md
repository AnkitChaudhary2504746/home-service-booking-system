# ADR-0014: Customers need an account to book

**Status:** Accepted
**Date:** 2026-12-28
**Deciders:** Project owner

Replaces the part of ADR-0009 that says that booking without an account stays possible.

## Context

Anybody could fill in the booking form, and the visit was confirmed at once (ADR-0012). Nobody checked
that the email address was theirs. So a provider could be sent to an invented customer, and somebody
could book with the email address of another person.

## Decision

**Customers log in before they book.** The login is the one from ADR-0009: an email address and a code
sent to it. The first login creates the account.

- The API has only `POST /me/bookings`, which needs a login. The open `POST /bookings` is gone.
- The form contains no email address. The API takes it from the login.
- Everybody can still look at services, prices and free times.

## Options considered

### Option A: Log in as a step of the form (chosen)

**Pros:** customers see first whether we can help them, and keep what they chose. **Cons:** they need
their mailbox while they book.

### Option B: Hide the whole page until somebody logs in

**Pros:** simple to explain. **Cons:** nobody registers just to see a price.

### Option C: Book without an account, and confirm by a link in the email

**Pros:** no login. **Cons:** the time has to be reserved until the link is clicked, so invented
bookings would still block the calendar for a while.

## Other decisions

- **The API decides, not the page.** Hiding the button alone would not stop a script.
- **Staff can still book for a customer on the phone,** with the customer's email address. That customer
  sees the visit after logging in with this address.
- **The name and the address can differ from the account,** for example for a visit to one's parents.
- **If the login ends while somebody fills in the form,** nothing is booked. The service and the time stay,
  but the name and the address are removed, because somebody else may log in next.

## Consequences

- **Easier:** every booking made on the page belongs to an email address that was checked.
- **Harder:** without working email, nobody can book on the page.

## Action items

1. [x] The endpoint, the login as a step of the form, and tests
