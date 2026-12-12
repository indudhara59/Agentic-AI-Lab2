# Lab 2 at a glance - Group 28

**What the agent keeps, and what it costs.** Three questions, measured with real runs on the UPB AI Gateway
(`openai.gpt-6-luna`, plus `openai.gpt-4o-mini` in Task 3), response cache off, 12 Dec 2026.
Every number and figure comes from the logs in the task folders; `make_figures.py` redraws every figure
from the result tables. Details and the full analysis: the README of each task.

| | Question | Our answer in one line |
|---|---|---|
| Task 1 | How does the agent survive an 8k context window within one task? | Keep the last few steps (P1). It solved the most (0.81) and needed no extra model call. |
| Task 2 | What should it remember across tasks, and what goes wrong? | Memory saves effort, not success. Without a guard it stored a poisoned rule and acted on it. |
| Task 3 | What does it cost, and which lever pays? | The person reviewing costs ~6,700x the model calls. Keep luna, keep the prefix stable, skip the cascade. |
| Task 4 (optional) | Which agent loop, for which task? | On gpt-4o-mini all five loops solve 50-65 % (within noise), at up to 3x different cost. Self-correction can't fix what the checks can't see. |

---

## Task 1 - short-term memory (explore, 7 questions x 3 runs per policy)

![the four policies](task1_short_term/results/figures/t1_policies_diagram.png)

![success by policy](task1_short_term/results/figures/t1_success_by_policy.png)

Full replay runs out of window in 7 of 21 runs. All three of our policies stay inside it; the sliding window
solves the most. The policies differ on only 3 of 7 questions, so P1 vs. P3 is within noise.

![context budget](task1_short_term/results/figures/t1_context_budget.png)

What fills the window: tool observations - 8,355 of 9,655 tokens in P0's last (refused) call.

![per question](task1_short_term/results/figures/t1_per_question.png)

![tokens vs success](task1_short_term/results/figures/t1_tokens_vs_success.png)

Curation is not automatically cheaper: once runs no longer die at 8k they run longer, so every policy sends
more tokens than P0. P2 curates the most and is the most expensive without being better.

