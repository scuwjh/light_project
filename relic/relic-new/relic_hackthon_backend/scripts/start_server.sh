#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "缺少配置文件: ${ENV_FILE}" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

if [[ -z "${CHARABOARD_API_KEY:-}" ]]; then
  echo "环境变量 CHARABOARD_API_KEY 不能为空，请先在 .env 中配置。" >&2
  exit 1
fi

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8001}"

cd "${ROOT_DIR}"
exec poetry run uvicorn "relic_backend.main:app" --host "${HOST}" --port "${PORT}"
