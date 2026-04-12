#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKEND_URL="${BACKEND_URL:-http://127.0.0.1:18081}"
WEB_URL="${WEB_URL:-http://127.0.0.1:5173}"
VERIFY_PAYLOAD="${VERIFY_PAYLOAD:-{\"run_frontend_build\":false,\"binance_public_probe\":true,\"binance_spot_demo_probe\":true,\"binance_spot_testnet_probe\":true,\"binance_testnet_probe\":false,\"live_llm_probe\":true,\"live_embedding_probe\":true}}"

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "missing required command: $1" >&2
    exit 1
  fi
}

require_cmd docker
require_cmd curl
require_cmd stat

if [[ ! -f .env ]]; then
  echo "missing .env in ${ROOT_DIR}" >&2
  exit 1
fi

ENV_PERM="$(stat -c '%a' .env)"
if [[ "${ENV_PERM}" != "600" ]]; then
  echo "warning: .env permissions are ${ENV_PERM}, expected 600" >&2
fi

echo "[verify] validating compose file"
docker compose -f "${COMPOSE_FILE}" config >/dev/null

echo "[verify] starting production stack"
docker compose -f "${COMPOSE_FILE}" up -d postgres redis backend worker web

echo "[verify] waiting for backend health"
for attempt in $(seq 1 30); do
  if curl -fsS "${BACKEND_URL}/api/crypto/health" >/dev/null; then
    break
  fi
  sleep 3
  if [[ "${attempt}" == "30" ]]; then
    echo "backend health check failed" >&2
    exit 1
  fi
done

echo "[verify] waiting for web"
for attempt in $(seq 1 30); do
  if curl -fsS "${WEB_URL}" >/dev/null; then
    break
  fi
  sleep 3
  if [[ "${attempt}" == "30" ]]; then
    echo "web health check failed" >&2
    exit 1
  fi
done

echo "[verify] backend environment status"
curl -fsS -X POST "${BACKEND_URL}/api/crypto/environment/verify" \
  -H "Content-Type: application/json" \
  -d "${VERIFY_PAYLOAD}" >/dev/null
curl -fsS "${BACKEND_URL}/api/crypto/environment/status" >/dev/null

echo "[verify] compose services"
docker compose -f "${COMPOSE_FILE}" ps

echo "[verify] completed"
