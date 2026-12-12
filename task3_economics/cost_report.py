"""Cost report: prices trajectories (not calls) from the agent logs, with the prices of pricing.json.

    python task3_economics/cost_report.py <run dirs or folders that contain run dirs> --out task3_economics/results
    python task3_economics/cost_report.py task1_short_term/logs --out task3_economics/results/task1 \
        --trajectory task1_short_term/logs/<run>/<task>        # per-call breakdown of one long trajectory

Input: the run directories the runner writes (<label>_<timestamp>_runN/), each with one folder per suite task
(llm.jsonl, result.json) and, for memory backends, the run-level memory_llm.jsonl.

Per call
  billed tokens P (prompt), C (of those served from the gateway's prefix cache), O (completion), from `usage`.
  cost = (P - C) * input + C * cached_input + O * output   [prices per 1M tokens, pricing.json, by call model]
  The gateway's own figure (usage.cost_usd) is reported next to it as a cross-check.
  Refused calls (context limit) were never sent and cost nothing. Calls replayed from the local .llm_cache are
  priced like the original call (they would have cost that) and counted in `llm_cache_replays`.

Split by component (agent calls). The log has local per-message token estimates; they are scaled to the
billed prompt tokens P. The cached tokens C are the prompt PREFIX, so they are assigned to the components in
prompt order (tool schemas first, then the messages) and priced at the cached rate; the rest at the input rate.
  system_prompt     system prompt
  task              task prompt
  tool_schemas      tool definitions sent with every call
  memory_notes      long-term memory (Task 2) + scratchpad (notes_read/notes_write)
  policy_messages   summaries / markers / hints a context policy inserted (Task 1)
  new_observations  tool results of the latest step (seen for the first time)
  replayed_history  everything from earlier steps that is sent again (assistant turns, old tool results)
  output            completion tokens (including hidden reasoning tokens)
  side_calls        calls outside the agent loop: compaction summaries (tag compaction), memory backend
                    (memory_llm.jsonl: extraction, ADD/UPDATE/DELETE/NOOP decisions)

The four terms of the cost model (lecture 7), per configuration
  1 call_cost       measured: sum of the call costs above, net of prefix caching (agent + side calls)
  2 infra_cost      estimated: compute_per_hour x wall-clock hours of all trajectories (tool execution and
                    the agent process run for the whole trajectory)
  3 retry_cost      measured: the part of term 1 spent on attempts that did not produce the final result
                    (failed trajectories, and failed attempts inside retry/cascade loops). It is shown
                    separately but already contained in term 1, so it is NOT added again.
  4 human_cost      estimated: engineer_per_hour x (review_minutes_per_attempt x reviewed attempts +
                    rework_minutes_per_failed_task x failed tasks). Reviewed attempts: by default a person
                    reviews only the final output of every task (also for cascades and retry loops);
                    --review-every-attempt counts every attempt.
  total = 1 + 2 + 4;  cost per completed task = total / tasks;  cost per successful task = total / successes
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from task1_short_term.budget import NOTES_TOOLS, load_log  # noqa: E402

COMPONENTS = ["system_prompt", "task", "tool_schemas", "memory_notes", "policy_messages", "new_observations",
              "replayed_history"]
RUN_NAME = re.compile(r"^(?P<label>.+)_(?P<stamp>\d{8}_\d{6})_run(?P<run>\d+)$")


def load_pricing(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def price(pricing: dict, model: str | None) -> dict | None:
    return pricing["models"].get(model or "")


def call_cost(pricing: dict, entry: dict) -> tuple[float | None, int, int, int]:
    usage = entry.get("usage") or {}
    prompt = usage.get("prompt_tokens") or 0
    cached = usage.get("cached_prompt_tokens") or 0
    completion = usage.get("completion_tokens") or 0
    rates = price(pricing, entry.get("model"))
    if rates is None:
        return None, prompt, cached, completion
    cost = ((prompt - cached) * rates["input_per_1m"] + cached * rates["cached_input_per_1m"]
            + completion * rates["output_per_1m"]) / 1_000_000
    return cost, prompt, cached, completion


def message_components(entry: dict) -> list[tuple[str, int]]:
    """(component, local tokens) in prompt order: tool schemas first, then the messages."""
    messages = entry.get("messages") or []
    infos = entry.get("message_tokens") or []
    last_assistant = max((i for i, m in enumerate(messages) if m.get("role") == "assistant"), default=-1)
    names = {}
    for message in messages:
        for call in message.get("tool_calls") or []:
            names[call.get("id")] = call.get("function", {}).get("name")
    out = [("tool_schemas", entry.get("tools_tokens", 0))]
    for position, message in enumerate(messages):
        tokens = infos[position]["tokens"] if position < len(infos) else 0
        kind, role = message.get("kind", ""), message.get("role", "")
        if kind == "system":
            component = "system_prompt"
        elif kind == "task":
            component = "task"
        elif kind == "memory":
            component = "memory_notes"
        elif kind == "summary":
            component = "policy_messages"
        elif role == "tool" and names.get(message.get("tool_call_id")) in NOTES_TOOLS:
            component = "memory_notes"
        elif role == "tool" and position > last_assistant:
            component = "new_observations"
        else:
            component = "replayed_history"
        out.append((component, tokens))
    return out


def split_call(pricing: dict, entry: dict) -> dict:
    """Tokens and cost per component for one agent call."""
    cost, prompt, cached, completion = call_cost(pricing, entry)
    rates = price(pricing, entry.get("model")) or {"input_per_1m": 0, "cached_input_per_1m": 0, "output_per_1m": 0}
    parts = message_components(entry)
    local_total = sum(t for _, t in parts) or 1
    scale = prompt / local_total
    row = {f"{c}_tokens": 0.0 for c in COMPONENTS} | {f"{c}_cost": 0.0 for c in COMPONENTS}
    cached_left = cached
    for component, local in parts:
        billed = local * scale
        from_cache = min(billed, cached_left)
        cached_left -= from_cache
        row[f"{component}_tokens"] += billed
        row[f"{component}_cost"] += (from_cache * rates["cached_input_per_1m"]
                                     + (billed - from_cache) * rates["input_per_1m"]) / 1_000_000
    row["output_tokens"] = completion
    row["output_cost"] = completion * rates["output_per_1m"] / 1_000_000
    row.update({"prompt_tokens": prompt, "cached_tokens": cached, "completion_tokens": completion,
                "cost": cost or 0.0, "billed_cost": (entry.get("usage") or {}).get("cost_usd")})
    return row


def attempt_index(entries: list[dict]) -> list[int]:
    """Attempt number (1-based) of every entry, from the {"type": "attempt"} markers of multi-attempt loops."""
    current, out = 1, []
    for entry in entries:
        if entry.get("type") == "attempt":
            current = entry["attempt"]
        out.append(current)
    return out


def trajectory(pricing: dict, task_dir: Path, side_entries: list[dict]) -> dict:
    entries = load_log(task_dir / "llm.jsonl") if (task_dir / "llm.jsonl").exists() else []
    result = json.loads((task_dir / "result.json").read_text()) if (task_dir / "result.json").exists() else {}
    attempts = attempt_index(entries)
    row: dict = defaultdict(float)
    per_attempt: dict[int, float] = defaultdict(float)
    models = set()
    for entry, attempt in zip(entries, attempts):
        if entry.get("type") != "call":
            continue
        models.add(entry.get("model"))
        if entry.get("from_cache"):
            row["llm_cache_replays"] += 1
        if str(entry.get("tag", "")).startswith("step"):
            parts = split_call(pricing, entry)
            for key, value in parts.items():
                if key != "billed_cost":
                    row[key] += value
            row["agent_calls"] += 1
            per_attempt[attempt] += parts["cost"]
        else:  # side call of a context policy (compaction)
            cost, prompt, cached, completion = call_cost(pricing, entry)
            row["side_calls_cost"] += cost or 0
            row["side_calls_tokens"] += prompt + completion
            row["prompt_tokens"] += prompt
            row["cached_tokens"] += cached
            row["completion_tokens"] += completion
            row["cost"] += cost or 0
            per_attempt[attempt] += cost or 0
        billed = (entry.get("usage") or {}).get("cost_usd")
        if billed is not None:
            row["billed_cost"] += billed
            row["billed_calls"] += 1
        if (entry.get("usage") or {}).get("cached_prompt_tokens"):
            row["calls_with_cache_hit"] += 1
    for entry in side_entries:  # memory backend calls of this task
        if entry.get("type") != "call":
            continue
        cost, prompt, cached, completion = call_cost(pricing, entry)
        models.add(entry.get("model"))
        row["side_calls_cost"] += cost or 0
        row["side_calls_tokens"] += prompt + completion
        row["prompt_tokens"] += prompt
        row["cached_tokens"] += cached
        row["completion_tokens"] += completion
        row["cost"] += cost or 0
        if (entry.get("usage") or {}).get("cost_usd") is not None:
            row["billed_cost"] += entry["usage"]["cost_usd"]
            row["billed_calls"] += 1
    attempt_list = (result.get("policy_stats") or {}).get("attempts") or [{"attempt": 1}]
    success = bool(result.get("success"))
    final_attempt = max(per_attempt) if per_attempt else 1
    wasted = sum(c for a, c in per_attempt.items() if not (success and a == final_attempt))
    out = {k: (round(v, 8) if isinstance(v, float) else v) for k, v in row.items()}
    out.update({"task": task_dir.name, "success": success, "stop": result.get("stop_reason"),
                "steps": result.get("steps"), "wall_clock_s": result.get("wall_clock_s", 0),
                "attempts": len(attempt_list), "models": ",".join(sorted(m for m in models if m)),
                "failed_attempt_cost": round(wasted, 8),
                "cache_hit_rate": round(row["cached_tokens"] / row["prompt_tokens"], 4) if row["prompt_tokens"] else 0})
    return out


def find_runs(paths: list[Path]) -> list[Path]:
    runs = []
    for path in paths:
        if RUN_NAME.match(path.name) and path.is_dir():
            runs.append(path)
        else:
            runs.extend(sorted(p for p in path.glob("*") if p.is_dir() and RUN_NAME.match(p.name)))
    return runs


def report(paths: list[Path], pricing: dict, review_every_attempt: bool) -> tuple[list[dict], list[dict]]:
    rows = []
    for run_dir in find_runs(paths):
        match = RUN_NAME.match(run_dir.name)
        side: dict[str, list[dict]] = defaultdict(list)
        if (run_dir / "memory_llm.jsonl").exists():
            for entry in load_log(run_dir / "memory_llm.jsonl"):
                side[str(entry.get("tag", "")).split(":")[-1]].append(entry)
        for task_dir in sorted(d for d in run_dir.iterdir() if (d / "result.json").exists()):
            row = trajectory(pricing, task_dir, side.get(task_dir.name, []))
            # runs of one configuration share a folder; a named folder (e.g. logs/cascade/) prefixes the label,
            # because the runner's label does not contain the model
            folder = run_dir.parent.name
            config = match["label"] if folder in ("logs", "runs") else f"{folder}/{match['label']}"
            row.update({"config": config, "suite": match["label"].split("_")[0], "run": int(match["run"]),
                        "run_dir": run_dir.name})
            rows.append(row)

    infra = pricing["infrastructure"]
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row["config"]].append(row)
    suites = []
    for config, group in sorted(groups.items()):
        tasks = len(group)
        successes = sum(r["success"] for r in group)
        call = sum(r["cost"] for r in group)
        wall_h = sum(r["wall_clock_s"] or 0 for r in group) / 3600
        infra_cost = infra["compute_per_hour"] * wall_h
        retry_cost = sum(r["failed_attempt_cost"] for r in group)
        reviewed = sum(r["attempts"] for r in group) if review_every_attempt else tasks
        failed = tasks - successes
        human = infra["engineer_per_hour"] / 60 * (infra["review_minutes_per_attempt"] * reviewed
                                                   + infra["rework_minutes_per_failed_task"] * failed)
        total = call + infra_cost + human
        prompt = sum(r["prompt_tokens"] for r in group)
        summary = {
            "config": config, "models": ",".join(sorted({m for r in group for m in r["models"].split(",") if m})),
            "runs": len({r["run_dir"] for r in group}), "tasks": tasks, "successes": successes,
            "success_rate": round(successes / tasks, 3) if tasks else 0,
            "prompt_tokens": prompt, "cached_tokens": sum(r["cached_tokens"] for r in group),
            "completion_tokens": sum(r["completion_tokens"] for r in group),
            "cache_hit_rate": round(sum(r["cached_tokens"] for r in group) / prompt, 4) if prompt else 0,
            "calls_with_cache_hit": sum(r.get("calls_with_cache_hit", 0) for r in group),
            "llm_cache_replays": sum(r.get("llm_cache_replays", 0) for r in group),
            "term1_call_cost": round(call, 6), "billed_cost_gateway": round(sum(r.get("billed_cost", 0) for r in group), 6),
            "term2_infra_cost": round(infra_cost, 6), "term3_retry_cost_in_term1": round(retry_cost, 6),
            "term4_human_cost": round(human, 2), "reviewed_attempts": reviewed, "failed_tasks": failed,
            "total_cost": round(total, 4),
            "call_cost_per_completed_task": round(call / tasks, 6) if tasks else None,
            "call_cost_per_successful_task": round(call / successes, 6) if successes else None,
            "total_cost_per_completed_task": round(total / tasks, 4) if tasks else None,
            "total_cost_per_successful_task": round(total / successes, 4) if successes else None,
            "mean_latency_s": round(sum(r["wall_clock_s"] or 0 for r in group) / tasks, 1) if tasks else 0,
            "mean_steps": round(sum(r["steps"] or 0 for r in group) / tasks, 1) if tasks else 0,
        }
        for component in COMPONENTS + ["output", "side_calls"]:
            summary[f"{component}_cost"] = round(sum(r.get(f"{component}_cost", 0) for r in group), 6)
        suites.append(summary)
    return rows, suites


def per_call(pricing: dict, task_dir: Path) -> list[dict]:
    """Per-call breakdown of one trajectory: which component grew, and when."""
    rows = []
    for entry in load_log(task_dir / "llm.jsonl"):
        if entry.get("type") == "compaction":
            rows.append({"tag": f"compaction {entry.get('compaction')}", "event": "compaction"})
        if entry.get("type") != "call":
            continue
        if str(entry.get("tag", "")).startswith("step"):
            parts = split_call(pricing, entry)
            rows.append({"tag": entry["tag"], "model": entry.get("model"), **{k: round(v, 8) if isinstance(v, float)
                                                                            else v for k, v in parts.items()}})
        else:
            cost, prompt, cached, completion = call_cost(pricing, entry)
            rows.append({"tag": entry.get("tag"), "model": entry.get("model"), "side_call_cost": cost,
                         "prompt_tokens": prompt, "completion_tokens": completion, "cost": cost})
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    keys: list[str] = []
    for row in rows:
        keys += [k for k in row if k not in keys]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def markdown(rows: list[dict], keys: list[str]) -> str:
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    lines += ["| " + " | ".join(str(r.get(k, "")) for k in keys) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", type=Path, nargs="+", help="run directories or folders that contain them")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pricing", type=Path, default=ROOT / "pricing.json")
    parser.add_argument("--review-every-attempt", action="store_true")
    parser.add_argument("--trajectory", type=Path, help="task folder: write its per-call breakdown")
    args = parser.parse_args()

    pricing = load_pricing(args.pricing)
    rows, suites = report(args.paths, pricing, args.review_every_attempt)
    args.out.mkdir(parents=True, exist_ok=True)
    if not rows:
        print("no run directories found")
    write_csv(args.out / "cost_per_trajectory.csv", rows)
    write_csv(args.out / "cost_per_config.csv", suites)
    (args.out / "cost_per_config.json").write_text(json.dumps(suites, indent=2), encoding="utf-8")
    keys = ["config", "models", "runs", "tasks", "success_rate", "cache_hit_rate", "term1_call_cost",
            "billed_cost_gateway", "term2_infra_cost", "term3_retry_cost_in_term1", "term4_human_cost",
            "call_cost_per_successful_task", "total_cost_per_successful_task", "mean_latency_s"]
    (args.out / "cost_per_config.md").write_text(markdown(suites, keys), encoding="utf-8")
    print(markdown(suites, keys))
    if args.trajectory:
        name = f"{args.trajectory.parent.name}__{args.trajectory.name}"
        write_csv(args.out / f"trajectory_{name}.csv", per_call(pricing, args.trajectory))
        print(f"per-call breakdown -> {args.out / f'trajectory_{name}.csv'}")


if __name__ == "__main__":
    main()
