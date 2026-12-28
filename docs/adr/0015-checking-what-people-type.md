# ADR-0015: Checking what people type

**Status:** Accepted
**Date:** 2026-12-28
**Deciders:** Project owner (asked for proper checks in every field, on both sides)

Changes a part of ADR-0007: the pages no longer wait for the server's answer to say what is wrong.

## Context

A mobile number could have 7 to 15 digits, so numbers with 9 or 12 digits were saved, with and without a
country code. Nobody could call them. A name could contain digits. What was wrong only showed after saving.

## Decision

Each value is checked in three places:

1. **While typing,** what can never be right does not appear: letters in a number, digits in a name, spaces in
   an email address.
2. **After leaving a field,** a message says what is wrong, and the field turns red.
3. **In the API,** everything is checked again. Only this one counts, because a script does not use the pages.

| Field | Rule |
|---|---|
| Mobile number | The country code and an exact number of digits. Both are in the settings, +91 and 10 at first |
| Name of a person | At least 2 letters of any language; also spaces, dots, hyphens and apostrophes |
| Email address | Like name@example.com |
| Price | More than 0, at most 2 decimals |
| Minutes and days | Whole numbers within their limits |
| Emailed code | 6 digits. A shorter one is not sent, so it costs none of the attempts |

## Options considered

### Option A: Only the API checks (until now)

**Pros:** one place for each rule. **Cons:** people learn of a mistake only after saving.

### Option B: Check in the pages too (chosen)

**Pros:** an answer at once. **Cons:** the simple rules exist three times: in Python for the API, in Python for the
booking page, and in TypeScript for the admin page. Tests cover each of them. If they ever differ, the
API wins, and its answer is shown at the same field.

## Other decisions

- **The country code is fixed in front of the field.** A pasted "+91 98765-43210" is understood as well.
- **All ways to write a number are saved the same,** as +919876543210.
- **Numbers from before stay,** apart from a missing +91. Only the customer knows the right one, so the page asks
  for it the next time.
- **The phone number of the company** can be a landline, so only its length is checked.
- **Typing mistakes do not count** towards the limits per visitor.

## Consequences

- **Easier:** calling customers; finding them by number.
- **Harder:** customers with a number from another country cannot enter it.
- A right format does not prove that a number is real. **Revisit:** a code by SMS.

## Action items

1. [x] Rules in the API and the settings, and checks in every form of both pages
