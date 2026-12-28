# ADR-0006: Admin login

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (approved login with JWT and delegated the design)

## Context

Admins manage everything: services, providers, customer details, bookings and emails. All of
that must be closed to everyone else. An admin who leaves the company must lose access at once.

## Decision

Admins log in with email and password and receive a **JWT** (a signed token) for 8 hours. Every
admin request checks the signature **and** looks up the admin in the database.

## Options considered

### Option A: JWT only, no database check

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Highest |
| Team familiarity | High |

**Pros:** no query per request.
**Cons:** a stolen token, or a dismissed admin, keeps working until the token expires.

### Option B: JWT with a database check (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low: one lookup by primary key per admin request |
| Scalability | Good: there are few admins |
| Team familiarity | High |

**Pros:** deactivating an admin or changing a password ends every session immediately.
**Cons:** one more query per request.

### Option C: External login service (Google, Auth0)

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Medium: another company to depend on |
| Scalability | High |
| Team familiarity | Low |

**Pros:** two-step login and password reset are included.
**Cons:** more setup than one small team needs now.

## Trade-off analysis

The usual argument for A is speed, which does not matter for a handful of admins. Losing access
at once does matter, so B is worth one small query. C is the natural next step if the company
grows or wants two-step login.

## Other decisions

- **One place protects everything:** `main.py` puts all admin routers behind `require_admin`. A
  test calls every endpoint without a login and fails if an unexpected one answers.
- **Passwords** are hashed with Argon2id, at least 10 characters long, and never returned.
- **Guessing:** 5 wrong passwords in 5 minutes, for one account and one visitor (ADR-0013). At first
  the whole account paused, so a stranger who knew the email could keep the admin out. Unknown emails
  are counted in the same way, so the answers never reveal who is an admin.
- **The first admin** is created with a command on the server, so there is never a default
  password. The same command resets a forgotten password.
- **One role:** every admin can do everything (replaced by ADR-0010). An admin cannot deactivate themselves, so at least
  one active admin always remains.
- **Logging out** ends the token on the server too. A signed token cannot be taken back, so its
  number is kept in `ended_admin_logins` until it would have expired. Only this one login ends;
  a new password ends all of them.
- **`SECRET_KEY`** signs the tokens. It lives in `.env`, and the app refuses to start without it.
  Changing it logs everyone out.

## Consequences

- **Easier:** adding admin features safely.
- **Harder:** an attacker with many internet addresses gets 5 attempts with each of them, because the
  account itself is never paused. A long password is the answer to that.
- **Revisit:** two-step login, and recording which admin made a change to a booking.

## Action items

1. [x] Accounts, login, protection of every admin endpoint
2. [x] Limits per visitor on login and the public endpoints (ADR-0013)
3. [ ] HTTPS in production, because passwords and tokens travel in each request
