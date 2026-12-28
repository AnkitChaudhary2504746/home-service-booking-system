# ADR-0007: Admin page

**Status:** Accepted
**Date:** 2026-12-24
**Deciders:** Project owner (asked for a polished admin page that is easy to use)

## Context

Admins do everything in the API documentation today, which is a tool for developers. They need a
page that answers "who is where, and what needs me?" at a glance, and that makes the common jobs
(taking a booking by phone, moving it, changing who goes) take a few clicks.

A booking page for customers follows, in the same visual style.

## Decision

A **React and TypeScript** app in `web/`, built with Vite. FastAPI serves the built files at
`/admin`, so there is still one server and one address.

## Options considered

### Option A: HTML pages from FastAPI (Jinja templates)

| Dimension | Assessment |
|---|---|
| Complexity | Low at first, high for a day planner, live search and side panels |
| Cost | Low |
| Scalability | Medium |
| Team familiarity | High |

**Pros:** only Python. **Cons:** interactive screens become loose scripts that are hard to test.

### Option B: React app served by FastAPI (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium: a second language and a build step |
| Cost | Low: no extra server |
| Scalability | High |
| Team familiarity | Medium |

**Pros:** reusable parts for the booking page; types generated from our own API, so a change in
the API that breaks the page is found while building. **Cons:** needs Node.js to build.

### Option C: React app on its own server

| Dimension | Assessment |
|---|---|
| Complexity | High: two deployments and cross-origin rules |
| Cost | Medium |
| Scalability | Highest |
| Team familiarity | Medium |

**Pros:** independent releases. **Cons:** solves a problem that one small team does not have.

## Trade-off analysis

A is simpler until the day planner; after that it costs more than it saves. C adds work for no
gain here, and B can become C later without changing the app itself.

## Other decisions

- **The API stays the only gate.** The page holds no secrets and enforces nothing by itself.
- **Rules live in the backend.** The page shows the server's answer next to the right field. Since
  ADR-0015, it also checks simple rules itself, to say sooner what is wrong.
- **The login token** is kept in `sessionStorage`: it survives a refresh and ends with the tab.
  A strict Content Security Policy blocks scripts and requests from anywhere else.
- **Times** are always shown in the business time zone, never the browser's.
- **The address shows the state** (`/admin/bookings?booking=BK-2026-00001`), so links, refresh and
  the back button work.
- **Currency** became a business setting, because nothing about the business is fixed in code.
- **Fonts and icons** are part of the build. The page contacts no other company.

## Consequences

- **Easier:** daily work for admins; building the booking page.
- **Harder:** after changing `web/`, the page has to be built again.
- **Revisit:** live updates (the day planner asks again every 30 seconds), and roles.

## Action items

1. [x] Day planner, bookings, customers, providers, services, emails, settings
2. [x] Booking page for customers (ADR-0008)
