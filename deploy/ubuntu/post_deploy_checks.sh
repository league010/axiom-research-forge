#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKEND_URL="${BACKEND_URL:-http://127.0.0.1:18081}"
WEB_URL="${WEB_URL:-http://127.0.0.1:5173}"

echo "[post-check] docker compose status"
docker compose -f "${COMPOSE_FILE}" ps

echo "[post-check] backend health"
curl -fsS "${BACKEND_URL}/api/crypto/health"
echo

echo "[post-check] environment status"
curl -fsS "${BACKEND_URL}/api/crypto/environment/status"
echo

echo "[post-check] environment summary"
curl -fsS "${BACKEND_URL}/api/crypto/environment/status" | grep -E '"status"|"llm_chat_probe"|"llm_embedding_probe"|"binance_public"|"binance_spot_demo"|"binance_spot_testnet"|"binance_testnet"' || true
echo

echo "[post-check] web root"
curl -fsS "${WEB_URL}" >/dev/null

echo "[post-check] backend logs (tail)"
docker compose -f "${COMPOSE_FILE}" logs --tail=50 backend

echo "[post-check] worker logs (tail)"
docker compose -f "${COMPOSE_FILE}" logs --tail=50 worker
