#!/usr/bin/env bash
# One command for the whole app: backend and frontend.
#
#   ./start.sh            demo mode: recorded Sixt answers (works offline), AI if a key or a local model is there
#   ./start.sh --real     real Sixt offers (read only; confirming a booking stays blocked, see ALLOW_REAL_BOOKING)
#   ./start.sh --no-web   backend only
#   ./start.sh --docker   the same in two containers (docker compose; the first build downloads, later starts are fast)
#
# The gateway key is asked once, hidden, and lives only in this terminal. It is never written to a file.
# Everything below can be overridden from the outside, for example:  LLM_MODEL=claude-haiku-5.5 ./start.sh
set -euo pipefail
cd "$(dirname "$0")"

MODE=demo
WEB=1
DOCKER=0
for arg in "$@"; do
  case "$arg" in
    --real) MODE=real ;;
    --no-web) WEB=0 ;;
    --docker) DOCKER=1 ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (try --help)"; exit 2 ;;
  esac
done

PORT="${BACKEND_PORT:-8000}"

# --- Backend environment -------------------------------------------------------------------------------------
if [ "$DOCKER" = 0 ] && [ ! -x backend/.venv/bin/uvicorn ]; then
  echo "First start: creating the Python environment (needs internet once) ..."
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi

if [ -z "${SIXT_LLM_API_KEY:-}" ] && [ -t 0 ]; then
  read -rs -p "Gateway key (just Enter to skip: then only the local model or the rules run): " KEY
  echo
  [ -n "$KEY" ] && export SIXT_LLM_API_KEY="$KEY"
  unset KEY
fi

LOCAL_OLLAMA=0
curl -s -m 2 -o /dev/null http://localhost:11434/api/tags && LOCAL_OLLAMA=1

export LLM_JSON_MODE="${LLM_JSON_MODE:-1}"
export LLM_TEMPERATURE="${LLM_TEMPERATURE:-0}"
export LLM_TIMEOUT="${LLM_TIMEOUT:-120}"
export GAME_SECRET="${GAME_SECRET:-demo-secret}"   # keeps won bonuses valid across code reloads
export CORS_ORIGINS="${CORS_ORIGINS:-http://localhost:5173,http://127.0.0.1:5173}"
if [ -n "${SIXT_LLM_API_KEY:-}" ]; then
  export LLM_PROVIDER=gateway
  export LLM_MODEL="${LLM_MODEL:-gpt-4.1-mini}"
  [ "$LOCAL_OLLAMA" = 1 ] && export LLM_FALLBACK_MODEL="${LLM_FALLBACK_MODEL:-qwen2.5:3b}"
elif [ "$LOCAL_OLLAMA" = 1 ]; then
  export LLM_PROVIDER=gateway
  export LLM_BASE_URL="${LLM_BASE_URL:-http://localhost:11434/v1}"
  export LLM_MODEL="${LLM_MODEL:-qwen2.5:3b}"
fi
[ "$MODE" = real ] && export USE_MOCK_MCP=0

# --- Start ---------------------------------------------------------------------------------------------------
if [ "$DOCKER" = 1 ]; then
  echo "Docker: backend on :${PORT}, frontend on :5173 (Ctrl+C stops both). The key is passed from this terminal, never stored."
  exec docker compose up --build
fi

LOG="${TMPDIR:-/tmp}/sixtskibidi-backend.log"
(cd backend && exec .venv/bin/uvicorn app.main:app --port "$PORT") > "$LOG" 2>&1 &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT INT TERM

for _ in $(seq 1 60); do
  curl -s -m 1 -o /dev/null "http://localhost:$PORT/health" && break
  kill -0 "$BACKEND_PID" 2>/dev/null || { echo "The backend did not start. Log:"; tail -n 15 "$LOG"; exit 1; }
  sleep 0.5
done
curl -s -m 1 -o /dev/null "http://localhost:$PORT/health" || { echo "The backend did not answer. Log:"; tail -n 15 "$LOG"; exit 1; }

echo "Backend:  http://localhost:$PORT   (mode: $MODE; log: $LOG)"
grep -E "LLM enabled|No language model|skipping that model" "$LOG" | sed 's/^[0-9:]* [A-Z]* *sixtskibidi\.[a-z]*: /  AI: /' | head -n 3
[ "$MODE" = real ] && echo "  Real Sixt offers. Confirming a booking stays blocked unless you start with ALLOW_REAL_BOOKING=1."

if [ "$WEB" = 1 ]; then
  [ -d node_modules ] || { echo "First start: npm install ..."; npm install --silent; }
  echo "Frontend: http://localhost:5173   (Ctrl+C stops both)"
  npm run dev
else
  echo "Backend only. Ctrl+C stops it."
  wait "$BACKEND_PID"
fi
