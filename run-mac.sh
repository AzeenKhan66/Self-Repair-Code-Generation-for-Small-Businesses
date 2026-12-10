#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"

case "${1:-start}" in
  setup)
    python_bin="${PYTHON:-python3.12}"
    if ! command -v "$python_bin" >/dev/null 2>&1; then
      printf 'Install Python 3.12 or set PYTHON to your Python 3.12 executable.\n' >&2
      exit 1
    fi
    if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
      printf 'Install Node.js 24 with npm, then run setup again.\n' >&2
      exit 1
    fi
    "$python_bin" -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    npm --prefix frontend ci
    npm --prefix frontend run build
    if [ ! -e .env ]; then
      (umask 077; cp .env.example .env)
    fi
    printf 'Setup complete. Run bash run-mac.sh to start SRDS Studio.\n'
    ;;
  start)
    if [ ! -x .venv/bin/python ] || [ ! -f frontend/dist/index.html ]; then
      printf 'Run bash run-mac.sh setup first.\n' >&2
      exit 1
    fi
    printf 'SRDS Studio: http://127.0.0.1:8000/\n'
    exec .venv/bin/python -m scripts.launch
    ;;
  *)
    printf 'Usage: bash run-mac.sh [setup|start]\n' >&2
    exit 2
    ;;
esac
