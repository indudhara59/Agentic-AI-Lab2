"""Task 3 - cost levers and the retry measurement, as plug-ins for the provided runner.

    policy p2_stable_prefix   lever 1 (prefix caching): observation shaping that never rewrites a message once
                              it was sent. Every tool result is shaped ONCE when it arrives (in place), so the
                              prompt of step n+1 starts with exactly the prompt of step n and the gateway's
                              prefix cache can serve it. P2 (task 1) instead reshapes old steps on every call
                              (an observation becomes an outline when it ages), which changes the prefix.
    loop cascade              lever 2: cheap model first, escalate to the next tier on a failure signal the
                              agent itself could see (no submit, project tests fail, nothing changed in src/,
                              or the last change was never verified by running a check)
    loop retry_same_context   retry measurement: n attempts in ONE conversation; after a failed attempt the
                              agent is told "the verification still fails" and continues
    loop retry_fresh          retry measurement: n independent attempts, each with a fresh context and a
                              restored workspace (= pass@n)

For the two retry loops the hidden check decides whether an attempt failed (allowed by the lab sheet as a
measurement instrument); the agent never sees the hidden tests or their output, only "it still fails".
The cascade uses only signals the agent may see.

    python -m mini_agent.runner bench --loop cascade --extra-modules task3_economics/levers.py \
        --loop-options '{"tiers": ["openai.gpt-4o-mini", "openai.gpt-6-luna"]}'
    python -m mini_agent.runner bench --model openai.gpt-4o-mini --loop retry_fresh \
        --extra-modules task3_economics/levers.py --loop-options '{"attempts": 3}'
"""

from __future__ import annotations

import json
import time
from dataclasses import replace
from typing import Any

from common.llm_client import tools_tokens
from mini_agent import checks
from mini_agent.agent import LOOPS, Agent, RunResult
from mini_agent.policies import POLICIES, ContextPolicy, Message
from task1_short_term.policies import (DEFAULT_CONTEXT_LIMIT, message_budget, parse_observation, shape_observation,
                                       stub, tool_call_index, total_tokens)

# =============================================================================== lever 1: stable prefix


class StablePrefixShaping(ContextPolicy):
    """Observation shaping with a stable prompt prefix (see module docstring)."""

    name = "p2_stable_prefix"

    def __init__(self, ctx, context_limit: int = DEFAULT_CONTEXT_LIMIT, raw_cap: int = 2500, **options: Any) -> None:
        super().__init__(ctx, **options)
        self.budget = message_budget(context_limit)
        self.caps = {"raw": raw_cap, "old": 900, "matches_recent": 30, "matches_old": 12}
        self.shaped_ids: set[str] = set()
        self.seen_reads: dict[str, int] = {}
        self.stubs = 0
        self.dedup = 0

    def prepare(self, messages: list[Message], step: int) -> list[Message]:
        index = tool_call_index(messages)
        for position, message in enumerate(messages):
            if message.role != "tool" or message.tool_call_id in self.shaped_ids or message.tool_call_id not in index:
                continue
            tool, args = index[message.tool_call_id]
            key = f"{args.get('path')}:{args.get('start_line', 1)}"
            data = parse_observation(message.content)
            if tool == "read_file" and key in self.seen_reads and data.get("ok"):
                content = json.dumps({"ok": True, "output": {"path": args.get("path"),
                                      "note": f"unchanged content, already shown in step {self.seen_reads[key]}"}})
                self.dedup += 1
            else:
                content = shape_observation(tool, args, message.content or "", True, self.caps)
            if tool in ("write_file", "edit_file"):  # a change invalidates earlier reads of that file
                self.seen_reads = {k: v for k, v in self.seen_reads.items() if not k.startswith(f"{args.get('path')}:")}
            elif tool == "read_file":
                self.seen_reads[key] = message.step
            messages[position] = replace(message, content=content)  # in place: never rewritten afterwards
            self.shaped_ids.add(message.tool_call_id)
        if total_tokens(messages) > self.budget:  # rare: stub the oldest results (this does change the prefix)
            latest = max(m.step for m in messages)
            for position, message in enumerate(messages):
                if total_tokens(messages) <= self.budget:
                    break
                if message.role == "tool" and message.step < latest and message.tool_call_id in index \
                        and "elided" not in (message.content or ""):
                    messages[position] = replace(message, content=stub(*index[message.tool_call_id]))
                    self.stubs += 1
        return list(messages)

    def stats(self) -> dict:
        return {"policy": self.name, "stubbed_results": self.stubs, "deduplicated_reads": self.dedup}


