#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

poetry run python -m benchmark_core.prepare.mix_window_sources --source-a "${REPO_ROOT}/prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws11" --source-b "${REPO_ROOT}/prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" --source-a-name "ws11" --source-b-name "ws101" --output-dir "${REPO_ROOT}/inputs" --request-count 5000 --mix 8:2
poetry run python -m benchmark_core.prepare.mix_window_sources --source-a "${REPO_ROOT}/prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws11" --source-b "${REPO_ROOT}/prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" --source-a-name "ws11" --source-b-name "ws101" --output-dir "${REPO_ROOT}/inputs" --request-count 5000 --mix 7:3
poetry run python -m benchmark_core.prepare.mix_window_sources --source-a "${REPO_ROOT}/prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws11" --source-b "${REPO_ROOT}/prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" --source-a-name "ws11" --source-b-name "ws101" --output-dir "${REPO_ROOT}/inputs" --request-count 5000 --mix 5:5
