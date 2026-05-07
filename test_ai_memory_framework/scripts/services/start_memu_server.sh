#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MEMU_DIR="${ROOT_DIR}/memU_server"
LOG_DIR="${ROOT_DIR}/logs/services"
RUN_DIR="${ROOT_DIR}/run"
ENV_FILE="${ROOT_DIR}/.env"

MODE="daemon"
HOST="0.0.0.0"
PORT="${MEMU_API_PORT:-18100}"
API_LOG_FILE="${LOG_DIR}/memu_api.log"
WORKER_LOG_FILE="${LOG_DIR}/memu_worker.log"
API_PID_FILE="${RUN_DIR}/memu_api.pid"
WORKER_PID_FILE="${RUN_DIR}/memu_worker.pid"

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

ensure_not_running() {
  local pid_file="$1"
  local service_name="$2"
  if [[ -f "${pid_file}" ]]; then
    local existing_pid
    existing_pid="$(cat "${pid_file}")"
    if [[ -n "${existing_pid}" ]] && kill -0 "${existing_pid}" >/dev/null 2>&1; then
      echo "${service_name} 已在运行，PID=${existing_pid}，如需重启请先结束旧进程" >&2
      exit 1
    fi
    rm -f "${pid_file}"
  fi
}

prepare_env() {
  export POSTGRES_HOST="${MEMU_POSTGRES_HOST:-localhost}"
  export POSTGRES_PORT="${MEMU_POSTGRES_PORT:-18432}"
  export POSTGRES_DB="${MEMU_POSTGRES_DB:-memu}"
  export POSTGRES_USER="${MEMU_POSTGRES_USER:-postgres}"
  export POSTGRES_PASSWORD="${MEMU_POSTGRES_PASSWORD:-postgres}"
  export TEMPORAL_HOST="${MEMU_TEMPORAL_HOST:-localhost}"
  export TEMPORAL_PORT="${MEMU_TEMPORAL_PORT:-17233}"
  export TEMPORAL_NAMESPACE="${MEMU_TEMPORAL_NAMESPACE:-default}"
  export OPENAI_API_KEY="${MEMU_OPENAI_API_KEY:-${MEMORY_LLM_API_KEY:-${OPENAI_API_KEY:-}}}"
  export OPENAI_BASE_URL="$(normalize_openai_base_url "${MEMU_OPENAI_BASE_URL:-${MEMORY_LLM_BASE_URL:-${OPENAI_BASE_URL:-http://192.168.12.226:7000/v1}}}")"
  export DEFAULT_LLM_MODEL="${MEMU_DEFAULT_LLM_MODEL:-${MEMORY_LLM_MODEL:-gpt-4o-mini}}"
  export EMBEDDING_API_KEY="${MEMU_EMBEDDING_API_KEY:-${MEMORY_EMBEDDING_API_KEY:-${OPENAI_API_KEY}}}"
  export EMBEDDING_BASE_URL="${MEMU_EMBEDDING_BASE_URL:-${MEMORY_EMBEDDING_BASE_URL:-https://api.siliconflow.cn/v1}}"
  export EMBEDDING_MODEL="${MEMU_EMBEDDING_MODEL:-${MEMORY_EMBEDDING_MODEL:-Qwen/Qwen3-Embedding-8B}}"
  export STORAGE_PATH="${MEMU_STORAGE_PATH:-./data/storage}"
  export HTTP_PROXY="${MEMU_HTTP_PROXY:-${HTTP_PROXY:-}}"
  export HTTPS_PROXY="${MEMU_HTTPS_PROXY:-${HTTPS_PROXY:-${HTTP_PROXY:-}}}"
  export ALL_PROXY="${MEMU_ALL_PROXY:-${ALL_PROXY:-${HTTP_PROXY:-}}}"
  export PYTHONUNBUFFERED=1
}

usage() {
  cat <<'USAGE'
用法：
  bash "scripts/services/start_memu_server.sh" [--daemon|--foreground] [--host HOST] [--port PORT] [--api-log-file PATH] [--worker-log-file PATH] [--api-pid-file PATH] [--worker-pid-file PATH]

说明：
  --daemon           后台启动 API + worker，默认值
  --foreground       前台启动 API，worker 会作为受控后台子进程启动
  --api-log-file     指定 API 日志路径
  --worker-log-file  指定 worker 日志路径
  --api-pid-file     指定 API pid 文件路径
  --worker-pid-file  指定 worker pid 文件路径
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --daemon|--foreground) MODE="${1#--}"; shift ;;
    --host|--port|--api-log-file|--worker-log-file|--api-pid-file|--worker-pid-file)
      case "$1" in
        --host) HOST="$2" ;;
        --port) PORT="$2" ;;
        --api-log-file) API_LOG_FILE="$2" ;;
        --worker-log-file) WORKER_LOG_FILE="$2" ;;
        --api-pid-file) API_PID_FILE="$2" ;;
        --worker-pid-file) WORKER_PID_FILE="$2" ;;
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

