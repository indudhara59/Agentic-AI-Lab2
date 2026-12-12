"""Context budget breakdown: where the tokens of one model call go.

For every logged call (llm.jsonl, also refused calls that hit the context limit) the per-message token
counts of the log are grouped into components:

    system_prompt   the system prompt
    tool_schemas    the JSON schemas of the tools (sent with every call)
    task            the task prompt
    memory          long-term memory injected at the start (Task 2)
    notes           the scratchpad: results of notes_read/notes_write and the arguments of notes_write
    summary         messages a context policy inserted (compaction summary, window marker, hints)
    observations    all other tool results
    history         the agent's own earlier turns (assistant messages, tool-call arguments, nudges)

Token counts are the local tiktoken estimates of the log (the same numbers the 8000-token window uses).

    python -m task1_short_term.budget runs/<run>/<task>/llm.jsonl                 # first and last call
    python -m task1_short_term.budget runs/<run>/<task>/llm.jsonl --all --csv out.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from common.llm_client import count_tokens

COMPONENTS = ["system_prompt", "tool_schemas", "task", "memory", "notes", "summary", "observations", "history"]
NOTES_TOOLS = {"notes_read", "notes_write"}


def load_log(path: Path) -> list[dict]:
    entries = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                entries.append(json.loads(line))
    return entries


def agent_calls(entries: list[dict]) -> list[dict]:
    """Calls of the agent loop (tag stepN), including the refused one, in order."""
    return [e for e in entries if e.get("type") in ("call", "refused") and str(e.get("tag", "")).startswith("step")]


def classify(messages: list[dict] | None, message_tokens: list[dict]) -> list[tuple[str, int]]:
    """(component, tokens) per message. Refused calls have no message bodies: then the kind decides."""
    names: dict[str, str] = {}
    for message in messages or []:
        for call in message.get("tool_calls") or []:
            names[call.get("id")] = call.get("function", {}).get("name", "")
    out = []
    for position, info in enumerate(message_tokens):
        message = (messages or [])[position] if messages and position < len(messages) else {}
        kind, role, tokens = info.get("kind", ""), info.get("role", ""), info.get("tokens", 0)
        if kind == "system":
            out.append(("system_prompt", tokens))
        elif kind == "task":
            out.append(("task", tokens))
        elif kind == "memory":
            out.append(("memory", tokens))
        elif kind == "summary":
            out.append(("summary", tokens))
        elif role == "tool":
            out.append(("notes" if names.get(message.get("tool_call_id")) in NOTES_TOOLS else "observations", tokens))
        elif role == "assistant" and message:
            notes = sum(count_tokens(c["function"].get("arguments", "")) for c in message.get("tool_calls") or []
                        if c.get("function", {}).get("name") == "notes_write")
            out.append(("notes", notes))
            out.append(("history", tokens - notes))
        else:
            out.append(("history", tokens))
    return out


def breakdown(entry: dict) -> dict:
    """Token breakdown of one logged call."""
    row = {c: 0 for c in COMPONENTS}
    row["tool_schemas"] = entry.get("tools_tokens", 0)
    for component, tokens in classify(entry.get("messages"), entry.get("message_tokens", [])):
        row[component] += tokens
    row["total"] = sum(row[c] for c in COMPONENTS)
    row["tag"] = entry.get("tag")
    row["type"] = entry.get("type")
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    parser.add_argument("--all", action="store_true", help="every call, not only the first and the last")
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    calls = agent_calls(load_log(args.log))
    if not calls:
        raise SystemExit("no agent calls in this log")
    chosen = calls if args.all else [calls[0], calls[-1]]
    rows = [breakdown(c) for c in chosen]
    header = ["tag", "type", *COMPONENTS, "total"]
    print(" ".join(f"{h:>13}" for h in header))
    for row in rows:
        print(" ".join(f"{str(row[h]):>13}" for h in header))
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            writer.writerows({h: r[h] for h in header} for r in rows)


if __name__ == "__main__":
    main()
