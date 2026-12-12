#!/usr/bin/env bash
# Task 3: bench baselines, the two levers, the retry measurement, then the cost report over the Task 3 runs
# and (lever "context/memory savings, priced") over the Task 1 and Task 2 runs.
#
#   bash task3_economics/run_task3.sh
#   LUNA=fake MINI=fake OUT=/tmp/t3 bash task3_economics/run_task3.sh     # free smoke test, not a measurement
set -euo pipefail
cd "$(dirname "$0")/.."

LUNA="${LUNA:-openai.gpt-6-luna}"
MINI="${MINI:-openai.gpt-4o-mini}"
RUNS="${RUNS:-2}"
OUT="${OUT:-task3_economics}"
LOGS="$OUT/logs"
RAW="$OUT/results/raw"
EXTRA=(--extra-modules task3_economics/levers.py --cache-mode off)

run() {  # run <config name> <suite> [runner args...]
  local name="$1" suite="$2"; shift 2
  uv run python -m mini_agent.runner "$suite" "${EXTRA[@]}" --run-dir "$LOGS/$name" --out "$RAW/$name.json" "$@"
}

# baselines (same 10 bench tasks for every configuration)
run bench_luna        bench --model "$LUNA" --runs "$RUNS"
run bench_mini        bench --model "$MINI" --runs "$RUNS"
# lever 2: cascade gpt-4o-mini -> luna, escalation on visible failure signals only
run bench_cascade     bench --model "$MINI" --runs "$RUNS" --loop cascade \
                      --loop-options "{\"tiers\": [\"$MINI\", \"$LUNA\"]}"
# lever 1: prefix caching - observation shaping that reshapes old steps (P2) vs. shaping once at arrival
run explore_p2_reshape explore --model "$LUNA" --runs "$RUNS" --policy p2_observation_shaping \
                      --extra-modules task1_short_term/policies.py,task3_economics/levers.py
run explore_p2_stable  explore --model "$LUNA" --runs "$RUNS" --policy p2_stable_prefix
run bench_luna_stable  bench   --model "$LUNA" --runs "$RUNS" --policy p2_stable_prefix
# retry measurement: n=3 sequential retries in one context vs. 3 independent fresh attempts (weak model,
# all 10 bench tasks; the hidden check is the oracle that decides whether an attempt failed)
run retry_same_context bench --model "$MINI" --loop retry_same_context --loop-options '{"attempts": 3}'
run retry_fresh        bench --model "$MINI" --loop retry_fresh        --loop-options '{"attempts": 3}'

# cost report over all Task 3 runs
uv run python task3_economics/cost_report.py "$LOGS"/* --out "$OUT/results"
# one long trajectory, per call (the explore run with the most steps)
long=$(ls -d "$LOGS"/explore_p2_reshape/*_run1/*/ | while read -r d; do
  echo "$(grep -c '"tag": "step' "$d/llm.jsonl" 2>/dev/null || echo 0) $d"; done | sort -n | tail -1 | cut -d' ' -f2)
if [[ -n "$long" ]]; then uv run python task3_economics/cost_report.py "$LOGS"/explore_p2_reshape \
  --out "$OUT/results/long_trajectory" --trajectory "${long%/}"; fi
# context/memory savings from Tasks 1 and 2, priced with the same cost model
if [[ -d task1_short_term/logs ]]; then uv run python task3_economics/cost_report.py task1_short_term/logs --out "$OUT/results/task1_policies"; fi
if [[ -d task2_long_term/logs ]]; then uv run python task3_economics/cost_report.py task2_long_term/logs --out "$OUT/results/task2_memories"; fi