API_LOG_FILE="$(resolve_path "${API_LOG_FILE}")"
WORKER_LOG_FILE="$(resolve_path "${WORKER_LOG_FILE}")"
API_PID_FILE="$(resolve_path "${API_PID_FILE}")"
WORKER_PID_FILE="$(resolve_path "${WORKER_PID_FILE}")"

mkdir -p "${LOG_DIR}" "${RUN_DIR}" "$(dirname "${API_LOG_FILE}")" "$(dirname "${WORKER_LOG_FILE}")" "$(dirname "${API_PID_FILE}")" "$(dirname "${WORKER_PID_FILE}")"

if ! command -v uv >/dev/null 2>&1; then
  echo "未找到 uv，可执行环境不完整" >&2
  exit 1
fi

load_root_env_file
prepare_env
ensure_not_running "${API_PID_FILE}" "MemU API"
ensure_not_running "${WORKER_PID_FILE}" "MemU worker"

cd "${MEMU_DIR}"
if [[ ! -d ".venv" ]]; then
  echo "首次启动 MemU，正在用 uv 同步 Python 3.13 运行环境"
  uv sync --frozen --no-dev >/dev/null
fi

API_CMD=("${MEMU_DIR}/.venv/bin/python" -m uvicorn app.main:app --host "${HOST}" --port "${PORT}")
WORKER_CMD=("${MEMU_DIR}/.venv/bin/python" -m app.workers.worker)

if [[ "${MODE}" == "foreground" ]]; then
  echo "前台启动 MemU API: ${API_CMD[*]}"
  echo "后台受控启动 MemU worker: ${WORKER_CMD[*]}"
  echo "API 日志: ${API_LOG_FILE}"
  echo "worker 日志: ${WORKER_LOG_FILE}"
  "${WORKER_CMD[@]}" 2>&1 | tee -a "${WORKER_LOG_FILE}" &
  WORKER_PID=$!
  echo "${WORKER_PID}" > "${WORKER_PID_FILE}"
  cleanup() {
    if kill -0 "${WORKER_PID}" >/dev/null 2>&1; then
      kill "${WORKER_PID}" >/dev/null 2>&1 || true
      wait "${WORKER_PID}" 2>/dev/null || true
    fi
    rm -f "${WORKER_PID_FILE}"
  }
  trap cleanup EXIT INT TERM
  exec "${API_CMD[@]}" 2>&1 | tee -a "${API_LOG_FILE}"
fi

echo "后台启动 MemU API: ${API_CMD[*]}"
echo "后台启动 MemU worker: ${WORKER_CMD[*]}"
echo "API 日志: ${API_LOG_FILE}"
echo "worker 日志: ${WORKER_LOG_FILE}"
setsid "${API_CMD[@]}" >"${API_LOG_FILE}" 2>&1 < /dev/null &
echo $! >"${API_PID_FILE}"
setsid "${WORKER_CMD[@]}" >"${WORKER_LOG_FILE}" 2>&1 < /dev/null &
echo $! >"${WORKER_PID_FILE}"
echo "API PID 文件: ${API_PID_FILE}"
echo "worker PID 文件: ${WORKER_PID_FILE}"
