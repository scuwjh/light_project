#!/usr/bin/env bash

set -euo pipefail

VLLM_VERSION="${1:-latest}"
if [[ "$VLLM_VERSION" == "latest" ]]; then
  ENV_NAME="vllm_latest"
  INSTALL_SPEC="vllm"
else
  ENV_NAME="vllm_${VLLM_VERSION}"
  INSTALL_SPEC="vllm==${VLLM_VERSION}"
fi

PYTHON_VERSION="${PYTHON_VERSION:-3.12}"
PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"

echo "Creating conda env: ${ENV_NAME}"
if ! conda env list | awk '{print $1}' | grep -Fxq "${ENV_NAME}"; then
  conda create -n "${ENV_NAME}" "python=${PYTHON_VERSION}" -y
fi

conda run -n "${ENV_NAME}" env PIP_INDEX_URL="${PIP_INDEX_URL}" \
  python -m pip install --upgrade pip
conda run -n "${ENV_NAME}" env PIP_INDEX_URL="${PIP_INDEX_URL}" \
  python -m pip install "${INSTALL_SPEC}"

echo "Created ${ENV_NAME}"
