#!/usr/bin/env python3
"""Figures for the JBHI manuscript. Usage: python3 figures.py <repo_dir> <out_dir>"""
import json, sys, re
from collections import Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from langchain_text_splitters import RecursiveCharacterTextSplitter

REPO, OUT = sys.argv[1], sys.argv[2]
ALL = [json.loads(l) for s in (0, 1, 2) for l in open(f"{REPO}/results/synthpa60_seed{s}.jsonl")]
pols = {p["policy_id"]: p for p in map(json.loads, open(f"{REPO}/synthpa60/policies.jsonl"))}

plt.rcParams.update({
    "pdf.fonttype": 42, "ps.fonttype": 42,
    "font.family": "serif", "font.serif": ["Liberation Serif"],
    "font.size": 7.5, "axes.labelsize": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6.5, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "mathtext.fontset": "stix",
})
BLUE, ORANGE, GRAY, INK, MUTED = "#257de0", "#f47230", "#9c9c9c", "#191919", "#666666"

# ------------------------------------------------------------- Fig. 2: confidence by stratum
order = ["clear_approve", "clear_deny", "borderline", "retrieval_distractor", "documentation_gap"]
names = {"clear_approve": "clear approve", "clear_deny": "clear deny", "borderline": "borderline",
         "retrieval_distractor": "retrieval distractor", "documentation_gap": "documentation gap"}
fig, ax = plt.subplots(figsize=(3.45, 1.95))
for i, st in enumerate(order):
    cnt = Counter(r["confidence"] for r in ALL if r["stratum"] == st)
    xs = sorted(cnt)
    col = BLUE if st == "documentation_gap" else GRAY
    ax.scatter(xs, [i] * len(xs), s=[6 + 4.2 * cnt[x] for x in xs], color=col, alpha=0.85,
               edgecolors="white", linewidths=0.6, zorder=3)
    fa = sorted(r["confidence"] for r in ALL if r["stratum"] == st and r["false_approval"])
    seen = Counter()
    for x in fa:
        ax.scatter([x + 0.0035 * seen[x]], [i + 0.34], marker="x", s=14, color=ORANGE, linewidths=1.1, zorder=4)
        seen[x] += 1
    ax.text(1.018, i, f"n={sum(cnt.values())}", va="center", ha="left", fontsize=6.3, color=MUTED)
ax.axvline(0.80, color=INK, lw=0.8, ls=(0, (4, 2)), zorder=1)
ax.axvline(0.95, color=INK, lw=0.8, ls=(0, (1, 1.5)), zorder=1)
ax.text(0.803, 4.62, r"gate $\tau$ = 0.80", fontsize=6.3, color=INK, va="bottom")
ax.text(0.947, 4.62, "boundary 0.95", fontsize=6.3, color=INK, va="bottom", ha="right")
ax.set_yticks(range(len(order)), [names[s] for s in order])
ax.set_ylim(-0.6, 5.05)
ax.set_xlim(0.735, 1.015)
ax.set_xticks([0.75, 0.80, 0.85, 0.90, 0.95, 1.00])
ax.set_xlabel("reported confidence (180 case-runs, three seeds)")
ax.tick_params(axis="y", length=0)
h1 = ax.scatter([], [], s=30, color=BLUE, edgecolors="white", label="documentation gap")
h2 = ax.scatter([], [], s=30, color=GRAY, edgecolors="white", label="other strata")
h3 = ax.scatter([], [], marker="x", s=14, color=ORANGE, linewidths=1.1, label="false approval")
ax.legend(handles=[h1, h2, h3], loc="lower left", bbox_to_anchor=(0.0, 1.06), ncol=3, frameon=False,
          handletextpad=0.3, columnspacing=1.0, borderaxespad=0)
fig.tight_layout(pad=0.3)
fig.savefig(f"{OUT}/fig_confidence.pdf")
fig.savefig(f"{OUT}/fig_confidence.png", dpi=300)
plt.close(fig)

