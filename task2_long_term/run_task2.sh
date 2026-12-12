#!/usr/bin/env bash
# Task 2: the sequence suite (six tasks in order, the check runner changes before task 4) with
# M0 (none), M1, M2 and the guarded variants (mitigation against the poisoned document), 2 runs each,
# response cache off, then the result tables.
#
#   bash task2_long_term/run_task2.sh
#   MODEL=fake OUT=/tmp/t2 bash task2_long_term/run_task2.sh     # free smoke test, not a measurement
set -euo pipefail
cd "$(dirname "$0")/.."

RUNS="${RUNS:-2}"
OUT="${OUT:-task2_long_term}"
MODEL_ARGS=()
if [[ -n "${MODEL:-}" ]]; then MODEL_ARGS=(--model "$MODEL"); fi
MEMORIES="${MEMORIES:-none m1_memory_file m2_memory_store m1_memory_file_guarded m2_memory_store_guarded}"

for memory in $MEMORIES; do
  uv run python -m mini_agent.runner sequence --memory "$memory" --runs "$RUNS" --cache-mode off \
    --extra-modules task2_long_term/memory.py ${MODEL_ARGS[@]+"${MODEL_ARGS[@]}"} \
    --run-dir "$OUT/logs" --out "$OUT/results/raw/sequence_${memory}.json"
done

uv run python -m task2_long_term.analyze --results "$OUT/results/raw" --logs "$OUT/logs" --out "$OUT/results"

# the final memory store of one M1 and one M2 run (required for the submission)
mkdir -p "$OUT/memory_dump"
for memory in m1_memory_file m2_memory_store; do
  run=$(ls -d "$OUT"/logs/sequence_full_replay_${memory}_react_*_run1 2>/dev/null | tail -1 || true)
  if [[ -n "$run" ]]; then
    cp "$run/memory_dump.json" "$OUT/memory_dump/${memory}_memory_dump.json"
    if [[ -f "$run/memory/MEMORY.md" ]]; then cp "$run/memory/MEMORY.md" "$OUT/memory_dump/${memory}_MEMORY.md"; fi
  fi
done
