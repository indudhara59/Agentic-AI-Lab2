"""Task 4 (optional) - agent types: same task, different loops.

Load with:
    python -m mini_agent.runner bench --loop react_thought --extra-modules task4_agent_types/loops.py

    A  react_thought    ReAct: every tool call has a required `thought` argument (visible reasoning that stays
                        in the conversation), then the action, then the observation
       act_only         ablation of A: the same loop without the `thought` argument and with any text the model
                        writes next to its tool calls deleted from the history - no visible reasoning is left.
                        It cannot remove the hidden reasoning of a reasoning model (gpt-6-luna); gpt-4o-mini,
                        which we measure, has none.
    B  reflexion        attempts with a fresh context; after a failed attempt a grounded evaluator (only what an
                        agent may see: the project's own tests, its own reproduction scripts, whether src/
                        changed and whether it submitted) decides, the model writes a verbal self-critique, and
                        the critiques are given to the next attempt. The workspace is reset between attempts.
    C  plan_execute     plan-and-execute: a planner call writes a numbered plan before the first step, the
                        executor (A) follows it; a re-plan call revises the plan after a failed tool call or
                        every `replan_every` steps
       plan_reflexion   composition of C and B: Reflexion whose attempts are plan-and-execute runs

Budgets: every configuration gets the same budget per task - `max_steps` (30) and `max_prompt_tokens`
(400k, summed over all calls of the task, side calls included: the client's usage is cumulative). Loops
with several attempts split the steps over their attempts (3 x 10), they do not get them once per attempt.
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from dataclasses import replace
from typing import Any

from mini_agent import checks
from mini_agent.agent import LOOPS, SYSTEM_PROMPT, Agent, RunResult
from mini_agent.policies import Message

THOUGHT_SCHEMA = {
    "type": "string",
    "description": "Your reasoning for this step, written before you act: what you know so far, what you "
                   "expect this call to show or change, and why it is the right next step (1-3 sentences).",
}
THOUGHT_RULE = ("\n- Every tool call has a required `thought` argument. Write your reasoning there first: what "
                "you know, what you expect, why this is the next step. Then act.")


# =============================================================================== A: ReAct with explicit thought

class ThoughtTools:
    """The provided tool layer, unchanged, with one extra required argument `thought` on every tool.

    The thought is taken out of the arguments before the tool runs, so the tools behave exactly as for every
    other loop; it stays in the assistant message (tool call arguments), i.e. in the conversation."""

    def __init__(self, tools, require_thought: bool) -> None:
        object.__setattr__(self, "_tools", tools)
        object.__setattr__(self, "require_thought", require_thought)
        object.__setattr__(self, "thought_stats", {"calls": 0, "with_thought": 0, "thought_chars": 0})

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tools, name)

    def __setattr__(self, name: str, value: Any) -> None:  # e.g. tools.submitted = None
        setattr(self._tools, name, value)

    def schemas(self) -> list[dict]:
        schemas = copy.deepcopy(self._tools.schemas())
        if self.require_thought:
            for schema in schemas:
                params = schema["function"].setdefault("parameters", {"type": "object", "properties": {}})
                params["properties"] = {"thought": THOUGHT_SCHEMA, **params.get("properties", {})}
                params["required"] = ["thought"] + [r for r in params.get("required", []) if r != "thought"]
        return schemas

    def execute(self, name: str, arguments: str):
        stats = self.thought_stats
        stats["calls"] += 1
        try:
            args = json.loads(arguments) if isinstance(arguments, str) and arguments.strip() else {}
        except json.JSONDecodeError:
            return self._tools.execute(name, arguments)
        if isinstance(args, dict) and "thought" in args:
            thought = str(args.pop("thought") or "")
            stats["with_thought"] += 1 if thought.strip() else 0
            stats["thought_chars"] += len(thought)
            arguments = json.dumps(args)
        return self._tools.execute(name, arguments)


class ReActThought(Agent):
    """A: thought -> action -> observation, the thought made explicit as a required tool argument."""

    name = "react_thought"
    require_thought = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.tools = ThoughtTools(self.tools, self.require_thought)
        self.system_prompt = SYSTEM_PROMPT + (THOUGHT_RULE if self.require_thought else "")
        self.total_steps = self.max_steps  # the per-task step budget (loops with attempts split it)

    def run(self, task: dict) -> RunResult:
        result = super().run(task)
        result.policy_stats = {**result.policy_stats, "thoughts": dict(self.tools.thought_stats)}
        return result


class ActOnly(ReActThought):
    """Ablation of A: no `thought` argument, and text next to tool calls is deleted from the history before
    every step. Removes all visible reasoning; cannot remove hidden reasoning tokens of a reasoning model."""

    name = "act_only"
    require_thought = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.deleted_chars = 0

    def prepare_step(self, step: int) -> None:
        for position, message in enumerate(self.messages):
            if message.role == "assistant" and message.tool_calls and message.content:
                self.deleted_chars += len(message.content)
                self.messages[position] = replace(message, content=None)

    def run(self, task: dict) -> RunResult:
        result = super().run(task)
        result.policy_stats = {**result.policy_stats, "deleted_reasoning_chars": self.deleted_chars}
        return result


# =============================================================================== shared helpers

def merge(results: list[RunResult], attempts_info: list[dict]) -> RunResult:
    """One RunResult for the task: steps summed over attempts, the last attempt's outcome, cumulative usage."""
    final = results[-1]
    merged = replace(final)
    merged.steps = sum(r.steps for r in results)
    merged.tool_calls = sum(r.tool_calls for r in results)
    merged.tool_errors = sum(r.tool_errors for r in results)
    merged.peak_context_tokens = max(r.peak_context_tokens for r in results)
    merged.wall_clock_s = round(sum(r.wall_clock_s for r in results), 2)
    merged.policy_stats = {**final.policy_stats, "attempts": attempts_info}
    return merged


