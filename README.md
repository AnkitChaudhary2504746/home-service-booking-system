# Home Service Booking System

A website where customers book home services, such as a plumber or an AC repair, and a company
manages the bookings.

| Part | What it is | Address |
|---|---|---|
| Booking page | Customers book, move and cancel visits | http://127.0.0.1:8501 |
| Admin page | The company manages services, providers and bookings | http://127.0.0.1:8000/admin |
| API | All the rules and data (FastAPI and PostgreSQL) | http://127.0.0.1:8000/docs |
| WhatsApp assistant | Customers book, move and cancel visits in the chat, and an AI answers questions (optional) | see [CLOUD.md](CLOUD.md#whatsapp-assistant) |

This page shows how to run it on your computer. For everything else (structure, features, all
endpoints, design decisions), read [CLOUD.md](CLOUD.md).

## What you need

| Program | Check that you have it |
|---|---|
| Python 3.13 | `python3.13 --version` |
| Node.js 22 or newer | `node --version` |
| PostgreSQL, running | `pg_isready` |
| Git | `git --version` |

The commands below are for Mac and Linux. On Windows, use
[WSL](https://learn.microsoft.com/windows/wsl/install).

## Setup

You do this only once. Run all commands in the same terminal, one after the other.

**1. Get the code**

```bash
git clone https://github.com/AnkitChaudhary2504746/home-service-booking-system.git
cd home-service-booking-system
```

**2. Install the Python packages**

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

**3. Create the database**

```bash
createdb home_service
```

**4. Create your settings file**

The second command writes a new secret key into it.

```bash
cp .env.example .env
python -c "import secrets, pathlib; p = pathlib.Path('.env'); p.write_text(p.read_text().replace('SECRET_KEY=\n', 'SECRET_KEY=' + secrets.token_urlsafe(48) + '\n'))"
```

Does your PostgreSQL need a user name and password? Then change this line in `.env`:

```
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/home_service
```

**5. Create the tables and your admin account**

The second command asks for your email, name and a password.

```bash
alembic upgrade head
python -m app.modules.admins.cli
```

**6. Build the admin page**

```bash
npm --prefix web install
npm --prefix web run build
```

## Run

```bash
./run.sh
```

This starts everything and prints the addresses: the backend with the admin page, the booking page
and, if `.env` has their settings, Mailpit and the WhatsApp assistant. With
[Postgres.app](https://postgresapp.com), it also starts the database. Press `Ctrl+C` to stop; only the
database keeps running.

## First steps

The database is empty at first, so there is nothing to book yet.

1. Open http://127.0.0.1:8000/admin and log in with the account from step 5.
2. **Services:** click **Categories** and add one, then click **Add service**.
3. **Providers:** click **Add provider** and choose the services this person does.
4. Open the provider and set their **Weekly hours**.
5. Open http://127.0.0.1:8501, choose a service and a time, and log in with any email address. The
   code is on the admin page under **Emails**. Then book the visit.

**Where are the emails?** Nothing is really sent. You find every email, also the login codes for
customers, on the admin page under **Emails**. [CLOUD.md](CLOUD.md#emails) shows how to send real
ones.

## Get the newest version

```bash
git pull
source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
npm --prefix web install
npm --prefix web run build
```

## Run the tests

The tests use their own database. Create it once:

```bash
createdb home_service_test
```

```bash
pytest
npm --prefix web test
```

## If something does not work

| Problem | Solution |
|---|---|
| `Port 8000 is already in use` | It is still running in another terminal. Press `Ctrl+C` there. |
| `connection refused` on port 5432 | PostgreSQL is not running. Start it and try again. |
| `WhatsApp not connected` | The reason is next to it. The token from the page of your app at Meta expires soon: create a new one and put it into `.env`. |
| `database "home_service" does not exist` | Do step 3 again. |
| `role "..." does not exist` or `password authentication failed` | Put your PostgreSQL user and password into `.env`, see step 4. |
| `createdb: command not found` | PostgreSQL is not in your `PATH`. With Postgres.app: `export PATH="/Applications/Postgres.app/Contents/Versions/latest/bin:$PATH"` |
| `secret_key` error at the start | `SECRET_KEY` in `.env` is empty. Do step 4 again. |
| The admin page says "Not built yet" | Do step 6. |
| `Refusing to create a venv ... because it contains the PATH separator :` | The folder path contains a `:`. Move the project to another folder. |
| Forgot the admin password | Run `python -m app.modules.admins.cli` with the same email. |
