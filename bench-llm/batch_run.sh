#!/bin/bash
set -e

if [ $# -lt 1 ]; then
    echo "Usage: sh batch_run.sh <pattern1> [pattern2] ..."
    echo "Example: sh batch_run.sh configs/flip_8b*.yaml configs/tak_12b*.yaml"
    exit 1
fi

# Collect all matching configs
configs=()
for pattern in "$@"; do
    # Use glob expansion within the script for patterns passed as strings
    matched=( $pattern )
    if [ ${#matched[@]} -eq 0 ] || [ ! -e "${matched[0]}" ]; then
        echo "Warning: no files matched pattern: $pattern"
        continue
    fi
    for f in "${matched[@]}"; do
        if [[ "$f" == *.yaml || "$f" == *.yml ]]; then
            configs+=("$f")
        else
            echo "Warning: skipping non-yaml file: $f"
        fi
    done
done

if [ ${#configs[@]} -eq 0 ]; then
    echo "Error: no matching yaml files found"
    exit 1
fi

echo "Found ${#configs[@]} config(s) to run:"
for c in "${configs[@]}"; do
    echo "  $c"
done
echo ""

# Run each config sequentially
total=${#configs[@]}
idx=0
for config in "${configs[@]}"; do
    idx=$((idx + 1))
    echo "=========================================="
    echo "[$idx/$total] Running: $config"
    echo "=========================================="
    python src/orchestrator.py --plan "$config"
    echo ""
done

echo "All $total config(s) completed."
