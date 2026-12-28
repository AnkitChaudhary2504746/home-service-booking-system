# ADR-0004: How bookings are created and kept free of conflicts

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (approved the booking rules and delegated the design)

## Context

A customer submits a form with contact details, a service, an address, the issue and a start
time. The system must check availability, assign a provider, create a readable Booking ID and
never give one provider two jobs at the same time, even when requests arrive together.

Rules already approved by the project owner:

- No customer accounts: a customer is matched or created by email. (Accounts came later, see
  ADR-0009. Since ADR-0014, customers need one to book.)
- Among free providers, choose the one with the fewest bookings that day.
- If nobody is free, refuse the booking and suggest other times.
- A booking starts as `confirmed` (`assigned` until ADR-0012). It can be moved or cancelled only
  before the job starts.

## Decision

**Lock, check, then let the database have the last word.**

1. Lock the active providers who offer the service, always in the same order.
2. Calculate who is free, counting existing bookings as busy time.
3. Save the booking. A PostgreSQL *exclusion constraint* refuses any overlap for one provider.

## Options considered

### Option A: Check in Python only

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Good |
| Team familiarity | High |

**Pros:** the least code.
**Cons:** broken: two requests can both see a free slot and both save.

### Option B: Unique rule on provider and start time

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Good |
| Team familiarity | High |

**Pros:** simple and enforced by the database.
**Cons:** misses overlaps: 10:00-11:30 and 10:30-11:30 have different start times.

### Option C: Row locks plus an exclusion constraint (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium: uses the `btree_gist` extension that ships with PostgreSQL |
| Cost | Low |
| Scalability | Good: only bookings for the same providers wait for each other |
| Team familiarity | Medium: a new idea, but a few lines |

**Pros:** overlaps are impossible, even if a future change to the Python code has a bug.
**Cons:** ties the project to PostgreSQL, which ADR-0001 already accepted.

## Trade-off analysis

A is wrong and B is only partly right. In C the lock gives correct answers and friendly error
messages, and the constraint is the guarantee. Either alone would work less well: a lock can be
forgotten in new code, and a constraint alone cannot pick the next free provider.

## Other decisions

- **Booking ID:** `BK-<year>-<number>`. A counter row per year is increased in the same
  transaction, so numbers never repeat. They are easy to guess, so an ID alone must never give
  access to a booking.
- **Contact details are copied onto the booking.** The public form never changes an existing
  customer record; otherwise anyone who knows an email could overwrite that customer's details.
- **The price is copied too,** so later price changes do not affect existing bookings.
- **Duplicate forms:** the same customer cannot hold the same service at the same time twice.
- **History:** every change adds a `booking_events` row, and rows are never edited.
- **Bookings never block time off or deactivation.** A sick provider must be marked away at once.
  ADR-0011 describes what happens to the jobs.
- **Rules for the locks,** so that simultaneous requests never lose a job or wait for each other
  forever: lock the booking first and alone, then the providers in the order of their ids. Read what
  belongs to them only after that. Provider locks are `FOR NO KEY UPDATE`, so a line of the history
  can mention a provider whom somebody else has locked.
- **Module direction:** `bookings` uses `availability`. Availability needs booked times too, and
  reads them from the small read-only `bookings/schedule.py`, which depends on nothing else.

## Status changes

| From | Can become |
|---|---|
| `pending` | `confirmed`, `assigned`, `cancelled` |
| `confirmed` | `pending`, `assigned`, `in_progress`, `cancelled` |
| `assigned` | `pending`, `confirmed`, `in_progress`, `cancelled` |
| `in_progress` | `confirmed`, `assigned` (undo a mistake), `completed` |
| `completed`, `cancelled` | nothing |

Every booking that is not cancelled has a provider and keeps its time slot.

A visit can become `in_progress` or `completed` only from its own day on, in the time zone of the
business. If the provider comes earlier, the booking is moved first.

## How far ahead

`booking_days_ahead` in the business settings gives the last day that can be booked. Free times,
suggestions, new bookings and moving all use it, for customers and admins alike. Without it, one
visitor could fill the calendar for years. A shorter period does not touch existing bookings.

## Consequences

- **Easier:** trusting the calendar; explaining what happened to a booking.
- **Harder:** a cancelled booking cannot be reopened; the customer books again.
- **Revisit:** limits on the public form against spam before deployment.

## Action items

1. [x] Customers, booking form, provider assignment, admin management and history
2. [x] Customer view, reschedule and cancel after verification by an emailed code (ADR-0005)
3. [x] Emails for confirmation, reschedule, cancellation and status changes
