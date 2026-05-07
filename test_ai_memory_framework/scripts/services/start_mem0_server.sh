#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MEM0_DIR="${ROOT_DIR}/mem0_server"
LOG_DIR="${ROOT_DIR}/logs/services"
RUN_DIR="${ROOT_DIR}/run"
ENV_FILE="${ROOT_DIR}/.env"

MODE="daemon"
HOST="${MEM0_HOST:-0.0.0.0}"
PORT="${MEM0_PORT:-8000}"
LOG_FILE="${LOG_DIR}/mem0_server.log"
PID_FILE="${RUN_DIR}/mem0_server.pid"

resolve_path() {
  local raw_path="$1"
  if [[ "${raw_path}" = /* ]]; then
    printf '%s\n' "${raw_path}"
    return
  fi
  printf '%s/%s\n' "${ROOT_DIR}" "${raw_path}"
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
  cat <<'EOF'
用法：
  bash "scripts/services/start_mem0_server.sh" [--daemon|--foreground] [--host HOST] [--port PORT] [--log-file PATH] [--pid-file PATH]

说明：
  --daemon       后台启动，默认值
  --foreground   前台启动
  --log-file     指定日志文件路径
  --pid-file     指定 pid 文件路径
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --daemon|--foreground) MODE="${1#--}"; shift ;;
    --host|--port|--log-file|--pid-file)
      case "$1" in
        --host) HOST="$2" ;;
        --port) PORT="$2" ;;
        --log-file) LOG_FILE="$2" ;;
        --pid-file) PID_FILE="$2" ;;
      esac
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "未知参数: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

LOG_FILE="$(resolve_path "${LOG_FILE}")"
PID_FILE="$(resolve_path "${PID_FILE}")"

mkdir -p "${LOG_DIR}" "${RUN_DIR}" "$(dirname "${LOG_FILE}")" "$(dirname "${PID_FILE}")"

if ! command -v python >/dev/null 2>&1; then
  echo "未找到 python，可执行环境不完整" >&2
  exit 1
fi

load_root_env_file

if [[ "${MEM0_KEEP_OPENROUTER_ENV:-0}" != "1" ]]; then
  unset OPENROUTER_API_KEY OPENROUTER_API_BASE
fi

# Avoid accidentally enabling asyncio debug through inherited shell/.env values.
unset PYTHONASYNCIODEBUG
export MEM0_TELEMETRY="${MEM0_TELEMETRY:-False}"
export MEM0_LLM_LOG_PATH="${MEM0_LLM_LOG_PATH:-${ROOT_DIR}/outputs/debug/mem0_llm_io.jsonl}"

export POSTGRES_HOST="${POSTGRES_HOST:-localhost}"
export POSTGRES_PORT="${POSTGRES_PORT:-8432}"
export POSTGRES_DB="${POSTGRES_DB:-postgres}"
export POSTGRES_USER="${POSTGRES_USER:-postgres}"
export POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
export HISTORY_DB_PATH="${HISTORY_DB_PATH:-${MEM0_DIR}/history/history.db}"
export NEO4J_URI="${NEO4J_URI:-bolt://localhost:8687}"
export NEO4J_USERNAME="${NEO4J_USERNAME:-neo4j}"
export NEO4J_PASSWORD="${NEO4J_PASSWORD:-mem0graph}"

export OPENAI_API_KEY="${OPENAI_API_KEY:-${MEMORY_LLM_API_KEY:-}}"
OPENAI_BASE_URL_RAW="${OPENAI_BASE_URL:-${OPENAI_API_BASE:-${LLM_BASE_URL:-${MEMORY_LLM_BASE_URL:-http://192.168.12.226:7000/v1}}}}"
export OPENAI_BASE_URL="$(normalize_openai_base_url "${OPENAI_BASE_URL_RAW}")"
export OPENAI_API_BASE="${OPENAI_API_BASE:-${OPENAI_BASE_URL}}"
export LLM_MODEL="${LLM_MODEL:-${MEMORY_LLM_MODEL:-gpt-4o-mini}}"

export EMBEDDING_API_KEY="${EMBEDDING_API_KEY:-${DASHSCOPE_API_KEY:-}}"
export EMBEDDING_API_BASE="${EMBEDDING_API_BASE:-${DASHSCOPE_EMBEDDING_BASE_URL:-https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding}}"
export EMBEDDING_MODEL="${EMBEDDING_MODEL:-${MEM0_EMBEDDING_MODEL:-${DASHSCOPE_EMBEDDING_MODEL:-text-embedding-v4}}}"
export EMBEDDING_DIMS="${EMBEDDING_DIMS:-${MEM0_EMBEDDING_DIMS:-${DASHSCOPE_EMBEDDING_DIMS:-1024}}}"
export MEM0_RERANKER_API_KEY="${MEM0_RERANKER_API_KEY:-${OPENAI_API_KEY}}"
export MEM0_RERANKER_MODEL="${MEM0_RERANKER_MODEL:-${MEMORY_MEM0_RERANK_MODEL:-${LLM_MODEL}}}"

cd "${MEM0_DIR}"
CMD=(python -m uvicorn main:app --host "${HOST}" --port "${PORT}")

if [[ "${MODE}" == "foreground" ]]; then
  echo "前台启动 mem0_server: ${CMD[*]}"
  echo "日志输出: ${LOG_FILE}"
  exec "${CMD[@]}" 2>&1 | tee -a "${LOG_FILE}"
fi

echo "后台启动 mem0_server: ${CMD[*]}"
echo "日志输出: ${LOG_FILE}"
nohup "${CMD[@]}" >"${LOG_FILE}" 2>&1 &
echo $! >"${PID_FILE}"
echo "PID 文件: ${PID_FILE}"
