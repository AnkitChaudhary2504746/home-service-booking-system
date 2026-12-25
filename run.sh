#!/usr/bin/env bash
# Starts everything for development: ./run.sh
# Ctrl+C stops everything again.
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

ports="8000 8501"
if $use_mailpit; then ports="$ports 1025 8025"; fi
for port in $ports; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null; then
    fail "Port $port is already in use. Press Ctrl+C in the terminal where it runs, then try again."
  fi
done

pids=()
stop_all() {
  trap - EXIT INT TERM
  echo
  echo "Stopping everything..."
  kill "${pids[@]}" 2>/dev/null || true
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

# Show the links once the backend and the booking page answer.
for _ in $(seq 60); do
  if curl -fs -o /dev/null http://127.0.0.1:8000/health &&
    curl -fs -o /dev/null http://127.0.0.1:8501/_stcore/health; then
    echo
    echo "  Booking page  http://127.0.0.1:8501"
    echo "  Admin page    http://127.0.0.1:8000/admin"
    echo "  API docs      http://127.0.0.1:8000/docs"
    if $use_mailpit; then echo "  Emails        http://localhost:8025"; fi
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
  sleep 1
done
