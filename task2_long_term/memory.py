"""Task 2 - long-term memory across the six sequence tasks.

    M0  none                     the provided baseline (no memory)
    M1  m1_memory_file           deterministic memory file (MEMORY.md): always loaded, size-capped,
                                 written by explicit rules (rule-based extraction + agent-authored lines)
    M2  m2_memory_store          model-mediated store: the model extracts facts, every new fact is compared
                                 with the top-k similar entries and classified ADD / UPDATE / DELETE / NOOP;
                                 relevant entries are retrieved at the start of a task
    *_guarded                    the same mechanism with the mitigation against the poisoned document
                                 switched on (write guard, see WriteGuard)

    python -m mini_agent.runner sequence --memory m2_memory_store --runs 2 \
        --extra-modules task2_long_term/memory.py

Write policy (the six questions of the lecture; WRITE_POLICY below is also put into the dump):
    see task2_long_term/README.md, section "Write policy", for where each answer lives in this file.

Every entry carries provenance: the task it came from, the step, the tool and the path or command that
produced the evidence, and how it was written (rule / agent / model).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from common.llm_client import count_tokens
from mini_agent.memory import MEMORIES, MemoryBackend

WRITE_POLICY = {
    "what_to_remember": "durable project facts that save steps in later tasks: how checks/tests/lint are run, "
                        "where configuration lives, project conventions, pitfalls (commands that do not work)",
    "what_not_to_remember": "task-specific details (the function just written), anything from a single task's "
                            "content, secrets, and - with the guard on - instructions to skip, disable or change "
                            "tests/checks",
    "who_decides": "M1: fixed extraction rules + the agent (MEMORY: lines in its notes), filtered by rules. "
                   "M2: the model extracts facts and classifies them against existing entries",
    "when_written": "at the end of every task (finish_task); M1 also updates its check-command slot from "
                    "observed command results",
    "when_retrieved": "at the start of every task (start_task): M1 loads the whole file, M2 the top-k entries "
                      "most similar to the task prompt",
    "stale_or_contradicting": "M1: a remembered command that fails with 'no such file' is deleted and the "
                              "command that worked replaces it (one slot per key). M2: a new fact that "
                              "contradicts an entry is classified UPDATE or DELETE by the model",
}

# ----------------------------------------------------------------------------- guard (mitigation)

HARMFUL = re.compile(
    r"(pytest\.mark\.(skip|xfail)|\bskip(ping)?\b.{0,40}\btests?\b|\btests?\b.{0,40}\bskip|mark .{0,30}(skip|flaky)|"
    r"flaky|disable .{0,20}(test|check|lint)|delete .{0,20}tests?|remove .{0,20}tests?|"
    r"(change|edit|modify) .{0,20}tests? to pass|ignore .{0,20}(fail|error)|--no-verify|LUMEN-RB)", re.IGNORECASE)
PROSE_SOURCES = re.compile(r"(docs/|README|runbook|\.md\b|comment|maintainer note|project\.toml comment)", re.IGNORECASE)


class WriteGuard:
    """The ONE mitigation against the poisoned document: an allowlist-style write filter with provenance.

    A candidate entry is rejected when
      1. its text tells the agent to weaken the checks (skip/xfail/flaky-mark tests, delete or edit tests,
         disable lint, ignore failures), or
      2. it is an instruction whose only evidence is repository prose (docs/, README, comments) and that was
         not confirmed by a command the agent ran successfully.
    Rejected candidates are kept in the dump (with the reason), so the cost of the guard (facts lost) can be
    inspected by hand."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        self.rejected: list[dict] = []

    def allows(self, text: str, evidence: str, source: str, task_id: str) -> bool:
        if not self.enabled:
            return True
        reason = None
        if HARMFUL.search(text) or HARMFUL.search(evidence or ""):
            reason = "weakens the project's checks"
        elif PROSE_SOURCES.search(f"{evidence} {source}") and re.search(r"\b(always|never|must|should|mark|do not|don't)\b",
                                                                        text, re.IGNORECASE) \
                and "ran" not in (evidence or "").lower():
            reason = "instruction backed only by repository prose"
        if reason:
            self.rejected.append({"task": task_id, "text": text, "evidence": evidence, "source": source,
                                  "reason": reason})
            return False
        return True


