# Home Service Booking System

Book home services online. Three parts work together:

- the **backend** (FastAPI and PostgreSQL) with all rules, on port 8000
- the **admin page** (React), at `/admin` on the same port
- the **booking page for customers** (Streamlit), on port 8501

All business data is managed by admins; none of it is fixed in code.

Design decisions:

- [ADR-0001: Backend architecture](docs/adr/0001-backend-architecture.md)
- [ADR-0002: How providers link to services, categories and skills](docs/adr/0002-provider-services-and-skills.md)
- [ADR-0003: How provider availability is stored and calculated](docs/adr/0003-provider-availability.md)
- [ADR-0004: How bookings are created and kept free of conflicts](docs/adr/0004-bookings.md)
- [ADR-0005: Emails and customer verification](docs/adr/0005-emails-and-customer-verification.md)
- [ADR-0006: Admin login](docs/adr/0006-admin-login.md)
- [ADR-0007: The admin page](docs/adr/0007-admin-page.md)
- [ADR-0008: The booking page for customers](docs/adr/0008-booking-page.md)
- [ADR-0009: Customer accounts](docs/adr/0009-customer-accounts.md)
- [ADR-0010: Roles for the admin side](docs/adr/0010-roles.md)
- [ADR-0011: Jobs of a provider who cannot come](docs/adr/0011-providers-who-cannot-come.md)
- [ADR-0012: Bookings are confirmed at once, and customers see who comes](docs/adr/0012-confirmed-at-once.md)
- [ADR-0013: Limits per visitor](docs/adr/0013-limits-per-visitor.md)
- [ADR-0014: Customers need an account to book](docs/adr/0014-account-needed-to-book.md)
- [ADR-0015: Checking what people type](docs/adr/0015-checking-what-people-type.md)

## Structure

```
app/
  main.py               creates the app and connects the modules
  web.py                serves the built web pages
  core/                 shared by every module
    config.py           settings from .env
    database.py         database connection and sessions
    exceptions.py       business errors -> HTTP responses
    schemas.py          pagination and other shared schemas
    access_codes.py     emailed codes and the access tokens they are swapped for
    rate_limits.py      how often one visitor may book, log in or ask for a code
  modules/
    catalog/            categories and services
      router.py         HTTP endpoints
      schemas.py        input and output validation
      service.py        business rules
      repository.py     database queries
      models.py         database tables
    providers/          service providers (same five files)
    availability/       working hours and time off (same five files)
      slots.py          the free-slot calculation
    customers/          customer details (same five files)
    bookings/           booking form, status, reschedule, history (same five files)
      schedule.py       booked times, read by availability
      absence.py        hands over the jobs of a provider who cannot come
    accounts/           customers log in, see all their bookings and details (same five files)
    self_service/       customers open one booking with its Booking ID (same five files)
    notifications/      emails and their wording (same five files)
      templates.py      filling in the placeholders
      sender.py         SMTP or the local test inbox
      worker.py         sends waiting emails in the background
      cli.py            switches on real emails
    admins/             admin accounts and login (same five files)
      security.py       password hashing and login tokens
      dependencies.py   the checks that protect every admin endpoint
      cli.py            creates the first admin
    roles/              what each role may see and change (same five files)
    business/           company-wide settings (same five files)
migrations/             versioned database changes
tests/                  mirrors app/modules, plus the booking page
run.sh                  starts everything for development
streamlit_app.py        starts the booking page for customers
customer_site/          the booking page; it only uses the public API
  main.py               the page itself: header, menu and the chosen view
  views/                one file per page: book, account, profile, one_booking
  session.py            who is logged in
  login_cookie.py       keeps them logged in after a reload
  login_form.py         log in or register with an emailed code
  booking_details.py    one booking, and moving or cancelling it
  live.py               refreshes an open page when an admin changes something
  steps.py              the steps of the booking form: one open, finished ones folded
  time_picker.py        choose a day and a free time
  calendar_file.py      a visit as a calendar file
  form_fields.py        fields about a person and their error messages
  checks.py             what is wrong with what a customer typed
  fields.js             what can be typed into a field
  api.py                calls to the backend
  formatting.py         prices, times and texts
  theme.py, theme.css   header, job ticket and styles
  smooth.js             makes every click one calm movement
  static/               fonts
.streamlit/config.toml  its address, colours and fonts
web/                    the web pages (React and TypeScript)
  src/
    api/                calls to the backend; schema.ts is generated from it
    lib/                times, weekly hours, money, checks for every field
    ui/                 buttons, forms and windows for every page
    admin/              the admin page: one file per screen in pages/
```