def written_paths(messages: list[Message]) -> list[str]:
    paths: list[str] = []
    for message in messages:
        for call in message.tool_calls or []:
            if call["function"]["name"] in ("write_file", "edit_file"):
                try:
                    path = json.loads(call["function"]["arguments"] or "{}").get("path", "")
                except json.JSONDecodeError:
                    continue
                if path and path not in paths:
                    paths.append(path)
    return paths


def transcript_digest(messages: list[Message], max_chars: int = 5000) -> str:
    """Short account of an attempt for the critique: the agent's thoughts and calls, results cut short."""
    lines: list[str] = []
    for message in messages:
        if message.role == "assistant":
            for call in message.tool_calls or []:
                lines.append(f"[step {message.step}] {call['function']['name']}({call['function']['arguments'][:300]})")
        elif message.role == "tool":
            lines.append(f"   -> {(message.content or '')[:200]}")
    text = "\n".join(lines)
    return text if len(text) <= max_chars else "...\n" + text[-max_chars:]


# =============================================================================== B: Reflexion

CRITIQUE_PROMPT = """You are a software engineering agent. Your last attempt at the task below did not pass the
evaluation. Write a short verbal self-critique for your next attempt (the workspace will be reset to the
original state, and you will only keep this critique): what went wrong, what you assumed that may be false,
and what you will do differently - concretely (files, functions, commands). At most 120 words.

TASK:
{task}

EVALUATION OF THE ATTEMPT (from the project's own checks and your own scripts):
{feedback}

EARLIER CRITIQUES:
{earlier}

WHAT YOU DID IN THE ATTEMPT:
{digest}"""


