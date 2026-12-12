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

## Results (cache off, 12 Dec 2026; bench configurations 2 runs × 10 tasks, retry loops 1 run × 10 tasks)

From `results/cost_per_config.md`. Call cost = term 1 (pricing.json, cached rate included); the gateway's
own `cost_usd` (`billed_cost_gateway`) is 0-1.2 % lower: the gateway bills some uncached first calls of luna
below the list price; in `retry_fresh` the gap is 2.2 % because 16 gpt-4o-mini calls came back without a
gateway cost. We report the `pricing.json` figure, as the lab sheet asks. Total = all four terms.

| Configuration | solved | call cost | call cost / success | cache hit | latency / task | total / success |
|---|---|---|---|---|---|---|
| bench, luna, ReAct, full replay (**baseline**) | 20/20 | $0.0296 | **$0.0015** | 79 % | 16.1 s | **$10.00** |
| bench, luna, `p2_stable_prefix` | 20/20 | $0.0310 | $0.0015 | 75 % | 14.6 s | $10.00 |
| bench, gpt-4o-mini, ReAct | 11/20 | $0.0693 | $0.0063 | 83 % | 29.1 s | $26.37 |
| bench, cascade mini → luna | 13/20 | $0.1025 | $0.0079 | 87 % | 30.8 s | $20.78 |
| explore, P2 reshaping every call (Task 1) | 8/14 | $0.1047 | $0.0131 | 15 % | 29.3 s | $25.02 |
| explore, `p2_stable_prefix` | 9/14 | $0.0714 | $0.0079 | 41 % | 20.7 s | $21.12 |
| bench, mini, retry in the same context (≤3) | 8/10 | $0.0823 | $0.0103 | 91 % | 27.0 s | $15.01 |
| bench, mini, fresh retries (≤3, pass@3) | 6/10 | $0.1269 | $0.0212 | 86 % | 55.5 s | $23.36 |

**Lever 1, prefix caching.** On explore, shaping each observation once instead of reshaping old steps on
every call raises the cache hit rate from 15 % to 41 % and cuts the call cost by 32 % (per successful task
by 39 %) at equal success (9 vs. 8 of 14). On bench it changes nothing: full replay never rewrites its
prefix, so it is already cached at 79 %; the shaping there only shrinks observations that are already small.

**Lever 2, cascade.** It does not pay off. gpt-4o-mini is *more* expensive per bench task than luna
($0.0035 vs. $0.0015 per task: 1.6× the steps (11.4 vs. 7.2), and per token it is not cheaper), and it fails 9 of 20
tasks. The cascade escalated 4 times (bench03 once, bench08 twice, bench10 once) and all 4 escalations
then succeeded with luna, but the 7 remaining failures were wrong fixes on issue-only tasks that mini
submitted with passing project tests, a change in `src/` and a check run after the edit - none of the
signals the agent can see fires there. Result: 5× the baseline's call cost per success, 65 % success.

**Lever 3, Tasks 1 and 2 priced** (`results/task1_policies/`, `results/task2_memories/`). Context
curation on explore: P1 $0.0646, P3 $0.1007, P2 $0.1200 for 21 questions, against P0 $0.0223 - curation
makes the calls more expensive (longer runs) but turns context-limit failures into successes, which lowers
the *total* cost per success (P1 $14.71 vs. P0 $22.31). Memory on sequence: M1 -5 % call cost against
no memory, M2 +16 % (memory-model calls), same success.

**Retry measurement** (gpt-4o-mini, oracle = hidden check). Same-context retries: 14 attempts for 10
tasks, 8 solved, all on the first attempt, the 6 extra attempts recovered nothing; $0.047 of $0.082
(57 %) was spent on attempts that did not produce the result. Fresh retries: 19 attempts, 6 solved, one
of them (bench08) by the second attempt; $0.109 of $0.127 (86 %) was spent on non-final attempts.
The first attempts of the two loops differ a lot (8/10 vs. 5/10 solved), which is the model's run-to-run
spread, not the retry strategy: with 1 run each, the only robust result is that retries rarely rescue a
failed task here and roughly double the bill of the tasks they are tried on.

**Long trajectory** (`results/long_trajectory/`, explore with P2, 24 calls): the replayed history grows
from 0 to about 6,400 tokens per call while the fixed part (system prompt, task, tool schemas) stays around
1,060; from step 9 on the history is the largest component of each call.

**What dominates the bill:** the estimated human term. One reviewed task costs $10 (10 min at $60/h), the
baseline's model calls $0.0015 per task, infrastructure $0.0007 per task.
