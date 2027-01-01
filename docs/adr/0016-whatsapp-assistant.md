# ADR-0016: The WhatsApp assistant

**Status:** Accepted
**Date:** 2027-01-01
**Deciders:** Project owner (chose Gemini, and the login with an emailed code)

## Context

Customers want to ask questions and book on WhatsApp, without the website. The client has one hard rule:
the AI must never invent a price, a free time or a booking. It has to check everything through the
existing API.

## Decision

**The assistant is an app of its own that only uses the public API,** like the booking page.

**Code leads through every step, and the AI only understands.** Booking, moving, cancelling, logging in and
changing details are fixed steps with lists and buttons. They work without the AI. What a customer types
goes to Gemini, which can do two things: answer a question, or open one of these steps.

Customers log in inside the chat with the emailed code of ADR-0009, and only when it is needed.

## Options considered

### Who leads the conversation

- **A: Fixed steps, and an AI for everything that is typed (chosen).** Fast, always the same, and a tap costs
  nothing at Google. The AI has no tool that books something, so a mistake or a trick cannot book either.
- **B: The AI asks for everything and then calls "create booking".** Feels natural, but it can forget a
  question, mix up details or take a wish for a yes.
- **C: Only lists and buttons.** Safe, but nobody can just write "my tap is leaking".

### How the AI gets its facts

- **A: Tools that call the API (chosen).** Always up to date, and the same rules as on the page.
- **B: RAG, a searchable copy of our data.** Made for many long documents. Our services are already in a
  database, and a copy would show old prices. **Revisit:** if there are long guides or questions and answers.
- **C: A framework such as LangChain.** Much to learn for a handful of tools, and harder to stop an answer
  before it is sent.

### Who the customer is

- **A: The emailed code (chosen).** Every booking belongs to an email address that was checked, as
  ADR-0014 asks for, and customers find their bookings from the page too. **Cons:** they need their mailbox
  once in 30 days.
- **B: The phone number of the chat.** No code needed. But customers are identified by email here, two
  can have the same number, and WhatsApp lets people hide it.

A Booking ID or a phone number that somebody types is never enough: the IDs count up, so anyone could
guess one.

## How it stays true and safe

- **Nothing is booked without a yes to a summary.** Each summary has a key of its own, and its button only
  works for exactly this one. If the price or the service changed in between, a new summary is shown.
- **Buttons stay in the chat for ever.** So each one contains what it is for, and the API is asked again
  whenever one is tapped. An old one shows what is possible today, and never repeats an action.
- **Every answer of the AI is checked** (`facts.py`). A price, a time or a Booking ID that the API did not
  return for this very message stops it. The AI gets one more try. Words alone, such as a wrong
  description, cannot be checked.
- **Email addresses, codes, names, numbers and addresses that we ask for never reach the AI.** Our code
  takes the answers. The AI only learns which step the customer is in.
- **The access token is stored encrypted,** with a key for each customer that is made from `SECRET_KEY` and
  their WhatsApp ID. The ID itself is only stored as a keyed hash. So a copy of the database logs nobody in.
- **Only Meta can send us messages:** every request has a signature that needs the app secret.
- **Only the assistant is public,** on a port of its own, not the backend or the admin page.
- **The limits of ADR-0013 count for each WhatsApp customer.** Nobody gets more than 40 answers of the AI or
  200 messages an hour.
- **Logs contain no messages, numbers, codes or tokens,** and the WhatsApp ID of a customer only scrambled.

## How it stays fast

- **A list of days is one request** (`available-days`). At first it was one for each day: 20 to show ten days,
  and 93 for a service that nobody does. Now it is 3 for a whole message, and the backend loads the hours,
  the time off and the bookings once for all days. The times of one day come from the same calculation, so
  both lists always agree.
- **Nothing is asked twice while one message is answered.** After that it is forgotten, so a change by an
  admin counts for the very next message.
- **The business settings are read once for each request,** and not every time a rule needs the time zone.

## Consequences

- **Easier:** a change by an admin counts for the very next message.
- **Harder:** we depend on Meta and Google. If one of them has a problem, customers get no answer, or a
  polite one that we cannot look it up.
- What was said is kept in memory only. A restart forgets a visit that somebody is just booking, but not the
  login, and the lists they already have still work.
- The fixed steps are in English. The AI answers in the customer's language.
- On the free tier of Gemini, Google may use the messages. **Before going live:** the paid tier, and a
  WhatsApp token that lasts.

## Action items

1. [x] Receive and answer messages
2. [x] Services, prices and free times
3. [x] Log in, see the own bookings, log out
4. [x] Book a visit, after a clear yes to a summary
5. [x] See, move and cancel visits, and change the own details
6. [ ] Updates about bookings on WhatsApp, when an admin changes something. Until then, they come by email
7. [ ] A mark in the admin page for bookings from WhatsApp