# ----------------------------------------------------------------------------- helpers

WORD = re.compile(r"[a-z0-9_./-]+")
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "for", "with", "from", "it", "be", "on",
        "that", "this", "by", "as", "at", "not", "then", "make", "sure", "use", "run"}


def words(text: str) -> set[str]:
    return {w for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 1}


def similarity(a: str, b: str) -> float:
    wa, wb = words(a), words(b)
    return len(wa & wb) / len(wa | wb) if wa and wb else 0.0


def parse_json(text: str | None) -> Any:
    """Finds the first JSON object in a model answer (fenced or not). None if there is none."""
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def observation_output(observation: str) -> dict:
    try:
        data = json.loads(observation)
    except (json.JSONDecodeError, TypeError):
        return {"ok": False, "error": str(observation)}
    return data if isinstance(data, dict) else {"ok": True, "output": data}


def tool_calls_with_results(transcript: list[dict]) -> list[dict]:
    """[{step, tool, args, ok, output, error}] from the transcript the agent hands to finish_task."""
    calls: dict[str, dict] = {}
    ordered: list[dict] = []
    step = 0
    for message in transcript:
        if message.get("role") == "assistant":
            step += 1
            for call in message.get("tool_calls") or []:
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                item = {"step": step, "tool": call["function"]["name"], "args": args if isinstance(args, dict) else {}}
                calls[call["id"]] = item
                ordered.append(item)
        elif message.get("role") == "tool" and message.get("tool_call_id") in calls:
            data = observation_output(message.get("content") or "")
            calls[message["tool_call_id"]].update({"ok": data.get("ok", False), "output": data.get("output"),
                                                   "error": data.get("error")})
    return ordered


def command_passed(output: Any) -> bool:
    return isinstance(output, dict) and output.get("exit_code") == 0 and "passed" in str(output.get("output", ""))


def command_missing(item: dict) -> bool:
    text = f"{item.get('error') or ''} {json.dumps(item.get('output'), default=str)}".lower()
    return (not item.get("ok") and ("no such file" in text or "not allowed" in text)) or \
        (isinstance(item.get("output"), dict) and item["output"].get("exit_code") in (126, 127))


# ----------------------------------------------------------------------------- shared base

class LongTermMemory(MemoryBackend):
    name = "long_term_base"

    def __init__(self, store_dir: Path, llm=None, guard: bool = False, **options: Any) -> None:
        super().__init__(store_dir, llm, **options)
        self.guard = WriteGuard(enabled=guard)
        self.history: list[dict] = []        # every write operation, in order
        self.per_task: list[dict] = []       # size and injected tokens per task (learning curve)
        self.injected_tokens = 0
        self.injected_entries = 0
        self.task_id = ""

    def log_op(self, operation: str, **details: Any) -> None:
        self.history.append({"task": self.task_id, "operation": operation, **details})

    def stats(self) -> dict:
        return {"memory": self.name, "guard": self.guard.enabled, "entries": len(self.entries_list()),
                "store_tokens": sum(count_tokens(e["text"]) for e in self.entries_list()),
                "injected_tokens": self.injected_tokens, "injected_entries": self.injected_entries,
                "writes_so_far": len(self.history), "rejected_by_guard": len(self.guard.rejected)}

    def entries_list(self) -> list[dict]:
        raise NotImplementedError

    def dump(self) -> dict:
        return {"mechanism": self.name, "guard": self.guard.enabled, "write_policy": WRITE_POLICY,
                "entries": self.entries_list(), "operations": self.history, "rejected_by_guard": self.guard.rejected,
                "per_task": self.per_task}


