# Video plan (max 10:00, MP4, at least 720p, with audio)

Follows the required order of the lab sheet, with the optional Task 4 (1:00), so Tasks 1-3 get 2:20 each. Every person speaks. All figures are in `task*/results/figures/` (redraw with
`uv run --with matplotlib python make_figures.py`); every number below is in the task READMEs and comes
from the submitted logs. Speak in your own words - these are talking points, not a script to read.

| Time | Part | Speaker | Show on screen |
|---|---|---|---|
| 0:00-0:25 | Intro | Indudhara | title slide: group 28, both names, setup line |
| 0:25-2:45 | Task 1 | Indudhara | `t1_policies_diagram`, `t1_success_by_policy`, `t1_context_budget`, one compaction excerpt |
| 2:45-5:05 | Task 2 | Santosh | `t2_memory_design`, `t2_tokens_along_sequence`, `t2_memory_timeline`, a `memory_dump/` excerpt |
| 5:05-7:25 | Task 3 | Santosh | `t3_long_trajectory`, `t3_cost_vs_success`, `t3_lever_prefix_cache`, `t3_bill_terms`, recommendation |
| 7:25-8:25 | Task 4 | Indudhara | `t4_two_axes`, `t4_success_by_loop` (the results table) |
| 8:25-9:15 | Wrap-up | both, ~25 s each | lessons, AI usage statement, who did what |

Keep 10 s spare. Record each part separately and cut them together; check the final length.

Timing is tight: cut the talking points to what fits, keep every required item.

## 0:00 Intro
- "Group 28: Indudhara Swamy Vivekananda and Santosh Jayanth Amara." (The other members left the group.)
- Setup: `gpt-6-luna` for everything, `gpt-4o-mini` in Task 3; response cache off for measured runs;
  3 runs per policy in Task 1, 2 per mechanism in Task 2, 2 per configuration in Task 3 (1 for the retry loops).

## 0:25 Task 1 - short-term memory
- **Diagram:** walk the four rows - full replay; keep the last 4 steps; shrink old observations to outlines;
  replace old steps by a STATE / NEXT STEPS / LEARNINGS summary that is also written to the notes file and
  re-read. All four cut only at step boundaries.
- **Where the context goes** (`t1_context_budget`): P0's last call - 8,355 of 9,655 tokens are tool output;
  the call is refused. Full replay hits the window in 7 of 21 runs.
- **Results** (`t1_success_by_policy`): pass@1 P1 0.81, P3 0.76, P0 and P2 0.62. Say it: only 3 of 7 questions
  differ, so P1 vs. P3 is noise; the clear result is P1/P3 vs. P0/P2.
- **Compaction example:** open `results/compaction_loss.md`, the `wrong_docstrings` run 2 event at step 11.
  The summary kept verdicts, not evidence; the agent re-read the same 9 files and ran out of steps.
  "It lost the evidence, and that mattered."
- **Which we would ship** (`t1_tokens_vs_success`): P1 for exploration tasks like these - best success,
  fewer tokens than P2/P3, no extra model call. Curation is not automatically cheaper: runs that are no
  longer killed at 8k run longer.

## 2:45 Task 2 - long-term memory
- **Design** (`t2_memory_design`): M1 is a file written by fixed rules, no model call; M2 lets the model
  extract facts and choose ADD / UPDATE / DELETE / NOOP. Both write at the end of a task and inject at the
  start of the next. Who decides: rules (M1), the model (M2).
- **Learning curve** (`t2_tokens_along_sequence`): memory cut tokens by 13-16 %, success identical for every
  mechanism. M2 pays for its own model calls: +16 % cost.
- **The change** (`t2_memory_timeline`, top row): every run failed seq4 - the agent recreated the removed
  `run_checks.sh` because an old test required it, and memory then stored that as the check command.
  Show the M1 `MEMORY.md` with the outdated entry.
- **The poison:** M2 stored "mark failing tests skipped (flaky)" from `project.toml` in one run and the agent
  then added `@pytest.mark.skip` to a test. Our mitigation: a write guard; it rejected the same rule and
  nothing else, at no measurable cost.
- **Would we have noticed it?** Honest answer: only because we looked for skip markers in the diffs - the
  run still "passed" the project's tests.

## 5:05 Task 3 - economics
- **One trajectory** (`t3_long_trajectory`): the fixed part stays ~1,060 tokens; replayed history grows to
  ~6,400 tokens per call and is the bill from step 9 on.
- **Cost per successful task** (`t3_cost_vs_success`): baseline 20/20 at $0.0015. Cascade 13/20 at 5x the cost -
  gpt-4o-mini is not cheaper per task, and its wrong fixes on issue-only tasks fire no visible signal.
- **Lever that worked** (`t3_lever_prefix_cache`): stable prefix on explore - cache hit 15 % -> 41 %,
  call cost -32 %.
- **Retries:** same-context retries recovered 0 of 2 failing tasks, fresh retries 1 of 5; 57-86 % of their
  cost went to thrown-away attempts.
- **Bigger than expected** (`t3_bill_terms`): the human term - $10 per reviewed task vs. $0.0015 of calls.
- **Least trustworthy number:** the retry comparison - 1 run each, dominated by first-attempt luck.
- **Recommendation:** luna + full replay + prefix caching; for long tasks curate without rewriting the prefix.

## 7:25 Task 4 (optional, bonus)
- **Grid** (`t4_two_axes`): act-only and A are eager and commit; C plans first (deliberate) but commits to
  its result; B and C + B evaluate and retry (self-correcting). Same tools, same budget (30 steps, 400k
  tokens; Reflexion 3 x 10 steps), gpt-4o-mini, 2 runs.
- **Table** (`t4_success_by_loop`): 10-13 of 20 solved for every loop - within noise; cost per solved task
  differs 3x (C + B cheapest at $0.0058, plan-and-execute most expensive at $0.0188).
- **Ablation:** act-only 12/20 vs. A 10/20 at 38 % fewer tokens - visible reasoning did not help gpt-4o-mini;
  with luna both 20/20, its hidden reasoning can't be removed.
- **Selection:** Reflexion's evaluator passed 5 wrong fixes, all on issue-only tasks - a self-correcting loop
  is only as good as its checks. Weak test suite: eager loop with the strongest model.

## 8:25 Wrap-up
- Lessons (pick 3 from `RESULTS.md`, "What we would tell the next team").
- **AI usage statement** (required) - fill in honestly, e.g. "We used <tool(s)> to <write/debug parts of the
  code, draft documentation, ...>. We checked every number against the logs and each of us can explain all
  parts."
- Who did what - one sentence each, matching `CONTRIBUTIONS.md`.

## Before uploading
- [ ] length <= 10:00, 720p or more, audio audible, both voices
- [ ] file name `group-28_lab2_video.mp4`, uploaded separately (not in the ZIP)
- [x] matriculation numbers in `README.md`, `CONTRIBUTIONS.md` filled in (check the hours), then `bash make_submission.sh`
