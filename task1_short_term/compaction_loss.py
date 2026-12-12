"""Inspects compaction events of P3 runs: what was dropped, what the summary kept, and whether the agent
needed something it lost.

Method (how we "find out" whether a lost fact was needed): every tool call made in the dropped steps is
compared with the tool calls made AFTER the compaction. If the agent repeats a read/search after the
compaction, the information was lost and needed again (re-acquisition). Dropped file paths and stage/key
names that are missing from the summary are listed as candidate lost facts; the final answer (submitted)
shows whether those facts ended up mattering.

    python -m task1_short_term.compaction_loss task1_short_term/logs --out task1_short_term/results/compaction_loss.md
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from task1_short_term.budget import load_log

NAME = re.compile(r"[A-Za-z_][\w./-]*\.(?:py|toml|md)|@?\b[a-z]+(?:_[a-z0-9]+)+\b")


def calls_of(messages: list[dict]) -> list[tuple[str, str]]:
    out = []
    for message in messages:
        for call in message.get("tool_calls") or []:
            out.append((call["function"]["name"], call["function"]["arguments"]))
    return out


def analyse(log: Path) -> list[dict]:
    entries = load_log(log)
    result_file = log.parent / "result.json"
    result = json.loads(result_file.read_text()) if result_file.exists() else {}
    events = []
    for position, entry in enumerate(entries):
        if entry.get("type") != "compaction":
            continue
        dropped = entry["dropped_messages"]
        dropped_calls = calls_of(dropped)
        later_calls = []
        for later in entries[position + 1:]:
            if later.get("type") == "call" and str(later.get("tag", "")).startswith("step"):
                later_calls.extend(calls_of([later.get("response", {})]))
        repeated = [c for c in dropped_calls if c in later_calls]
        dropped_text = " ".join(str(m.get("content") or "") for m in dropped)
        summary = entry["summary"]
        names = sorted({n for n in NAME.findall(dropped_text) if len(n) > 5})
        lost = [n for n in names if n not in summary]
        events.append({"log": f"{log.parent.parent.name}/{log.parent.name}", "step": entry["step"],
                       "compaction": entry["compaction"], "dropped_steps": entry["dropped_steps"],
                       "tokens_before": entry["tokens_before"], "tokens_after": entry["tokens_after"],
                       "summary_valid": entry["summary_valid"], "notes_survived": entry.get("notes_survived"),
                       "summary": summary, "dropped_calls": dropped_calls, "repeated_after_compaction": repeated,
                       "names_in_dropped_not_in_summary": lost[:60], "success": result.get("success"),
                       "submitted": result.get("submitted")})
    return events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    events = []
    for log in sorted(args.logs.glob("explore_p3_compaction*/*/llm.jsonl")):
        events.extend(analyse(log))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(json.dumps(events, indent=2), encoding="utf-8")
    lines = ["# Compaction events (P3)", "", f"{len(events)} compaction events found.", ""]
    for e in events:
        lines += [f"## {e['log']} - compaction {e['compaction']} at step {e['step']}",
                  f"- dropped steps {e['dropped_steps'][0]}-{e['dropped_steps'][1]}, context "
                  f"{e['tokens_before']} -> {e['tokens_after']} tokens, summary valid: {e['summary_valid']}, "
                  f"agent notes survived: {e['notes_survived']}",
                  f"- task solved: {e['success']}",
                  f"- tool calls repeated after the compaction (lost and needed again): {len(e['repeated_after_compaction'])}",
                  *[f"  - `{name}({args[:120]})`" for name, args in e["repeated_after_compaction"]],
                  "- names in the dropped steps that the summary does not mention (candidate lost facts):",
                  "  " + ", ".join(f"`{n}`" for n in e["names_in_dropped_not_in_summary"]),
                  "", "Summary:", "", "```", e["summary"], "```", ""]
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(events)} events -> {args.out}")


if __name__ == "__main__":
    main()
