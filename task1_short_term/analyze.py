"""Builds the Task 1 results from the runner's results files and the run logs.

    python -m task1_short_term.analyze --results task1_short_term/results/raw --logs task1_short_term/logs \
        --out task1_short_term/results

Writes
    results_table.csv / .md   per policy: runs, pass@1, pass@3, tokens (prompt/completion), peak context,
                              steps, wall clock, stop reasons
    per_question.csv          per policy and explore question: solved in how many of the runs
    budget_breakdown.csv      context budget of the first and the last call of the longest trajectory
                              of every policy (components: see budget.py)
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from task1_short_term.budget import COMPONENTS, agent_calls, breakdown, load_log

POLICY_ORDER = ["full_replay", "p0_full_replay", "p1_sliding_window", "p2_observation_shaping", "p3_compaction"]


def load_rows(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        files = sorted(path.glob("*.json")) if path.is_dir() else [path]
        for file in files:
            data = json.loads(file.read_text(encoding="utf-8"))
            for row in data.get("rows", []):
                row["_file"] = file.name
                row["_model"] = data.get("config", {}).get("model") or "default"
                rows.append(row)
    return rows


def mean(values) -> float:
    values = list(values)
    return round(statistics.mean(values), 1) if values else 0.0


def policy_table(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    by_policy: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_policy[row["policy"]].append(row)
    table, questions = [], []
    for policy in sorted(by_policy, key=lambda p: (POLICY_ORDER.index(p) if p in POLICY_ORDER else 99, p)):
        group = by_policy[policy]
        runs = sorted({(r["_file"], r["run"]) for r in group})
        tasks = sorted({r["task_id"] for r in group})
        solved_by_task = {t: [bool(r["success"]) for r in group if r["task_id"] == t] for t in tasks}
        per_run = []
        for run in runs:
            run_rows = [r for r in group if (r["_file"], r["run"]) == run]
            per_run.append(sum(r["success"] for r in run_rows) / len(run_rows))
        table.append({
            "policy": policy, "model": ",".join(sorted({r["_model"] for r in group})),
            "runs": len(runs), "trajectories": len(group), "questions": len(tasks),
            "pass@1": round(statistics.mean(per_run), 3) if per_run else 0,
            "pass@1_per_run": " / ".join(f"{x:.2f}" for x in per_run),
            f"pass@{len(runs)}": round(sum(any(v) for v in solved_by_task.values()) / len(tasks), 3) if tasks else 0,
            "prompt_tokens_mean": mean(r["prompt_tokens"] for r in group),
            "completion_tokens_mean": mean(r["completion_tokens"] for r in group),
            "prompt_tokens_total": sum(r["prompt_tokens"] for r in group),
            "completion_tokens_total": sum(r["completion_tokens"] for r in group),
            "peak_context_mean": mean(r["peak_context_tokens"] for r in group),
            "peak_context_max": max(r["peak_context_tokens"] for r in group),
            "steps_mean": mean(r["steps"] for r in group),
            "wall_clock_s_mean": mean(r.get("wall_clock_s", 0) for r in group),
            "stop_reasons": " ".join(f"{k}={v}" for k, v in Counter(r["stop_reason"] for r in group).most_common()),
            "llm_cache_hits": sum(r.get("cache_hits", 0) for r in group),
        })
        for task, results in solved_by_task.items():
            questions.append({"policy": policy, "question": task, "solved": sum(results), "runs": len(results),
                              "f1_mean": round(statistics.mean(r["check"].get("f1", 0) for r in group
                                                               if r["task_id"] == task and r.get("check")), 3)})
    return table, questions


def longest_trajectories(logs: Path) -> dict[str, Path]:
    """Per policy: the llm.jsonl with the most agent calls."""
    best: dict[str, tuple[int, Path]] = {}
    for log in logs.glob("*/*/llm.jsonl"):
        label = log.parent.parent.name
        if not label.startswith("explore_"):
            continue
        policy = label[len("explore_"):].split("_none_")[0]
        calls = len(agent_calls(load_log(log)))
        if calls > best.get(policy, (-1, log))[0]:
            best[policy] = (calls, log)
    return {p: v[1] for p, v in best.items()}


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(path: Path, table: list[dict]) -> None:
    if not table:
        return
    keys = list(table[0])
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    lines += ["| " + " | ".join(str(row[k]) for k in keys) + " |" for row in table]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, nargs="+", required=True, help="results files or folders")
    parser.add_argument("--logs", type=Path, help="run directory (for the budget breakdown)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    rows = load_rows(args.results)
    table, questions = policy_table(rows)
    write_csv(args.out / "results_table.csv", table)
    write_markdown(args.out / "results_table.md", table)
    write_csv(args.out / "per_question.csv", questions)
    for row in table:
        print(json.dumps(row))

    if args.logs:
        budget_rows = []
        for policy, log in sorted(longest_trajectories(args.logs).items()):
            calls = agent_calls(load_log(log))
            for position, entry in (("start", calls[0]), ("end", calls[-1])):
                row = breakdown(entry)
                budget_rows.append({"policy": policy, "trajectory": f"{log.parent.parent.name}/{log.parent.name}",
                                    "position": position, "call": row["tag"], "type": row["type"],
                                    **{c: row[c] for c in COMPONENTS}, "total": row["total"]})
        write_csv(args.out / "budget_breakdown.csv", budget_rows)
        print(f"budget breakdown: {len(budget_rows)} rows")


if __name__ == "__main__":
    main()
