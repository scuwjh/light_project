#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
COMPOSE_FILES=(
  -f "${ROOT_DIR}/memU_server/docker-compose.yml"
  -f "${ROOT_DIR}/run/memu.deps.override.yaml"
)
SERVICES=(postgres temporal temporal-ui)
ACTION="up"

load_root_env_file() {
  if [[ ! -f "${ENV_FILE}" ]]; then
    echo "缺少 ${ENV_FILE}，请先在仓库根目录准备统一环境配置" >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
}

usage() {
  cat <<'USAGE'
用法：
  bash "scripts/services/start_memu_deps.sh" [up|down|logs|ps]

说明：
  up     启动 MemU 依赖容器，默认动作
  down   停止 MemU 依赖容器
  logs   查看依赖容器日志
  ps     查看依赖容器状态
USAGE
}

ensure_app_database() {
  local container_name="memu_server-postgres-1"
  local db_name="${POSTGRES_DB}"
  local db_exists
  db_exists="$(docker exec "${container_name}" psql -U "${POSTGRES_USER}" -tAc "SELECT 1 FROM pg_database WHERE datname='${db_name}'" 2>/dev/null || true)"
  if [[ "${db_exists}" != "1" ]]; then
    docker exec "${container_name}" createdb -U "${POSTGRES_USER}" "${db_name}"
  fi
}

if [[ $# -gt 1 ]]; then
  usage >&2
  exit 1
fi
if [[ $# -eq 1 ]]; then
  ACTION="$1"
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "未找到 docker，可执行环境不完整" >&2
  exit 1
fi

load_root_env_file

export POSTGRES_HOST="${MEMU_POSTGRES_HOST:-localhost}"
export POSTGRES_PORT="${MEMU_POSTGRES_PORT:-18432}"
export POSTGRES_DB="${MEMU_POSTGRES_DB:-memu}"
export POSTGRES_USER="${MEMU_POSTGRES_USER:-postgres}"
export POSTGRES_PASSWORD="${MEMU_POSTGRES_PASSWORD:-postgres}"
export TEMPORAL_DB="${MEMU_TEMPORAL_DB:-temporal}"
export MEMU_TEMPORAL_PORT="${MEMU_TEMPORAL_PORT:-17233}"
export MEMU_TEMPORAL_UI_PORT="${MEMU_TEMPORAL_UI_PORT:-18088}"

case "${ACTION}" in
  up)
    docker compose "${COMPOSE_FILES[@]}" up -d "${SERVICES[@]}"
    ensure_app_database
    ;;
  down)
    docker compose "${COMPOSE_FILES[@]}" down
    ;;
  logs)
    docker compose "${COMPOSE_FILES[@]}" logs -f "${SERVICES[@]}"
    ;;
  ps)
    docker compose "${COMPOSE_FILES[@]}" ps
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    echo "未知动作: ${ACTION}" >&2
    usage >&2
    exit 1
    ;;
esac
