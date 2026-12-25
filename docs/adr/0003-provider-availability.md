# ADR-0003: How provider availability is stored and calculated

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (asked for admin-managed data and delegated the design)

## Context

Admins define each provider's working days, hours, and unavailable dates or times. Customers
need to see which start times are free for a service, and a booking must check the same rules.

Services have different lengths, so one fixed list of slots cannot fit all of them. Business
values such as the slot spacing must be managed by admins, not fixed in code.

## Decision

Store the **rules** and calculate free slots when they are asked for:

- `provider_working_hours`: weekly periods, several per day if needed (for a lunch break).
- `provider_time_off`: exact periods when the provider is away, from one hour to many days.
- `business_settings`: one row with the time zone and the spacing between slot start times.

A slot is free when the whole visit fits inside a working period, touches no time off, and
has not started yet.

## Options considered

### Option A: Store rules, calculate slots (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium: one small calculation, kept in `slots.py` without database code |
| Cost | Low: a few rows per provider |
| Scalability | Good: three small queries for all providers of a service |
| Team familiarity | High: plain Python and SQL |

**Pros:** a change to hours or service length takes effect at once; nothing to keep in step.
**Cons:** slots are calculated on every request.

### Option B: Store every slot as a row

| Dimension | Assessment |
|---|---|
| Complexity | High: a job must create slots ahead of time and repair them after changes |
| Cost | Medium: thousands of rows per provider each year |
| Scalability | Medium |
| Team familiarity | High |

**Pros:** reading free slots is a simple query.
**Cons:** slots go stale when hours change; services of different lengths do not fit.

## Trade-off analysis

B makes reading simple but every change hard. Hours, time off and service lengths change often,
and the calculation in A is small, so A is both simpler and always correct.

## Consequences

- **Easier:** changing hours, time off, service length or slot spacing at any time.
- Existing bookings count as busy time in the same calculation. ADR-0004 describes the database
  rule that prevents double booking.
- Working hours are local wall-clock times; exact moments are stored with a time zone.
- A working period must start and end on the same day. Overnight shifts are not supported.
- Customers see free times only, never which provider is free.

## Action items

1. [x] Business settings, working hours, time off and free slots
2. [x] Count existing bookings as busy time (see ADR-0004)
3. [x] New time off lists the bookings it affects and leaves the decision to the admin (ADR-0004)
