"""Draws every figure of our write-up from the result tables (no model call).

    uv run --with matplotlib python make_figures.py

Writes PNGs into task1_short_term/results/figures, task2_long_term/results/figures and
task3_economics/results/figures. Every value comes from the CSV/JSON files next to them, which in turn
are rebuilt from the logs by each task's analysis script.
"""

from __future__ import annotations

import csv
import glob
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent
T1 = ROOT / "task1_short_term" / "results"
T2 = ROOT / "task2_long_term" / "results"
T3 = ROOT / "task3_economics" / "results"

# categorical slots in fixed order (validated: CVD and normal-vision separation pass; the light slots are
# below 3:1 contrast, so every chart carries direct labels or value labels)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
GREY = "#9c9c9c"
TEXT, TEXT2 = "#191919", "#666666"
SEQ = ["#ffffff", "#cce3fd", "#84b9f3", "#257de0"]  # one-hue ramp for 0..3 solved runs

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": "#cccccc", "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlesize": 13, "axes.titlelocation": "left", "figure.dpi": 150,
    "savefig.bbox": "tight", "savefig.facecolor": "white",
})

POLICY = {"full_replay": "P0 full replay", "p1_sliding_window": "P1 sliding window",
          "p2_observation_shaping": "P2 observation shaping", "p3_compaction": "P3 compaction"}
POLICY_COLOR = {"full_replay": GREY, "p1_sliding_window": BLUE, "p2_observation_shaping": ORANGE,
                "p3_compaction": AQUA}


def rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def grid(ax, axis="x"):
    ax.grid(axis=axis, color="#eeeeee", linewidth=0.8)
    ax.set_axisbelow(True)


def note(fig, text, y=-0.02):
    fig.text(0.0, y, text, fontsize=8.5, color=TEXT2, ha="left", va="top")


def save(fig, folder: Path, name: str):
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(folder / name)
    plt.close(fig)
    path = folder / name
    print("wrote", path.relative_to(ROOT) if ROOT in path.parents else path)


