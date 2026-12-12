"""Task 1 - context policies P0..P3.

Load with:
    python -m mini_agent.runner explore --policy p3_compaction --extra-modules task1_short_term/policies.py

    P0  full_replay              the provided baseline (registered by mini_agent itself)
    P1  p1_sliding_window        system prompt + task + the last k steps
    P2  p2_observation_shaping   every step is kept, tool results are shrunk and de-duplicated
    P3  p3_compaction            above a threshold the model summarises old steps (STATE / NEXT STEPS /
                                 LEARNINGS); the summary is also written to the notes file (scratchpad),
                                 which is re-read into the context after every compaction

All policies cut only along step boundaries (Message.step), so an assistant message with tool calls is
never separated from its tool results.
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import replace
from typing import Any

from common.llm_client import count_tokens, tools_tokens
from mini_agent.policies import POLICIES, ContextPolicy, FullReplay, Message
from mini_agent.tools import TOOL_SPECS

# tokens of the tool schemas, sent with every call (counted against the context window by the agent)
SCHEMA_TOKENS = tools_tokens([{"type": "function", "function": {"name": n, "description": d, "parameters": p}}
                              for n, (d, p) in TOOL_SPECS.items()])
DEFAULT_CONTEXT_LIMIT = 8_000
POLICY_KIND = "summary"  # kind of every message a policy inserts (marker, hint, compaction summary)


# --------------------------------------------------------------------------- helpers

def total_tokens(messages: list[Message]) -> int:
    return sum(m.tokens for m in messages)


def split_steps(messages: list[Message]) -> tuple[list[Message], "OrderedDict[int, list[Message]]"]:
    """head = everything before step 1 (system, memory, task, policy messages);
    steps = step number -> messages of that step (assistant + its tool results / nudges)."""
    head: list[Message] = []
    steps: OrderedDict[int, list[Message]] = OrderedDict()
    for message in messages:
        if message.step <= 0:
            head.append(message)
        else:
            steps.setdefault(message.step, []).append(message)
    return head, steps


def message_budget(context_limit: int, reserve: int = 250) -> int:
    """Tokens available for messages: the window minus the tool schemas and a small reserve."""
    return context_limit - SCHEMA_TOKENS - reserve


def tool_call_index(messages: list[Message]) -> dict[str, tuple[str, dict]]:
    """tool_call_id -> (tool name, parsed arguments)."""
    index: dict[str, tuple[str, dict]] = {}
    for message in messages:
        for call in message.tool_calls or []:
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            index[call["id"]] = (call["function"]["name"], args if isinstance(args, dict) else {})
    return index


def parse_observation(content: str | None) -> dict:
    try:
        data = json.loads(content or "")
        return data if isinstance(data, dict) else {"ok": True, "output": data}
    except json.JSONDecodeError:
        return {"ok": True, "output": content}


def dump(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


# --------------------------------------------------------------------------- P1

class SlidingWindow(ContextPolicy):
    """P1: keep the system prompt, (memory,) the task and the last `keep_last` steps.

    Dropped: every assistant turn and every tool result older than the window, including their content
    (file contents, search results, command output). The notes file is NOT dropped (it lives outside the
    context, the agent can re-read it). A one-line marker says how many steps were removed.
    If the window still does not fit the budget, k is reduced step by step (down to 1)."""

    name = "p1_sliding_window"

    def __init__(self, ctx, keep_last: int = 4, context_limit: int = DEFAULT_CONTEXT_LIMIT, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.keep_last = keep_last
        self.budget = message_budget(context_limit)
        self.max_dropped_steps = 0
        self.shrinks = 0
        self.calls = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        self.calls += 1
        head, steps = split_steps(messages)
        keys = list(steps)
        k = self.keep_last
        while True:
            kept = keys[-k:] if k > 0 else []
            dropped = keys[: len(keys) - len(kept)]
            out = list(head)
            if dropped:
                out.append(Message(role="user", kind=POLICY_KIND, content=(
                    f"[context window] Steps {dropped[0]}-{dropped[-1]} ({len(dropped)} steps: their tool calls "
                    "and results) were removed to save space. Facts you saved with notes_write are still "
                    "available via notes_read.")))
            for key in kept:
                out.extend(steps[key])
            if total_tokens(out) <= self.budget or k <= 1:
                break
            k -= 1
            self.shrinks += 1
        self.max_dropped_steps = max(self.max_dropped_steps, len(dropped))
        return out

    def stats(self) -> dict:
        return {"policy": self.name, "keep_last": self.keep_last, "max_dropped_steps": self.max_dropped_steps,
                "window_shrinks": self.shrinks}


# --------------------------------------------------------------------------- P2

OUTLINE_CODE = re.compile(r"^\s*(@|def |async def |class |import |from \S+ import |[A-Z][A-Z0-9_]*\s*=|#.*(TODO|FIXME))")
OUTLINE_TEXT = re.compile(r"^\s*(\[|#|[\w.\-]+\s*=|- )")
LINE = re.compile(r"^\s*(\d+) \| (.*)$")


def outline_file(content: str, path: str, max_chars: int) -> tuple[str, bool]:
    """Structured view of a read_file result: for code the decorators, signatures, imports, constants,
    TODOs and the first docstring line of each class/function; for text/config the headings and keys.
    Line numbers are kept, so the agent can re-read exactly what it needs."""
    rows = content.splitlines()
    pattern = OUTLINE_CODE if path.endswith(".py") else OUTLINE_TEXT
    keep: list[str] = []
    previous_was_def = False
    for row in rows:
        match = LINE.match(row)
        code = match.group(2) if match else row
        if pattern.match(code) or (previous_was_def and code.strip().startswith(('"""', "'''"))):
            keep.append(row)
        previous_was_def = bool(re.match(r"^\s*(def |async def |class )", code))
    text = "\n".join(keep)
    cut = len(text) > max_chars
    return (text[:max_chars] + "\n... [outline cut]" if cut else text), True


