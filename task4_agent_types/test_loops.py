"""Tests of the Task 4 loops that need no model: thought argument, ablation, budget split."""

import json

from mini_agent.policies import Message
from task4_agent_types.loops import ActOnly, Reflexion, ThoughtTools


class FakeTools:
    def __init__(self):
        self.submitted = None
        self.received = []

    def schemas(self):
        return [{"type": "function", "function": {"name": "read_file", "parameters": {
            "type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]

    def execute(self, name, arguments):
        self.received.append((name, json.loads(arguments)))
        return "ok"


def test_thought_is_required_and_stripped_before_the_tool_runs():
    raw = FakeTools()
    tools = ThoughtTools(raw, require_thought=True)
    schema = tools.schemas()[0]["function"]["parameters"]
    assert schema["required"][0] == "thought" and "thought" in schema["properties"]
    assert "thought" not in raw.schemas()[0]["function"]["parameters"]["properties"]  # provided layer untouched
    tools.execute("read_file", json.dumps({"thought": "need the file", "path": "a.py"}))
    assert raw.received == [("read_file", {"path": "a.py"})]
    assert tools.thought_stats == {"calls": 1, "with_thought": 1, "thought_chars": len("need the file")}
    tools.submitted = "x"  # attribute writes reach the real tool layer
    assert raw.submitted == "x"


def test_act_only_has_no_thought_and_deletes_text_next_to_tool_calls():
    tools = ThoughtTools(FakeTools(), require_thought=False)
    assert "thought" not in tools.schemas()[0]["function"]["parameters"]["properties"]
    agent = ActOnly.__new__(ActOnly)
    agent.deleted_chars = 0
    call = [{"id": "1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}]
    agent.messages = [Message(role="assistant", content="I think the bug is in x", tool_calls=call, step=1),
                      Message(role="tool", content="result", tool_call_id="1", step=1)]
    agent.prepare_step(2)
    assert agent.messages[0].content is None and agent.messages[0].tool_calls == call
    assert agent.deleted_chars == len("I think the bug is in x")


def test_reflexion_task_prompt_carries_the_critiques():
    agent = Reflexion.__new__(Reflexion)
    agent.reflections = ["edited the wrong function"]
    text = agent.task_prompt({"id": "t", "prompt": "fix it"})
    assert "fix it" in text and "edited the wrong function" in text