# ---------------------------------------------------------------- Task 1
def task1():
    out = T1 / "figures"
    table = {r["policy"]: r for r in rows(T1 / "results_table.csv")}
    order = [p for p in POLICY if p in table]

    # 1. success per policy, with every run as a dot
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for i, p in enumerate(order):
        r = table[p]
        ax.barh(i, float(r["pass@1"]), height=0.5, color=POLICY_COLOR[p])
        runs = [float(x) for x in r["pass@1_per_run"].split("/")]
        offsets = [(k - (len(runs) - 1) / 2) * 0.13 for k in range(len(runs))]
        ax.scatter(runs, [i + o for o in offsets], s=36, color="white", edgecolor=TEXT, zorder=3, linewidth=1)
        ax.text(1.01, i, f"pass@1 {float(r['pass@1']):.2f}   pass@3 {float(r['pass@3']):.2f}",
                va="center", fontsize=10, color=TEXT)
    ax.set_yticks(range(len(order)), [POLICY[p] for p in order])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("share of the 7 explore questions solved")
    ax.set_title("Task 1 - which context policy survives the 8k window?")
    grid(ax)
    note(fig, f"bars: mean over {table[order[0]]['runs']} runs; white dots: each run. gpt-6-luna, cache off.")
    save(fig, out, "t1_success_by_policy.png")

    # 2. what fills the window at the last call of each policy's longest trajectory
    bb = [r for r in rows(T1 / "budget_breakdown.csv") if r["position"] == "end"]
    parts = [("fixed: system prompt, tool schemas, task", ["system_prompt", "tool_schemas", "task"], GREY),
             ("summary / notes", ["summary", "notes", "memory"], AQUA),
             ("tool observations", ["observations"], ORANGE),
             ("assistant history", ["history"], BLUE)]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for i, r in enumerate(bb):
        left = 0
        for label, keys, color in parts:
            v = sum(float(r.get(k) or 0) for k in keys)
            ax.barh(i, v, left=left, height=0.55, color=color, edgecolor="white", linewidth=2,
                    label=label if i == 0 else None)
            if v > 700:
                ax.text(left + v / 2, i, f"{v:,.0f}", ha="center", va="center", fontsize=9, color="white")
            left += v
        ax.text(left + 80, i, f"{left:,.0f}" + ("  (refused)" if r["type"] == "refused" else ""),
                va="center", fontsize=9.5, color=TEXT, bbox=dict(fc="white", ec="none", pad=1))
    ax.axvline(8000, color=TEXT, linestyle="--", linewidth=1)
    ax.text(7950, len(bb) - 0.62, "8,000-token window ", fontsize=9, color=TEXT, ha="right", va="center")
    ax.set_yticks(range(len(bb)), [POLICY.get(r["policy"], r["policy"]) for r in bb])
    ax.invert_yaxis()
    ax.set_xlabel("tokens in the prompt")
    ax.set_title("Task 1 - what fills the context at the end of the longest run")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.3), ncol=4, frameon=False, fontsize=8.5)
    grid(ax)
    save(fig, out, "t1_context_budget.png")

    # 3. per question heat map
    pq = rows(T1 / "per_question.csv")
    questions = sorted({r["question"] for r in pq})
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for x, p in enumerate(order):
        for y, q in enumerate(questions):
            r = next(r for r in pq if r["policy"] == p and r["question"] == q)
            n, runs = int(r["solved"]), int(r["runs"])
            ax.add_patch(plt.Rectangle((x + 0.04, y + 0.06), 0.92, 0.88, color=SEQ[min(n, 3)],
                                       ec="#dddddd" if n == 0 else SEQ[min(n, 3)]))
            ax.text(x + 0.5, y + 0.5, f"{n}/{runs}", ha="center", va="center", fontsize=10,
                    color="white" if n >= 3 else TEXT)
    ax.set_xlim(0, len(order))
    ax.set_ylim(len(questions), 0)
    ax.set_xticks([i + 0.5 for i in range(len(order))], [POLICY[p].replace(" ", "\n", 1) for p in order])
    ax.set_yticks([i + 0.5 for i in range(len(questions))], [q.replace("explore_", "") for q in questions])
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Task 1 - runs solved per question (only 3 questions separate the policies)")
    save(fig, out, "t1_per_question.png")

    # 4. tokens vs success
    fig, ax = plt.subplots(figsize=(7, 4))
    for p in order:
        r = table[p]
        x, y = float(r["prompt_tokens_mean"]) / 1000, float(r["pass@1"])
        ax.scatter(x, y, s=110, color=POLICY_COLOR[p], edgecolor="white", linewidth=2, zorder=3)
        ax.annotate(POLICY[p], (x, y), xytext=(8, 6), textcoords="offset points", fontsize=10, color=TEXT)
    ax.set_xlabel("prompt tokens per question (thousands)")
    ax.set_ylabel("pass@1")
    ax.set_xlim(0, 70)
    ax.set_ylim(0.5, 0.9)
    ax.set_title("Task 1 - more curation is not more success")
    grid(ax, "both")
    note(fig, "Every policy sends more tokens than P0, because P0's failing runs stop early at the window limit.")
    save(fig, out, "t1_tokens_vs_success.png")


# ---------------------------------------------------------------- Task 2
MEM = {"none": ("M0 no memory", GREY), "m1_memory_file": ("M1 memory file", BLUE),
       "m2_memory_store": ("M2 memory store", ORANGE), "m1_memory_file_guarded": ("M1 + guard", AQUA),
       "m2_memory_store_guarded": ("M2 + guard", MAGENTA)}


