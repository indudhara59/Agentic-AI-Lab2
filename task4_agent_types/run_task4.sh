#!/usr/bin/env bash
# Task 4: the loops on the bench suite (10 tasks), cache off, same budget per task for every configuration
# (30 steps, 400k prompt tokens; loops with attempts split the steps). At most 3 configurations run at the
# same time: the gateway allows 100 requests per minute per key, and rate-limit waits would distort latency.
#   MINI=openai.gpt-4o-mini LUNA=openai.gpt-6-luna RUNS=2 OUT=task4_agent_types bash task4_agent_types/run_task4.sh
#   free smoke test:  MINI=fake LUNA=fake RUNS=1 OUT=/tmp/t4 bash task4_agent_types/run_task4.sh
set -euo pipefail
cd "$(dirname "$0")/.."

MINI="${MINI:-openai.gpt-4o-mini}"
LUNA="${LUNA:-openai.gpt-6-luna}"
RUNS="${RUNS:-2}"
OUT="${OUT:-task4_agent_types}"
LOGS="$OUT/logs"
mkdir -p "$LOGS" "$OUT/results/raw"

run() {  # name model loop [loop-options]
  local name=$1 model=$2 loop=$3 options=${4:-"{}"}
  uv run python -m mini_agent.runner bench --model "$model" --loop "$loop" --loop-options "$options" \
    --runs "$RUNS" --cache-mode off --extra-modules task4_agent_types/loops.py \
    --run-dir "$LOGS/$name" --out "$OUT/results/raw/$name.json" > "$LOGS/$name.out" 2>&1
}

run mini_reflexion      "$MINI" reflexion '{"attempts": 3}' &
run mini_react_thought  "$MINI" react_thought &
run mini_act_only       "$MINI" act_only &
wait
run mini_plan_reflexion "$MINI" plan_reflexion '{"attempts": 3}' &
run mini_plan_execute   "$MINI" plan_execute &
run luna_react_thought  "$LUNA" react_thought &
wait
run luna_act_only       "$LUNA" act_only


uv run python task3_economics/cost_report.py "$LOGS"/*/ --out "$OUT/results"
uv run python -m task4_agent_types.analyze --logs "$LOGS" --out "$OUT/results"
