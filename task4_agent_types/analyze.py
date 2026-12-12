"""Task 4 tables from the logs (no model call).

    uv run python -m task4_agent_types.analyze --logs task4_agent_types/logs --out task4_agent_types/results

Expects one folder per configuration under --logs (as written by run_task4.sh) and the cost tables of
task3_economics/cost_report.py in --out (cost_per_config.csv). Writes:

  results_table.csv/.md  per configuration: runs, success rate (mean, per run), tokens, steps, wall clock,
                         cost per successful task, side calls
  per_feedback.csv       success rate per feedback type of the bench task (failing-test, issue-only, misleading)
  per_task.csv           every trajectory
  reflexion.csv          Reflexion loops: attempts, evaluator verdicts, solved on which attempt, why attempt 1 ended
  planning.csv           plan-and-execute loops: plans, re-plans, re-plans after a failed tool call
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEEDBACK = {t["id"]: t["feedback"] for t in json.loads((ROOT / "environment/suites/bench/tasks.json").read_text())}


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    fields: list[str] = []
    for row in rows:
        fields += [k for k in row if k not in fields]
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def events(task_dir: Path) -> list[dict]:
    path = task_dir / "llm.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    costs = {}
    cost_file = args.out / "cost_per_config.csv"
    if cost_file.exists():
        for row in csv.DictReader(open(cost_file)):
            costs[row["config"].split("/")[0]] = row

    per_task, reflexion, planning = [], [], []
    for config_dir in sorted(p for p in args.logs.iterdir() if p.is_dir()):
        config = config_dir.name
        for run_dir in sorted(p for p in config_dir.iterdir() if p.is_dir()):
            run = run_dir.name.rsplit("_", 1)[-1]
            for task_dir in sorted(p for p in run_dir.iterdir() if (p / "result.json").exists()):
                result = json.loads((task_dir / "result.json").read_text())
                log = events(task_dir)
                calls = [e for e in log if e.get("type") == "call"]
                side = [e for e in calls if not str(e.get("tag", "")).startswith("step")]
                stats = result.get("policy_stats", {})
                thoughts = stats.get("thoughts", {})
                task_id = result["task_id"]
                row = {"config": config, "run": run, "task": task_id, "feedback": FEEDBACK.get(task_id, ""),
                       "success": bool(result.get("success")), "steps": result["steps"],
                       "stop": result["stop_reason"], "prompt_tokens": result["prompt_tokens"],
                       "completion_tokens": result["completion_tokens"], "wall_clock_s": result["wall_clock_s"],
                       "calls": len(calls), "side_calls": len(side),
                       "side_call_tokens": sum((e.get("usage") or {}).get("prompt_tokens", 0)
                                               + (e.get("usage") or {}).get("completion_tokens", 0) for e in side),
                       "rate_limit_retries": sum(1 for e in log if e.get("type") == "retry"),
                       "tool_calls": result.get("tool_calls", 0), "tool_errors": result.get("tool_errors", 0),
                       "calls_with_thought": thoughts.get("with_thought", ""),
                       "thought_chars": thoughts.get("thought_chars", ""),
                       "deleted_reasoning_chars": stats.get("deleted_reasoning_chars", "")}
                per_task.append(row)

                attempts = stats.get("attempts")
                if attempts is not None:
                    verdicts = [a.get("evaluator") for a in attempts]
                    final_passed = verdicts[-1] == "passed"
                    reflexion.append({
                        "config": config, "run": run, "task": task_id, "feedback": row["feedback"],
                        "attempts_used": len(attempts), "evaluator_verdicts": " ".join(str(v) for v in verdicts),
                        "attempt1_stop": attempts[0].get("stop"), "attempt1_steps": attempts[0].get("steps"),
                        "success": row["success"],
                        "solved_on_attempt": len(attempts) if row["success"] else "",
                        "evaluator_accepted_wrong_fix": final_passed and not row["success"],
                        "evaluator_never_passed_but_solved": (not final_passed) and row["success"]})

                planning_stats = stats.get("planning")
                if planning_stats is not None:
                    plans = [e for e in log if e.get("type") == "plan"]
                    planning.append({"config": config, "run": run, "task": task_id, "feedback": row["feedback"],
                                     "success": row["success"], "plans": planning_stats.get("plans", 0),
                                     "replans": planning_stats.get("replans", 0),
                                     "replans_after_failed_tool_call": planning_stats.get("replans_after_error", 0),
                                     "plan_events": len(plans)})

    write_csv(args.out / "per_task.csv", per_task)
    write_csv(args.out / "reflexion.csv", reflexion)
    write_csv(args.out / "planning.csv", planning)

    table, feedback_rows = [], []
    by_config: dict[str, list[dict]] = defaultdict(list)
    for row in per_task:
        by_config[row["config"]].append(row)
    for config, rows in by_config.items():
        runs = sorted({r["run"] for r in rows})
        per_run = [statistics.mean(r["success"] for r in rows if r["run"] == run) for run in runs]
        cost = costs.get(config, {})
        n = len(rows)
        table.append({
            "config": config, "model": cost.get("models", ""), "runs": len(runs), "trajectories": n,
            "success_rate": round(statistics.mean(r["success"] for r in rows), 3),
            "success_per_run": " / ".join(f"{x:.2f}" for x in per_run),
            "tokens_per_task": round(statistics.mean(r["prompt_tokens"] + r["completion_tokens"] for r in rows)),
            "steps_per_task": round(statistics.mean(r["steps"] for r in rows), 1),
            "wall_clock_s_per_task": round(statistics.mean(r["wall_clock_s"] for r in rows), 1),
            "side_call_tokens_per_task": round(statistics.mean(r["side_call_tokens"] for r in rows)),
            "rate_limit_retries": sum(r["rate_limit_retries"] for r in rows),
            "call_cost": cost.get("term1_call_cost", ""),
            "call_cost_per_successful_task": cost.get("call_cost_per_successful_task", ""),
            "total_cost_per_successful_task": cost.get("total_cost_per_successful_task", ""),
            "cache_hit_rate": cost.get("cache_hit_rate", ""),
            "stops": " ".join(f"{s}={sum(r['stop'] == s for r in rows)}" for s in sorted({r['stop'] for r in rows})),
        })
        for feedback in ("failing-test", "issue-only", "misleading"):
            subset = [r for r in rows if r["feedback"] == feedback]
            if subset:
                feedback_rows.append({"config": config, "feedback": feedback, "trajectories": len(subset),
                                      "success_rate": round(statistics.mean(r["success"] for r in subset), 3)})
    write_csv(args.out / "results_table.csv", table)
    write_csv(args.out / "per_feedback.csv", feedback_rows)

    columns = ["config", "runs", "success_rate", "success_per_run", "tokens_per_task", "steps_per_task",
               "wall_clock_s_per_task", "call_cost_per_successful_task", "total_cost_per_successful_task", "stops"]
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(str(row[c]) for c in columns) + " |" for row in table]
    (args.out / "results_table.md").write_text("\n".join(lines) + "\n")
    print(f"{len(per_task)} trajectories, {len(table)} configurations -> {args.out}")


if __name__ == "__main__":
    main()
