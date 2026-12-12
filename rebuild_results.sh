#!/usr/bin/env bash
# Rebuilds every table and figure from the submitted logs, without a single model call.
# After running it, `git status` shows no change: every reported number comes from the logs.
set -euo pipefail
cd "$(dirname "$0")"

# Task 1: results table, per question, budget breakdown, compaction loss
uv run python -m task1_short_term.analyze --results task1_short_term/results/raw --logs task1_short_term/logs \
  --out task1_short_term/results
uv run python -m task1_short_term.compaction_loss task1_short_term/logs --out task1_short_term/results/compaction_loss.md

# Task 2: per task, learning curve, memory growth, change, poisoned document, final memories
uv run python -m task2_long_term.analyze --results task2_long_term/results/raw --logs task2_long_term/logs \
  --out task2_long_term/results

# Task 3: cost per configuration, the long trajectory, and Tasks 1 and 2 priced with the same cost model
uv run python task3_economics/cost_report.py task3_economics/logs/* --out task3_economics/results
long=$(ls -d task3_economics/logs/explore_p2_reshape/*_run1/*/ | while read -r d; do
  echo "$(grep -c '"tag": "step' "$d/llm.jsonl" 2>/dev/null || echo 0) $d"; done | sort -n | tail -1 | cut -d' ' -f2)
uv run python task3_economics/cost_report.py task3_economics/logs/explore_p2_reshape \
  --out task3_economics/results/long_trajectory --trajectory "${long%/}"
uv run python task3_economics/cost_report.py task1_short_term/logs --out task3_economics/results/task1_policies
uv run python task3_economics/cost_report.py task2_long_term/logs --out task3_economics/results/task2_memories

# Task 4: cost tables and loop analysis
if [[ -d task4_agent_types/logs ]]; then
  uv run python task3_economics/cost_report.py task4_agent_types/logs/*/ --out task4_agent_types/results
  uv run python -m task4_agent_types.analyze --logs task4_agent_types/logs --out task4_agent_types/results
fi

# all figures
uv run --with matplotlib python make_figures.py
