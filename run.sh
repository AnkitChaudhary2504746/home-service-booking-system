#!/usr/bin/env bash
# Starts everything for development: ./run.sh
# Ctrl+C stops everything again, except the database.
set -euo pipefail
cd "$(dirname "$0")"

fail() {
  echo "$1" >&2
  exit 1
}

[ -x .venv/bin/python ] || fail "The .venv folder is missing. See 'Setup' in README.md."
[ -f .env ] || fail "The .env file is missing. See 'Setup' in README.md."

# Mailpit is only needed while .env sends the emails to it.
use_mailpit=false
if grep -q '^SMTP_PORT=1025' .env && grep -q '^EMAIL_DELIVERY=smtp' .env; then
  command -v mailpit >/dev/null || fail "Mailpit is missing. Install it with: brew install mailpit"
  use_mailpit=true
fi

# The WhatsApp assistant is optional: it starts once its settings are in .env.
use_whatsapp=false
if grep -q '^WHATSAPP_TOKEN=.' .env && grep -q '^GEMINI_API_KEY=.' .env; then
  command -v ngrok >/dev/null || fail "ngrok is missing. Install it with: brew install --cask ngrok"
  use_whatsapp=true
fi

ports="8000 8501"
if $use_mailpit; then ports="$ports 1025 8025"; fi
if $use_whatsapp; then ports="$ports 8002 4040"; fi
for port in $ports; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null; then
    fail "Port $port is already in use. Press Ctrl+C in the terminal where it runs, then try again."
  fi
done

database_works() {
  problem=$(.venv/bin/python -c "from app.core.database import engine; engine.connect().close()" 2>&1)
}

# With Postgres.app, the database can be started from here. It keeps running after Ctrl+C.
if ! database_works; then
  postgres=/Applications/Postgres.app/Contents/Versions/latest/bin/pg_ctl
  data=$(ls -d "$HOME/Library/Application Support/Postgres/"var-* 2>/dev/null | sort -V | tail -1 || true)
  if [ -x "$postgres" ] && [ -n "$data" ]; then
    echo "Starting PostgreSQL..."
    # After a crash of the computer, PostgreSQL leaves its lock file behind. If another program now
    # has the process number in it, PostgreSQL thinks that it already runs, and never starts again.
    # The file is only moved, and only if no PostgreSQL runs at all.
    lock="$data/postmaster.pid"
    if [ -f "$lock" ] && ! pgrep -x postgres >/dev/null &&
      ! ps -o command= -p "$(head -1 "$lock")" | grep -q postgres; then
      mv "$lock" "$lock.old"
    fi
    "$postgres" start -w -t 30 -D "$data" -l "$data/postgresql.log" >/dev/null ||
      tail -3 "$data/postgresql.log" >&2
  fi
  database_works || fail "$(echo "$problem" | grep -v '^(Background' | tail -3)

The database does not answer. Start PostgreSQL, then try again. If it is running, check
DATABASE_URL in .env. See 'If something does not work' in README.md."
fi

pids=()
stop_all() {
  trap - EXIT INT TERM
  echo
  echo "Stopping everything..."
  kill "${pids[@]}" ${whatsapp_pids:-} 2>/dev/null || true
  wait 2>/dev/null || true
}
trap stop_all EXIT
trap 'exit 0' INT TERM

if $use_mailpit; then
  mailpit --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025 --disable-version-check --quiet &
  pids+=($!)
fi
.venv/bin/python -m uvicorn app.main:app --reload --reload-dir app &
pids+=($!)
.venv/bin/python -m streamlit run streamlit_app.py &
pids+=($!)
# Kept apart: if WhatsApp has a problem, everything else goes on.
whatsapp_pids=""
if $use_whatsapp; then
  # Without a log of every address, because Meta sends the verify token in one of them.
  .venv/bin/python -m uvicorn assistant.main:app --port 8002 --no-access-log \
    --reload --reload-dir assistant &
  whatsapp_pids="$!"
  ngrok http 8002 --log stdout --log-level error &
  whatsapp_pids="$whatsapp_pids $!"
fi

answers() {
  curl -fs -m 2 -o /dev/null "$1"
}

# Show the links once the backend and the booking page answer.
for _ in $(seq 60); do
  if answers http://127.0.0.1:8000/health && answers http://127.0.0.1:8501/_stcore/health; then
    echo
    echo "  Booking page  http://127.0.0.1:8501"
    echo "  Admin page    http://127.0.0.1:8000/admin"
    echo "  API docs      http://127.0.0.1:8000/docs"
    if $use_mailpit; then echo "  Emails        http://localhost:8025"; fi
    if $use_whatsapp; then
      for _ in $(seq 20); do answers http://127.0.0.1:8002/health && break; sleep 0.5; done
      .venv/bin/python -m assistant.connect || true
    fi
    echo
    echo "  Press Ctrl+C to stop everything."
    echo
    break
  fi
  sleep 0.5
done

# If one of them ends by itself, stop the others too, so that the problem is noticed.
while true; do
  for pid in "${pids[@]}"; do
    kill -0 "$pid" 2>/dev/null || exit 1
  done
  for pid in $whatsapp_pids; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "WhatsApp has stopped. Everything else goes on. The reason is above." >&2
      kill $whatsapp_pids 2>/dev/null || true
      whatsapp_pids=""
      break
    fi
  done
  sleep 1
done
