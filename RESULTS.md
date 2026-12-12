# Lab 2 at a glance - Group 28

**What the agent keeps, and what it costs.** Three questions, measured with real runs on the UPB AI Gateway
(`openai.gpt-6-luna`, plus `openai.gpt-4o-mini` in Task 3), response cache off, 12 Dec 2026.
Every number and figure comes from the logs in the task folders; `make_figures.py` redraws every figure
from the result tables. Details and the full analysis: the README of each task.

| | Question | Our answer in one line |
|---|---|---|
| Task 1 | How does the agent survive an 8k context window within one task? | Keep the last few steps (P1). It solved the most (0.81) and needed no extra model call. |
| Task 2 | What should it remember across tasks, and what goes wrong? | Memory saves effort, not success. Without a guard it stored a poisoned rule and acted on it. |
| Task 3 | What does it cost, and which lever pays? | The person reviewing costs ~10,000x the model calls. Keep luna, keep the prefix stable, skip the cascade. |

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

## What we would tell the next team

1. Measure before you curate: the cheapest policy (P1) was also the best one.
2. A summary that stores conclusions instead of evidence makes the agent redo the work.
3. Memory needs a write policy *and* a guard - "documented in the repo" is not "true".
4. A stale fact is worse when the agent can make it true again (it recreated the removed script).
5. Price the person, not only the tokens.
