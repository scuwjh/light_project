#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOG_DIR="${ROOT_DIR}/logs/services"
RUN_DIR="${ROOT_DIR}/run"
ENV_FILE="${ROOT_DIR}/.env"

MODE="daemon"
HOST="0.0.0.0"
PORT="${MEMOS_API_PORT:-18001}"
LOG_FILE="${LOG_DIR}/memos_api.log"
PID_FILE="${RUN_DIR}/memos_api.pid"
VENV_DIR="${RUN_DIR}/.venv_memos"
PIP_SPEC="${MEMOS_PIP_SPEC:-MemoryOS[mem-reader,tree-mem]}"
RUNTIME_PACKAGES=(
  "uvicorn"
  "neo4j"
  "qdrant-client"
  "jieba"
  "rank-bm25"
  "cachetools"
  "pika"
  "redis"
)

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

prepare_runtime_dirs() {
  mkdir -p \
    "${LOG_DIR}" \
    "${RUN_DIR}" \
    "${ROOT_DIR}/run/hf_cache" \
    "${ROOT_DIR}/run/memos/files" \
    "${ROOT_DIR}/run/memos/base" \
    "${ROOT_DIR}/run/memos/cubes" \
    "$(dirname "${LOG_FILE}")" \
    "$(dirname "${PID_FILE}")"
}

