#!/usr/bin/env bash
# MySQL은 Docker로, FastAPI는 현재 활성화한 가상환경에서 실행한다.
set -euo pipefail
cd "$(dirname "$0")"

# 같은 DB와 8000 포트를 쓰는 Docker API는 중지한다.
docker compose stop api
docker compose up -d --wait db

unset DATABASE_URL
set -a
source .env
set +a

python -m alembic upgrade head
exec python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