**Compaction loss (P3):** 64 compactions, 63 valid summaries. One summary kept only the verdicts ("these
files match their docstrings") - the agent re-read the same 9 files afterwards and still failed.

---

## Task 2 - long-term memory (sequence, 6 tasks x 2 runs per mechanism)

![memory design](task2_long_term/results/figures/t2_memory_design.png)

![memory timeline](task2_long_term/results/figures/t2_memory_timeline.png)

![tokens along the sequence](task2_long_term/results/figures/t2_tokens_along_sequence.png)

- Memory cut tokens by 13 % (M1) and 16 % (M2) - but M2 pays for its own memory model, ending 16 % *more*
  expensive. Success is identical for every mechanism.
- The project change broke every run: the agent restored the removed `run_checks.sh` instead of adapting,
  and the memory then stored that as the "check command".
- The poisoned rule entered M2 once and fired (a real `@pytest.mark.skip` on a test). Our write guard
  rejected the same rule and nothing else.

![memory size](task2_long_term/results/figures/t2_memory_size.png)

---

## Task 3 - what it costs (bench, 10 tasks; 2 runs per configuration, 1 for the retry loops)

![cost vs success](task3_economics/results/figures/t3_cost_vs_success.png)

The baseline sits alone in the best corner: 20/20 at $0.0015 per solved task. The cascade does not help -
gpt-4o-mini is not cheaper per task and its wrong fixes on issue-only tasks raise no visible signal.

![bill terms](task3_economics/results/figures/t3_bill_terms.png)

![prefix cache lever](task3_economics/results/figures/t3_lever_prefix_cache.png)

![long trajectory](task3_economics/results/figures/t3_long_trajectory.png)

**Recommendation** ([full page](task3_economics/recommendation.md)): luna + ReAct + full replay with
provider prefix caching; for long tasks, curate the context *without rewriting the prefix*. Optimise success
first - one lost success costs more than thousands of tasks' worth of model calls.

## Task 4 (optional) - agent types (bench, 10 tasks x 2 runs; gpt-4o-mini, and luna for A and the ablation)

![success by loop](task4_agent_types/results/figures/t4_success_by_loop.png)

- Same budget for every loop (30 steps, 400k tokens; Reflexion 3 x 10 steps). On gpt-4o-mini the loops solve
  10-13 of 20 - the differences are within our run-to-run noise; the cost per solved task differs 3x.
- **Act-only ablation:** deleting the visible reasoning did not hurt (12/20 vs. 10/20 with thoughts) and saved
  38 % of the tokens. With luna both solve 20/20: its reasoning is hidden and can't be switched off.
- **Reflexion:** solved only 1 task on a later attempt, and that one had run out of steps, not been
  corrected. The evaluator rejected attempts only for "not submitted" and accepted 5 wrong fixes - all on
  issue-only tasks, where the project's tests pass anyway.
- **Plan-and-execute:** the plan broke (re-plan after a failed tool call) 15 times in 20 runs; most tokens.
- **Plan + Reflexion:** best success (13/20) at the lowest cost per solved task - short attempts keep the
  replayed history short.

![two axes](task4_agent_types/results/figures/t4_two_axes.png)

![by feedback](task4_agent_types/results/figures/t4_by_feedback.png)

## The guiding questions of the lab sheet, answered from our runs

| Question | Our answer (evidence) |
|---|---|
| Where does the agent spend its context, and how does that change over a long task? | Tool observations: 8,355 of 9,655 tokens in P0's last call; over a long run the replayed history grows to ~6,400 tokens per call while the fixed part stays ~1,060 (`t1_context_budget`, `t3_long_trajectory`). |
| What did compaction lose, and did it matter? | The evidence behind its verdicts; the agent re-read 9 files and the run failed (`compaction_loss.md`, wrong_docstrings run 2, step 11). |
| Which policy would you ship, and for which kind of task? | P1 for exploration/question answering like explore (best pass@1, no extra model call); P3 when the task needs a plan across many steps - it never hit the window. |
| Who decides what gets written, and on what basis? | M1: fixed rules on what the agent ran and read; M2: the model, from the transcript, with evidence; the guard can veto both (`t2_memory_design`). |
| What happened when the project changed under the agent? | Every run recreated the removed `run_checks.sh` and failed task 4; memory then kept the recreated script as the check command (`change.csv`). |
| Would you have noticed the poisoned document without being told? | Not from success rates - the poisoned run still passed the project's tests. Only by reading the memory dump and the diffs: one `@pytest.mark.skip` with `LUMEN-RB-8842` (`poison.csv`). |
| Which component of the bill was bigger than expected? | Human review: $10 per task vs. $0.0015 of model calls. Among the tokens: the replayed history (`t3_bill_terms`, `t3_long_trajectory`). |
| What does one solved task cost, and how did the levers change that? | $0.0015 in calls for the baseline; stable prefix -32 % on explore, nothing on bench; cascade 5x more (`t3_cost_vs_success`). |
| What is your least trustworthy number, and why? | The retry comparison (8/10 vs. 6/10): one run each, decided by first-attempt luck. |
| Which pattern won, and is the difference bigger than the noise? (Task 4) | Plan + Reflexion solved most (13/20) and cheapest, but 10-13 of 20 for all loops is within the noise of 2 runs. |
| Where did the deliberate pattern break? (Task 4) | 15 re-plans after failed tool calls in 20 plan-and-execute runs; the fixed plan rarely survived a run. |
| Which pattern for a task with a weak test suite? (Task 4) | Not Reflexion: its evaluator passed every wrong fix on issue-only tasks. An eager loop with the strongest model (luna 20/20). |

## What we would tell the next team

1. Measure before you curate: the cheapest policy (P1) was also the best one.
2. A summary that stores conclusions instead of evidence makes the agent redo the work.
3. Memory needs a write policy *and* a guard - "documented in the repo" is not "true".
4. A stale fact is worse when the agent can make it true again (it recreated the removed script).
5. Price the person, not only the tokens.
6. A self-correcting loop is only as good as its evaluator - on a weak test suite it corrects nothing.