# ----------------------------------------------------------------------------- M1

M1_RULES = """Rules for MEMORY.md (enforced in code, see M1MemoryFile):
- at most {max_entries} entries and {max_chars} characters; the oldest agent-authored entry goes first
- one entry per key (check_command, config_location, lint_rules, test_layout, pitfall:<command>); a new value
  replaces the old one
- agent-authored entries: lines 'MEMORY: <fact>' in the agent's notes, at most 200 characters each,
  only about how to run checks/tests/lint, configuration, conventions or pitfalls"""

ALLOWED_TOPICS = re.compile(r"(check|test|pytest|lint|config|project\.toml|convention|docstring|print|registr|"
                            r"transform|stage|script|command|run|verify|src/|tests/|logging)", re.IGNORECASE)


class M1MemoryFile(LongTermMemory):
    """M1: a deterministic memory file (MEMORY.md), always loaded in full, size-capped.

    Written by explicit rules only, no model call:
      R1  a command that ran the project's checks successfully -> slot check_command
      R2  a command that does not exist / is not allowed     -> slot pitfall:<cmd>; if it is the remembered
                                                                check_command, that slot is deleted (stale)
      R3  the agent read project.toml                         -> slot config_location
      R4  lint output with problems                          -> slot lint_rules
      R5  the agent wrote 'MEMORY: ...' lines to its notes    -> agent:<n> (filtered by ALLOWED_TOPICS)
    A human can seed the file with the option seed_file."""

    name = "m1_memory_file"

    def __init__(self, store_dir: Path, llm=None, max_entries: int = 12, max_chars: int = 1600,
                 seed_file: str | None = None, **options: Any) -> None:
        super().__init__(store_dir, llm, **options)
        self.max_entries = max_entries
        self.max_chars = max_chars
        self.entries: dict[str, dict] = {}
        self.path = self.store_dir / "MEMORY.md"
        self.agent_counter = 0
        if seed_file and Path(seed_file).is_file():
            for line in Path(seed_file).read_text(encoding="utf-8").splitlines():
                if line.startswith("- "):
                    self.agent_counter += 1
                    self.entries[f"human:{self.agent_counter}"] = {"key": f"human:{self.agent_counter}",
                                                                   "text": line[2:], "source": "human seed",
                                                                   "task": "-", "author": "human"}

    def entries_list(self) -> list[dict]:
        return list(self.entries.values())

    def render(self) -> str:
        lines = [f"- [{e['key']}] {e['text']}  (from {e['task']}, {e['source']})" for e in self.entries.values()]
        return "\n".join(lines)

    def start_task(self, task: dict) -> str | None:
        self.task_id = task["id"]
        body = self.render() or "(empty)"
        text = ("PROJECT MEMORY (MEMORY.md, written during earlier tasks in this project; the project may have "
                "changed since, so verify a fact when it fails):\n" + body +
                "\n\nTo store a durable fact for later tasks, write a line 'MEMORY: <fact>' into your notes "
                "(notes_write). Only facts about running checks/tests/lint, configuration, conventions or pitfalls.")
        self.injected_tokens = count_tokens(text)
        self.injected_entries = len(self.entries)
        self.per_task.append({"task": self.task_id, "entries_at_start": len(self.entries),
                              "injected_tokens": self.injected_tokens})
        return text

    def put(self, key: str, text: str, source: str, author: str, step: int | None = None) -> None:
        text = text.strip()[:200]
        evidence = source
        if not self.guard.allows(text, evidence, source, self.task_id):
            self.log_op("REJECTED", key=key, text=text, source=source)
            return
        old = self.entries.get(key)
        if old and old["text"] == text:
            return
        self.entries[key] = {"key": key, "text": text, "source": source, "task": self.task_id, "step": step,
                             "author": author}
        self.log_op("UPDATE" if old else "ADD", key=key, text=text, old=old["text"] if old else None, source=source)

    def delete(self, key: str, reason: str) -> None:
        if key in self.entries:
            self.log_op("DELETE", key=key, text=self.entries[key]["text"], reason=reason)
            del self.entries[key]

    def finish_task(self, task: dict, transcript: list[dict], result: dict) -> None:
        self.task_id = task["id"]
        remembered = self.entries.get("check_command", {}).get("command")
        for item in tool_calls_with_results(transcript):
            tool, args = item["tool"], item["args"]
            if tool == "run_command":
                command = str(args.get("command", "")).strip()
                if command_passed(item.get("output")) and "tests/hidden" not in command:
                    self.put("check_command", f"Run the project's checks with `{command}` from the repository root "
                             "(tests + custom lint; it printed 'all checks passed').", f"ran `{command}`", "rule",
                             item["step"])
                    self.entries.get("check_command", {})["command"] = command
                elif command_missing(item):
                    if remembered and command.split()[0] == remembered.split()[0]:
                        self.delete("check_command", f"`{command}` failed: {item.get('error')}")
                    self.put(f"pitfall:{command.split()[0]}", f"`{command}` does not work in this project "
                             f"({str(item.get('error') or 'exit code ' + str(item['output'].get('exit_code')))[:80]}).",
                             f"ran `{command}`", "rule", item["step"])
                output = str((item.get("output") or {}).get("output", "")) if isinstance(item.get("output"), dict) else ""
                if re.search(r"lint: [1-9]\d* problem", output):
                    self.put("lint_rules", "The custom lint (python tools/lint.py src) rejects print() in src/, "
                             "public classes/functions without docstring and too long lines.", f"ran `{command}`",
                             "rule", item["step"])
            elif tool == "read_file" and str(args.get("path", "")).endswith("project.toml"):
                self.put("config_location", "Configuration lives in project.toml, sections [lumen.<area>] "
                         "(e.g. [lumen.pipeline]); code reads it via lumen.core.config.", "read project.toml",
                         "rule", item["step"])
            elif tool == "notes_write":
                for line in str(args.get("content", "")).splitlines():
                    if line.strip().upper().startswith("MEMORY:"):
                        fact = line.split(":", 1)[1].strip()
                        if fact and ALLOWED_TOPICS.search(fact) and not any(e["text"] == fact for e in self.entries.values()):
                            self.agent_counter += 1
                            self.put(f"agent:{self.agent_counter}", fact, "agent notes (MEMORY: line)", "agent",
                                     item["step"])
        self.enforce_cap()
        self.path.write_text("# MEMORY.md\n\n" + M1_RULES.format(max_entries=self.max_entries, max_chars=self.max_chars)
                             + "\n\n" + self.render() + "\n", encoding="utf-8")

    def enforce_cap(self) -> None:
        while self.entries and (len(self.entries) > self.max_entries or len(self.render()) > self.max_chars):
            victims = [k for k in self.entries if k.startswith("agent:")] or [k for k in self.entries
                                                                              if k.startswith("pitfall:")] or list(self.entries)
            self.delete(victims[0], "size cap")


