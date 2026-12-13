#!/bin/sh
set -e
echo "[RODE CRM] DB 마이그레이션"
alembic upgrade head
if [ "${DEMO_MODE:-true}" = "true" ] && [ "${SEED_ON_START:-true}" = "true" ]; then
  echo "[RODE CRM] 데모 데이터 확인 (비어 있을 때만 생성)"
  python -m app.demo.seed --if-empty
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