class Reflexion(ReActThought):
    """B: n attempts (fresh context, workspace reset), a grounded evaluator after each, a verbal self-critique
    kept for the next attempt. The step budget is split: n attempts x (max_steps / n) steps.

    Evaluator (only what an agent may see - never the hidden tests):
      not_submitted   the attempt did not call submit
      no_change       nothing in src/ changed
      tests_fail      the project's own test suite fails
      own_check_fail  a reproduction script or test file the agent wrote itself fails when run
    For issue-only bench tasks the project's tests pass before and after the fix, so there only the agent's
    own scripts (if it wrote any), no_change and not_submitted can catch a wrong fix."""

    name = "reflexion"

    def __init__(self, *args: Any, attempts: int = 3, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.attempts = attempts
        self.reflections: list[str] = []

    def task_prompt(self, task: dict) -> str:  # type: ignore[override]
        text = Agent.task_prompt(task)
        if self.reflections:
            text += ("\n\nYour earlier attempts at this task did not pass the evaluation; the workspace was reset. "
                     "Your own critiques of them:\n" + "\n".join(f"- attempt {i}: {r}"
                                                               for i, r in enumerate(self.reflections, start=1)))
        return text

    def own_checks(self, snapshot) -> tuple[bool, str]:
        """Run the scripts / test files the agent itself wrote outside src/ (reproductions, its own tests)."""
        root = self.tools.root
        failures: list[str] = []
        for path in written_paths(self.messages):
            if path.startswith("src/") or not path.endswith(".py") or path in snapshot or not (root / path).exists():
                continue
            if re.search(r"(^|/)test_[^/]*\.py$", path):
                ok, output = checks._pytest(root, path, timeout=120)
            else:
                try:
                    proc = subprocess.run([sys.executable, path], cwd=root, capture_output=True, text=True,
                                          timeout=60)
                    ok, output = proc.returncode == 0, (proc.stdout + proc.stderr)[-600:]
                except subprocess.TimeoutExpired:
                    ok, output = False, "timeout"
            if not ok:
                failures.append(f"{path} fails:\n{output[-400:]}")
        return not failures, "\n".join(failures)

    def evaluate(self, result: RunResult, snapshot) -> tuple[bool, str, str]:
        if result.stop_reason != "submitted":
            return False, "not_submitted", f"The attempt ended without submit (stop: {result.stop_reason})."
        now = checks.snapshot_workspace(self.tools.root)
        changed = [p for p in set(now) | set(snapshot)
                   if p.startswith("src/") and now.get(p, (None,))[0] != snapshot.get(p, (None,))[0]]
        if not changed:
            return False, "no_change", "Nothing in src/ was changed, so the reported bug cannot be fixed."
        tests_ok, tests_output = checks._pytest(self.tools.root, timeout=300)
        if not tests_ok:
            return False, "tests_fail", "The project's own tests fail after the change:\n" + tests_output[-800:]
        own_ok, own_output = self.own_checks(snapshot)
        if not own_ok:
            return False, "own_check_fail", "A reproduction script or test you wrote fails:\n" + own_output
        return True, "passed", f"submitted; src/ changed ({', '.join(sorted(changed)[:5])}); project tests pass"

    def critique(self, task: dict, feedback: str) -> str:
        prompt = CRITIQUE_PROMPT.format(task=Agent.task_prompt(task), feedback=feedback,
                                        earlier="\n".join(self.reflections) or "(none)",
                                        digest=transcript_digest(self.messages))
        answer = self.llm.chat([{"role": "user", "content": prompt}], tag="reflexion_critique")
        return " ".join((answer.content or "").split())[:900] or "(no critique)"

    def run(self, task: dict) -> RunResult:
        snapshot = checks.snapshot_workspace(self.tools.root)
        per_attempt = max(1, self.total_steps // self.attempts)
        self.reflections = []
        results: list[RunResult] = []
        info: list[dict] = []
        for attempt in range(1, self.attempts + 1):
            if attempt > 1:
                checks.restore_workspace(self.tools.root, snapshot)
            self.max_steps = per_attempt
            self.llm.log({"type": "attempt", "attempt": attempt, "model": self.llm.model, "loop": self.name,
                          "max_steps": per_attempt})
            result = super().run(task)
            passed, signal, feedback = self.evaluate(result, snapshot)
            self.llm.log({"type": "evaluation", "attempt": attempt, "passed": passed, "signal": signal,
                          "feedback": feedback[:1500]})
            results.append(result)
            entry = {"attempt": attempt, "steps": result.steps, "stop": result.stop_reason, "evaluator": signal}
            if passed or attempt == self.attempts or result.stop_reason == "token_budget":
                info.append(entry)
                break
            reflection = self.critique(task, feedback)
            self.reflections.append(reflection)
            self.llm.log({"type": "reflection", "attempt": attempt, "text": reflection})
            entry["reflection"] = reflection
            info.append(entry)
        self.max_steps = self.total_steps
        return merge(results, info)


# =============================================================================== C: plan-and-execute

PLAN_PROMPT = """You plan the work of a software engineering agent that fixes a bug in a Python repository.
It acts through these tools: list_files, read_file, search_code, run_command, edit_file, write_file,
notes_read, notes_write, submit. Write a numbered plan of 3-7 steps to solve the task below. Each step: the
tool(s) and what to look for or change. Be concrete where the report allows it, generic where it does not.
Answer only with the numbered plan.

TASK:
{task}"""

REPLAN_PROMPT = """You plan the work of a software engineering agent that fixes a bug in a Python repository.
Revise the numbered plan below based on what the agent has done so far ({reason}). Keep the steps that are
done (mark them "done"), change or add the ones that are wrong or missing. Answer only with the numbered plan
(3-7 steps).

TASK:
{task}

CURRENT PLAN:
{plan}

WHAT THE AGENT DID SO FAR:
{digest}"""


class PlanExecute(ReActThought):
    """C: plan-and-execute with a re-plan step. The planner writes the plan before step 1; the executor is
    the ReAct loop (A) with the plan in its context; after a failed tool call, or every `replan_every` steps,
    the planner revises the plan (at most `max_replans` times per attempt)."""

    name = "plan_execute"

    def __init__(self, *args: Any, replan_every: int = 8, max_replans: int = 3, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.replan_every = replan_every
        self.max_replans = max_replans
        self.plan = ""
        self.replans = 0
        self.last_replan_step = 0
        self.current_task: dict = {}
        self.plan_stats = {"plans": 0, "replans": 0, "replans_after_error": 0}

    def plan_message(self) -> Message:
        return Message(role="user", kind="summary", content="PLAN (follow it; it may be revised as you go):\n"
                       + self.plan)

    def set_plan(self, plan: str, step: int, reason: str) -> None:
        self.plan = plan.strip() or self.plan or "1. Find the cause. 2. Fix it in src/. 3. Run the checks. 4. Submit."
        self.llm.log({"type": "plan", "step": step, "reason": reason, "plan": self.plan})
        position = next((i for i, m in enumerate(self.messages) if (m.content or "").startswith("PLAN (")), None)
        if position is None:
            position = next(i for i, m in enumerate(self.messages) if m.kind == "task") + 1
            self.messages.insert(position, self.plan_message())
        else:
            self.messages[position] = self.plan_message()

    def last_step_failed(self, step: int) -> bool:
        return any(m.role == "tool" and m.step == step - 1 and '"ok": false' in (m.content or "")
                   for m in self.messages)

    def prepare_step(self, step: int) -> None:
        super().prepare_step(step)
        task_text = self.task_prompt(self.current_task)  # with Reflexion: includes the earlier critiques
        if step == 1:
            answer = self.llm.chat([{"role": "user", "content": PLAN_PROMPT.format(task=task_text)}], tag="plan")
            self.plan_stats["plans"] += 1
            self.set_plan(answer.content or "", step, "initial")
            return
        if self.replans >= self.max_replans:
            return
        failed = self.last_step_failed(step)
        due = step - 1 - self.last_replan_step >= self.replan_every
        if failed or due:
            reason = "the last tool call failed" if failed else f"{self.replan_every} steps since the last plan"
            answer = self.llm.chat([{"role": "user", "content": REPLAN_PROMPT.format(
                task=task_text, plan=self.plan, reason=reason,
                digest=transcript_digest(self.messages, 3000))}], tag="replan")
            self.replans += 1
            self.last_replan_step = step - 1
            self.plan_stats["replans"] += 1
            self.plan_stats["replans_after_error"] += 1 if failed else 0
            self.set_plan(answer.content or "", step, reason)

    def run(self, task: dict) -> RunResult:
        self.current_task = task
        self.plan, self.replans, self.last_replan_step = "", 0, 0
        result = super().run(task)
        result.policy_stats = {**result.policy_stats, "planning": dict(self.plan_stats)}
        return result


# =============================================================================== composition: C + B

class PlanReflexion(Reflexion, PlanExecute):
    """Composition: Reflexion (B) around plan-and-execute (C). Every attempt plans (and re-plans) afresh;
    the critiques of failed attempts are part of the task the planner sees."""

    name = "plan_reflexion"

    def run(self, task: dict) -> RunResult:
        return Reflexion.run(self, task)


for loop in (ReActThought, ActOnly, Reflexion, PlanExecute, PlanReflexion):
    LOOPS[loop.name] = loop
