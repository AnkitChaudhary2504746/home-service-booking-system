# ADR-0001: Backend architecture and code structure

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (approved PostgreSQL, delegated the code structure)

## Context

We are building the backend for a home service company. Customers book services;
admins manage services, providers, availability and bookings.

What shapes the design:

- The data is strongly related: a booking joins a customer, a service, a provider and a time slot.
- Two customers must never get the same provider at the same time, even if they click together.
- One developer, one deployment, modest traffic.
- The code should be easy to learn from and to extend one feature at a time.

## Decision

Build a **modular monolith** with FastAPI and PostgreSQL. Code is grouped **by feature**,
and each feature has the same four layers:

```
HTTP request
  -> router.py       reads the request, returns the response
  -> service.py      business rules and transactions
  -> repository.py   database queries
  -> models.py       database tables
     schemas.py      shape and validation of API input/output
```

Supporting choices:

| Area | Choice | Reason |
|---|---|---|
| Database access | SQLAlchemy 2, synchronous, psycopg 3 | Easier to write and debug than async; FastAPI runs sync endpoints in a thread pool |
| Schema changes | Alembic migrations | Every database change is versioned and repeatable |
| Settings | Environment variables through pydantic-settings | No configuration or secrets in code |
| Tests | pytest against a real PostgreSQL test database | Constraints behave as they do in production |

## Options considered

### Option A: Modular monolith, grouped by feature (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Low: one app, one database |
| Scalability | Enough for this product; a module can be extracted later |
| Team familiarity | Good: standard FastAPI and SQLAlchemy |

**Pros:** everything about a feature is in one folder; each layer can be understood on its own.
**Cons:** more files than a small script needs.

### Option B: Grouped by layer (`models/`, `schemas/`, `routers/`)

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Folders become crowded as features grow |
| Team familiarity | High: common in tutorials |

**Pros:** simple to begin with.
**Cons:** one feature change touches many distant folders.

### Option C: Microservices

| Dimension | Assessment |
|---|---|
| Complexity | High |
| Cost | High: several deployments, networking, monitoring |
| Scalability | Highest |
| Team familiarity | Low |

**Pros:** parts deploy and scale independently.
**Cons:** a booking would span several databases, which makes preventing double booking much harder.

## Trade-off analysis

The hardest requirement is preventing conflicting bookings. One PostgreSQL database can
enforce that itself, which rules out Option C at this size. Between A and B the runtime
behaviour is identical; A costs a few more files now and stays easy to navigate once there
are six or more features.

Decisions specific to the Services feature:

- The feature folder is called `catalog`, so that the *home service* being sold is not
  confused with the *service layer* in `service.py`.
- Services are deactivated, never deleted, because old bookings must still refer to them.
- Business data is never fixed in code. Categories, services, prices and durations are rows
  that admins manage; the same rule applies to every later module. Code holds only rules and
  safety limits, such as "price must be above 0".
- Deactivating a category hides all of its services from customers without changing them.
- Name uniqueness is enforced by the database, so simultaneous requests cannot create duplicates.

## Consequences

- **Easier:** adding a feature means copying a known pattern; business rules have one home.
- **Harder:** a very small change may still pass through several files.
- **Revisit:** synchronous database access if traffic grows.

## Action items

1. [x] Project skeleton, settings, database and migrations
2. [x] Categories and services (`catalog`)
3. [x] Providers (`providers`, see ADR-0002)
4. [x] Provider availability and business settings (see ADR-0003)
5. [x] Customers, bookings, provider assignment and conflict prevention (see ADR-0004)
6. [x] Email notifications and customer verification (see ADR-0005)
7. [x] Admin login (see ADR-0006)
8. [ ] Booking page and admin page (admin page done, see ADR-0007)
