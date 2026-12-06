#!/usr/bin/env sh
set -eu

export DB_PATH="${DB_PATH:-/tmp/hisaab.db}"
export UPLOADS_DIR="${UPLOADS_DIR:-/tmp/uploads}"
export DEMO_MODE="${DEMO_MODE:-1}"
export SIE_CACHE_ONLY="${SIE_CACHE_ONLY:-1}"
export MUNIM_API_TOKEN="${MUNIM_API_TOKEN:-dev-munim-secret}"
export API_URL="http://127.0.0.1:8000"
WEB_PORT="${PORT:-3000}"

mkdir -p "$(dirname "$DB_PATH")" "$UPLOADS_DIR"

uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1 &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

i=0
while [ "$i" -lt 40 ]; do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health?deep=1', timeout=2)" 2>/dev/null; then
    break
  fi
  if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "uvicorn exited prematurely" >&2
    exit 1
  fi
  i=$((i + 1))
  sleep 0.5
done

cd /app/console
exec ./node_modules/.bin/next start -H 0.0.0.0 -p "$WEB_PORT"
