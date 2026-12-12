# Recommendation: which configuration we would run in production

All numbers from `results/cost_per_config.md` (cache off, 12 Dec 2026, 2 runs × 10 bench tasks per
configuration unless stated).

## Recommended configuration

**`openai.gpt-6-luna`, ReAct, full replay with provider prefix caching - the baseline - and the
cache-stable observation shaping (`p2_stable_prefix`) for tasks whose context grows past the window.**
On bench it solved 20/20 at $0.0015 call cost per successful task (cache hit 79 %, 16 s per task); the
total including the estimated human review is $10.00 per successful task. No lever we measured beats it on
bench: the stable-prefix policy costs the same ($0.0015, 20/20), the gpt-4o-mini → luna cascade costs 5×
more per success at 65 % success, gpt-4o-mini alone 4× more at 55 %.

For long, exploratory tasks the context has to be curated, and then the curation must keep the prompt
prefix stable: on explore, `p2_stable_prefix` cut the call cost by 32 % against the Task 1 P2 policy
(cache hit 15 % → 41 %) at equal success; among the Task 1 policies the sliding window had the best
success (0.81 pass@1) and the lowest total cost per success.

## Why, in terms of the bill

- **Human review and rework dominate.** With the shared estimates (10 min per reviewed attempt and per
  failed task at $60/h) a reviewed task costs $10; the baseline's calls cost $0.0015 per task, 4 orders of
  magnitude less. One lost success costs as much as several thousand tasks' worth of calls, so we optimise
  success first and tokens second. That rules out the cascade and the cheaper model here.
- **The cheaper model is not cheaper per task.** gpt-4o-mini needs 1.6× the steps of luna and is not
  cheaper per token, so it costs more per bench task even before its failures.
- **Caching is the token lever that works**, and only when the policy does not rewrite the prefix.
- **Retries do not buy much** (gpt-4o-mini, 1 run): same-context retries recovered 0 of 2 failing tasks,
  fresh retries 1 of 5, and 57-86 % of their call cost went to attempts that were thrown away. If a retry
  is needed, a fresh one is more likely to change the outcome.

## Limits of our measurement

- 2 runs per bench configuration, 1 run for the retry loops, 3 runs for Task 1 and 2 for Task 2. The
  retry loops' first attempts differ by 3 tasks out of 10 for the same model, so differences of 1-3 tasks
  are within the run-to-run spread.
- Bench has 10 tasks, 6 of them issue-only; on these the cascade's signals (tests fail, no change, no check
  after the edit) cannot see a wrong fix, which is why it fails - a cascade with a better signal (e.g. a
  reviewer model) was not measured.
- Terms 2 and 4 are estimates from `pricing.json`, not measurements. The review assumption (only the final
  output of every task is reviewed) drives the total; with `--review-every-attempt` the retry and cascade
  configurations get more expensive still.
- The component split uses local token estimates scaled to the billed prompt tokens.
- **Least trustworthy number:** the retry comparison (8/10 vs. 6/10). It rests on one run each and is
  dominated by the first attempt's luck, not by the retry strategy.
