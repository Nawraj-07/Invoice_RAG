#!/usr/bin/env bash
# One-time host prep for CA-Agent compose (Linux/VPS).
set -euo pipefail

DATA_DIR="${HOST_DATA_ROOT:-/opt/finaxis/data}"

echo "==> Creating external Docker volumes"
docker volume create rag_bot_postgres_storage
docker volume create rag_bot_qdrant_storage

echo "==> Ensuring data directory exists: $DATA_DIR"
mkdir -p "$DATA_DIR"

echo ""
echo "Add to project .env if missing:"
echo "  HOST_DATA_ROOT=$DATA_DIR"
echo ""
echo "In gateway/.env set:"
echo "  GATEWAY_PUBLIC_URL=http://localhost:8910"
echo "  (or https://ca.capractice.ai in production)"
echo ""
echo "Then: docker compose up -d --build"
echo "Check:  curl -s http://127.0.0.1:8910/health"
echo "        curl -s http://127.0.0.1:8911/health"