def compact_list(files: list[str], max_chars: int) -> str:
    groups: OrderedDict[str, list[str]] = OrderedDict()
    for path in files:
        folder, _, name = path.rpartition("/")
        groups.setdefault(folder + "/" if folder else "./", []).append(name)
    text = "\n".join(f"{folder} {' '.join(names)}" for folder, names in groups.items())
    return text if len(text) <= max_chars else text[:max_chars] + "\n... [list cut]"


def compact_matches(matches: list[str], limit: int) -> str:
    groups: OrderedDict[str, list[str]] = OrderedDict()
    for match in matches[:limit]:
        path, _, rest = match.partition(":")
        line, _, text = rest.partition(":")
        groups.setdefault(path, []).append(f"L{line}:{text[:160]}")
    return "\n".join(f"{path}: " + " | ".join(items) for path, items in groups.items())


def tail_output(text: str, lines: int) -> str:
    rows = text.splitlines()
    important = [r for r in rows[:-lines] if re.search(r"(FAILED|Error|error:|assert)", r)][:10]
    return "\n".join(important + (["..."] if important else []) + rows[-lines:])


def shape_observation(tool: str, args: dict, content: str, recent: bool, caps: dict) -> str:
    """Returns a smaller, structured version of one tool result."""
    data = parse_observation(content)
    if not data.get("ok", True) or not isinstance(data.get("output"), dict):
        text = content or ""
        cap = caps["raw"] if recent else caps["old"]
        return text if len(text) <= cap else text[:cap] + " ...[cut]"
    out = data["output"]
    if tool == "read_file":
        body = out.get("content", "")
        path = out.get("path", args.get("path", ""))
        if recent:
            cut = len(body) > caps["raw"]
            shaped = {"path": path, "start_line": out.get("start_line"),
                      "content": body[: caps["raw"]] + ("\n... [cut, re-read with start_line]" if cut else "")}
        else:
            text, _ = outline_file(body, path, caps["old"])
            shaped = {"path": path, "view": "outline (signatures, decorators, imports, docstrings)", "content": text}
        if out.get("note"):
            shaped["note"] = out["note"]
        return dump({"ok": True, "output": shaped})
    if tool == "list_files":
        files = out.get("files", [])
        return dump({"ok": True, "output": {"count": out.get("count", len(files)),
                                            "files_by_folder": compact_list(files, caps["raw"] if recent else caps["old"])}})
    if tool == "search_code":
        matches = out.get("matches", [])
        limit = caps["matches_recent"] if recent else caps["matches_old"]
        return dump({"ok": True, "output": {"total_matches": out.get("total_matches", len(matches)),
                                            "shown": min(limit, len(matches)),
                                            "matches_by_file": compact_matches(matches, limit)}})
    if tool == "run_command":
        return dump({"ok": True, "output": {"exit_code": out.get("exit_code"),
                                            "output_tail": tail_output(out.get("output", ""), 30 if recent else 6)}})
    return content or ""


