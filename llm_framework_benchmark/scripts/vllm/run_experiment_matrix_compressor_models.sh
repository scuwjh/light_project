#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

SERVE_LIST_FILE="configs/serve/compressor_models_matrix.txt"
DATASET_LIST_FILE="configs/datasets/default_matrix.txt"
PLAN_LIST_FILE="configs/plans/default_matrix.txt"
VLLM_PYTHON="/data/shi/miniconda3/envs/vllm_latest/bin/python"

OUTPUT_DIR="${REPO_ROOT}/outputs"
LOG_DIR="${OUTPUT_DIR}/server_logs"
STARTUP_WAIT_SECONDS=240
REQUEST_TIMEOUT_SECONDS=600
SERVER_PID=""
MATRIX_DIR=""
MATRIX_FINALIZED="0"

mkdir -p "${LOG_DIR}"

cleanup_server() {
  if [[ -n "${SERVER_PID}" ]] && kill -0 "${SERVER_PID}" >/dev/null 2>&1; then
    kill "${SERVER_PID}" >/dev/null 2>&1 || true
    wait "${SERVER_PID}" >/dev/null 2>&1 || true
  fi
  SERVER_PID=""
}

create_matrix_run() {
  MATRIX_DIR="$(
    SERVE_FILES_JSON="$(printf '%s\n' "${SERVE_FILES[@]}" | poetry run python -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')" \
    DATASET_NAMES_JSON="$(printf '%s\n' "${DATASET_NAMES[@]}" | poetry run python -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')" \
    PLAN_NAMES_JSON="$(printf '%s\n' "${PLAN_NAMES[@]}" | poetry run python -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')" \
    BASE_DIR="${OUTPUT_DIR}" \
    SERVE_LIST_FILE="${SERVE_LIST_FILE}" \
    DATASET_LIST_FILE="${DATASET_LIST_FILE}" \
    PLAN_LIST_FILE="${PLAN_LIST_FILE}" \
    poetry run python - <<'PY'
import json
import os

from benchmark_core.executor.matrix_report import create_matrix_run

matrix_dir = create_matrix_run(
    base_dir=os.environ["BASE_DIR"],
    serve_list_file=os.environ["SERVE_LIST_FILE"],
    serve_files=json.loads(os.environ["SERVE_FILES_JSON"]),
    dataset_list_file=os.environ["DATASET_LIST_FILE"],
    dataset_names=json.loads(os.environ["DATASET_NAMES_JSON"]),
    plan_list_file=os.environ["PLAN_LIST_FILE"],
    plan_names=json.loads(os.environ["PLAN_NAMES_JSON"]),
)
print(matrix_dir)
PY
  )"
}

extract_startup_failure_message() {
  local log_file="$1"
  poetry run python -m benchmark_core.executor.log_diagnostics \
    --log-file "${log_file}"
}

record_case_result() {
  local serve_name="$1"
  local dataset_name="$2"
  local plan_name="$3"
  local status="$4"
  local stage="$5"
  local run_dir="${6:-}"
  local log_file="${7:-}"
  local message="${8:-}"

  MATRIX_DIR="${MATRIX_DIR}" \
  SERVE_NAME="${serve_name}" \
  DATASET_NAME="${dataset_name}" \
  PLAN_NAME="${plan_name}" \
  STATUS="${status}" \
  STAGE="${stage}" \
  RUN_DIR="${run_dir}" \
  LOG_FILE="${log_file}" \
  MESSAGE="${message}" \
  poetry run python - <<'PY'
import os
from datetime import datetime, timezone

from benchmark_core.executor.matrix_report import append_case_result

append_case_result(
    matrix_dir=os.environ["MATRIX_DIR"],
    case_result={
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "serve_name": os.environ["SERVE_NAME"],
        "dataset_name": os.environ["DATASET_NAME"],
        "plan_name": os.environ["PLAN_NAME"],
        "status": os.environ["STATUS"],
        "stage": os.environ["STAGE"],
        "run_dir": os.environ["RUN_DIR"] or None,
        "log_file": os.environ["LOG_FILE"] or None,
        "message": os.environ["MESSAGE"] or None,
    },
)
PY

  refresh_matrix_summary >/dev/null || true
}

