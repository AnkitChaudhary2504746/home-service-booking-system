# ADR-0009: Customer accounts

**Status:** Accepted
**Date:** 2026-12-25
**Deciders:** Project owner (asked for a login that shows a customer all their bookings)

## Context

So far a customer could only open one booking at a time, with its Booking ID and an emailed code.
The owner wants customers to log in and see everything they booked. Customers who booked before
this change must find their old bookings too.

## Decision

**Customers log in with their email address and a code sent to it.** There is no password. The
first login also registers them. The email address is the account: all bookings made with it belong
to it, also those from before.

A login lasts 30 days. Opening one booking with its Booking ID stays possible. Booking without an
account was possible too, until ADR-0014.

## Options considered

### Option A: Emailed code (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Low: reuses the codes from ADR-0005 |
| Cost | One email for each login |
| Scalability | High |
| Team familiarity | High |

**Pros:** nothing to remember, leak or reset; proves that the email address is theirs, which is
what makes it safe to show old bookings. **Cons:** a login takes as long as an email; without
working email nobody can log in.

### Option B: Email and password

| Dimension | Assessment |
|---|---|
| Complexity | Medium: also needs address confirmation and password reset, both by email |
| Cost | Low |
| Scalability | High |
| Team familiarity | High |

**Pros:** familiar. **Cons:** one more password for a service people use a few times a year.

### Option C: Google or Apple login

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Low |
| Scalability | High |
| Team familiarity | Low |

**Pros:** one click. **Cons:** needs an account at that company; can be added next to A later.

## How it stays safe

- **Codes** work once, for 10 minutes, with 5 wrong attempts. One per minute and 5 per hour for
  each address. The answer is the same whether or not the address is known.
- **Only hashes** of codes and access tokens are stored. Logging out ends the token in the
  database, so a copy of it is worthless.
- **Somebody else's booking** gives the same "not found" as one that does not exist.
- **Nobody can change the email address,** neither the customer nor staff nor an admin, because it is the
  proof of ownership. At first, staff could. Then they could enter their own address, log in as the
  customer, and change it back. With a wrong address, book again with the right one and cancel the old visit.
- **In the browser** the token is kept in a cookie that scripts cannot read (`HttpOnly`) and that
  other websites cannot use (`SameSite=Strict`). A script cannot set such a cookie, so Streamlit's
  own server does it at `/login-cookie`. The token is in the page only for the moment this takes.

## Consequences

- **Easier:** customers find all visits in one place, and the booking form fills itself in.
- **Harder:** whoever can read a customer's email can log in as them. A password reset by email has
  the same weakness.
- **Revisit:** log out on all devices, and a safe way to change the email address, which has to be
  confirmed from the old one.

## Action items

1. [x] Login, details and all bookings in the API and on the booking page
2. [x] Limits per visitor (ADR-0013)
3. [ ] HTTPS before going live