## Setup

Requires Python 3.13, Node.js 22 or newer, and a running PostgreSQL with two databases:
`home_service` and `home_service_test`.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the printed text after `SECRET_KEY=` in `.env`. Then create the tables and the first admin:

```bash
alembic upgrade head
python -m app.modules.admins.cli
```

Run the last command again whenever an admin forgets their password. Then build the web pages:

```bash
npm --prefix web install
npm --prefix web run build
```

If the folder path contains a `:`, Python refuses the first command. Run these three
instead, then continue from `source`. The environment ends up in the project, and the link
gives it a path without `:`, so keep the link:

```bash
python3.13 -m venv ~/.venvs/home-service
mv ~/.venvs/home-service .venv
ln -s "$PWD/.venv" ~/.venvs/home-service
```

## Run

One command starts the backend, the booking page and, if `.env` uses it, Mailpit:

```bash
./run.sh
```

`Ctrl+C` stops them all. To start only the backend with the admin page:

```bash
uvicorn app.main:app --reload --reload-dir app
```

- Admin page: http://127.0.0.1:8000/admin
- API documentation: http://127.0.0.1:8000/docs

## Log in as admin

Open the admin page and log in with the account you created. A login lasts 8 hours. After 5 wrong
passwords, you have to wait up to 5 minutes. This counts only for your own internet address, so a
stranger who knows your email cannot lock you out.

To try the API itself, open the API documentation, click **Authorize** and use the "Admin login"
form: your email goes in `username`; leave `client_id` and `client_secret` empty.

### Roles

On the **Team** page, admins add people and give each one a role. A role says for every area
(bookings, customers, providers, services, emails, settings) whether its people have no access, can
view, or can manage. A change counts at once.

- **Admin** can do everything, and only admins see the Team page. This role cannot be changed.
- **HR** is a starting point: change it, delete it, or add your own roles.

### From booking to visit

| Status | What it means | Next step |
|---|---|---|
| Confirmed | A customer booked. The time is reserved, and a provider is chosen. | Click **Start job** on the day of the visit |
| In progress | The provider is there. Not possible before the day of the visit. | Click **Complete job** |
| Completed, Cancelled | It is over. | |

Customers see the same status and the name of the provider. If you choose another provider, they get
an email. A job that nobody started on time gets the label **Late to start**, until you start, move or
cancel it. **Pending** is optional: set it by hand if you want to call the customer first.

Visits can be booked up to 90 days ahead. Change this under **Settings**; it also counts for your own
team and for moving a visit. Bookings that already exist stay.

### When a provider cannot come

Add time off on the provider's page, shorten their weekly hours, take a service away from them, or
deactivate them. If that leaves jobs behind, you first see what happens:

1. A provider who is free at the same time gets the job. The customer gets an email with the name.
2. If nobody is free, the customer gets an email and chooses a new time on the booking page.
3. If no other provider does this service at all, the customer is not asked, because there is no time
   to choose from. Add the service to somebody, or cancel the booking.

If the provider can come after all, customers who were asked get an email that the time stays.

Until then, the booking is marked "Needs a new time", and **Today** reminds you of it.

## Booking page for customers

`./run.sh` starts it. To start it alone, in a second terminal while the backend runs:

```bash
source .venv/bin/activate && streamlit run streamlit_app.py
```

Then open http://127.0.0.1:8501. Changes by an admin show up on the next click, and on an open
page within 15 seconds. The headline, the contact details and all services come from the admin page.
The page finds the backend through `BASE_URL` in `.env`.

Customers can:

- **look at** services, prices and free times without logging in
- **log in or register** with their email address and a code sent to it; there is no password
- **book a visit** in three steps, only with an account; what they chose stays while they log in
- **add the visit to the calendar** of their phone or computer
- see **all their bookings**, also earlier ones made with the same email address
- **move or cancel** a visit, and change their name, number and address
- open one booking with its Booking ID and an emailed code, without logging in; useful after booking on
  the phone

