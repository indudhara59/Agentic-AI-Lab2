# Recommendation: which configuration we would run in production

_Draft structure. Every number below must be copied from `results/cost_per_config.md` after the measured
runs; nothing here is a measurement yet._

## Baseline

`openai.gpt-6-luna`, ReAct, full replay, on the 10 bench tasks: success rate __, call cost per successful
task $__, total cost per successful task (with review and rework) $__, mean latency __ s
(runs: __).

## Recommended configuration

_Name the configuration (model / loop / context policy)._ Compared with the baseline it saves __ % of the call
cost per successful task (and __ % of the total cost) at a success rate of __ (baseline __).

Why: _which lever moved which component of the bill (see the component columns), and why the others did
not (e.g. whether the gpt-4o-mini → luna cascade saves anything, given that gpt-4o-mini costs more per bench
task than luna)._

## What dominates the bill

_The four terms: call cost vs. infrastructure vs. human review and rework. With the shared estimates
(10 min review per attempt at $60/h) one reviewed task costs $10, several orders of magnitude more than the
model calls, so a lever that loses one success costs more than it saves in tokens._

## Limits of our measurement

- number of runs per configuration (__) and the spread between runs; differences of one task are noise
- the bench has 10 tasks, six of them issue-only; a cascade signal based on the project's tests cannot fire there
- terms 2 and 4 are estimates from `pricing.json`, not measurements; the review assumption (only the final
  output of every task is reviewed) drives the total
- component split uses local token estimates scaled to the billed prompt tokens
- the least trustworthy number: _name it and say why_