def stub(tool: str, args: dict) -> str:
    detail = args.get("path") or args.get("pattern") or args.get("command") or ""
    return dump({"ok": True, "output": f"[elided to save context: {tool} {detail}]".strip()})


class ObservationShaping(ContextPolicy):
    """P2: every step stays in the context, but tool results are shrunk:

    - structured instead of raw (file outline, files grouped by folder, matches grouped by file,
      command exit code + tail),
    - caps per result: the last `recent_steps` steps get generous caps, older steps the compact form,
    - no duplicated file content: if the same file is read again later, the earlier copy is replaced by
      a pointer to the later one,
    - if the context still does not fit, the oldest results are replaced by one-line stubs (the step and
      its tool call stay).

    Shaping is done on copies every call (the history itself stays raw), so the compact form of an old
    step can be recomputed. Side effect: the prefix of the prompt changes as steps age (see Task 3)."""

    name = "p2_observation_shaping"

    def __init__(self, ctx, recent_steps: int = 1, context_limit: int = DEFAULT_CONTEXT_LIMIT,
                 raw_cap: int = 3500, old_cap: int = 900, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.recent_steps = recent_steps
        self.budget = message_budget(context_limit)
        self.caps = {"raw": raw_cap, "old": old_cap, "matches_recent": 40, "matches_old": 12}
        self.tokens_raw = 0
        self.tokens_sent = 0
        self.stubs = 0
        self.dedup = 0

    def shape(self, messages: list[Message], step: int, recent_from: int) -> list[Message]:
        index = tool_call_index(messages)
        last_read: dict[str, int] = {}
        for position, message in enumerate(messages):
            if message.role == "tool" and message.tool_call_id in index:
                tool, args = index[message.tool_call_id]
                if tool == "read_file":
                    last_read[f"{args.get('path')}:{args.get('start_line', 1)}"] = position
        out: list[Message] = []
        for position, message in enumerate(messages):
            if message.role != "tool" or message.tool_call_id not in index:
                out.append(message)
                continue
            tool, args = index[message.tool_call_id]
            key = f"{args.get('path')}:{args.get('start_line', 1)}"
            if tool == "read_file" and last_read.get(key, position) != position:
                later = messages[last_read[key]].step
                self.dedup += 1
                content = dump({"ok": True, "output": {"path": args.get("path"),
                                                       "note": f"same content is shown again in step {later}"}})
            else:
                content = shape_observation(tool, args, message.content or "", message.step >= recent_from, self.caps)
            out.append(replace(message, content=content))
        return out

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        self.tokens_raw += total_tokens(messages)
        latest = max((m.step for m in messages), default=0)
        recent_from = latest - self.recent_steps + 1
        out = self.shape(messages, step, recent_from)
        if total_tokens(out) > self.budget:
            out = self.shape(messages, step, latest + 1)  # everything in compact form
        if total_tokens(out) > self.budget:  # last resort: stubs for the oldest results, oldest first
            index = tool_call_index(messages)
            for position, message in enumerate(out):
                if total_tokens(out) <= self.budget:
                    break
                if message.role == "tool" and message.tool_call_id in index and message.step < latest:
                    out[position] = replace(message, content=stub(*index[message.tool_call_id]))
                    self.stubs += 1
        self.tokens_sent += total_tokens(out)
        return out

    def stats(self) -> dict:
        return {"policy": self.name, "recent_steps": self.recent_steps, "message_tokens_raw": self.tokens_raw,
                "message_tokens_sent": self.tokens_sent, "stubbed_results": self.stubs, "deduplicated_reads": self.dedup}


# --------------------------------------------------------------------------- P3

SUMMARY_FIELDS = ("STATE:", "NEXT STEPS:", "LEARNINGS:")
AUTO_SECTION = "## [auto] Summary of compacted steps"
HINT = ("Context note: when this conversation grows too long, its older steps are replaced by a summary. "
        "Save intermediate findings you must not lose (file names, partial answers, what you already checked) "
        "with notes_write; the notes file survives every summary and is re-read for you afterwards.")

SUMMARY_PROMPT = """You compress the working memory of a software engineering agent that is in the middle of a task.
The transcript below will be deleted; your summary replaces it. Write exactly these three sections:

STATE: what has been done and what is known so far. Keep every concrete fact the remaining work needs:
file paths, function/class/stage names, config keys, partial answers, results of commands.
NEXT STEPS: what is still left to do, in order, so the agent can continue without re-reading.
LEARNINGS: facts about the repository and the tools that save time (what worked, what did not).

Plain text, at most 350 words, no preamble.

TASK:
{task}

PREVIOUS SUMMARY:
{previous}

AGENT NOTES FILE:
{notes}

TRANSCRIPT OF THE STEPS TO BE REMOVED:
{transcript}"""


def render_transcript(messages: list[Message], obs_cap: int) -> str:
    index = tool_call_index(messages)
    lines: list[str] = []
    for message in messages:
        if message.role == "assistant":
            if message.content:
                lines.append(f"[step {message.step}] agent: {message.content[:400]}")
            for call in message.tool_calls or []:
                lines.append(f"[step {message.step}] call {call['function']['name']}({call['function']['arguments'][:300]})")
        elif message.role == "tool":
            tool = index.get(message.tool_call_id, ("?", {}))[0]
            text = message.content or ""
            lines.append(f"[step {message.step}] result of {tool}: {text[:obs_cap]}{' ...[cut]' if len(text) > obs_cap else ''}")
        elif message.kind == "observation":
            lines.append(f"[step {message.step}] note: {(message.content or '')[:200]}")
    return "\n".join(lines)


class Compaction(ContextPolicy):
    """P3: above `threshold` tokens, all steps except the last `keep_last` are replaced by a model-written
    summary with STATE / NEXT STEPS / LEARNINGS. Everything before the summary is dropped (in place, for
    good). The summary is also written to the notes file (scratchpad, outside the context); right after the
    compaction the notes file is re-read and put into the context together with the summary, so whatever
    the agent saved with notes_write survives every compaction."""

    name = "p3_compaction"

    def __init__(self, ctx, threshold: int | None = None, keep_last: int = 1,
                 context_limit: int = DEFAULT_CONTEXT_LIMIT, summary_input_tokens: int = 6000, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.threshold = threshold or int(message_budget(context_limit) * 0.68)
        self.keep_last = keep_last
        self.summary_input_tokens = summary_input_tokens
        self.compactions = 0
        self.invalid_summaries = 0
        self.summary_tokens = 0
        self.hint_added = False

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        if not self.hint_added:
            position = next((i for i, m in enumerate(messages) if m.kind == "task"), len(messages) - 1) + 1
            messages.insert(position, Message(role="user", kind=POLICY_KIND, content=HINT))
            self.hint_added = True
        head, steps = split_steps(messages)
        if total_tokens(messages) > self.threshold and len(steps) > self.keep_last:
            self.compact(messages, step, head, steps)
        return list(messages)

    def compact(self, messages: list[Message], step: int, head: list[Message], steps) -> None:
        keys = list(steps)
        drop_keys, keep_keys = keys[: len(keys) - self.keep_last], keys[len(keys) - self.keep_last:]
        dropped = [m for k in drop_keys for m in steps[k]]
        previous = [m for m in head if m.kind == POLICY_KIND and (m.content or "").startswith("SUMMARY")]
        base_head = [m for m in head if m not in previous]
        task = next((m.content for m in head if m.kind == "task"), "")
        notes = self.agent_notes()

        obs_cap = 1500
        while True:
            transcript = render_transcript(dropped, obs_cap)
            prompt = SUMMARY_PROMPT.format(task=task, previous="\n".join(m.content or "" for m in previous) or "(none)",
                                           notes=notes or "(empty)", transcript=transcript)
            if count_tokens(prompt) <= self.summary_input_tokens or obs_cap <= 150:
                break
            obs_cap = int(obs_cap * 0.6)

        answer = self.ctx.llm.chat([{"role": "user", "content": prompt}], tag="compaction")
        summary = (answer.content or "").strip()
        valid = all(field in summary for field in SUMMARY_FIELDS)
        if not valid:  # the model did not keep the format: fall back to a deterministic summary
            self.invalid_summaries += 1
            calls = [f"{c['function']['name']}({c['function']['arguments'][:120]})"
                     for m in dropped for c in (m.tool_calls or [])]
            summary = ("STATE: steps {}-{} made these tool calls: {}\nNEXT STEPS: continue the task; re-read files if "
                       "details are needed.\nLEARNINGS: (summary model gave no usable answer) {}").format(
                drop_keys[0], drop_keys[-1], "; ".join(calls)[:1500], summary[:300])

        self.compactions += 1
        self.summary_tokens += count_tokens(summary)
        # scratchpad: the agent's own notes stay, the latest summary is (re)written as an auto section
        self.ctx.notes_write((notes.rstrip() + "\n\n" if notes.strip() else "")
                             + f"{AUTO_SECTION} (compaction {self.compactions}, steps {drop_keys[0]}-{drop_keys[-1]})\n"
                             + summary + "\n")
        reread = self.ctx.notes_read()  # re-read after compaction: proves the scratchpad survived
        summary_message = Message(role="user", kind=POLICY_KIND, content=(
            f"SUMMARY of steps {drop_keys[0]}-{drop_keys[-1]} (removed from the conversation; compaction "
            f"{self.compactions}). Your notes file, re-read after the compaction:\n\n{reread}"))
        tokens_before = total_tokens(messages)
        messages[:] = base_head + [summary_message] + [m for k in keep_keys for m in steps[k]]
        self.ctx.log({"type": "compaction", "step": step, "compaction": self.compactions,
                      "dropped_steps": [drop_keys[0], drop_keys[-1]], "tokens_before": tokens_before,
                      "tokens_after": total_tokens(messages), "summary_valid": valid, "summary": summary,
                      "notes_reread_chars": len(reread), "agent_notes_chars": len(notes.strip()),
                      "notes_survived": (notes.strip() in reread) if notes.strip() else None,
                      "dropped_messages": [m.to_api() | {"step": m.step} for m in dropped]})

    def agent_notes(self) -> str:
        """The notes file without our own auto section (that one is rewritten every compaction)."""
        text = self.ctx.notes_read() or ""
        return text.split(AUTO_SECTION)[0].rstrip()

    def stats(self) -> dict:
        return {"policy": self.name, "threshold": self.threshold, "compactions": self.compactions,
                "invalid_summaries": self.invalid_summaries, "summary_tokens": self.summary_tokens}


POLICIES["p0_full_replay"] = FullReplay
POLICIES[SlidingWindow.name] = SlidingWindow
POLICIES[ObservationShaping.name] = ObservationShaping
POLICIES[Compaction.name] = Compaction
