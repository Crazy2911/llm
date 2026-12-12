#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR/backend"

if [ ! -d ".venv" ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
  .venv/bin/python -m spacy download en_core_web_sm || true
fi

export PYTHONPATH="$ROOT_DIR/backend"
PORT="${PORT:-8001}"
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --reload