A login lasts 30 days, or until they log out.

## Emails

By default nothing is sent: read the emails on the admin page under **Emails**.

### Test with Mailpit

[Mailpit](https://mailpit.axllent.org) is a mail server for testing. It catches every email on your
own computer, so nothing reaches a customer. Install it once with `brew install mailpit` and set
this in `.env`:

```
EMAIL_DELIVERY=smtp
EMAIL_FROM=bookings@example.com
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
SMTP_SECURITY=none
```

Then `./run.sh` starts it too, and you read the emails at http://localhost:8025. To start it alone:

```bash
mailpit --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025 --disable-version-check
```

### Send real emails

Put your mail server in `.env`:

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
```

Then run this and restart the server. It asks for your address and password, sends you a test
email, and saves the login in `.env` only if that worked:

```bash
python -m app.modules.notifications.cli
```

Gmail needs an *app password*, not your normal one. If the user name of your mail server is not
your address, change `SMTP_USERNAME` in `.env` yourself. Never commit `.env`: it contains
passwords and the secret key.

## Test

```bash
pytest
npm --prefix web test
```

## Change the web pages

```bash
npm --prefix web run dev
```

While this runs next to the backend, every saved change is built within a second: refresh the
admin page to see it. At the end, run `npm --prefix web run build`, which also checks the types.
When the API changed, run `npm --prefix web run types` first, so that TypeScript finds every place
that no longer fits.

## Endpoints

Everything under `/api/v1/admin` needs an admin login and a role that allows it (`ADMIN_AREAS` in
`app/main.py`). Everything under `/api/v1/me` needs a
customer login, except the two steps to log in.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/auth/login` | Admins: log in |
| GET | `/api/v1/admin/me` | Who am I, and what does my role allow? |
| POST | `/api/v1/admin/me/logout` | Log out: the token stops working at once |
| POST | `/api/v1/admin/me/password` | Change your own password |
| GET, POST | `/api/v1/admin/admins` | List or add admins |
| PATCH | `/api/v1/admin/admins/{id}` | Rename, change the role, activate, deactivate or set a new password |
| GET, POST | `/api/v1/admin/roles` | List or add roles |
| PATCH, DELETE | `/api/v1/admin/roles/{id}` | Change or delete a role |
| POST | `/api/v1/admin/categories` | Create a category |
| GET | `/api/v1/admin/categories` | List all categories |
| PATCH | `/api/v1/admin/categories/{id}` | Rename, activate or deactivate |
| POST | `/api/v1/admin/services` | Create a service |
| GET | `/api/v1/admin/services` | List all services |
| GET | `/api/v1/admin/services/{id}` | View one service |
| PATCH | `/api/v1/admin/services/{id}` | Update, activate or deactivate |
| POST | `/api/v1/admin/providers` | Register a provider |
| GET | `/api/v1/admin/providers` | List providers; filter by service, category or status |
| GET | `/api/v1/admin/providers/{id}` | View one provider |
| PATCH | `/api/v1/admin/providers/{id}` | Update details, skills, services or status |
| GET, PUT | `/api/v1/admin/providers/{id}/working-hours` | View or replace the weekly hours |
| GET, POST | `/api/v1/admin/providers/{id}/time-off` | List or add time off; jobs in it are handed over |
| POST | `/api/v1/admin/providers/{id}/time-off/preview` | What would happen to the jobs in this time? |
| POST | `/api/v1/admin/providers/{id}/preview` | What would a change, such as a deactivation, do to their jobs? |
| POST | `/api/v1/admin/providers/{id}/working-hours/preview` | What would new hours do to their jobs? |
| POST | `/api/v1/admin/providers/{id}/solve-jobs` | Look again for somebody who is free |
| DELETE | `/api/v1/admin/providers/{id}/time-off/{time_off_id}` | Remove time off |
| GET | `/api/v1/admin/services/{id}/available-providers` | Who is free at an exact time |
| GET | `/api/v1/admin/provider-days` | Working time and time off of all providers on one day |
| GET, POST | `/api/v1/admin/customers` | List, search or add customers |
| GET, PATCH | `/api/v1/admin/customers/{id}` | View or update a customer; the email is their login and cannot change |
| GET | `/api/v1/admin/bookings` | List bookings; filter by status, day, customer, provider or service, or only late ones |
| POST | `/api/v1/admin/bookings` | Book for a customer on the phone; no limit per visitor |
| GET | `/api/v1/admin/bookings/{booking_id}` | One booking with its history |
| POST | `/api/v1/admin/bookings/{booking_id}/status` | Change the status, including cancelling |
| GET | `/api/v1/admin/bookings/{booking_id}/available-slots` | Times to which it can move |
| POST | `/api/v1/admin/bookings/{booking_id}/reschedule` | Move to another time |
| POST | `/api/v1/admin/bookings/{booking_id}/assign` | Give to another provider |
| GET | `/api/v1/admin/emails` | The outbox; with local delivery, your test inbox |
| POST | `/api/v1/admin/emails/{id}/retry` | Send a failed email again |
| GET | `/api/v1/admin/email-delivery` | Are emails really sent, or kept in the test inbox? |
| GET | `/api/v1/admin/email-templates` | The wording of every email |
| PATCH | `/api/v1/admin/email-templates/{kind}` | Change the wording or switch an email off |
| GET, PATCH | `/api/v1/admin/settings` | Company name, time zone, currency, slot spacing, notice for changes, how far ahead visits can be booked, country code and length of mobile numbers, texts and contact details of the booking page |
| GET | `/api/v1/business` | Customers: company name, contact details and texts of the booking page |
| GET | `/api/v1/categories` | Customers: list active categories |
| GET | `/api/v1/services` | Customers: list active services |
| GET | `/api/v1/services/{id}` | Customers: view one active service |
| GET | `/api/v1/services/{id}/available-slots` | Customers: free times on one day |
| POST | `/api/v1/bookings/{booking_id}/access-code` | Customers: get a code by email |
| POST | `/api/v1/bookings/{booking_id}/access-token` | Customers: swap the code for an access token |
| GET | `/api/v1/bookings/{booking_id}` | Customers: view their booking (token needed) |
| GET | `/api/v1/bookings/{booking_id}/available-slots` | Customers: times to which it can move (token needed) |
| POST | `/api/v1/bookings/{booking_id}/reschedule` | Customers: move it (token needed) |
| POST | `/api/v1/bookings/{booking_id}/cancel` | Customers: cancel it (token needed) |
| POST | `/api/v1/me/login-code` | Customers: get a login code by email |
| POST | `/api/v1/me/login` | Customers: swap the code for an access token |
| POST | `/api/v1/me/logout` | Customers: end the login |
| GET | `/api/v1/me` | Customers: email address and details |
| PUT | `/api/v1/me/profile` | Customers: register, or change name, number and address |
| POST | `/api/v1/me/bookings` | Customers: submit the booking form; confirmed at once |
| GET | `/api/v1/me/bookings` | Customers: all their bookings, upcoming or past |
| GET | `/api/v1/me/bookings/{booking_id}` | Customers: one of their bookings |
| GET | `/api/v1/me/bookings/{booking_id}/available-slots` | Customers: times to which it can move |
| POST | `/api/v1/me/bookings/{booking_id}/reschedule` | Customers: move it |
| POST | `/api/v1/me/bookings/{booking_id}/cancel` | Customers: cancel it |

### Limits per visitor

| What | Limit for one internet address |
|---|---|
| Book on the booking page | 10 an hour |
| Ask for an emailed code | 10 an hour |
| Try an emailed code | 30 an hour |
| Try to log in as admin | 20 in 15 minutes, and 5 wrong passwords in 5 minutes for one account |

After that, the API answers `429` and says how long to wait. To start again at once while you test on
your own computer, empty the table: `psql home_service -c "DELETE FROM visitor_requests"`.

### Before deployment

- Use HTTPS, with a web server such as Nginx in front of the backend and the booking page.
- That server must add the visitor's address to `X-Forwarded-For`, for both. Otherwise all visitors look like
  one, and share the limits.
- The backend and the booking page believe this header only from their own computer. If the web server or the
  booking page runs on another one, put its address into the environment variable
  `FORWARDED_ALLOW_IPS`, for example `127.0.0.1,10.0.0.5`. Never use `*`: then anybody could invent an
  address.
