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

## Results

_To be filled in from `results/` after the measured runs (number of runs: 3 per policy, model
`openai.gpt-6-luna`)._ Answers to the analysis questions (compaction loss, P2 vs. P3, P1 wins?, "better
curation is cheaper and better") go here and into the video, with the numbers from the tables.