refresh_matrix_summary() {
  MATRIX_DIR="${MATRIX_DIR}" poetry run python - <<'PY'
import json
import os

from benchmark_core.executor.matrix_report import finalize_matrix_run

summary = finalize_matrix_run(os.environ["MATRIX_DIR"])
print(json.dumps(summary, ensure_ascii=False))
PY
}

finalize_matrix_run() {
  refresh_matrix_summary
  MATRIX_FINALIZED="1"
}

on_exit() {
  local exit_code="$?"
  cleanup_server
  if [[ -n "${MATRIX_DIR}" ]] && [[ -d "${MATRIX_DIR}" ]] && [[ "${MATRIX_FINALIZED}" != "1" ]]; then
    finalize_matrix_run >/dev/null || true
  fi
  exit "${exit_code}"
}

wait_for_server() {
  local health_url="$1"
  local models_url="$2"
  local log_file="$3"
  local attempts="$((STARTUP_WAIT_SECONDS / 2))"
  if [[ "${attempts}" -lt 1 ]]; then
    attempts=1
  fi

  for _ in $(seq 1 "${attempts}"); do
    if ! kill -0 "${SERVER_PID}" >/dev/null 2>&1; then
      echo "vLLM server exited early" >&2
      tail -n 120 "${log_file}" >&2 || true
      return 1
    fi

    if curl -fsS "${health_url}" >/dev/null 2>&1 || \
      curl -fsS "${models_url}" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done

  echo "Timed out waiting for vLLM server readiness" >&2
  tail -n 120 "${log_file}" >&2 || true
  return 1
}

extract_preferred_port() {
  local args=("$@")
  local preferred_port="9090"
  local index=0
  while [[ "${index}" -lt "${#args[@]}" ]]; do
    if [[ "${args[${index}]}" == "--port" ]]; then
      preferred_port="${args[$((index + 1))]}"
      break
    fi
    index="$((index + 1))"
  done
  echo "${preferred_port}"
}

build_resolved_args() {
  local actual_port="$1"
  shift
  local args=("$@")
  local resolved=()
  local port_set="0"
  local index=0
  while [[ "${index}" -lt "${#args[@]}" ]]; do
    if [[ "${args[${index}]}" == "--port" ]]; then
      resolved+=("--port" "${actual_port}")
      port_set="1"
      index="$((index + 2))"
      continue
    fi
    resolved+=("${args[${index}]}")
    index="$((index + 1))"
  done
  if [[ "${port_set}" != "1" ]]; then
    resolved+=("--port" "${actual_port}")
  fi
  printf '%s\n' "${resolved[@]}"
}

trap on_exit EXIT

if [[ ! -x "${VLLM_PYTHON}" ]]; then
  echo "Python executable not found: ${VLLM_PYTHON}" >&2
  exit 1
fi

mapfile -t SERVE_FILES < <(grep -vE '^\s*(#|$)' "${REPO_ROOT}/${SERVE_LIST_FILE}")
mapfile -t PLAN_NAMES < <(grep -vE '^\s*(#|$)' "${REPO_ROOT}/${PLAN_LIST_FILE}")
mapfile -t DATASET_NAMES < <(grep -vE '^\s*(#|$)' "${REPO_ROOT}/${DATASET_LIST_FILE}")
if [[ "${#SERVE_FILES[@]}" -eq 0 ]]; then
  echo "No serve files found in ${SERVE_LIST_FILE}" >&2
  exit 1
fi
if [[ "${#PLAN_NAMES[@]}" -eq 0 ]]; then
  echo "No plan names found in ${PLAN_LIST_FILE}" >&2
  exit 1
fi
if [[ "${#DATASET_NAMES[@]}" -eq 0 ]]; then
  echo "No dataset names found in ${DATASET_LIST_FILE}" >&2
  exit 1
fi

create_matrix_run

VLLM_VERSION="$("${VLLM_PYTHON}" -c "import importlib.metadata as m; print(m.version('vllm'))")"
TOTAL_CASES="$(( ${#SERVE_FILES[@]} * ${#DATASET_NAMES[@]} * ${#PLAN_NAMES[@]} ))"
CASE_INDEX=0

