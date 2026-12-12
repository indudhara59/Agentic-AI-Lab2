# Lab 2 – What the Agent Keeps, and What It Costs (Group 28)

Agentic Software Engineering, WS 2026/27, Paderborn University.

| Member | Matriculation number |
|---|---|
| Indudhara Swamy Vivekananda | 4106839 |
| Santosh Jayanth Amara | 4108313 |

Group 28 has two members: the other members left the group during the semester, so the two of us did the
whole lab (see [CONTRIBUTIONS.md](CONTRIBUTIONS.md)).

**Start here: [RESULTS.md](RESULTS.md)** - every result on one page, with figures.
Who did what: [CONTRIBUTIONS.md](CONTRIBUTIONS.md). Video outline: [VIDEO_PLAN.md](VIDEO_PLAN.md). The provided starter README (gateway access, models,
budget, troubleshooting) is kept as [STARTER_README.md](STARTER_README.md).

## Layout

| Folder | Content |
|---|---|
| `mini_agent/`, `common/`, `environment/`, `pricing.json` | provided material, **unchanged** (we did not edit `tools.py` either) |
| [`task1_short_term/`](task1_short_term/README.md) | context policies P0–P3, budget breakdown, analysis, `results/`, `logs/` |
| [`task2_long_term/`](task2_long_term/README.md) | memory backends M1/M2 (+ guarded variants), write policy, analysis, `results/`, `logs/`, `memory_dump/` |
| [`task3_economics/`](task3_economics/README.md) | `cost_report.py`, cost levers, retry measurement, `results/`, `logs/`, `recommendation.md` |
| [`task4_agent_types/`](task4_agent_types/README.md) | optional: ReAct with thought, act-only ablation, Reflexion, plan-and-execute, their composition; `results/`, `logs/` |

Our code only plugs into the documented seams (`POLICIES`, `MEMORIES`, `LOOPS`) and is loaded with
`--extra-modules`; the provided loop, tools and checks are used as they are.

## Setup

Python 3.11+, [uv](https://docs.astral.sh/uv/), university network or VPN for the gateway.

```bash
uv sync
cp .env.example .env        # put your own UPB AI Gateway key into .env (never commit it)
uv run python -m mini_agent.runner sequence --model fake --limit 1      # free check
uv run python -m mini_agent.runner sequence --limit 1                   # gateway check (~$0.002)
uv run pytest task1_short_term/test_policies.py task2_long_term/test_memory.py task3_economics/test_levers.py task4_agent_types/test_loops.py -q      # tests of our code (no gateway)
```

## Reproducing every number

All measured runs use `--cache-mode off` and the default model `openai.gpt-6-luna` unless stated otherwise.
Each script runs the evaluation, writes the logs into the task's `logs/` folder and rebuilds every table in
the task's `results/` folder from those logs.

```bash
bash task1_short_term/run_task1.sh     # explore, P0..P3, 3 runs each
bash task2_long_term/run_task2.sh      # sequence, M0/M1/M2 (+ guarded), 2 runs each
bash task3_economics/run_task3.sh      # bench baselines, levers, retry measurement, cost report
bash task4_agent_types/run_task4.sh    # optional Task 4: five loops on bench, 2 runs each
```

Every table and figure can be rebuilt from the submitted logs alone, without any model call. After this,
`git status` shows no change - we checked:

```bash
bash rebuild_results.sh
```

It runs, in order: `task1_short_term.analyze` and `task1_short_term.compaction_loss` (Task 1 tables),
`task2_long_term.analyze` (Task 2 tables and final memories), `task3_economics/cost_report.py` over the
Task 3 logs, the long trajectory, and the Task 1 and Task 2 logs (Task 3 tables), then `make_figures.py`.

Where each number comes from:

| Numbers in | Come from |
|---|---|
| `task1_short_term/README.md` | `task1_short_term/results/*.csv`, `compaction_loss.md`, `task3_economics/results/task1_policies/` |
| `task2_long_term/README.md` | `task2_long_term/results/*.csv`, `memory_dump/`, `task3_economics/results/task2_memories/` |
| `task3_economics/README.md`, `recommendation.md` | `task3_economics/results/cost_per_config.*`, `long_trajectory/` |
| `task4_agent_types/README.md` | `task4_agent_types/results/*.csv`, `cost_per_config.md` |
| `RESULTS.md`, `VIDEO_PLAN.md`, figures | the tables above |

Every script accepts `MODEL=fake` (Task 3: `LUNA=fake MINI=fake`) and `OUT=<folder>` for a free smoke test;
numbers from the fake model are not measurements and are not part of our results.

## Submission archive

```bash
bash make_submission.sh      # -> group-28_lab2.zip (code, results, logs; no .env, venv, caches, workspaces)
```

The video (`group-28_lab2_video.mp4`) is uploaded separately.
