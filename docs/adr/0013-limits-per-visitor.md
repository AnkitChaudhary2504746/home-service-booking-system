# ADR-0013: Limits per visitor

**Status:** Accepted
**Date:** 2026-12-28
**Deciders:** Project owner (asked for limits on booking, login and emailed codes)

## Context

Anybody may use the booking form, both logins and the emailed codes. In a test, a script without a
login made 160 bookings in a few seconds. That fills the calendar, so real customers find no free time,
and sends 160 emails to strangers. The existing limits count per email address, so a script that uses a new
address each time never reaches them.

## Decision

**Count requests per internet address, in PostgreSQL.** One row for each visitor and action holds a
count and the time when it starts again. Too many requests get the answer `429` with the time to wait.

| Action | Limit |
|---|---|
| Book | 10 an hour |
| Ask for a code (login and one booking together) | 10 an hour |
| Try a code | 30 an hour |
| Admin login | 20 in 15 minutes |
| Wrong password for one admin account | 5 in 5 minutes |

## Options considered

### Option A: Count in PostgreSQL (chosen)

**Pros:** nothing new to run; exact with several server processes; survives a restart.
**Cons:** one small write for each of these requests. They write to the database anyway.

### Option B: Count in memory

**Pros:** the fastest. **Cons:** each server process counts for itself, and a restart forgets everything.

### Option C: Redis

**Pros:** made for this. **Cons:** one more server to run, for a few requests per minute.

### Option D: Only in the web server (Nginx)

**Pros:** stops a flood before it reaches the app. **Cons:** Streamlit sends every click over one open
connection, so Nginx cannot see single bookings. Useful in addition.

## Other decisions

- **The booking page passes on the customer's address** in `X-Forwarded-For`. Uvicorn believes this
  header only from trusted computers (`FORWARDED_ALLOW_IPS`), so a stranger cannot invent an address.
- **Staff book through `POST /admin/bookings`,** which has no such limit: a whole team can share one address.
- **The limits are generous,** because many mobile phones can share one address.
- **They are fixed in code,** like the limits of the emailed codes. They protect the system and are not
  business data; a wrong value could lock out every customer.
- **Input with typing mistakes does not count.** Everything else does, also a time that is taken.
- **Only a keyed hash of the address is stored,** and it is deleted when it no longer counts.
- **One IPv6 /64 network is one visitor,** because a single customer owns all its addresses.

## Consequences

- **Easier:** going live without one script being able to fill the calendar.
- **Harder:** many people behind one address share its limits.
- A count starts again at a fixed time, so around that moment twice as many requests are possible.
- An attacker with many addresses is slowed down, not stopped. Since ADR-0014, each booking also needs
  an email address that was checked. **Revisit:** a CAPTCHA, if that is not enough.

## Action items

1. [x] Limits, the customer's address, clear messages, and the endpoint for staff
2. [x] Count wrong admin passwords per visitor, so that a stranger cannot lock an admin out