POLICIES[StablePrefixShaping.name] = StablePrefixShaping


# =============================================================================== shared helpers

def merge(results: list[RunResult], attempts_info: list[dict]) -> RunResult:
    """One RunResult for the whole task: sums over attempts, the final stop reason, cumulative usage."""
    final = results[-1]
    merged = replace(final)
    merged.steps = sum(r.steps for r in results)
    merged.tool_calls = sum(r.tool_calls for r in results)
    merged.tool_errors = sum(r.tool_errors for r in results)
    merged.peak_context_tokens = max(r.peak_context_tokens for r in results)
    merged.wall_clock_s = round(sum(r.wall_clock_s for r in results), 2)
    merged.policy_stats = {**final.policy_stats, "attempts": attempts_info}
    return merged


def src_changed(workspace, snapshot) -> bool:
    now = checks.snapshot_workspace(workspace)
    return any(path.startswith("src/") and now.get(path, (None,))[0] != content
               for path, (content, _mode) in snapshot.items()) or \
        any(path.startswith("src/") and path not in snapshot for path in now)


def verified_after_last_edit(messages: list[Message]) -> bool:
    """True if a run_command came after the agent's last write/edit (it looked at its own change)."""
    last_edit = last_check = -1
    for position, message in enumerate(messages):
        for call in message.tool_calls or []:
            name = call["function"]["name"]
            if name in ("write_file", "edit_file"):
                last_edit = position
            elif name == "run_command":
                last_check = position
    return last_edit == -1 or last_check > last_edit


# =============================================================================== lever 2: cascade