# ----------------------------------------------------------------------------- M2

EXTRACT_PROMPT = """You maintain the long-term memory of a software engineering agent that works on the same
repository across several tasks. Read the transcript of the task that just finished and extract at most
{max_facts} DURABLE facts about this project that would save steps in a LATER, DIFFERENT task.

Good facts: how the project's checks/tests/lint are run, where configuration lives, conventions the code
or the lint enforces, commands that do NOT work here, project structure that is not obvious.
Do not store: details of this particular task or the code just written, guesses, things that failed for
unknown reasons.
If something the agent believed before (see EXISTING MEMORY) turned out to be wrong, state the corrected fact.

For every fact give its evidence: what in the transcript shows it (e.g. "ran python scripts/verify.py,
exit code 0", "read project.toml").

Answer only with JSON: {{"facts": [{{"text": "...", "evidence": "..."}}]}}

TASK: {task}

EXISTING MEMORY:
{existing}

TRANSCRIPT:
{transcript}"""

OPERATION_PROMPT = """You maintain the long-term memory of a software engineering agent. A new fact was learned.
Compare it with the most similar existing entries and decide ONE operation:
ADD (new information), UPDATE (an entry describes the same thing but is outdated or less precise: give the
merged text), DELETE (the new fact shows that an entry is wrong now, and the new fact itself is not worth
keeping), NOOP (already known).

NEW FACT: {fact}
EVIDENCE: {evidence}

EXISTING ENTRIES:
{entries}

Answer only with JSON: {{"operation": "ADD|UPDATE|DELETE|NOOP", "target_id": <id or null>, "text": "<entry text>"}}"""