for serve_file in "${SERVE_FILES[@]}"; do
  SERVE_PATH="${REPO_ROOT}/${serve_file}"
  if [[ ! -f "${SERVE_PATH}" ]]; then
    echo "Serve config not found: ${serve_file}" >&2
    exit 1
  fi

  SERVE_NAME="$(basename "${serve_file%.*}")"
  SERVE_ARGS_LINE="$(grep -vE '^\s*(#|$)' "${SERVE_PATH}" | head -n 1)"
  if [[ -z "${SERVE_ARGS_LINE}" ]]; then
    echo "Serve config is empty: ${serve_file}" >&2
    exit 1
  fi
  read -r -a ORIGINAL_ARGS <<< "${SERVE_ARGS_LINE}"

  for dataset_name in "${DATASET_NAMES[@]}"; do
    DATASET_DIR="${REPO_ROOT}/inputs/datasets/${dataset_name}"
    DATASET_JSONL="${DATASET_DIR}/source_mix.jsonl"
    if [[ ! -f "${DATASET_JSONL}" ]]; then
      echo "Dataset file not found: ${DATASET_JSONL}" >&2
      exit 1
    fi

    for plan_name in "${PLAN_NAMES[@]}"; do
      CASE_INDEX="$((CASE_INDEX + 1))"
      PLAN_DIR="${REPO_ROOT}/inputs/plans/${plan_name}"
      if [[ ! -d "${PLAN_DIR}" ]]; then
        echo "Plan directory not found: ${PLAN_DIR}" >&2
        exit 1
      fi

      cleanup_server

      PREFERRED_PORT="$(extract_preferred_port "${ORIGINAL_ARGS[@]}")"
      ACTUAL_PORT="$(bash "${REPO_ROOT}/scripts/vllm/find_available_port.sh" "${PREFERRED_PORT}")"
      mapfile -t RESOLVED_ARGS < <(build_resolved_args "${ACTUAL_PORT}" "${ORIGINAL_ARGS[@]}")

      LOG_FILE="${LOG_DIR}/${SERVE_NAME}_${dataset_name}_${plan_name}_port_${ACTUAL_PORT}.log"
      SERVER_BASE_URL="http://127.0.0.1:${ACTUAL_PORT}/v1"
      HEALTH_URL="http://127.0.0.1:${ACTUAL_PORT}/health"
      MODELS_URL="http://127.0.0.1:${ACTUAL_PORT}/v1/models"

      echo "[${CASE_INDEX}/${TOTAL_CASES}] ${SERVE_NAME} x ${dataset_name} x ${plan_name}"
      echo "  port=${ACTUAL_PORT}"
      echo "  log=${LOG_FILE}"

      env PYTHONUNBUFFERED=1 \
        "${VLLM_PYTHON}" -u -m vllm.entrypoints.openai.api_server \
        "${RESOLVED_ARGS[@]}" >"${LOG_FILE}" 2>&1 &
      SERVER_PID=$!

      if ! wait_for_server "${HEALTH_URL}" "${MODELS_URL}" "${LOG_FILE}"; then
        STARTUP_FAILURE_MESSAGE="$(extract_startup_failure_message "${LOG_FILE}")"
        record_case_result \
          "${SERVE_NAME}" \
          "${dataset_name}" \
          "${plan_name}" \
          "failed" \
          "serve_startup" \
          "" \
          "${LOG_FILE}" \
          "${STARTUP_FAILURE_MESSAGE}"
        cleanup_server
        continue
      fi

      PLAN_MODE="$(
      PLAN_DIR="${PLAN_DIR}" poetry run python - <<'PY'
import json
import os
from pathlib import Path

plan_path = Path(os.environ["PLAN_DIR"]) / "plan.json"
print(json.loads(plan_path.read_text(encoding="utf-8"))["mode"])
PY
)"

      SERVER_CONFIG_JSON="$(
      SERVE_NAME="${SERVE_NAME}" \
      DATASET_NAME="${dataset_name}" \
      SERVE_FILE="${serve_file}" \
      PLAN_NAME="${plan_name}" \
      VLLM_VERSION="${VLLM_VERSION}" \
      VLLM_PYTHON="${VLLM_PYTHON}" \
      LOG_FILE="${LOG_FILE}" \
      ORIGINAL_ARGS="${SERVE_ARGS_LINE}" \
      RESOLVED_ARGS="${RESOLVED_ARGS[*]}" \
      ACTUAL_PORT="${ACTUAL_PORT}" \
      poetry run python - <<'PY'