prepare_env() {
  if [[ "${MEMOS_KEEP_OPENROUTER_ENV:-0}" != "1" ]]; then
    unset OPENROUTER_API_KEY OPENROUTER_API_BASE
  fi

  export FILE_LOCAL_PATH="${MEMOS_FILE_LOCAL_PATH:-${ROOT_DIR}/run/memos/files}"
  export MOS_CUBE_PATH="${MOS_CUBE_PATH:-${ROOT_DIR}/run/memos/cubes}"
  export MEMOS_BASE_PATH="${MEMOS_BASE_PATH:-${ROOT_DIR}/run/memos/base}"
  export MOS_ENABLE_DEFAULT_CUBE_CONFIG="${MOS_ENABLE_DEFAULT_CUBE_CONFIG:-true}"
  export MOS_ENABLE_REORGANIZE="${MOS_ENABLE_REORGANIZE:-false}"
  export ASYNC_MODE="${ASYNC_MODE:-sync}"
  export ENABLE_PREFERENCE_MEMORY="${ENABLE_PREFERENCE_MEMORY:-false}"
  export MEMSCHEDULER_USE_REDIS_QUEUE="${MEMSCHEDULER_USE_REDIS_QUEUE:-false}"
  export MOS_ENABLE_SCHEDULER="${MOS_ENABLE_SCHEDULER:-false}"
  export API_SCHEDULER_ON="${API_SCHEDULER_ON:-false}"

  export OPENAI_API_KEY="${MEMORY_LLM_API_KEY:-${OPENAI_API_KEY:-}}"
  export OPENAI_API_BASE="$(normalize_openai_base_url "${MEMORY_LLM_BASE_URL:-${OPENAI_API_BASE:-http://192.168.12.226:7000/v1}}")"
  export MOS_CHAT_MODEL_PROVIDER="${MOS_CHAT_MODEL_PROVIDER:-openai}"
  export MOS_CHAT_MODEL="${MEMORY_LLM_MODEL:-${MOS_CHAT_MODEL:-gpt-4o-mini}}"
  export MEMRADER_MODEL="${MEMRADER_MODEL:-${MEMORY_LLM_MODEL:-gpt-4o-mini}}"
  export MEMRADER_API_KEY="${MEMRADER_API_KEY:-${MEMORY_LLM_API_KEY:-${OPENAI_API_KEY:-}}}"
  export MEMRADER_API_BASE="$(normalize_openai_base_url "${MEMORY_LLM_BASE_URL:-${MEMRADER_API_BASE:-http://192.168.12.226:7000/v1}}")"

  export MOS_EMBEDDER_BACKEND="${MOS_EMBEDDER_BACKEND:-universal_api}"
  export MOS_EMBEDDER_PROVIDER="${MOS_EMBEDDER_PROVIDER:-openai}"
  export MOS_EMBEDDER_MODEL="${MEMORY_EMBEDDING_MODEL:-${MOS_EMBEDDER_MODEL:-Qwen/Qwen3-Embedding-8B}}"
  export MOS_EMBEDDER_API_BASE="${MEMORY_EMBEDDING_BASE_URL:-${MOS_EMBEDDER_API_BASE:-https://api.siliconflow.cn/v1}}"
  export MOS_EMBEDDER_API_KEY="${MEMORY_EMBEDDING_API_KEY:-${MOS_EMBEDDER_API_KEY:-}}"
  export EMBEDDING_DIMENSION="${EMBEDDING_DIMENSION:-4096}"

  export MOS_RERANKER_BACKEND="${MEMOS_RERANKER_BACKEND:-cosine_local}"
  export MOS_RERANKER_MODEL="${MEMORY_RERANK_MODEL:-${MOS_RERANKER_MODEL:-Qwen/Qwen3-Reranker-4B}}"
  export MOS_RERANKER_URL="${MEMORY_RERANK_BASE_URL:-${MOS_RERANKER_URL:-}}"
  if [[ -n "${MOS_RERANKER_HEADERS_EXTRA:-}" ]]; then
    export MOS_RERANKER_HEADERS_EXTRA
  else
    export MOS_RERANKER_HEADERS_EXTRA="{}"
  fi

  export NEO4J_BACKEND="${NEO4J_BACKEND:-neo4j-community}"
  export NEO4J_URI="${NEO4J_URI:-bolt://localhost:${MEMOS_NEO4J_BOLT_PORT:-17687}}"
  export NEO4J_USER="${NEO4J_USER:-${MEMOS_NEO4J_USER:-neo4j}}"
  export NEO4J_PASSWORD="${NEO4J_PASSWORD:-${MEMOS_NEO4J_PASSWORD:-memosgraph}}"
  export NEO4J_DB_NAME="${NEO4J_DB_NAME:-neo4j}"
  export QDRANT_HOST="${QDRANT_HOST:-localhost}"
  export QDRANT_PORT="${QDRANT_PORT:-${MEMOS_QDRANT_PORT:-16333}}"

  export HTTP_PROXY="${MEMOS_HTTP_PROXY:-${HTTP_PROXY:-}}"
  export HTTPS_PROXY="${MEMOS_HTTPS_PROXY:-${HTTPS_PROXY:-${HTTP_PROXY:-}}}"
  export ALL_PROXY="${MEMOS_ALL_PROXY:-${ALL_PROXY:-${HTTP_PROXY:-}}}"
  export http_proxy="${HTTP_PROXY}"
  export https_proxy="${HTTPS_PROXY}"
  export all_proxy="${ALL_PROXY}"
  export HF_HOME="${MEMOS_HF_HOME:-${ROOT_DIR}/run/hf_cache}"
  export TRANSFORMERS_CACHE="${HF_HOME}"
  export HF_HUB_DISABLE_TELEMETRY=1
  export UV_HTTP_TIMEOUT="${UV_HTTP_TIMEOUT:-120}"
  export UV_HTTP_RETRIES="${UV_HTTP_RETRIES:-5}"
  export PYTHONUNBUFFERED=1
}

ensure_runtime() {
  if ! command -v uv >/dev/null 2>&1; then
    echo "未找到 uv，可执行环境不完整" >&2
    exit 1
  fi

  if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    uv venv "${VENV_DIR}" >/dev/null
  fi

  if ! "${VENV_DIR}/bin/python" - <<'PY' >/dev/null 2>&1
import importlib
import sys
for module_name in (
    "memos",
    "uvicorn",
    "neo4j",
    "qdrant_client",
    "jieba",
    "rank_bm25",
    "cachetools",
    "pika",
    "redis",
    "chonkie",
    "langchain_text_splitters",
    "markitdown",
):
    if importlib.util.find_spec(module_name) is None:
        sys.exit(1)
PY
  then
    uv pip install --python "${VENV_DIR}/bin/python" "${PIP_SPEC}" "${RUNTIME_PACKAGES[@]}" >/dev/null
  fi
}

ensure_hf_cache() {
  "${VENV_DIR}/bin/python" - <<'PY' >/dev/null
import os
from transformers import AutoTokenizer

cache_dir = os.environ["HF_HOME"]
try:
    AutoTokenizer.from_pretrained("gpt2", cache_dir=cache_dir, local_files_only=True)
except Exception:
    AutoTokenizer.from_pretrained("gpt2", cache_dir=cache_dir)
PY
}

usage() {
  cat <<'USAGE'
用法：
  bash "scripts/services/start_memos_server.sh" [--daemon|--foreground] [--host HOST] [--port PORT] [--log-file PATH] [--pid-file PATH]

说明：
  --daemon       后台启动，默认值
  --foreground   前台启动
  --log-file     指定日志文件路径
  --pid-file     指定 pid 文件路径
USAGE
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
VENV_DIR="$(resolve_path "${VENV_DIR}")"

prepare_runtime_dirs
load_root_env_file
prepare_env
ensure_not_running "${PID_FILE}" "MemOS API"
ensure_runtime
ensure_hf_cache

export PYTHONPATH="${ROOT_DIR}:${PYTHONPATH:-}"

CMD=("${VENV_DIR}/bin/python" -m uvicorn memos_server_compat:app --host "${HOST}" --port "${PORT}" --workers 1)

if [[ "${MODE}" == "foreground" ]]; then
  echo "前台启动 MemOS API: ${CMD[*]}"
  echo "日志输出: ${LOG_FILE}"
  exec "${CMD[@]}" 2>&1 | tee -a "${LOG_FILE}"
fi

echo "后台启动 MemOS API: ${CMD[*]}"
echo "日志输出: ${LOG_FILE}"
setsid "${CMD[@]}" >"${LOG_FILE}" 2>&1 < /dev/null &
echo $! >"${PID_FILE}"
echo "PID 文件: ${PID_FILE}"
