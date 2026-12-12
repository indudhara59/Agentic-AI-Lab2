"""Checks of the Task 3 code without the gateway:  uv run pytest task3_economics -q"""

from __future__ import annotations

import json
from pathlib import Path

from task3_economics import cost_report

PRICING = json.loads((Path(__file__).resolve().parent.parent / "pricing.json").read_text())


def entry(prompt, cached, completion, model="openai.gpt-6-luna"):
    return {"type": "call", "tag": "step2", "model": model, "tools_tokens": 100,
            "messages": [{"role": "system", "kind": "system", "content": "s"},
                         {"role": "user", "kind": "task", "content": "t"},
                         {"role": "assistant", "kind": "assistant", "content": None,
                          "tool_calls": [{"id": "a", "function": {"name": "read_file", "arguments": "{}"}}]},
                         {"role": "tool", "kind": "observation", "tool_call_id": "a", "content": "x"}],
            "message_tokens": [{"tokens": 100}, {"tokens": 100}, {"tokens": 100}, {"tokens": 600}],
            "usage": {"prompt_tokens": prompt, "cached_prompt_tokens": cached, "completion_tokens": completion}}


def test_call_cost_uses_pricing_and_cached_rate():
    cost, *_ = cost_report.call_cost(PRICING, entry(1_000_000, 400_000, 100_000))
    assert abs(cost - (0.6 * 0.125 + 0.4 * 0.01 + 0.1 * 0.5)) < 1e-9


def test_component_split_adds_up_and_cache_goes_to_the_prefix():
    parts = cost_report.split_call(PRICING, entry(2000, 400, 50))
    tokens = sum(parts[f"{c}_tokens"] for c in cost_report.COMPONENTS)
    costs = sum(parts[f"{c}_cost"] for c in cost_report.COMPONENTS) + parts["output_cost"]
    assert abs(tokens - 2000) < 1e-6
    assert abs(costs - parts["cost"]) < 1e-12
    # the 400 cached tokens are the prefix: tool schemas (200 billed) and system prompt (200 billed)
    assert abs(parts["tool_schemas_cost"] - 200 * 0.01 / 1e6) < 1e-12
    assert parts["new_observations_tokens"] == 1200
