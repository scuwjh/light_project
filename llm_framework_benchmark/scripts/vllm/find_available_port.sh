#!/usr/bin/env bash

set -euo pipefail

START_PORT="${1:-9090}"
PORT="${START_PORT}"

while ss -ltn | awk '{print $4}' | grep -Eq "(:|\\])${PORT}$"; do
  PORT="$((PORT + 1))"
done

echo "${PORT}"