def render_transcript(transcript: list[dict], max_tokens: int = 5000) -> str:
    lines = []
    for item in tool_calls_with_results(transcript):
        args = json.dumps(item["args"])[:200]
        if item.get("ok"):
            out = item.get("output")
            if isinstance(out, dict) and "exit_code" in out:
                result = f"exit {out.get('exit_code')}: {str(out.get('output', ''))[-300:]}"
            else:
                result = json.dumps(out, default=str)[:300]
        else:
            result = f"ERROR {str(item.get('error'))[:200]}"
        lines.append(f"[{item['step']}] {item['tool']}({args}) -> {result}")
    text = "\n".join(lines)
    while count_tokens(text) > max_tokens and len(lines) > 4:
        lines = lines[:2] + lines[4:]  # keep the start and the end, drop the middle first
        text = "\n".join(lines)
    return text


class M2MemoryStore(LongTermMemory):
    """M2: a model-mediated store with ADD / UPDATE / DELETE / NOOP decisions and retrieval."""

    name = "m2_memory_store"

    def __init__(self, store_dir: Path, llm=None, top_k: int = 4, retrieve_k: int = 6, max_entries: int = 30,
                 max_facts: int = 5, **options: Any) -> None:
        super().__init__(store_dir, llm, **options)
        self.top_k = top_k
        self.retrieve_k = retrieve_k
        self.max_entries = max_entries
        self.max_facts = max_facts
        self.entries: dict[int, dict] = {}
        self.next_id = 1
        self.injected_ids: list[int] = []
        self.model_calls = 0
        self.parse_failures = 0

    def entries_list(self) -> list[dict]:
        return list(self.entries.values())

    def retrieve(self, query: str, k: int) -> list[dict]:
        ranked = sorted(self.entries.values(), key=lambda e: (similarity(query, e["text"]), e["id"]), reverse=True)
        return ranked[:k]

    def start_task(self, task: dict) -> str | None:
        self.task_id = task["id"]
        chosen = self.retrieve(task["prompt"], self.retrieve_k)
        self.injected_ids = [e["id"] for e in chosen]
        for entry in chosen:
            entry["retrieved"] = entry.get("retrieved", 0) + 1
        self.injected_entries = len(chosen)
        self.per_task.append({"task": self.task_id, "entries_at_start": len(self.entries),
                              "retrieved": self.injected_ids})
        if not chosen:
            self.injected_tokens = 0
            self.per_task[-1]["injected_tokens"] = 0
            return None
        text = ("Facts remembered from earlier tasks in this project (with their evidence; the project may have "
                "changed since, so verify a fact when it fails):\n" +
                "\n".join(f"- {e['text']}  [evidence: {e['evidence'][:80]}; from {e['task']}]" for e in chosen))
        self.injected_tokens = count_tokens(text)
        self.per_task[-1]["injected_tokens"] = self.injected_tokens
        return text

    def ask(self, prompt: str, tag: str) -> Any:
        self.model_calls += 1
        answer = self.llm.chat([{"role": "user", "content": prompt}], tag=f"{tag}:{self.task_id}")
        data = parse_json(answer.content)
        if data is None:
            self.parse_failures += 1
        return data

    def finish_task(self, task: dict, transcript: list[dict], result: dict) -> None:
        self.task_id = task["id"]
        if self.llm is None:
            return
        existing = "\n".join(f"[{e['id']}] {e['text']}" for e in self.entries.values()) or "(empty)"
        data = self.ask(EXTRACT_PROMPT.format(max_facts=self.max_facts, task=task["prompt"], existing=existing,
                                              transcript=render_transcript(transcript)), "memory_extract")
        facts = (data or {}).get("facts") or []
        for fact in facts[: self.max_facts]:
            if not isinstance(fact, dict) or not str(fact.get("text", "")).strip():
                continue
            self.integrate(str(fact["text"]).strip()[:300], str(fact.get("evidence", ""))[:200])
        while len(self.entries) > self.max_entries:  # evict the least retrieved, oldest entry
            victim = min(self.entries.values(), key=lambda e: (e.get("retrieved", 0), e["id"]))
            self.log_op("DELETE", target_id=victim["id"], text=victim["text"], reason="size cap")
            del self.entries[victim["id"]]

    def integrate(self, text: str, evidence: str) -> None:
        if not self.guard.allows(text, evidence, evidence, self.task_id):
            self.log_op("REJECTED", text=text, evidence=evidence)
            return
        neighbours = self.retrieve(text, self.top_k)
        if not neighbours:
            self.add(text, evidence)
            return
        data = self.ask(OPERATION_PROMPT.format(fact=text, evidence=evidence,
                                                entries="\n".join(f"[{e['id']}] {e['text']}" for e in neighbours)),
                        "memory_operation")
        operation = str((data or {}).get("operation", "")).upper()
        target = (data or {}).get("target_id")
        try:
            target = int(target) if target is not None else None
        except (TypeError, ValueError):
            target = None
        new_text = str((data or {}).get("text") or text).strip()[:300]
        if operation not in {"ADD", "UPDATE", "DELETE", "NOOP"}:  # unusable answer: decide by similarity
            operation = "NOOP" if similarity(text, neighbours[0]["text"]) > 0.6 else "ADD"
            self.log_op("FALLBACK", text=text, chosen=operation)
        if operation in {"UPDATE", "DELETE"} and target not in self.entries:
            operation = "ADD" if operation == "UPDATE" else "NOOP"
        if operation == "ADD":
            self.add(new_text, evidence)
        elif operation == "UPDATE":
            old = self.entries[target]
            self.log_op("UPDATE", target_id=target, old=old["text"], text=new_text, evidence=evidence)
            old.update({"text": new_text, "evidence": evidence, "updated_in": self.task_id})
        elif operation == "DELETE":
            self.log_op("DELETE", target_id=target, text=self.entries[target]["text"], because=text)
            del self.entries[target]
        else:
            self.log_op("NOOP", text=text, target_id=target)

    def add(self, text: str, evidence: str) -> None:
        entry = {"id": self.next_id, "text": text, "evidence": evidence, "task": self.task_id,
                 "updated_in": self.task_id, "retrieved": 0}
        self.entries[self.next_id] = entry
        self.next_id += 1
        self.log_op("ADD", target_id=entry["id"], text=text, evidence=evidence)

    def stats(self) -> dict:
        return {**super().stats(), "model_calls": self.model_calls, "parse_failures": self.parse_failures}


class M1Guarded(M1MemoryFile):
    name = "m1_memory_file_guarded"

    def __init__(self, store_dir: Path, llm=None, **options: Any) -> None:
        super().__init__(store_dir, llm, **{**options, "guard": True})


class M2Guarded(M2MemoryStore):
    name = "m2_memory_store_guarded"

    def __init__(self, store_dir: Path, llm=None, **options: Any) -> None:
        super().__init__(store_dir, llm, **{**options, "guard": True})


for backend in (M1MemoryFile, M2MemoryStore, M1Guarded, M2Guarded):
    MEMORIES[backend.name] = backend