import json
import os
import shlex

print(
    json.dumps(
        {
            "serve_name": os.environ["SERVE_NAME"],
            "dataset_name": os.environ["DATASET_NAME"],
            "serve_file": os.environ["SERVE_FILE"],
            "plan_name": os.environ["PLAN_NAME"],
            "vllm_version": os.environ["VLLM_VERSION"],
            "vllm_python": os.environ["VLLM_PYTHON"],
            "log_file": os.environ["LOG_FILE"],
            "original_args": shlex.split(os.environ["ORIGINAL_ARGS"]),
            "resolved_args": shlex.split(os.environ["RESOLVED_ARGS"]),
            "resolved_port": int(os.environ["ACTUAL_PORT"]),
        },
        ensure_ascii=False,
    )
)
PY
)"

      if [[ "${PLAN_MODE}" == "fixed_concurrency" ]]; then
        if ! RUN_DIR="$(poetry run python -m benchmark_core.executor.run_fixed_concurrency \
          --server-base-url "${SERVER_BASE_URL}" \
          --plan-dir "${PLAN_DIR}" \
          --dataset-jsonl "${DATASET_JSONL}" \
          --output-dir "${OUTPUT_DIR}" \
          --timeout-seconds "${REQUEST_TIMEOUT_SECONDS}" \
          --server-config-json "${SERVER_CONFIG_JSON}")"; then
          record_case_result \
            "${SERVE_NAME}" \
            "${dataset_name}" \
            "${plan_name}" \
            "failed" \
            "executor" \
            "" \
            "${LOG_FILE}" \
            "executor failed"
          cleanup_server
          continue
        fi
      else
        if ! RUN_DIR="$(poetry run python -m benchmark_core.executor.run_timeline \
          --server-base-url "${SERVER_BASE_URL}" \
          --plan-dir "${PLAN_DIR}" \
          --dataset-jsonl "${DATASET_JSONL}" \
          --output-dir "${OUTPUT_DIR}" \
          --timeout-seconds "${REQUEST_TIMEOUT_SECONDS}" \
          --server-config-json "${SERVER_CONFIG_JSON}")"; then
          record_case_result \
            "${SERVE_NAME}" \
            "${dataset_name}" \
            "${plan_name}" \
            "failed" \
            "executor" \
            "" \
            "${LOG_FILE}" \
            "executor failed"
          cleanup_server
          continue
        fi
      fi

      if ! poetry run python -m benchmark_core.analysis.minimal_summary \
        --results-jsonl "${RUN_DIR}/results.jsonl" \
        --gpu-metrics-jsonl "${RUN_DIR}/gpu_metrics.jsonl" \
        --output-dir "${RUN_DIR}/analysis"; then
        record_case_result \
          "${SERVE_NAME}" \
          "${dataset_name}" \
          "${plan_name}" \
          "failed" \
          "analysis" \
          "${RUN_DIR}" \
          "${LOG_FILE}" \
          "analysis failed"
        cleanup_server
        continue
      fi

      echo "  run_dir=${RUN_DIR}"
      record_case_result \
        "${SERVE_NAME}" \
        "${dataset_name}" \
        "${plan_name}" \
        "success" \
        "completed" \
        "${RUN_DIR}" \
        "${LOG_FILE}" \
        ""
      cleanup_server
    done
  done
done

SUMMARY_JSON="$(finalize_matrix_run)"
echo "matrix_summary=${SUMMARY_JSON}"

FAILED_CASES="$(
  SUMMARY_JSON="${SUMMARY_JSON}" poetry run python - <<'PY'
import json
import os

print(json.loads(os.environ["SUMMARY_JSON"])["failed_cases"])
PY
)"
if [[ "${FAILED_CASES}" != "0" ]]; then
  exit 1
fi
