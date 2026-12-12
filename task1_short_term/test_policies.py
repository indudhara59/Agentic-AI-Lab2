"""Checks of the Task 1 policies without the gateway:  uv run pytest task1_short_term -q"""

from __future__ import annotations

import json
from types import SimpleNamespace

from common.fake_model import check_messages
from mini_agent.policies import Message, PolicyContext
from task1_short_term.policies import POLICIES, SUMMARY_FIELDS, message_budget


class FakeLLM:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.prompts: list[str] = []

    def chat(self, messages, **kwargs):
        self.prompts.append(messages[-1]["content"])
        return SimpleNamespace(content=self.answer)


def context(answer="STATE: read a.py and b.py\nNEXT STEPS: submit\nLEARNINGS: x"):
    notes = {"text": ""}
    log: list[dict] = []
    ctx = PolicyContext(llm=FakeLLM(answer), notes_read=lambda: notes["text"],
                        notes_write=lambda text: notes.update(text=text), log=log.append)
    return ctx, notes, log


def conversation(steps: int, size: int = 3000) -> list[Message]:
    messages = [Message(role="system", content="system prompt", kind="system"),
                Message(role="user", content="TASK-ID: t\nfind things", kind="task")]
    for step in range(1, steps + 1):
        calls = [{"id": f"c{step}_{i}", "type": "function",
                  "function": {"name": "read_file", "arguments": json.dumps({"path": f"src/f{step}_{i}.py"})}}
                 for i in range(2)]
        messages.append(Message(role="assistant", content=None, kind="assistant", tool_calls=calls, step=step))
        for call in calls:
            body = "\n".join(f"{n:>5} | def f{n}(): pass  # filler text filler text" for n in range(1, size // 40))
            messages.append(Message(role="tool", kind="observation", tool_call_id=call["id"], step=step,
                                    content=json.dumps({"ok": True, "output": {"path": "x.py", "start_line": 1,
                                                                                 "content": body}})))
    return messages


def test_all_policies_fit_the_window_and_keep_tool_pairs():
    for name in ["p1_sliding_window", "p2_observation_shaping", "p3_compaction"]:
        ctx, _, _ = context()
        policy = POLICIES[name](ctx)
        messages = conversation(12)
        out = policy.prepare(messages, 13)
        check_messages([m.to_api() for m in out])  # raises like the gateway if a tool result lost its call
        assert sum(m.tokens for m in out) <= message_budget(8000), name


def test_compaction_keeps_required_fields_and_the_scratchpad_survives():
    ctx, notes, log = context()
    notes["text"] = "my finding: the answer contains clip_min_score"
    policy = POLICIES["p3_compaction"](ctx)
    messages = conversation(12)
    policy.prepare(messages, 13)
    event = next(e for e in log if e["type"] == "compaction")
    assert all(field in event["summary"] for field in SUMMARY_FIELDS)
    summary = next(m for m in messages if (m.content or "").startswith("SUMMARY"))
    assert "clip_min_score" in summary.content          # the agent's notes were re-read into the context
    assert event["notes_survived"] is True
    assert "clip_min_score" in notes["text"]             # and are still in the file
    # a second compaction keeps the notes and replaces (not stacks) the old summary
    messages.extend(conversation(24)[2 + 12 * 3:])
    policy.prepare(messages, 25)
    assert sum(1 for m in messages if (m.content or "").startswith("SUMMARY")) == 1
    assert notes["text"].count("[auto]") == 1 and "clip_min_score" in notes["text"]


def test_invalid_summary_falls_back_to_the_required_fields():
    ctx, _, log = context(answer="[fake] no scripted answer for this call")
    policy = POLICIES["p3_compaction"](ctx)
    policy.prepare(conversation(12), 13)
    event = next(e for e in log if e["type"] == "compaction")
    assert not event["summary_valid"] and all(field in event["summary"] for field in SUMMARY_FIELDS)
