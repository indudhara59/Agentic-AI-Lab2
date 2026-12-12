# Lab 2 – What the Agent Keeps, and What It Costs (Group 28)

Agentic Software Engineering, WS 2026/27, Paderborn University.

| Member | Matriculation number |
|---|---|
| Indudhara Swamy Vivekananda | _to fill in_ |
| Pawankumar Ravish | _to fill in_ |
| Santosh Jayanth Amara | _to fill in_ |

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

Task 4 (optional) was not done.

Our code only plugs into the documented seams (`POLICIES`, `MEMORIES`, `LOOPS`) and is loaded with
`--extra-modules`; the provided loop, tools and checks are used as they are.

## Setup

Python 3.11+, [uv](https://docs.astral.sh/uv/), university network or VPN for the gateway.

```bash
uv sync
cp .env.example .env        # put your own UPB AI Gateway key into .env (never commit it)
uv run python -m mini_agent.runner sequence --model fake --limit 1      # free check
uv run python -m mini_agent.runner sequence --limit 1                   # gateway check (~$0.002)
uv run pytest task1_short_term/test_policies.py task2_long_term/test_memory.py task3_economics/test_levers.py -q      # tests of our code (no gateway)
```

## Reproducing every number

All measured runs use `--cache-mode off` and the default model `openai.gpt-6-luna` unless stated otherwise.
Each script runs the evaluation, writes the logs into the task's `logs/` folder and rebuilds every table in
the task's `results/` folder from those logs.

```bash
bash task1_short_term/run_task1.sh     # explore, P0..P3, 3 runs each
bash task2_long_term/run_task2.sh      # sequence, M0/M1/M2 (+ guarded), 2 runs each
bash task3_economics/run_task3.sh      # bench baselines, levers, retry measurement, cost report
```

The tables can be rebuilt from the submitted logs alone, without any model call:

```bash
uv run python -m task1_short_term.analyze --results task1_short_term/results/raw --logs task1_short_term/logs --out task1_short_term/results
uv run python -m task1_short_term.compaction_loss task1_short_term/logs --out task1_short_term/results/compaction_loss.md
uv run python -m task2_long_term.analyze --results task2_long_term/results/raw --logs task2_long_term/logs --out task2_long_term/results
uv run python task3_economics/cost_report.py task3_economics/logs/* --out task3_economics/results
```

The figures in `task*/results/figures/` are drawn from those tables:

```bash
uv run --with matplotlib python make_figures.py
```

Every script accepts `MODEL=fake` (Task 3: `LUNA=fake MINI=fake`) and `OUT=<folder>` for a free smoke test;
numbers from the fake model are not measurements and are not part of our results.

## Submission archive

```bash
bash make_submission.sh      # -> group-28_lab2.zip (code, results, logs; no .env, venv, caches, workspaces)
```

The video (`group-28_lab2_video.mp4`) is uploaded separately.
