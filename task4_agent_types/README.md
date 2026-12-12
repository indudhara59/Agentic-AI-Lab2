# Task 4 (optional) – Agent types: same task, different loops

Suite `bench` (10 bug-fixing tasks with hidden tests): 2 failing-test, 6 issue-only, 2 misleading.
Every configuration gets the **same budget per task**: 30 steps and 400k prompt tokens (`--max-steps`,
`--max-prompt-tokens`, the runner's defaults). The token budget counts every call of the task, side calls
(plans, critiques) included, because the client's usage is cumulative. Loops with attempts **split** the steps:
Reflexion runs 3 attempts × 10 steps. All loops use the provided tool layer unchanged and full replay.

## Files

| File | Purpose |
|---|---|
| `loops.py` | the loops below, registered in `LOOPS` |
| `analyze.py` | results table, success per feedback type, Reflexion and planning tables (from the logs) |
| `test_loops.py` | thought argument, ablation, critique in the next prompt |
| `run_task4.sh` | the full grid (cache off, 2 runs per configuration), cost tables, analysis |

## The loops

| Loop | Pattern | How it works in our code |
|---|---|---|
| `react_thought` | **A – ReAct** | Every tool gets a required `thought` argument ("what you know, what you expect, why this is the next step"). It is removed before the tool runs (tools behave exactly as for every other loop) but stays in the assistant message, so the reasoning is in the conversation. The thought count and length are logged (`policy_stats.thoughts`). |
| `act_only` | **ablation of A** | Same loop, no `thought` argument, and any text the model writes next to its tool calls is deleted from the history before every step. It removes all *visible* reasoning. It cannot remove the *hidden* reasoning of a reasoning model (gpt-6-luna reasons internally; the gateway ignores `reasoning_effort`); gpt-4o-mini has no hidden reasoning, so there the ablation removes all reasoning between steps. |
| `reflexion` | **B – Reflexion** | 3 attempts, fresh context, workspace reset between attempts. After each attempt a **grounded evaluator** decides, using only what an agent may see: did it submit, did anything in `src/` change, do the project's own tests pass, do the reproduction scripts / test files the agent wrote itself pass. The hidden tests are never used. On a failed verdict the model writes a verbal self-critique (≤120 words), which is put into the task prompt of every later attempt. |
| `plan_execute` | **C – plan-and-execute** with re-plan | A planner call writes a numbered plan (3–7 steps) before step 1; the executor is loop A with the plan in its context. After a failed tool call, or every 8 steps, a re-plan call revises the plan (at most 3 re-plans). |
| `plan_reflexion` | **composition C + B** | Reflexion whose attempts are plan-and-execute runs; the planner of a later attempt sees the critiques. |

Limits we know of:
- On the 6 issue-only tasks the project's tests pass before and after the fix, so the evaluator can only
  reject an attempt that did not submit, changed nothing in `src/`, or broke the tests / the agent's own
  reproduction script. A wrong fix that changes `src/` passes the evaluator there.
- The evaluator restores the workspace after a rejected attempt; if a rejected attempt was in fact right,
  that fix is lost.

## Measurements

```bash
bash task4_agent_types/run_task4.sh
```

`openai.gpt-4o-mini` for all five loops (it fails about half of the bench, so the loops have something to
differ on) and `openai.gpt-6-luna` for A and the ablation; 2 runs per configuration, cache off. At most 3
configurations run at the same time (the gateway allows 100 requests per minute per key).

| Output | Content |
|---|---|
| `results/results_table.csv/.md` | per configuration: runs, success rate (mean and per run), tokens, steps, wall clock, cost per successful task, stop reasons |
| `results/per_feedback.csv` | success per feedback type (failing-test / issue-only / misleading) |
| `results/reflexion.csv` | per Reflexion trajectory: attempts used, evaluator verdicts, how attempt 1 ended, solved on which attempt, evaluator accepted a wrong fix |
| `results/planning.csv` | plans, re-plans, re-plans after a failed tool call |
| `results/cost_per_config.*` | the Task 3 cost report over these runs |
| `results/figures/` | success per loop, the two axes, success per feedback type |
| `logs/<configuration>/` | the runs |

## Results (2 runs per configuration, 10 bench tasks, cache off, 12 Dec 2026)

From `results/results_table.md`, `per_feedback.csv`, `reflexion.csv`, `planning.csv`, `cost_per_config.md`.
9 of 140 trajectories saw a rate-limit retry (10 retries in all) (`rate_limit_retries`), which adds a few seconds of latency.

| Configuration | solved (runs) | tokens / task | steps / task | latency / task | call cost / solved task |
|---|---|---|---|---|---|
| mini, act-only (ablation) | 0.60 (0.60 / 0.60) | 48.7k | 12.9 | 26 s | $0.0075 |
| mini, **A** ReAct with thought | 0.50 (0.50 / 0.50) | 78.7k | 12.7 | 36 s | $0.0145 |
| mini, **B** Reflexion (3 × 10 steps) | 0.50 (0.50 / 0.50) | 59.0k | 15.8 | 45 s | $0.0126 |
| mini, **C** plan-and-execute | 0.55 (0.60 / 0.50) | 102.0k | 13.6 | 43 s | $0.0188 |
| mini, **C + B** composition | 0.65 (0.60 / 0.70) | 32.1k | 8.7 | 21 s | $0.0058 |
| luna, act-only (ablation) | 1.00 (1.00 / 1.00) | 34.7k | 7.5 | 14 s | $0.0015 |
| luna, **A** ReAct with thought | 1.00 (1.00 / 1.00) | 32.4k | 7.3 | 15 s | $0.0015 |

**Is any difference bigger than the noise?** On gpt-4o-mini the five loops solve 10-13 of 20 tasks. One task
more or less is 0.05; the spread between the two runs of one configuration is up to 0.10. So the success
differences between the loops (0.50-0.65) are **not** larger than our noise. What does differ clearly is
the cost: tokens per task range from 32k to 102k, and the cost per solved task by a factor of 3.

**The act-only ablation.** With gpt-4o-mini, deleting the visible reasoning did not hurt: act-only solved
12/20, A 10/20, at 38 % fewer tokens (the 1-3 sentence thought on each of 282 calls, ~316 characters each,
is replayed in every later call). gpt-4o-mini also writes text next to its tool calls on its own: act-only
deleted 12,731 characters of it, so the provided loop is not act-only with this model. With luna both
solve 20/20 at the same cost; luna wrote no text next to its tool calls (0 characters deleted) and its
reasoning is hidden, so for luna the ablation removes only our `thought` argument - the reasoning that
matters happens inside the model and cannot be switched off. Our data therefore does **not** show the
lecture's claim that explicit reasoning helps; with a reasoning model it is already built in, and with
gpt-4o-mini on these short tasks the extra text cost more than it helped (within noise).

**Reflexion (B).** Attempts used: 1 in 11 trajectories, 2 in 2, 3 in 7. Every rejection by the evaluator
was `not_submitted` - attempt 1 ran out of its 10 steps in 9 of 20 trajectories. `tests_fail`,
`no_change` and `own_check_fail` never fired (gpt-4o-mini wrote no reproduction scripts). Solved only on a
later attempt: **1 task** (bench09, run 1), and its attempt 1 had ended at the step limit, not with a wrong
fix - so it is the first attempt running out of budget, not self-correction. The evaluator accepted 5
wrong fixes (submitted, `src/` changed, project tests pass, hidden test fails), all on issue-only tasks
where the project's tests cannot tell. Splitting 30 steps into 3 × 10 hurt more than the critiques helped.

**Plan-and-execute (C).** 20 plans and 23 re-plans in 20 trajectories, 15 of them after a failed tool call:
the plan "broke" (needed a revision because a step failed) in most trajectories. It is the most expensive
loop: 102k tokens per task, because the plan text and the re-plan calls are added to every replayed call.

**Composition C + B.** Best success (0.65) at the lowest cost per solved task ($0.0058). It also used the
fewest steps (8.7): with 10 steps per attempt and a plan, the agent submits early (17 of 20 on attempt 1).
It accepted 7 wrong fixes, all on issue-only tasks - the evaluator is no better here. With 2 runs its lead over act-only (13 vs. 12
of 20) is noise; its cost advantage is real: short attempts mean short replayed histories.

**By kind of feedback** (`per_feedback.csv`, gpt-4o-mini, 4 / 12 / 4 trajectories): on the 2 failing-test
tasks act-only and C + B solve 4/4; on the 6 issue-only tasks every loop solves 42-58 %; on the 2 misleading
tasks only C + B solves 4/4. Issue-only tasks are where all loops fail, and the loops that self-correct
cannot help there, because a wrong fix still passes every check the agent may see.

### The two axes and which pattern for which task

![two axes](results/figures/t4_two_axes.png)

- **eager ↔ deliberate**: act-only and A act at once (A writes one thought per action); C plans the
  whole task first and re-plans; C + B plans on every attempt.
- **commit ↔ self-correcting**: act-only, A and C commit to one trajectory (C corrects its plan, not its
  result); B and C + B evaluate the result and retry.

Which pattern when - argued with feedback quality and error tolerance, from our runs:
- **Strong, cheap feedback (failing tests) and a capable model:** an eager, committing loop (act-only/A
  with luna: 20/20 at $0.0015). Deliberation and retries only add cost.
- **Weak feedback (issue-only, weak test suite):** self-correction does not help, because the evaluator
  passes wrong fixes (B: 5, C + B: 7 accepted). What helps is a stronger model or a better evaluator (a
  reproduction test the agent must write first). For a task with a weak test suite we would use A with the
  strongest model, not Reflexion.
- **Low error tolerance (a wrong fix is expensive):** none of our self-correcting loops lowers the rate of
  confidently wrong submissions; they need a grounded check that can actually fail.
- **Misleading feedback:** deliberate planning (C + B 4/4) looked better than eager loops (2/4), but on 4
  trajectories this is an indication, not a result.

![success by loop](results/figures/t4_success_by_loop.png)

![by feedback](results/figures/t4_by_feedback.png)