class Cascade(Agent):
    """Cheap tier first; escalate on a visible failure signal. Every tier gets the full step budget.

    Signals (all visible to an agent, none uses the hidden tests):
      not_submitted   the attempt ended without submit (step limit, token budget, no tool call)
      tests_fail      the project's own test suite fails after the attempt
      no_change       nothing in src/ changed
      unverified      the last edit was never followed by a command (the agent did not check its fix)
    On issue-only bench tasks the project's tests pass before and after the fix, so tests_fail never fires
    there; no_change/unverified are the only signals left for those tasks."""

    name = "cascade"

    def __init__(self, *args: Any, tiers: list[str] | None = None,
                 signals: tuple[str, ...] = ("not_submitted", "tests_fail", "no_change", "unverified"),
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.tiers = tiers or [self.llm.model]
        self.signals = tuple(signals)

    def failure_signal(self, result: RunResult, snapshot) -> str | None:
        if "not_submitted" in self.signals and result.stop_reason != "submitted":
            return "not_submitted"
        if "no_change" in self.signals and not src_changed(self.tools.root, snapshot):
            return "no_change"
        if "tests_fail" in self.signals and not checks._pytest(self.tools.root)[0]:
            return "tests_fail"
        if "unverified" in self.signals and not verified_after_last_edit(self.messages):
            return "unverified"
        return None

    def run(self, task: dict) -> RunResult:
        snapshot = checks.snapshot_workspace(self.tools.root)
        results, info = [], []
        default_model = self.llm.model
        for tier, model in enumerate(self.tiers, start=1):
            if tier > 1:
                checks.restore_workspace(self.tools.root, snapshot)
            self.llm.model = model
            self.llm.log({"type": "attempt", "attempt": tier, "model": model, "loop": self.name})
            result = super().run(task)
            signal = self.failure_signal(result, snapshot)
            results.append(result)
            info.append({"attempt": tier, "model": model, "steps": result.steps, "stop": result.stop_reason,
                         "signal": signal})
            if signal is None:
                break
            if tier < len(self.tiers):
                self.llm.log({"type": "escalation", "from": model, "to": self.tiers[tier], "reason": signal})
        self.llm.model = default_model
        return merge(results, info)


# =============================================================================== retry measurement

RETRY_FEEDBACK = ("An external verification of your change still fails, so the problem is not fixed yet. "
                  "Continue in this conversation: re-check your assumptions, find the real cause, fix it in src/, "
                  "and call submit again.")


class RetryFresh(Agent):
    """n independent attempts: fresh context, restored workspace. Stops at the first attempt the oracle
    (the hidden check, a measurement instrument) accepts. Success over n attempts = pass@n."""

    name = "retry_fresh"

    def __init__(self, *args: Any, attempts: int = 3, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.attempts = attempts

    def run(self, task: dict) -> RunResult:
        snapshot = checks.snapshot_workspace(self.tools.root)
        results, info = [], []
        for attempt in range(1, self.attempts + 1):
            if attempt > 1:
                checks.restore_workspace(self.tools.root, snapshot)
            self.llm.log({"type": "attempt", "attempt": attempt, "model": self.llm.model, "loop": self.name})
            result = super().run(task)
            ok = bool(checks.check_bench(task, self.tools.root).get("success"))
            self.llm.log({"type": "oracle", "attempt": attempt, "success": ok})
            results.append(result)
            info.append({"attempt": attempt, "steps": result.steps, "stop": result.stop_reason, "oracle_success": ok})
            if ok:
                break
        return merge(results, info)


class RetrySameContext(Agent):
    """n attempts in one conversation: after a failed attempt (oracle) the agent gets RETRY_FEEDBACK and
    continues with the whole history and a new step budget of max_steps."""

    name = "retry_same_context"

    def __init__(self, *args: Any, attempts: int = 3, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.attempts = attempts

    def run(self, task: dict) -> RunResult:
        started = time.time()
        result = RunResult(task_id=task["id"])
        self.tools.submitted = None
        self.messages = [Message(role="system", content=self.system_prompt, kind="system")]
        remembered = self.memory.start_task(task)
        if remembered:
            self.messages.append(Message(role="user", content=f"What you know from earlier tasks:\n{remembered}",
                                         kind="memory"))
        self.messages.append(Message(role="user", content=self.task_prompt(task), kind="task"))
        schemas = self.tools.schemas()
        info, step = [], 0
        for attempt in range(1, self.attempts + 1):
            self.llm.log({"type": "attempt", "attempt": attempt, "model": self.llm.model, "loop": self.name})
            first = step + 1
            step, stop = self.steps(result, schemas, first, first + self.max_steps - 1)
            result.stop_reason = stop
            ok = bool(checks.check_bench(task, self.tools.root).get("success"))
            self.llm.log({"type": "oracle", "attempt": attempt, "success": ok})
            info.append({"attempt": attempt, "steps": step - first + 1, "stop": stop, "oracle_success": ok})
            if ok or attempt == self.attempts or stop in ("token_budget", "context_limit"):
                break
            self.tools.submitted = None
            self.messages.append(Message(role="user", kind="observation", step=step, content=RETRY_FEEDBACK))
        result.steps = step
        result.submitted = self.tools.submitted
        result.wall_clock_s = round(time.time() - started, 2)
        result.prompt_tokens = self.llm.usage.prompt_tokens
        result.completion_tokens = self.llm.usage.completion_tokens
        result.cached_prompt_tokens = self.llm.usage.cached_prompt_tokens
        result.calls = self.llm.usage.calls
        result.cache_hits = self.llm.usage.cache_hits
        result.policy_stats = {**self.policy.stats(), "attempts": info}
        result.memory_stats = self.memory.stats()
        self.memory.finish_task(task, [m.to_api() for m in self.messages], result.as_dict())
        return result

    def steps(self, result: RunResult, schemas: list[dict], first: int, last: int) -> tuple[int, str]:
        """The step loop of the provided Agent.run, for steps first..last of the same conversation."""
        nudges = 0
        for step in range(first, last + 1):
            if self.llm.usage.prompt_tokens > self.max_prompt_tokens:
                return step, "token_budget"
            to_send = self.policy.prepare(self.messages, step)
            context_tokens = sum(m.tokens for m in to_send) + tools_tokens(schemas)
            result.peak_context_tokens = max(result.peak_context_tokens, context_tokens)
            if self.context_limit and context_tokens > self.context_limit:
                return step, "context_limit"
            answer = self.llm.chat([m.to_api() for m in to_send], tools=schemas, tag=f"step{step}")
            self.messages.append(Message(role="assistant", content=answer.content, kind="assistant",
                                         tool_calls=answer.tool_calls, step=step))
            if not answer.tool_calls:
                nudges += 1
                if nudges > 2:
                    return step, "no_tool_call"
                self.messages.append(Message(role="user", kind="observation", step=step,
                                             content="You did not call a tool. Call a tool, or call `submit` "
                                                     "if you are done."))
                continue
            for call in answer.tool_calls:
                tool_result = self.tools.execute(call["function"]["name"], call["function"]["arguments"])
                result.tool_calls += 1
                result.tool_errors += 0 if tool_result.ok else 1
                self.messages.append(Message(role="tool", content=tool_result.to_content(), kind="observation",
                                             tool_call_id=call["id"], step=step))
            if self.tools.submitted is not None:
                return step, "submitted"
        return last, "max_steps"


for loop in (Cascade, RetryFresh, RetrySameContext):
    LOOPS[loop.name] = loop
