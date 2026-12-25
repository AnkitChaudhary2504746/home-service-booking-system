# ADR-0012: Bookings are confirmed at once, and customers see who comes

**Status:** Accepted
**Date:** 2026-12-25
**Deciders:** Project owner

Replaces two earlier decisions: that a booking starts as `assigned` (ADR-0004), and that customers
never learn who the provider is (ADR-0005).

## Context

A new booking was "Assigned" on the admin page and "Confirmed" on the booking page. Two words for
the same thing confused the owner. Customers also wanted to know who comes to their home.

When a customer books, the system has already checked that a provider is free, chosen one and
reserved the time. Nothing is left that a person would have to decide.

## Decision

- **A booking is `confirmed` from the first moment,** whoever enters it.
- **Both sides show the same status and the same provider.** The booking page, My bookings and the
  emails name the provider.
- **Customers see only the name,** never the provider's number or email address.

## Options considered

### Option A: Keep `assigned` for admins and "Confirmed" for customers

| Dimension | Assessment |
|---|---|
| Complexity | Low: no change |
| Cost | Confusion: the same booking has two names |
| Scalability | High |
| Team familiarity | Low |

### Option B: Start as `pending` until an admin confirms

| Dimension | Assessment |
|---|---|
| Complexity | Medium: another email, and a list of bookings that wait |
| Cost | One click for every booking, and customers wait for it |
| Scalability | Low: at night and on holidays nobody confirms |
| Team familiarity | High |

**Pros:** the company can refuse a booking before it counts. **Cons:** the system already knows
that somebody is free. It was built and tried, and the owner found it more work than it is worth.

### Option C: Confirm at once and name the provider (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | None for the admin |
| Scalability | High |
| Team familiarity | High |

**Pros:** one word on both sides, and an answer for the customer in a second. **Cons:** a booking
that the company does not want has to be cancelled afterwards.

## Other decisions

- **If somebody else comes, the customer gets an email.** They were told a name, so nobody else may
  stand at the door without a word. This also holds for the handover in ADR-0011.
- **While nobody can come, no name is shown,** because it would be a promise that we cannot keep.
- **Another provider or time does not change the status.**
- **`pending` can still be set by hand,** for example to call the customer first. **`assigned`**
  stays in the database for the history of old bookings, but nothing sets it any more. Open
  bookings that had it became `confirmed`, without emails.

## Consequences

- **Easier:** both sides talk about the same thing, and admins have less to click.
- **Harder:** a provider's name is now known to customers. Providers should know that.
- **Revisit:** a photo of the provider, or confirming by hand for single expensive services.

## Action items

1. [x] Status, provider name, email about a new provider, and both pages
