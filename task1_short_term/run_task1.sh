#!/usr/bin/env bash
# Task 1: all four context policies on the explore suite (7 questions, 8000-token window), 3 runs each,
# with the response cache off, then the result tables.
#
#   bash task1_short_term/run_task1.sh                  # real measurement (gateway, default model)
#   MODEL=fake OUT=/tmp/t1 bash task1_short_term/run_task1.sh   # free smoke test, not a measurement
set -euo pipefail
cd "$(dirname "$0")/.."

RUNS="${RUNS:-3}"
OUT="${OUT:-task1_short_term}"
MODEL_ARGS=()
if [[ -n "${MODEL:-}" ]]; then MODEL_ARGS=(--model "$MODEL"); fi
POLICIES="${POLICIES:-full_replay p1_sliding_window p2_observation_shaping p3_compaction}"

for policy in $POLICIES; do
  uv run python -m mini_agent.runner explore --policy "$policy" --runs "$RUNS" --cache-mode off \
    --extra-modules task1_short_term/policies.py ${MODEL_ARGS[@]+"${MODEL_ARGS[@]}"} \
    --run-dir "$OUT/logs" --out "$OUT/results/raw/explore_${policy}.json"
done

uv run python -m task1_short_term.analyze --results "$OUT/results/raw" --logs "$OUT/logs" --out "$OUT/results"
uv run python -m task1_short_term.compaction_loss "$OUT/logs" --out "$OUT/results/compaction_loss.md"