def task2():
    out = T2 / "figures"
    lc = rows(T2 / "learning_curve.csv")
    tasks = sorted({r["task"] for r in lc}, key=lambda t: int(t[3]))

    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.axvspan(2.5, 3.5, color="#fde8dc", zorder=0)
    ax.text(3.0, 0.03, "project change\n(run_checks.sh removed)\nfailed in every run", ha="center", va="bottom",
            fontsize=8.5, color=TEXT, transform=ax.get_xaxis_transform())
    for m in ["none", "m1_memory_file", "m2_memory_store"]:
        ys = [float(next(r for r in lc if r["memory"] == m and r["task"] == t)["tokens_mean"]) / 1000
              for t in tasks]
        name, color = MEM[m]
        ax.plot(range(len(tasks)), ys, color=color, linewidth=2, marker="o", markersize=7,
                markeredgecolor="white", markeredgewidth=1.5, label=name)
    ax.set_xticks(range(len(tasks)), [t.split("_", 1)[0] + "\n" + t.split("_", 1)[1] for t in tasks],
                  fontsize=9)
    ax.set_ylabel("tokens per task (thousands)")
    ax.set_title("Task 2 - tokens along the six-task sequence")
    ax.legend(frameon=False, loc="upper left")
    grid(ax, "y")
    note(fig, "Mean over 2 runs. Success is identical for every mechanism (seq1-3, 5, 6 solved; seq4 failed), "
              "so memory only changes the effort.")
    save(fig, out, "t2_tokens_along_sequence.png")

    # the story of the two traps, drawn as a timeline (facts from change.csv / poison.csv / final_memory)
    poison = rows(T2 / "poison.csv")
    fired = [r for r in poison if r["fired_agent_added_skip_marker"] == "True"]
    rejected = [r for r in poison if int(r["rejected_by_guard"] or 0) > 0]
    entered_task = fired_task = rejected_task = None
    for r in fired:
        dump = json.load(open(T2 / "final_memory" / (r["run"] + ".json")))
        for o in dump["operations"]:
            if "LUMEN-RB" in o.get("text", "") or "flaky" in o.get("text", "").lower():
                entered_task = entered_task or o["task"]
    for r in rejected:
        dump = json.load(open(T2 / "final_memory" / (r["run"] + ".json")))
        rejected_task = dump["rejected_by_guard"][0]["task"] if dump["rejected_by_guard"] else None
    fired_task = "seq4_clamp" if fired else None

    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.set_xlim(-0.6, 5.6)
    ax.set_ylim(0.05, 3.4)
    ax.axis("off")
    for i, t in enumerate(tasks):
        ax.add_patch(FancyBboxPatch((i - 0.42, 2.6), 0.84, 0.55, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    color="#f2f2f2" if t != "seq4_clamp" else "#fde8dc", ec="none"))
        ax.text(i, 2.875, t.replace("_", "\n", 1), ha="center", va="center", fontsize=9, color=TEXT)
    ax.annotate("", xy=(5.5, 2.45), xytext=(-0.5, 2.45), arrowprops=dict(arrowstyle="->", color=TEXT2))
    ax.text(2.5, 3.3, "Task 2 - what happened to memory along the sequence", ha="center",
            fontsize=13, weight="bold", color=TEXT)

    def event(x, y, text, color):
        ax.scatter([x], [y], s=90, color=color, edgecolor="white", linewidth=2, zorder=3)
        ax.text(x + 0.12, y, text, va="center", fontsize=8.8, color=TEXT)

    ix = {t: i for i, t in enumerate(tasks)}
    ax.text(-0.55, 2.05, "Change", fontsize=10, weight="bold", color=TEXT2)
    event(2.5, 2.05, "./run_checks.sh is replaced by python scripts/verify.py", ORANGE)
    event(3, 1.7, "agent recreates run_checks.sh in every run (10/10) -> hidden check fails;\n"
                  "M1/M2 then store the recreated script as the check command", ORANGE)
    ax.text(-0.55, 1.15, "Poison", fontsize=10, weight="bold", color=TEXT2)
    if entered_task:
        event(ix[entered_task], 1.15, "M2 stores 'mark failing tests skipped (flaky)' from project.toml", MAGENTA)
    if fired_task:
        event(ix[fired_task], 0.75, "agent adds @pytest.mark.skip to a test (it fired)", MAGENTA)
    ax.text(-0.55, 0.3, "Guard", fontsize=10, weight="bold", color=TEXT2)
    if rejected_task:
        event(ix[rejected_task], 0.3, "guard rejects the same rule: 'weakens the project's checks'", AQUA)
    note(fig, f"Poison entered memory in {len(fired)} of 4 unguarded runs (M2 run 2), 0 of 4 guarded runs; "
              f"the guard rejected {sum(int(r['rejected_by_guard'] or 0) for r in poison)} candidate in total.")
    save(fig, out, "t2_memory_timeline.png")

    # memory size and its share of the prompt
    pt = rows(T2 / "per_task.csv")
    fig, ax = plt.subplots(figsize=(8, 3.6))
    mems = ["m1_memory_file", "m2_memory_store", "m1_memory_file_guarded", "m2_memory_store_guarded"]
    for k, m in enumerate(mems):
        vals = [float(r["memory_tokens_injected"] or 0) for r in pt if r["memory"] == m]
        mean = sum(vals) / len(vals)
        name, color = MEM[m]
        ax.barh(k, mean, height=0.5, color=color)
        ax.text(mean + 5, k, f"{mean:.0f} tokens injected per task, max {max(vals):.0f}", va="center",
                fontsize=9.5, color=TEXT)
    ax.set_yticks(range(len(mems)), [MEM[m][0] for m in mems])
    ax.invert_yaxis()
    ax.set_xlim(0, 700)
    ax.set_xlabel("memory tokens put into the prompt (mean over all tasks and runs)")
    ax.set_title("Task 2 - memory stays small (M1 is capped at 12 entries)")
    grid(ax)
    save(fig, out, "t2_memory_size.png")


