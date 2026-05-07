#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
EVER_DIR="${ROOT_DIR}/EverMemOS"
LOG_DIR="${ROOT_DIR}/logs/services"
RUN_DIR="${ROOT_DIR}/run"
ENV_FILE="${ROOT_DIR}/.env"

MODE="daemon"
LOG_FILE="${LOG_DIR}/evermemos.log"
PID_FILE="${RUN_DIR}/evermemos.pid"
PORT="${MEMSYS_PORT:-1995}"
MILVUS_PORT="${MILVUS_PORT:-29530}"
LLM_MODEL="${LLM_MODEL:-gpt-4o-mini}"
METRICS_PORT="${METRICS_PORT:-19090}"
TMP_DIR="${EVER_TMP_DIR:-${RUN_DIR}/tmp/evermemos}"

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
  bash "scripts/services/start_evermemos.sh" [--daemon|--foreground] [--port PORT] [--milvus-port PORT] [--llm-model MODEL] [--metrics-port PORT] [--log-file PATH] [--pid-file PATH]

说明：
  --daemon       后台启动，默认值
  --foreground   前台启动
  --metrics-port Prometheus 指标端口，默认 19090
  --log-file     指定日志文件路径
  --pid-file     指定 pid 文件路径
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --daemon|--foreground) MODE="${1#--}"; shift ;;
    --port|--milvus-port|--llm-model|--metrics-port|--log-file|--pid-file)
      case "$1" in
        --port) PORT="$2" ;;
        --milvus-port) MILVUS_PORT="$2" ;;
        --llm-model) LLM_MODEL="$2" ;;
        --metrics-port) METRICS_PORT="$2" ;;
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
TMP_DIR="$(resolve_path "${TMP_DIR}")"

mkdir -p "${LOG_DIR}" "${RUN_DIR}" "${TMP_DIR}" "$(dirname "${LOG_FILE}")" "$(dirname "${PID_FILE}")"

if ! command -v uv >/dev/null 2>&1; then
  echo "未找到 uv，可执行环境不完整" >&2
  exit 1
fi

load_root_env_file

cd "${EVER_DIR}"

export MEMSYS_PORT="${PORT}"
export API_BASE_URL="${API_BASE_URL:-http://localhost:${PORT}}"
export MILVUS_PORT="${MILVUS_PORT}"
export METRICS_PORT="${METRICS_PORT}"
export TMPDIR="${TMP_DIR}"
export TMP="${TMP_DIR}"
export TEMP="${TMP_DIR}"
export LLM_API_KEY="${MEMORY_LLM_API_KEY:-${LLM_API_KEY:-${OPENAI_API_KEY:-}}}"
LLM_BASE_URL_RAW="${MEMORY_LLM_BASE_URL:-${LLM_BASE_URL:-${OPENAI_BASE_URL:-http://192.168.12.226:7000/v1}}}"
export LLM_BASE_URL="$(normalize_openai_base_url "${LLM_BASE_URL_RAW}")"
export LLM_MODEL="${MEMORY_LLM_MODEL:-${LLM_MODEL}}"
export VECTORIZE_API_KEY="${MEMORY_EMBEDDING_API_KEY:-${VECTORIZE_API_KEY:-${EMBEDDING_API_KEY:-${SILICONFLOW_API_KEY:-}}}}"
export VECTORIZE_BASE_URL="${MEMORY_EMBEDDING_BASE_URL:-${VECTORIZE_BASE_URL:-${EMBEDDING_API_BASE:-https://api.siliconflow.cn/v1}}}"
export VECTORIZE_MODEL="${MEMORY_EMBEDDING_MODEL:-${VECTORIZE_MODEL:-Qwen/Qwen3-Embedding-8B}}"
export RERANK_API_KEY="${MEMORY_RERANK_API_KEY:-${RERANK_API_KEY:-${LLM_API_KEY}}}"
export RERANK_BASE_URL="${MEMORY_RERANK_BASE_URL:-${RERANK_BASE_URL:-${LLM_BASE_URL}}}"
export RERANK_MODEL="${MEMORY_RERANK_MODEL:-${RERANK_MODEL:-${LLM_MODEL}}}"
export BOUNDARY_LLM_RETRIES="${BOUNDARY_LLM_RETRIES:-1}"
export BOUNDARY_FALLBACK_ENABLED="${BOUNDARY_FALLBACK_ENABLED:-true}"
export BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT="${BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT:-6}"
export BOUNDARY_FALLBACK_TIME_GAP_SECONDS="${BOUNDARY_FALLBACK_TIME_GAP_SECONDS:-3600}"
export BOUNDARY_HARD_MESSAGE_LIMIT="${BOUNDARY_HARD_MESSAGE_LIMIT:-10}"
export BOUNDARY_HARD_TOKEN_LIMIT="${BOUNDARY_HARD_TOKEN_LIMIT:-4096}"
export LLM_REQUEST_MAX_RETRIES="${LLM_REQUEST_MAX_RETRIES:-3}"
export LLM_REQUEST_TIMEOUT_SEC="${LLM_REQUEST_TIMEOUT_SEC:-45}"
export EPISODE_LLM_RETRIES="${EPISODE_LLM_RETRIES:-3}"
export EPISODE_FALLBACK_ENABLED="${EPISODE_FALLBACK_ENABLED:-true}"
export MEMORIZE_DISABLE_AUX_MEMORY="${MEMORIZE_DISABLE_AUX_MEMORY:-true}"

CMD=(uv run python src/run.py --env-file ../.env)

if [[ "${MODE}" == "foreground" ]]; then
  echo "前台启动 EverMemOS: ${CMD[*]}"
  echo "日志输出: ${LOG_FILE}"
  exec "${CMD[@]}" 2>&1 | tee -a "${LOG_FILE}"
fi

echo "后台启动 EverMemOS: ${CMD[*]}"
echo "日志输出: ${LOG_FILE}"
nohup "${CMD[@]}" >"${LOG_FILE}" 2>&1 &
echo $! >"${PID_FILE}"
echo "PID 文件: ${PID_FILE}"
