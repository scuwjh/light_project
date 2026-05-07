#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
COMPOSE_FILE="${ROOT_DIR}/run/memos.deps.override.yaml"
SERVICES=(neo4j qdrant)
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
  bash "scripts/services/start_memos_deps.sh" [up|down|logs|ps]

说明：
  up     启动 MemOS 依赖容器，默认动作
  down   停止 MemOS 依赖容器
  logs   查看依赖容器日志
  ps     查看依赖容器状态
USAGE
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

export MEMOS_NEO4J_HTTP_PORT="${MEMOS_NEO4J_HTTP_PORT:-17474}"
export MEMOS_NEO4J_BOLT_PORT="${MEMOS_NEO4J_BOLT_PORT:-17687}"
export MEMOS_NEO4J_USER="${MEMOS_NEO4J_USER:-neo4j}"
export MEMOS_NEO4J_PASSWORD="${MEMOS_NEO4J_PASSWORD:-memosgraph}"
export MEMOS_QDRANT_PORT="${MEMOS_QDRANT_PORT:-16333}"
export MEMOS_QDRANT_GRPC_PORT="${MEMOS_QDRANT_GRPC_PORT:-16334}"

case "${ACTION}" in
  up)
    docker compose -f "${COMPOSE_FILE}" up -d "${SERVICES[@]}"
    ;;
  down)
    docker compose -f "${COMPOSE_FILE}" down
    ;;
  logs)
    docker compose -f "${COMPOSE_FILE}" logs -f "${SERVICES[@]}"
    ;;
  ps)
    docker compose -f "${COMPOSE_FILE}" ps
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
