# Task 1 – Short-term memory: surviving one task

Suite `explore` (7 questions), simulated context window of 8,000 tokens (`--context-limit`, default for
explore). A call that would not fit ends the run with `stop=context_limit` and counts as failed.

## Files

| File | Purpose |
|---|---|
| `policies.py` | P1–P3 (P0 is the provided `full_replay`), registered in `POLICIES` |
| `budget.py` | context budget breakdown of a logged call |
| `analyze.py` | results table, per-question table, budget breakdown of the longest trajectories |
| `compaction_loss.py` | every P3 compaction: what was dropped, the summary, what the agent had to re-read |
| `test_policies.py` | tool-call pairing, window fit, required summary fields, scratchpad survival |
| `run_task1.sh` | the full evaluation (4 policies × 7 questions × 3 runs, cache off) + all tables |

## The four policies

All policies cut only at step boundaries (`Message.step`), so an assistant message with tool calls always
keeps its tool results. The message budget is the window minus the tool schemas (867 tokens) minus a
250-token reserve: 6,883 tokens.

| Policy | What is sent | What is dropped |
|---|---|---|
| **P0** `full_replay` | everything | nothing |
| **P1** `p1_sliding_window` (`keep_last`=4) | system prompt, task, a one-line marker, the last k steps | all assistant turns and tool results older than k steps (file contents, search hits, command output). The notes file is not dropped. If the window still does not fit, k shrinks down to 1 |
| **P2** `p2_observation_shaping` | every step; tool results shrunk | raw content: read_file of older steps becomes an outline (decorators, signatures, imports, constants, TODOs, first docstring line, toml/markdown keys and headings, line numbers kept); list_files grouped by folder; search hits grouped by file and capped; commands → exit code + tail; a file read twice keeps only the later copy; if still too large, the oldest results become one-line stubs |
| **P3** `p3_compaction` | system prompt, task, hint, summary + re-read notes, the last step | above a threshold (68 % of the message budget) all steps but the last are replaced by a model summary with `STATE:` / `NEXT STEPS:` / `LEARNINGS:` (a summary without the three fields is replaced by a deterministic one). The summary is written into the notes file (scratchpad) next to the agent's own notes; right after the compaction the notes file is re-read into the context |

Options (via `--policy-options`): P1 `keep_last`, P2 `recent_steps`, `raw_cap`, `old_cap`,
P3 `threshold`, `keep_last`, `summary_input_tokens`; all `context_limit`.

## Measurements

```bash
bash task1_short_term/run_task1.sh
```

| Output | Content |
|---|---|
| `results/results_table.csv/.md` | per policy: runs, pass@1 (mean success over the runs, plus the value of each run), pass@3, prompt and completion tokens (mean and total), peak context (mean, max), steps, wall clock, stop reasons |
| `results/per_question.csv` | solved in how many of the 3 runs, mean F1, per policy and question |
| `results/budget_breakdown.csv` | system prompt / tool schemas / task / memory / notes / policy messages / observations / history, first and last call of the longest trajectory of each policy |
| `results/compaction_loss.md/.json` | every compaction event (for the "three lost facts" analysis) |
| `results/raw/` | the runner's results files |
| `logs/` | the run directories the numbers come from (`llm.jsonl`, `result.json`, `notes.md` per question) |

How we answer "did the agent need the lost facts?": `compaction_loss.py` compares the tool calls of the
dropped steps with the calls after the compaction. A read/search repeated after the compaction was lost and
needed again; names (files, stages, config keys) that appear in the dropped steps but not in the summary are
the candidate lost facts, and the final answer and check result show whether they mattered.

## Results (3 runs per policy, `openai.gpt-6-luna`, cache off, 12 Dec 2026)

From `results/results_table.md`, `results/per_question.csv`, `results/budget_breakdown.csv`,
`results/compaction_loss.md`; cost from `../task3_economics/results/task1_policies/`.

