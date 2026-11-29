#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

HOST="${PHAGERAG_MCP_HOST:-127.0.0.1}"
PORT="${PHAGERAG_MCP_PORT:-19682}"

: "${DOMAIN_KG_PHAGERAG_MCP_TOKEN:?Set a private standalone MCP bearer token}"
export DOMAIN_KG_PHAGERAG_ONLY=true
export DOMAIN_KG_PHAGERAG_API_URL="${DOMAIN_KG_PHAGERAG_API_URL:-http://127.0.0.1:19681}"
export DOMAIN_KG_PUBLIC_URL="${DOMAIN_KG_PUBLIC_URL:-http://${HOST}:${PORT}}"
export PYTHONPATH="${ROOT_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"
export NO_PROXY="${NO_PROXY:-127.0.0.1,localhost}"
export no_proxy="${no_proxy:-127.0.0.1,localhost}"

exec "${ROOT_DIR}/.venv/bin/uvicorn" \
  --factory domain_kg.app:create_app \
  --host "$HOST" \
  --port "$PORT"
