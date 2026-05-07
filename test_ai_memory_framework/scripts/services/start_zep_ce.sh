#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
COMPOSE_FILE="${ROOT_DIR}/run/zep.deps.override.yaml"
ZEP_CONFIG_TEMPLATE="${ROOT_DIR}/run/zep.yaml"
ZEP_CONFIG_RENDERED="${ROOT_DIR}/run/zep.runtime.yaml"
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

normalize_openai_base_url() {
  local base="$1"
  base="${base%/}"
  if [[ "${base}" == */v1 ]]; then
    printf '%s\n' "${base}"
    return
  fi
  printf '%s/v1\n' "${base}"
}

render_zep_config() {
  local api_secret="$1"
  local escaped_secret

  if [[ ! -f "${ZEP_CONFIG_TEMPLATE}" ]]; then
    echo "缺少 ${ZEP_CONFIG_TEMPLATE}" >&2
    exit 1
  fi

  escaped_secret="$(printf '%s' "${api_secret}" | sed -e 's/[\\/&]/\\&/g')"
  sed "s/__ZEP_API_SECRET__/${escaped_secret}/g" "${ZEP_CONFIG_TEMPLATE}" >"${ZEP_CONFIG_RENDERED}"
}

usage() {
  cat <<'USAGE'
用法：
  bash "scripts/services/start_zep_ce.sh" [up|down|logs|ps]

说明：
  up     启动 Zep CE 整套容器，默认动作
  down   停止 Zep CE 整套容器
  logs   查看 Zep CE 日志
  ps     查看 Zep CE 容器状态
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

export MEMORY_LLM_BASE_URL="$(normalize_openai_base_url "${MEMORY_LLM_BASE_URL:-http://192.168.12.226:7000/v1}")"
export MEMORY_LLM_MODEL="${MEMORY_LLM_MODEL:-gpt-4o-mini}"
export MEMORY_EMBEDDING_BASE_URL="$(normalize_openai_base_url "${MEMORY_EMBEDDING_BASE_URL:-${MEMORY_LLM_BASE_URL}}")"
export MEMORY_EMBEDDING_MODEL="${MEMORY_EMBEDDING_MODEL:-text-embedding-3-small}"
export ZEP_API_PORT="${ZEP_API_PORT:-18002}"
export ZEP_GRAPHITI_PORT="${ZEP_GRAPHITI_PORT:-18003}"
export ZEP_POSTGRES_PORT="${ZEP_POSTGRES_PORT:-15432}"
export ZEP_POSTGRES_USER="${ZEP_POSTGRES_USER:-postgres}"
export ZEP_POSTGRES_PASSWORD="${ZEP_POSTGRES_PASSWORD:-postgres}"
export ZEP_POSTGRES_DB="${ZEP_POSTGRES_DB:-postgres}"
export ZEP_NEO4J_HTTP_PORT="${ZEP_NEO4J_HTTP_PORT:-17475}"
export ZEP_NEO4J_BOLT_PORT="${ZEP_NEO4J_BOLT_PORT:-17688}"
export ZEP_NEO4J_USER="${ZEP_NEO4J_USER:-neo4j}"
export ZEP_NEO4J_PASSWORD="${ZEP_NEO4J_PASSWORD:-zepzepzep}"
export ZEP_API_SECRET="${ZEP_API_SECRET:-zep-local-dev-secret}"
export ZEP_GRAPHITI_OPENAI_API_KEY="${MEMORY_LLM_API_KEY}"
export ZEP_GRAPHITI_OPENAI_BASE_URL="${MEMORY_LLM_BASE_URL}"
export ZEP_GRAPHITI_MODEL_NAME="${MEMORY_LLM_MODEL}"
export ZEP_GRAPHITI_EMBEDDING_API_KEY="${MEMORY_EMBEDDING_API_KEY:-${MEMORY_LLM_API_KEY}}"
export ZEP_GRAPHITI_EMBEDDING_BASE_URL="${MEMORY_EMBEDDING_BASE_URL}"
export ZEP_GRAPHITI_EMBEDDING_MODEL="${MEMORY_EMBEDDING_MODEL}"
export ZEP_CONFIG_FILENAME="$(basename "${ZEP_CONFIG_RENDERED}")"

case "${ACTION}" in
  up)
    render_zep_config "${ZEP_API_SECRET}"
    docker compose -f "${COMPOSE_FILE}" up -d
    ;;
  down)
    docker compose -f "${COMPOSE_FILE}" down
    ;;
  logs)
    docker compose -f "${COMPOSE_FILE}" logs -f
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