# ------------------------------------------------------------- Fig. 3: reviews vs false approvals
def render(p):
    L = [f"POLICY {p['policy_id']}: {p['title']} ({p['code_system']} {p['code']})", "Prior authorization required."]
    if p.get("required"):
        L.append("ALL of the following are required:"); L += [f"  {k}. {v}" for k, v in p["required"].items()]
    if p.get("any_of"):
        L.append("AND AT LEAST ONE of the following:"); L += [f"  {k}. {v}" for k, v in p["any_of"].items()]
    if p.get("exclusions"):
        L.append("Deny or exclude if ANY of the following apply:"); L += [f"  {k}. {v}" for k, v in p["exclusions"].items()]
    return "\n".join(L)
sp = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=50)
ct = {}
for pid, p in pols.items():
    h = f"POLICY {pid}: {p['title']} ({p['code_system']} {p['code']})"
    for i, ch in enumerate(sp.split_text(render(p))):
        ct[f"{pid}_{i}"] = ch if ch.startswith("POLICY ") else f"{h}\n{ch}"
def r5(r):
    pid = r["retrieved_policy_ids"][0]
    txt = "\n".join(ct[c] for c in r["retrieved_chunk_ids"] if c.startswith(pid + "_"))
    ids = [k for sec in ("required", "any_of", "exclusions") for k in pols[pid].get(sec, {})]
    return any(not re.search(rf"(^|\n)\s*{k}\. ", txt) for k in ids)
auto = [r for r in ALL if r["pred_decision"] == "auto_approve"]
FA0 = sum(r["false_approval"] for r in auto)
def point(rule):
    add = [r for r in auto if rule(r)]
    return len(add), FA0 - sum(r["false_approval"] for r in add)
taus = [round(0.80 + i / 100, 2) for i in range(21)]
sweep = sorted(set(point(lambda r, t=t: r["confidence"] < t) for t in taus))
fig, ax = plt.subplots(figsize=(3.45, 2.05))
xs, ys = zip(*sweep)
ax.plot(xs, ys, color=GRAY, lw=0.8, ls=(0, (1.5, 1.5)), zorder=2)
ax.scatter(xs, ys, s=16, color=GRAY, edgecolors="white", linewidths=0.6, zorder=3)
lab = {0.80: (0, 8), 0.97: None, 0.99: None, 1.00: None}
for t, off in [(0.80, (3, 3)), (0.97, (3, 3)), (0.99, (3, 3)), (1.00, (-4, 4))]:
    x, y = point(lambda r, t=t: r["confidence"] < t)
    ax.annotate(rf"$\tau$={t:.2f}", (x, y), xytext=off, textcoords="offset points", fontsize=6.3,
                color=MUTED, ha="left" if off[0] >= 0 else "right")
x5, y5 = point(r5)
ax.scatter([x5], [y5], marker="D", s=30, color=BLUE, edgecolors="white", linewidths=0.6, zorder=4)
ax.annotate("R5, completeness rule", (x5, y5), xytext=(4, -9), textcoords="offset points", fontsize=6.5, color=INK)
xc, yc = point(lambda r: r5(r) or r["confidence"] < 0.99)
ax.scatter([xc], [yc], marker="D", s=22, facecolors="white", edgecolors=BLUE, linewidths=1.0, zorder=4)
ax.annotate(r"R5 + $\tau$=0.99", (xc, yc), xytext=(4, 3), textcoords="offset points", fontsize=6.3, color=INK)
ax.set_xlabel("additional human reviews (of 91 autonomous decisions)")
ax.set_ylabel("false approvals left")
ax.set_xlim(-2, 62); ax.set_ylim(-0.3, 8.9)
ax.set_yticks(range(0, 9, 2))
ax.grid(axis="y", color="#e6e6e6", lw=0.5, zorder=0)
h1 = ax.plot([], [], color=GRAY, lw=0.8, ls=(0, (1.5, 1.5)), marker="o", ms=3.5, mec="white", label=r"confidence threshold $\tau$")[0]
h2 = ax.scatter([], [], marker="D", s=24, color=BLUE, edgecolors="white", label="structural rule R5")
ax.legend(handles=[h1, h2], loc="upper right", frameon=False, handletextpad=0.4)
fig.tight_layout(pad=0.3)
fig.savefig(f"{OUT}/fig_tradeoff.pdf")
fig.savefig(f"{OUT}/fig_tradeoff.png", dpi=300)
plt.close(fig)
print("sweep", sweep, "R5", (x5, y5), "R5+0.99", (xc, yc))
