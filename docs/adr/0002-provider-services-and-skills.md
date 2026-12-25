# ADR-0002: How providers link to services, categories and skills

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (asked for admin-managed data and delegated the design)

## Context

The company manages service providers: contact details, skills, service categories and the
services they offer. The booking system will later ask one question many times: *which active
providers can do this service?* The answer must be fast and never contradictory.

Business data must be managed by admins, not fixed in code (see ADR-0001).

## Decision

- A provider is linked to **services** through a `provider_services` table (many-to-many).
- A provider's **categories are worked out** from those services and never stored separately.
- **Skills** are free text tags on the provider. They inform admins and do not affect assignment.

## Options considered

### Option A: Link to services, derive the categories (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Low: one link table |
| Cost | Low |
| Scalability | Good: both sides of the link are indexed |
| Team familiarity | High: standard many-to-many |

**Pros:** exact; one source of truth; categories are always correct.
**Cons:** a new service must be added to each provider who offers it.

### Option B: Link to categories only

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Good |
| Team familiarity | High |

**Pros:** less data entry; new services are covered automatically.
**Cons:** wrong bookings: a plumber who only repairs taps would be sent to fit a boiler.

### Option C: Store services and categories separately

| Dimension | Assessment |
|---|---|
| Complexity | Medium: two link tables to keep in step |
| Cost | Low |
| Scalability | Good |
| Team familiarity | High |

**Pros:** matches the wording of the requirements literally.
**Cons:** the two lists can disagree, for example "Plumbing" with no plumbing service.

## Trade-off analysis

Sending the wrong person to a customer costs more than a little extra data entry, which rules
out B. C stores the same fact twice, so it can become inconsistent. A gives the exact answer
that booking needs and still shows categories to the admin.

## Consequences

- **Easier:** finding providers for a booking; trusting the category list.
- **Harder:** adding a new service means updating the providers who offer it.
- **Revisit:** skills become their own table if they are ever used to choose a provider.
- `providers` uses the catalog only through `CatalogService`, never through its repository.
- Providers are deactivated, never deleted, because bookings will refer to them.
- Email is unique per provider. Mobile numbers may repeat, since a team can share one phone.

## Action items

1. [x] Providers module with admin endpoints
2. [x] Availability for each provider (see ADR-0003)
3. [x] When a provider is deactivated, existing bookings stay and the admin reassigns them (ADR-0004)
