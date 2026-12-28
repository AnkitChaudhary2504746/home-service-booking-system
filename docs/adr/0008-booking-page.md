# ADR-0008: Booking page for customers

**Status:** Accepted
**Date:** 2026-12-25
**Deciders:** Project owner (chose Streamlit)

## Context

Customers need a page to book a visit, and to view, move or cancel it with their Booking ID and an
emailed code. The backend for all of this exists. The owner is learning Python and wants the page
in Python too, instead of the React used for the admin page.

## Decision

A **Streamlit** app: `streamlit_app.py` starts it and `customer_site/` holds its code. It runs as
its own server on port 8501 and uses **only the public HTTP API**, like any other client. It never
imports the backend or opens the database.

## Options considered

### Option A: Streamlit that calls the API (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Low: one language, no build step |
| Cost | Medium: a second server, which keeps memory for every open tab |
| Scalability | Medium |
| Team familiarity | High |

**Pros:** only Python; every rule stays in the backend; scripts in the browser can
never read an access token (ADR-0009). **Cons:** each click goes to the server and back; less control over the
design than in React.

### Option B: Streamlit that uses the services and the database directly

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | Low |
| Scalability | Low |
| Team familiarity | High |

**Pros:** no HTTP calls. **Cons:** a public page would hold the database password and could skip
the checks at the edge of the API.

### Option C: A second page in the React app

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Low: no extra server |
| Scalability | High |
| Team familiarity | Low |

**Pros:** fastest page, shares its parts with the admin page. **Cons:** another language to learn.

## Trade-off analysis

C is the better choice for a very busy public site. For learning, and for the traffic of one
company, A is simpler. Because A only uses the public API, C can replace it later without any
change to the backend.

## Consequences

- Two servers run side by side: the backend (8000) and the booking page (8501).
- A new public endpoint, `GET /business`, gives the page the company name, currency, time zone,
  headline and contact details. Admins change them under Settings.
- To the backend, all customers come from the address of the booking page. The page therefore passes on
  the address of each customer, so that the limits per visitor work (ADR-0013).
- The page remembers no services, settings or free times: it asks the API on every click. At first
  it kept them for a minute, and then offered a service that an admin had just switched off. An
  open page asks again every 15 seconds, and is redrawn only if something changed.
- Before booking, the page checks that service and price are still the ones the customer saw.

## One step at a time

At first, all steps were on the page at once. On a phone it was 3,800 pixels long: after choosing a
service, the free times were far below, and the button to book was at the very end.

- **One step is open.** A finished one folds into a single line with a link to change it, and the next
  one opens in the same place. The page scrolls only if that place is not in view.
- **Which step is open is not stored.** It follows from what was chosen, so a time that somebody else
  takes, or a service that is switched off, opens the right step again by itself.
- **A week is always complete.** Days without free times are grey, instead of missing.
- **Customers who were here before** check their details in one line and only describe the problem.
- **On a phone** the menu is at the bottom, near the thumb.

## Every click is one movement

Streamlit sends a changed page piece by piece and removes the old pieces at the end. In between, the
customer saw both: old cards squeezed next to the new line, an empty step, and then the page scrolled.
One click showed about 25 different layouts within half a second.

- **The browser holds the old page** until the new one is complete, and then glides to it, including the
  scrolling (`smooth.js`, with the View Transitions of the browser). A click now shows two layouts: the
  old one and the new one. It waits 1.5 seconds at most.
- **A step always has the same boxes,** whatever its state (`steps.py`). So browsers without View
  Transitions show no squeezed cards either.
- **Typing is never held.** Only clicks and the Enter key are.
- **Customers who asked their device for less motion** see the new page at once.

## Action items

1. [x] Booking form, confirmation, and view, move and cancel
2. [x] Log in and see all bookings (ADR-0009)
3. [x] Limits per visitor (ADR-0013)
4. [ ] HTTPS before going live
