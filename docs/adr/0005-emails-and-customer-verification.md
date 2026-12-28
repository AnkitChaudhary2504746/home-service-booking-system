# ADR-0005: Emails and customer verification

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (approved a local test inbox with real SMTP through settings, and
verification by an emailed code; delegated the design)

## Context

Customers must get an email when a booking is made, moved, cancelled or changes status. Mail
servers are slow and sometimes down, and that must never lose a booking or an email.

Customers have no account, and Booking IDs are easy to guess (`BK-2026-00001`, `00002`, ...).
Before showing or changing a booking, the system must know that the visitor owns it.

The wording of the emails is business data, so admins must be able to change it.

## Decision

**Emails use an outbox.** The email is saved in the `emails` table in the same transaction as the
booking change. A background worker sends saved emails and tries again after a failure.

**Customers prove ownership with a code** sent to the email on the booking. A correct code gives a
temporary access token for that one booking.

## Options considered

### Option A: Send during the request

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Poor: every booking waits for the mail server |
| Team familiarity | High |

**Pros:** the least code.
**Cons:** a slow mail server makes booking slow; a failed email is lost, or undoes the booking.

### Option B: FastAPI background tasks

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Medium |
| Team familiarity | High |

**Pros:** the customer does not wait.
**Cons:** waiting emails live in memory, so a restart loses them; no retry and no record.

### Option C: Outbox table and worker (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium: one table and one small loop |
| Cost | Low: no extra server |
| Scalability | Good: several workers can share the table safely |
| Team familiarity | Medium |

**Pros:** no booking without its email and no email without its booking; retries; admins can see
what was sent.
**Cons:** in rare crashes an email may be sent twice.

### Option D: Message queue (Celery with Redis)

| Dimension | Assessment |
|---|---|
| Complexity | High: two more programs to run |
| Cost | Medium |
| Scalability | Highest |
| Team familiarity | Low |

**Pros:** the usual choice for heavy background work.
**Cons:** far more than a few emails per booking need.

## Trade-off analysis

A and B can lose emails. D solves a scale problem this project does not have. C gives the
reliability with the database we already run. An occasional duplicate is better than a loss.

## Other decisions

- **Two delivery modes**, chosen in `.env`. `local` sends nothing: admins read the emails at
  `GET /admin/emails`. `smtp` sends real email.
- **Retries** after 1, 5, 30 and 120 minutes. After that the email is `failed`, and an admin can
  queue it again.
- **Templates** are plain text with placeholders such as `{booking_id}`. Unknown placeholders are
  refused when saving, so a typing mistake never reaches a customer.
- **Asking for a code always gives the same answer**, so nobody can test which Booking IDs or
  email addresses exist.
- **Limits:** a code works once, for 10 minutes, with 5 wrong attempts. At most one code per minute
  and 5 per hour for a booking. The access token lasts 30 minutes.
- **Only hashes** of codes and tokens are stored. The email itself contains the code, so its text
  is erased once it is sent by SMTP.
- **How late a customer may change a booking** is a business setting. Admins are not limited by it.
- Admin notes are never shown to customers. The same was true for the provider's identity, until
  ADR-0012 allowed the name, but not the contact details.

## Consequences

- **Easier:** changing wording; seeing and repeating failed emails; adding new kinds of email.
- **Harder:** an email arrives a few seconds after the booking, not at the same instant.
- **Solved later:** limits per visitor (ADR-0013), and the booking form no longer sends an email to any
  address that is typed in, because customers have to log in first (ADR-0014).

## Action items

1. [x] Outbox, worker, templates and booking emails
2. [x] Verification code, and customer view, reschedule and cancel
3. [x] Limits per visitor on public endpoints (ADR-0013)