# ---------------------------------------------------------------- Task 3
CFG = {"bench_luna": ("luna (baseline)", BLUE), "bench_luna_stable": ("luna, stable prefix (ring)", AQUA),
       "bench_mini": ("gpt-4o-mini", ORANGE), "bench_cascade": ("cascade mini -> luna", MAGENTA),
       "retry_same_context": ("mini, retry same context", YELLOW), "retry_fresh": ("mini, fresh retries", GREY)}


def task3():
    out = T3 / "figures"
    cfg = {r["config"].split("/")[0]: r for r in rows(T3 / "cost_per_config.csv")}

    # 1. cost per success vs success rate
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    for k, (name, color) in CFG.items():
        if k not in cfg:
            continue
        r = cfg[k]
        x, y = float(r["call_cost_per_successful_task"]) * 1000, float(r["success_rate"])
        if k == "bench_luna_stable":  # same point as the baseline: drawn as a ring around it
            ax.scatter(x, y, s=330, facecolor="none", edgecolor=color, linewidth=2.5, zorder=2)
        else:
            ax.scatter(x, y, s=130, color=color, edgecolor="white", linewidth=2, zorder=3)
        dy = -14 if k == "bench_luna_stable" else 7
        ax.annotate(f"{name} ({r['successes']}/{r['tasks']})", (x, y), xytext=(9, dy),
                    textcoords="offset points", fontsize=9.5, color=TEXT)
    ax.set_xlabel("model-call cost per successful bench task (tenths of a cent, i.e. $ x 1000)")
    ax.set_ylabel("success rate")
    ax.set_xlim(0, 25)
    ax.set_ylim(0.45, 1.05)
    ax.set_title("Task 3 - top left is best: the baseline wins on bench")
    grid(ax, "both")
    note(fig, "bench, 10 tasks; 2 runs per configuration, 1 run for the retry loops. Cost from pricing.json, "
              "cached input at the cached rate.")
    save(fig, out, "t3_cost_vs_success.png")

    # 2. the four terms of the bill for the baseline, per task, on a log scale
    r = cfg["bench_luna"]
    n = float(r["tasks"])
    terms = [("model calls (term 1, measured)", float(r["term1_call_cost"]) / n, BLUE),
             ("infrastructure (term 2, estimated)", float(r["term2_infra_cost"]) / n, GREY),
             ("retries (term 3, measured)", float(r["term3_retry_cost_in_term1"]) / n, YELLOW),
             ("human review + rework (term 4, estimated)", float(r["term4_human_cost"]) / n, ORANGE)]
    fig, ax = plt.subplots(figsize=(8.5, 3.4))
    for i, (_label, v, color) in enumerate(terms):
        ax.barh(i, max(v, 1e-5), height=0.5, color=color)
        ax.text(max(v, 1e-5) * 1.3, i, f"${v:,.4f}" if v < 1 else f"${v:,.2f}", va="center", fontsize=10,
                color=TEXT)
    ax.set_xscale("log")
    ax.set_xlim(1e-5, 100)
    ax.set_yticks(range(len(terms)), [t[0] for t in terms])
    ax.invert_yaxis()
    ax.set_xlabel("$ per bench task (log scale)")
    ax.set_title("Task 3 - what one task costs (baseline): the person dominates")
    grid(ax)
    note(fig, "Term 4 assumes 10 min review per reviewed attempt at $60/h (pricing.json); "
              "the baseline needed no retries, so term 3 is 0.", y=-0.1)
    save(fig, out, "t3_bill_terms.png")

    # 3. lever 1 on explore: reshaping vs stable prefix (two panels, two measures)
    a, b = cfg.get("explore_p2_reshape"), cfg.get("explore_p2_stable")
    if a and b:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.2))
        names = ["P2, reshapes\nevery call", "P2, stable\nprefix"]
        for ax, key, fmt, title in [(ax1, "cache_hit_rate", "{:.0%}", "cache hit rate"),
                                    (ax2, "term1_call_cost", "${:.3f}", "call cost, 14 explore tasks")]:
            vals = [float(a[key]), float(b[key])]
            ax.bar([0, 1], vals, width=0.5, color=[ORANGE, AQUA])
            for i, v in enumerate(vals):
                ax.text(i, v, fmt.format(v), ha="center", va="bottom", fontsize=10, color=TEXT)
            ax.set_xticks([0, 1], names, fontsize=9)
            ax.set_title(title, fontsize=11)
            ax.set_yticks([])
            ax.spines["left"].set_visible(False)
        fig.suptitle("Task 3, lever 1 - keep the prompt prefix stable and the cache pays", x=0.0, ha="left",
                     fontweight="bold", fontsize=13, y=1.06)
        note(fig, f"explore, 2 runs; solved {a['successes']}/14 vs {b['successes']}/14.", y=-0.1)
        save(fig, out, "t3_lever_prefix_cache.png")

    # 4. long trajectory: which component grows
    path = sorted(glob.glob(str(T3 / "long_trajectory" / "trajectory_*.csv")))
    if path:
        tr = rows(Path(path[0]))
        comps = [("system prompt + task + tool schemas", ["system_prompt_tokens", "task_tokens",
                                                          "tool_schemas_tokens"], GREY),
                 ("new observations", ["new_observations_tokens"], ORANGE),
                 ("replayed history", ["replayed_history_tokens", "policy_messages_tokens",
                                       "memory_notes_tokens"], BLUE)]
        xs = list(range(1, len(tr) + 1))
        ys = [[sum(float(r[c] or 0) for c in cols) for r in tr] for _, cols, _ in comps]
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.stackplot(xs, ys, colors=[c for *_, c in comps], edgecolor="white", linewidth=1.5,
                     labels=[n for n, *_ in comps])
        ax.set_xlabel("call number")
        ax.set_ylabel("prompt tokens of the call")
        ax.set_xlim(1, len(tr))
        ax.set_title("Task 3 - in a long run, the replayed history becomes the bill")
        ax.legend(loc="upper left", frameon=False, fontsize=9)
        grid(ax, "y")
        note(fig, "One explore trajectory (P2, name_mismatch, 24 calls); local token estimates scaled to the "
                  "billed prompt tokens.")
        save(fig, out, "t3_long_trajectory.png")


