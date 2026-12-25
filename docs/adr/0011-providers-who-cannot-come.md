# ADR-0011: Jobs of a provider who cannot come

**Status:** Accepted
**Date:** 2026-12-25
**Deciders:** Project owner (asked that jobs do not stay with a provider who is away)

## Context

A provider got time off on a day with a booked job. The job stayed with them: the API only listed
it, and it was easy to overlook. The customer would have waited for nobody.

## Decision

Adding time off also takes care of the jobs in it, and deactivating a provider of all their jobs to
come, one by one:

1. **Somebody else is free at the same time:** they get the job. The one with the fewest jobs that
   day goes first, as for new bookings. The customer keeps the time and gets no email.
2. **Nobody is free:** the booking is marked "needs a new time" and the customer gets an email. On
   the booking page they choose a new time or cancel, even if it is normally too late for changes.

The admin sees what will happen to every job before saving.

## Options considered

### Option A: Refuse time off while there are jobs

**Pros:** no conflict is possible. **Cons:** somebody who is sick cannot be marked away, and new
customers keep booking them.

### Option B: Move the booking to the next free time by itself

**Pros:** no work for anybody. **Cons:** nobody asked the customer whether they are at home then.

### Option C: Hand over at the same time, otherwise ask the customer (chosen)

**Pros:** most customers notice nothing, and the others decide for themselves. **Cons:** a booking
can be open until the customer answers.

## Other decisions

- **"Needs a new time" is not stored.** The database works it out from the time off and from
  whether the provider is active, so it is always true. It ends when the booking moves, gets
  another provider, or the provider can come again.
- **The time off or deactivation is saved first,** then each job on its own. If something fails in between, no job is
  lost: it stays marked, and "Solve now" tries again.
- **Customers are asked once,** however often an admin tries again.
- **Visits from the past** are left alone: nobody gets an email about last week.

## Consequences

- **Easier:** marking somebody away in one step, also at short notice.
- **Harder:** customers who do not read emails. **Today** lists open cases, so an admin can call.
- **Revisit:** doing the same when a provider gets shorter weekly hours, or no longer does a
  service.

## Action items

1. [x] Handover, preview, the email, and both pages
