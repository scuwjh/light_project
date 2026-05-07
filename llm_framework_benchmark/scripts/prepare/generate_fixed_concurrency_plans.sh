#!/usr/bin/env bash

set -euo pipefail

poetry run python -m benchmark_core.prepare.plan_templates --output-dir "inputs" --plan-id "fixed_concurrency_c8" --mode fixed_concurrency --fixed-concurrency 8
poetry run python -m benchmark_core.prepare.plan_templates --output-dir "inputs" --plan-id "fixed_concurrency_c16" --mode fixed_concurrency --fixed-concurrency 16
poetry run python -m benchmark_core.prepare.plan_templates --output-dir "inputs" --plan-id "fixed_concurrency_c32" --mode fixed_concurrency --fixed-concurrency 32
poetry run python -m benchmark_core.prepare.plan_templates --output-dir "inputs" --plan-id "fixed_concurrency_c64" --mode fixed_concurrency --fixed-concurrency 64