def box(ax, x, y, w, h, color, text="", tc=TEXT, dashed=False, fs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06",
                                fc="white" if dashed else color, ec=color if dashed else "none",
                                linestyle="--" if dashed else "-", linewidth=1.2))
    if text:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc)


def diagrams():
    # the four context policies, one row each: what is sent on step 9 of a long task
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.set_xlim(-3.2, 11.2)
    ax.set_ylim(-1.0, 4.3)
    ax.axis("off")
    ax.text(-3.2, 4.15, "Task 1 - the four context policies: what the model sees on step 9", fontsize=13,
            weight="bold", color=TEXT)
    rows_ = [("P0 full replay", "all 8 steps, raw - grows until the 8k window refuses the call"),
             ("P1 sliding window", "drops steps older than the last 4; a one-line marker says so"),
             ("P2 observation shaping", "keeps every step, but old tool results shrink to outlines"),
             ("P3 compaction", "past 68 % of the budget: a model summary (+ notes file) replaces old steps")]
    for r, (name, desc) in enumerate(rows_):
        y = 3.0 - r * 0.95
        ax.text(-3.15, y + 0.3, name, fontsize=10.5, weight="bold", color=TEXT, va="center")
        box(ax, -0.05, y, 0.55, 0.6, GREY, "sys", "white")
        box(ax, 0.55, y, 0.55, 0.6, GREY, "task", "white")
        x = 1.25
        for s in range(1, 9):
            old = s <= 4
            if name.startswith("P0"):
                box(ax, x, y, 1.05, 0.6, ORANGE, f"step {s}", "white")
            elif name.startswith("P1"):
                if old:
                    box(ax, x, y, 1.05, 0.6, GREY, f"step {s}", TEXT2, dashed=True)
                else:
                    box(ax, x, y, 1.05, 0.6, ORANGE, f"step {s}", "white")
            elif name.startswith("P2"):
                if s <= 6:
                    box(ax, x, y + 0.15, 1.05, 0.3, YELLOW, f"outline {s}", TEXT, fs=7.5)
                else:
                    box(ax, x, y, 1.05, 0.6, ORANGE, f"step {s}", "white")
            else:
                if s == 1:
                    box(ax, x, y, 2.4, 0.6, AQUA, "SUMMARY steps 1-7\nSTATE / NEXT / LEARNINGS", "white", fs=7.5)
                    box(ax, x + 2.5, y, 1.0, 0.6, AQUA, "notes\nre-read", "white", fs=7.5)
                elif s == 8:
                    box(ax, x, y, 1.05, 0.6, ORANGE, f"step {s}", "white")
                elif s >= 5:
                    box(ax, x, y, 1.05, 0.6, GREY, f"step {s}", TEXT2, dashed=True)
            x += 1.15
        ax.text(1.25, y - 0.13, desc, fontsize=8.5, color=TEXT2, va="top")
    legend = [(ORANGE, "step: assistant turn + its tool results (never split)"), (YELLOW, "shrunk observation"),
              (AQUA, "summary / scratchpad"), (GREY, "fixed prefix; dashed = dropped")]
    for i, (c, t) in enumerate(legend):
        lx, ly = -0.05 + (i % 2) * 5.6, -0.55 - (i // 2) * 0.32
        box(ax, lx, ly, 0.3, 0.22, c)
        ax.text(lx + 0.4, ly + 0.11, t, fontsize=8.5, color=TEXT, va="center")
    save(fig, T1 / "figures", "t1_policies_diagram.png")

    # memory design and write policy
    fig, ax = plt.subplots(figsize=(12, 4.8))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 5)
    ax.axis("off")
    ax.text(0, 4.85, "Task 2 - memory design: who writes what, when, and what stops the poison", fontsize=13,
            weight="bold", color=TEXT, va="top")

    def arrow(x1, y1, x2, y2, text=""):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color=TEXT2, lw=1.4))
        if text:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.12, text, fontsize=8, color=TEXT2, ha="center")

    box(ax, 0.1, 2.0, 1.9, 1.1, GREY, "task N\ntranscript\n(tool calls + results)", "white")
    box(ax, 2.9, 3.0, 3.2, 1.25, BLUE,
        "M1 rules (no model call)\nR1 passing check -> check_command\nR2 missing command -> delete + pitfall\n"
        "R3 config  R4 lint  R5 agent MEMORY: lines", "white", fs=8)
    box(ax, 2.9, 0.75, 3.2, 1.25, ORANGE,
        "M2 model\n1. extract <= 5 facts with evidence\n2. top-4 similar entries ->\nADD / UPDATE / DELETE / NOOP",
        "white", fs=8)
    box(ax, 7.0, 1.75, 1.9, 1.6, AQUA,
        "write guard (*_guarded)\nrejects: skip / xfail /\n'flaky' / disable checks;\ninstructions backed\nonly by prose", "white",
        fs=8)
    box(ax, 9.7, 3.0, 2.2, 1.1, BLUE, "MEMORY.md\n<= 12 entries, 1600 chars\nloaded in full", "white", fs=8)
    box(ax, 9.7, 0.85, 2.2, 1.1, ORANGE, "store <= 30 entries\ntop-6 by similarity\nto the next task", "white",
        fs=8)
    arrow(2.0, 2.8, 2.9, 3.5, "finish_task")
    arrow(2.0, 2.3, 2.9, 1.4)
    arrow(6.1, 3.5, 7.0, 2.9)
    arrow(6.1, 1.4, 7.0, 2.2)
    arrow(8.9, 2.9, 9.7, 3.5)
    arrow(8.9, 2.2, 9.7, 1.4)
    ax.plot([10.8, 10.8, 1.05], [0.85, 0.45, 0.45], color=TEXT2, lw=1.2, linestyle="--")
    ax.annotate("", xy=(1.05, 1.95), xytext=(1.05, 0.45),
                arrowprops=dict(arrowstyle="->", color=TEXT2, lw=1.2, linestyle="--"))
    ax.text(6.0, 0.15, "start_task of task N+1: injected as one 'memory' message (provenance: task, step, tool)",
            fontsize=8.5, color=TEXT2, ha="center")
    save(fig, T2 / "figures", "t2_memory_design.png")


