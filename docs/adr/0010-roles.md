# ADR-0010: Roles for the admin side

**Status:** Accepted
**Date:** 2026-12-25
**Deciders:** Project owner (asked for role-wise access in the admin panel)

## Context

So far everybody with an account could do everything (ADR-0006). HR, reception or an accountant
need only a part of it. Which parts differs from company to company, and business data must never
be fixed in code.

## Decision

**Roles are data.** Admins create them on the Team page. For each of six areas, a role has one
level: no access, view or manage. Every person has exactly one role.

**One role is special:** Admin has full access, now and in areas that are added later. There is
exactly one such role, and it cannot be changed or deleted. Only its people manage people and roles.

## Options considered

### Option A: Fixed roles in code (Admin, HR)

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | A code change for every new wish |
| Scalability | Low |
| Team familiarity | High |

### Option B: Roles in the database, three levels for each area (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | One more small query for each admin request |
| Scalability | Good: enough for dozens of roles |
| Team familiarity | High |

**Pros:** the owner decides, without a programmer; fits on one screen.
**Cons:** nothing finer than an area, such as "may cancel but not move".

### Option C: One permission for every action

| Dimension | Assessment |
|---|---|
| Complexity | High |
| Cost | Long lists that nobody reads, so people get too much |
| Scalability | High |
| Team familiarity | Low |

## How it stays safe

- **The API decides.** `ADMIN_AREAS` in `main.py` puts every router into an area. Reading needs
  "view" and every other request needs "manage". The admin page only hides what would be refused.
- **People and roles are not an area.** Whoever may change roles could give themselves everything.
- **Nobody changes their own role or deactivates themselves.** Two admins who demote each other in
  the same moment wait for each other, and the second is refused. So one admin always remains.
- **Changes count at once,** because the role is read from the database for every request.
- **Codes in emails are hidden** without full access: with a login code, anyone could log in as
  that customer. For the same reason, only full access can change the wording of the two emails that
  contain a code. Otherwise somebody could put the code into a link to their own website.
- **Tests try every admin endpoint with every kind of role,** against a list written by hand.

## Consequences

- **Easier:** giving somebody access to only their own work.
- **Harder:** a new admin endpoint must be put into an area, and into the list in the tests.
- "Bookings" includes the customer's contact details and the provider's name of each booking,
  because the work cannot be done without them.
- **Revisit:** recording who changed a booking, now that several people work on them.

## Action items

1. [x] Roles, permissions for every endpoint, and the Team page
