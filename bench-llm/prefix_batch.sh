#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# Prefix-Repetition Benchmark — Background runner with Feishu notification
# ============================================================

PROJECT_DIR="/data/wangjiahao/wjh_project/bench-llm"
PLAN="configs/remote_229_qwen3-0.6b_prefix-rep.yaml"
RESULTS_DIR="${PROJECT_DIR}/results"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="${PROJECT_DIR}/logs/prefix_batch_${TIMESTAMP}.log"
FEISHU_WEBHOOK="https://open.feishu.cn/open-apis/bot/v2/hook/4cf4d92a-c034-436f-a650-ffaa7d1ff887"

mkdir -p "$(dirname "${LOG_FILE}")"

# Redirect stdout/stderr to log file + console
exec > >(tee -a "${LOG_FILE}")
exec 2>&1

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Benchmark started"
echo "Plan: ${PLAN}"
echo "Log : ${LOG_FILE}"

# Run benchmark
cd "${PROJECT_DIR}"
set +e
python src/orchestrator.py --plan "${PLAN}" --output-dir "${RESULTS_DIR}/prefix_rep_run_${TIMESTAMP}"
EXIT_CODE=$?
set -e

# Determine status message
if [ ${EXIT_CODE} -eq 0 ]; then
    STATUS="SUCCESS"
    MSG="✅ Prefix-Repetition benchmark completed successfully.\nLog: ${LOG_FILE}\nResults: ${RESULTS_DIR}/prefix_rep_run_${TIMESTAMP}"
else
    STATUS="FAILED"
    MSG="❌ Prefix-Repetition benchmark failed (exit code ${EXIT_CODE}).\nLog: ${LOG_FILE}"
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Benchmark finished with status: ${STATUS}"

# Send Feishu notification
curl -s -X POST "${FEISHU_WEBHOOK}" \
    -H 'Content-Type: application/json' \
    -d "{\"msg_type\": \"text\", \"content\": {\"text\": \"${MSG}\"}}" || true

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Notification sent"