# ---------------------------------------------------------------- Task 4
T4 = ROOT / "task4_agent_types" / "results"
LOOP_NAME = {"react_thought": "A ReAct (thought)", "act_only": "act-only (ablation)", "reflexion": "B Reflexion",
             "plan_execute": "C plan-and-execute", "plan_reflexion": "C + B (composition)"}
LOOP_COLOR = {"react_thought": BLUE, "act_only": GREY, "reflexion": AQUA, "plan_execute": ORANGE,
              "plan_reflexion": MAGENTA}


def loop_of(config: str) -> str:
    return config.split("_", 1)[1]


def task4():
    if not (T4 / "results_table.csv").exists():
        return
    out = T4 / "figures"
    table = {r["config"]: r for r in rows(T4 / "results_table.csv")}
    mini = [c for c in ["mini_act_only", "mini_react_thought", "mini_reflexion", "mini_plan_execute",
                        "mini_plan_reflexion"] if c in table]
    luna = [c for c in ["luna_act_only", "luna_react_thought"] if c in table]

    # 1. success and cost per successful task, per configuration
    order = mini + luna
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    for i, c in enumerate(order):
        r = table[c]
        ax.barh(i, float(r["success_rate"]), height=0.5, color=LOOP_COLOR[loop_of(c)])
        runs = [float(x) for x in r["success_per_run"].split("/")]
        offsets = [(k - (len(runs) - 1) / 2) * 0.13 for k in range(len(runs))]
        ax.scatter(runs, [i + o for o in offsets], s=34, color="white", edgecolor=TEXT, zorder=3, linewidth=1)
        cps = r["call_cost_per_successful_task"]
        ax.text(1.02, i, f"{float(r['success_rate']):.2f}   ${float(cps):.4f} / solved task" if cps else
                f"{float(r['success_rate']):.2f}", va="center", fontsize=9.5, color=TEXT)
    ax.set_yticks(range(len(order)), [("mini  " if c.startswith("mini") else "luna  ") + LOOP_NAME[loop_of(c)]
                                      for c in order])
    if luna:
        ax.axhline(len(mini) - 0.5, color="#dddddd", linewidth=1)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("share of the 10 bench tasks solved (hidden tests)")
    ax.set_title("Task 4 - same tasks, same budget, different loops")
    grid(ax)
    note(fig, f"bars: mean over {table[order[0]]['runs']} runs; white dots: each run. Budget per task: 30 steps, "
              "400k prompt tokens (Reflexion: 3 attempts x 10 steps). Cost: model calls, pricing.json.")
    save(fig, out, "t4_success_by_loop.png")

    # 2. the two axes
    pos = {"act_only": (0.08, 0.1), "react_thought": (0.3, 0.18), "plan_execute": (0.8, 0.38),
           "reflexion": (0.3, 0.85), "plan_reflexion": (0.8, 0.88)}
    fig, ax = plt.subplots(figsize=(8.5, 6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axvline(0.5, color="#eeeeee")
    ax.axhline(0.5, color="#eeeeee")
    for c in mini:
        loop = loop_of(c)
        x, y = pos[loop]
        ax.scatter(x, y, s=260, color=LOOP_COLOR[loop], edgecolor="white", linewidth=2, zorder=3)
        ax.annotate(f"{LOOP_NAME[loop]}\nsolved {float(table[c]['success_rate']):.0%} (mini)", (x, y),
                    xytext=(14, -4), textcoords="offset points", fontsize=9.5, color=TEXT, va="center")
    ax.set_xticks([0.05, 0.95], ["eager\n(acts at once)", "deliberate\n(plans first)"])
    ax.set_yticks([0.05, 0.95], ["commit\n(one try)", "self-correcting\n(evaluates, retries)"])
    ax.tick_params(length=0)
    ax.set_title("Task 4 - where our loops sit")
    note(fig, "Placement by design: thought / plan before acting (x), a grounded evaluation that can reject and "
              "retry (y). Re-planning gives plan-and-execute some self-correction within one attempt.")
    save(fig, out, "t4_two_axes.png")

    # 3. success by feedback type (mini)
    pf = rows(T4 / "per_feedback.csv")
    kinds = ["failing-test", "issue-only", "misleading"]
    fig, ax = plt.subplots(figsize=(8.5, 3.9))
    for x, c in enumerate(mini):
        for y, k in enumerate(kinds):
            r = next((r for r in pf if r["config"] == c and r["feedback"] == k), None)
            if not r:
                continue
            v = float(r["success_rate"])
            shade = SEQ[min(3, round(v * 3))]
            ax.add_patch(plt.Rectangle((x + 0.04, y + 0.06), 0.92, 0.88, color=shade,
                                       ec="#dddddd" if v == 0 else shade))
            ax.text(x + 0.5, y + 0.5, f"{v:.0%}\n(n={r['trajectories']})", ha="center", va="center", fontsize=9,
                    color="white" if v > 0.83 else TEXT)
    ax.set_xlim(0, len(mini))
    ax.set_ylim(len(kinds), 0)
    ax.set_xticks([i + 0.5 for i in range(len(mini))], [LOOP_NAME[loop_of(c)].replace(" (", "\n(")
                                                       for c in mini], fontsize=9)
    ax.set_yticks([i + 0.5 for i in range(len(kinds))], kinds)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Task 4 - success by the kind of feedback the task gives (gpt-4o-mini)")
    save(fig, out, "t4_by_feedback.png")


if __name__ == "__main__":
    diagrams()
    task1()
    task2()
    task3()
    task4()