| Policy | pass@1 (runs) | pass@3 | prompt tok / question | peak ctx mean / max | stops | call cost / success |
|---|---|---|---|---|---|---|
| P0 full replay | 0.62 (0.71 / 0.57 / 0.57) | 0.71 | 13.6k | 5,709 / 9,655 | 7× context_limit | $0.0017 |
| P1 sliding window | **0.81** (0.71 / 0.86 / 0.86) | **0.86** | 28.5k | 5,151 / 7,738 | 2× max_steps | $0.0038 |
| P2 observation shaping | 0.62 (0.57 / 0.71 / 0.57) | 0.71 | 56.3k | 4,962 / 8,428 | 1× context_limit | $0.0092 |
| P3 compaction | 0.76 (0.86 / 0.71 / 0.71) | **0.86** | 42.1k | 4,499 / 6,395 | 4× max_steps | $0.0063 |

Only three questions separate the policies (solved runs out of 3, P0/P1/P2/P3): `dead_config` 1/3/1/3,
`wrong_docstrings` 0/2/0/1, `unused_stages` 0/0/0/0; the other four are solved 3/3 by every policy.
With three runs, one question flipping changes pass@1 by 0.05, so P1 vs. P3 (0.81 vs. 0.76) is within noise;
P1/P3 vs. P0/P2 (two questions) is the difference we trust.

**Where the budget goes.** At the last call of P0's longest trajectory (`budget_breakdown.csv`) 8,355 of
9,655 tokens are tool observations, 237 assistant history, 1,063 the fixed part (system prompt 133, tool
schemas 867, task 63); the call was refused at the limit. P1 ends its longest run at 5,150 (3,977
observations of the last 4 steps), P3 at 3,294 (summary 458, one step of observations 1,682).

**Compaction loss (P3).** 64 compactions, 63 summaries had all three fields (one fell back to the
deterministic summary). In 46 of them the agent repeated a tool call from the dropped steps, 43 of those
in the two hardest questions (`wrong_docstrings` 26, `unused_stages` 17). Three facts that were lost and needed again, from
`explore_p3_compaction_..._run2/explore_wrong_docstrings`, compaction at step 11 (context 7,070 → 3,654):
the summary kept only the verdict "`clip_max_amount.py`, `clip_max_price.py`, `drop_field_amount.py` …
match their docstrings" but not the docstring/`apply()` text it was based on; after the compaction the agent
re-read exactly these files (9 repeated `read_file` calls) and ran out of steps without submitting. The lost
facts were needed (the run failed) - the summary stored conclusions, the agent did not trust them and
paid the reads twice. The agent never wrote its own notes in any run (`agent_notes_chars` 0), so the
scratchpad held only the policy's summary; it survived every compaction because the policy re-reads it.

**P2 vs. P3.** P2 never loses a step but every older read becomes an outline; on the questions that need
the exact body (docstring vs. behaviour, config keys used in code) the agent re-reads files, which gives
the most tokens (56k per question) and the lowest pass@1 of the three policies. P3 throws away more but
keeps an explicit plan, which keeps the agent going (no context_limit stop) at 25 % fewer tokens than P2.

**Did P1 win?** Yes, on these questions. Most explore questions need the last few observations plus the
task, not the full history, and the agent re-reads what it needs. P1 had the best pass@1, the lowest
tokens of P1–P3 and no extra model call. P0 is cheaper per call only because its failed runs stop early.

**"Better curation is both cheaper and better."** Partly. Compared with P0, every policy fixes the
context-limit failures, but all of them send *more* prompt tokens (2–4×), because the agent runs longer
when it is not stopped at 8k. Compared with each other, P1 is both cheaper and better than P2 and P3 here;
P2's richer curation is the most expensive and not better. Including the human terms (Task 3 cost model)
P1 has the lowest total cost per successful question ($14.71 vs. $22.31 for P0).
