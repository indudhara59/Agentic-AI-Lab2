# Task 3 – What does this actually cost?

## Files

| File | Purpose |
|---|---|
| `cost_report.py` | prices trajectories from the logs (per trajectory and per configuration), see its docstring |
| `levers.py` | lever 1 `p2_stable_prefix` (policy), lever 2 `cascade` (loop), the retry loops `retry_same_context` and `retry_fresh` |
| `test_levers.py` | cost formula, component split, cached prefix |
| `run_task3.sh` | all Task 3 runs (cache off) and all cost tables |
| `recommendation.md` | the one-page recommendation |

## cost_report.py

```bash
uv run python task3_economics/cost_report.py <run dirs or folders> --out <dir> [--trajectory <task dir>] [--review-every-attempt]
```

- **Prices** come only from `pricing.json`, by the model of each call:
  `(prompt − cached) × input + cached × cached_input + completion × output`. The gateway's own
  `usage.cost_usd` is summed next to it (`billed_cost_gateway`) as a cross-check.
- **Components** (agent calls): system prompt, task, tool schemas, memory/notes, policy messages, new
  observations, replayed history, output; plus side calls (compaction summaries, memory backend). Local
  per-message token estimates are scaled to the billed prompt tokens; the cached tokens are assigned to the
  prompt prefix (tool schemas first, then the messages in order).
- **Cache**: cached vs. uncached prompt tokens, hit rate, calls with a cache hit; calls replayed from the local
  `.llm_cache` are counted separately (`llm_cache_replays`; 0 in measured runs).
- **Cost per completed task** = total / tasks; **cost per successful task** = total / successes (failed
  attempts included).
- **Four terms**: (1) call cost net of caching, measured; (2) tool and infrastructure,
  estimated = `compute_per_hour` × wall-clock hours; (3) retry-amplified cost, measured = the part of (1)
  spent on attempts that did not produce the final result (shown, not added twice); (4) human verification and
  rework, estimated = `engineer_per_hour` × (10 min × reviewed attempts + 10 min × failed tasks).
  **Reviewed attempts in our setup: only the final output of every task** (also for the cascade and the
  retry loops); `--review-every-attempt` shows the alternative.

## Levers (measured on the same tasks)

1. **Prefix caching** – `p2_stable_prefix`: shapes every tool result once when it arrives and never rewrites
   it, so each prompt starts with the previous prompt. Compared with Task 1's P2, which reshapes old steps
   every call (an observation becomes an outline when it ages and changes the prefix). Effect shown in the
   cache statistics (`cache_hit_rate`, cached tokens) on explore and bench.
2. **Cascade** – `cascade` with tiers `openai.gpt-4o-mini` → `openai.gpt-6-luna`. Escalation signals use only
   what the agent can see: no submit, the project's tests fail, nothing changed in `src/`, or the last edit was
   never followed by a check command. On issue-only tasks the project's tests pass before and after the fix, so
   only the last two signals can fire there.
3. **Context/memory savings from Tasks 1 and 2, priced** – the same cost report over `task1_short_term/logs`
   and `task2_long_term/logs` (`results/task1_policies/`, `results/task2_memories/`).

## Retry measurement

`retry_same_context` (3 attempts in one conversation; after a failure the agent is told the verification
still fails) vs. `retry_fresh` (3 independent attempts, fresh context, restored workspace = pass@3), both with
`openai.gpt-4o-mini` on all 10 bench tasks. **Signal: the hidden check** decides whether an attempt failed
(a measurement instrument, allowed by the lab sheet); the agent never sees the hidden tests or their output.
Each attempt gets the full 30-step budget.

## Outputs

`results/cost_per_config.csv/.md/.json` (lever comparison: success rate, cost per successful task, latency,
cache hit rate, the four terms), `results/cost_per_trajectory.csv`, `results/long_trajectory/trajectory_*.csv`
(per-call breakdown of one long trajectory: which component grew, and when), `results/task1_policies/`,
`results/task2_memories/`, `logs/<configuration>/` (the runs).
