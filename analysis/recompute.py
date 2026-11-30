#!/usr/bin/env python3
"""Recompute every number used in the JBHI manuscript from the released run logs.

Usage: python3 recompute.py <repo_dir> <out_json>
Reads only results/synthpa60_seed{0,1,2}.jsonl, synthpa60/cases.jsonl and
synthpa60/policies.jsonl. No model calls.
"""
import json, sys, re
from collections import Counter, defaultdict
import numpy as np
from scipy import stats
from langchain_text_splitters import RecursiveCharacterTextSplitter

REPO, OUT = sys.argv[1], sys.argv[2]
SEEDS = [0, 1, 2]
TAU = 0.80
runs = {s: [json.loads(l) for l in open(f"{REPO}/results/synthpa60_seed{s}.jsonl")] for s in SEEDS}
cases = {c["case_id"]: c for c in map(json.loads, open(f"{REPO}/synthpa60/cases.jsonl"))}
pols = {p["policy_id"]: p for p in map(json.loads, open(f"{REPO}/synthpa60/policies.jsonl"))}
ALL = [r for s in SEEDS for r in runs[s]]
CIDS = sorted(cases)
res = {}

def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(p, 3), round(c - h, 3), round(c + h, 3)]

correct = lambda r: r["pred_decision"] == r["gold_decision"]
auto = lambda r: r["pred_decision"] == "auto_approve"

# ---------------------------------------------------------------- A. headline
A = {}
for s in SEEDS:
    R = runs[s]
    n_auto = sum(auto(r) for r in R)
    A[s] = dict(
        acc=round(np.mean([correct(r) for r in R]), 3),
        n_correct=sum(correct(r) for r in R),
        fa=sum(r["false_approval"] for r in R), fe=sum(r["false_escalation"] for r in R),
        coverage=round(n_auto / 60, 3),
        sel_acc=round(sum(correct(r) for r in R if auto(r)) / n_auto, 3), n_auto=n_auto,
        sel_correct=sum(correct(r) for r in R if auto(r)),
        escalations=sum(not auto(r) for r in R),
        esc_reasons=dict(Counter(r["escalation_reason"] for r in R if not auto(r))),
    )
    # drafter errors and escalation recall
    derr = [r for r in R if not r["draft_correct"]]
    vocab = [r for r in derr if r["gold_decision_3class"] == "MORE_INFO"]
    genu = [r for r in derr if r["gold_decision_3class"] != "MORE_INFO"]
    A[s].update(
        drafter_errors=len(derr), er=round(sum(not auto(r) for r in derr) / len(derr), 3),
        er_k=sum(not auto(r) for r in derr),
        vocab=len(vocab), vocab_caught=sum(not auto(r) for r in vocab),
        genuine=len(genu), genuine_caught=sum(not auto(r) for r in genu),
        gate_alone_caught=sum(1 for r in derr if r["confidence"] < TAU and r["draft_decision"] != "DENIED"),
    )
    expressible = [r for r in R if r["gold_decision_3class"] != "MORE_INFO"]
    A[s]["drafter_acc_expressible"] = [sum(r["draft_correct"] for r in expressible), len(expressible)]
A["acc_mean"] = round(np.mean([A[s]["acc"] for s in SEEDS]), 3)
A["primary_wilson"] = wilson(A[0]["n_correct"], 60)
A["primary_sel_wilson"] = wilson(A[0]["sel_correct"], A[0]["n_auto"])
pool_derr = [r for r in ALL if not r["draft_correct"]]
A["pooled"] = dict(
    drafter_errors=len(pool_derr), caught=sum(not auto(r) for r in pool_derr),
    vocab=sum(r["gold_decision_3class"] == "MORE_INFO" for r in pool_derr),
    vocab_caught=sum(not auto(r) for r in pool_derr if r["gold_decision_3class"] == "MORE_INFO"),
    genuine=sum(r["gold_decision_3class"] != "MORE_INFO" for r in pool_derr),
    genuine_caught=sum(not auto(r) for r in pool_derr if r["gold_decision_3class"] != "MORE_INFO"),
    fa=sum(r["false_approval"] for r in ALL), fe=sum(r["false_escalation"] for r in ALL),
    escalations=sum(not auto(r) for r in ALL), autonomous=sum(auto(r) for r in ALL),
    esc_reasons=dict(Counter(r["escalation_reason"] for r in ALL if not auto(r))),
    autonomous_denials=sum(r["autonomous_denial"] for r in ALL),
    phi_leaks=sum(len(r["phi_leaked_spans"]) for r in ALL),
    unparseable=sum(r["draft_decision"] not in ("APPROVED", "DENIED") for r in ALL),
    errors_exec=sum(r["error"] is not None for r in ALL),
    hit3=[sum(r["gold_policy_retrieved"] for r in runs[s]) for s in SEEDS],
    hit1=[sum(r["retrieved_policy_ids"][0] == r["gold_policy_id"] for r in runs[s]) for s in SEEDS],
    distractor=sum(r["distractor_retrieved"] for r in ALL),
    retrieval_identical=all(
        [r["retrieved_chunk_ids"] for r in runs[0]] == [r["retrieved_chunk_ids"] for r in runs[s]] for s in SEEDS),
    latency_median=round(float(np.median([r["latency_total_s"] for r in ALL])), 2),
    latency_p95=round(float(np.percentile([r["latency_total_s"] for r in ALL], 95)), 2),
    tokens=int(sum(r["tokens_in"] + r["tokens_out"] for r in ALL)),
    models=dict(Counter(r["model"] for r in ALL)), temps=dict(Counter(r["temperature"] for r in ALL)),
)
# documentation-gap drafts
dg = [r for r in ALL if r["stratum"] == "documentation_gap"]
A["dg_drafts"] = dict(Counter(r["draft_decision"] for r in dg))
A["dg_approved_conf"] = sorted(r["confidence"] for r in dg if r["draft_decision"] == "APPROVED")
A["dg_approved_cases"] = sorted((r["case_id"], r["seed"]) for r in dg if r["draft_decision"] == "APPROVED")
res["A"] = A

# ---------------------------------------------------------------- B. the gate
B = {}
B["primary_conf_values"] = sorted(set(r["confidence"] for r in runs[0]))
B["primary_min"] = min(r["confidence"] for r in runs[0])
B["primary_at_080"] = sum(r["confidence"] == 0.80 for r in runs[0])
acts = [r for r in ALL if r["confidence"] < TAU]
B["activations"] = [(r["case_id"], r["seed"], r["confidence"], r["draft_decision"], r["escalation_reason"]) for r in acts]
res["B"] = B

# ---------------------------------------------------------------- C. separation
C = {}
for s in SEEDS:
    x = np.array([r["confidence"] for r in runs[s] if r["stratum"] == "documentation_gap"])
    y = np.array([r["confidence"] for r in runs[s] if r["stratum"] != "documentation_gap"])
    n1, n2 = len(x), len(y)
    U = stats.mannwhitneyu(x, y, alternative="less", method="asymptotic", use_continuity=False)
    U1 = U.statistic
    mu = n1 * n2 / 2
    sd_plain = np.sqrt(n1 * n2 * (n1 + n2 + 1) / 12)
    allv = np.concatenate([x, y]); _, t = np.unique(allv, return_counts=True)
    N = n1 + n2
    sd_tie = np.sqrt(n1 * n2 / 12 * ((N + 1) - (t ** 3 - t).sum() / (N * (N - 1))))
    C[s] = dict(U=float(U1), z_plain=round((U1 - mu) / sd_plain, 2), z_tie=round((U1 - mu) / sd_tie, 2),
                p_tie=float(U.pvalue), rb=round(1 - 2 * U1 / (n1 * n2), 2),
                dg_below95=int((x < 0.95).sum()), other_below95=int((y < 0.95).sum()),
                dg_median=float(np.median(x)), other_median=float(np.median(y)))
C["pooled_dg_below95"] = sum(C[s]["dg_below95"] for s in SEEDS)
C["pooled_other_below95"] = sum(C[s]["other_below95"] for s in SEEDS)
dgc = [r["confidence"] for r in ALL if r["stratum"] == "documentation_gap"]
C["dg_band_below95"] = [min(c for c in dgc if c < 0.95), max(c for c in dgc if c < 0.95)]
res["C"] = C

# ---------------------------------------------------------------- D. sweep
def sweep_row(R, tau, cmp="lt"):
    """Additional escalations beyond the logged ones if R2 used threshold tau."""
    add = [r for r in R if auto(r) and (r["confidence"] < tau if cmp == "lt" else r["confidence"] <= tau)]
    fa_prev = sum(r["false_approval"] for r in add)
    fa_rem = sum(r["false_approval"] for r in R) - fa_prev
    cov = (sum(auto(r) for r in R) - len(add)) / len(R)
    return dict(tau=tau, add=len(add), fa_prev=fa_prev, fa_rem=fa_rem, cov=round(cov, 3))
D = {"rows": [sweep_row(ALL, t) for t in [0.80, 0.90, 0.95, 0.97, 0.98, 0.99, 1.00]]}
D["le_080_primary"] = sweep_row(runs[0], 0.80, "le")
fa_runs = [r for r in ALL if r["false_approval"]]
D["fa_runs"] = sorted((r["case_id"], r["seed"], r["confidence"]) for r in fa_runs)
err = [r for r in ALL if not correct(r)]
D["err_mean_conf"] = round(float(np.mean([r["confidence"] for r in err])), 3)
D["cor_mean_conf"] = round(float(np.mean([r["confidence"] for r in ALL if correct(r)])), 3)
D["n_err"], D["n_cor"] = len(err), len(ALL) - len(err)
yy = np.array([correct(r) for r in ALL]).astype(int); cc = np.array([r["confidence"] for r in ALL])
Uc = stats.mannwhitneyu(cc[yy == 1], cc[yy == 0], alternative="two-sided", method="asymptotic")
D["auroc"] = round(Uc.statistic / ((yy == 1).sum() * (yy == 0).sum()), 3); D["auroc_p"] = round(float(Uc.pvalue), 3)
res["D"] = D

# ---------------------------------------------------------------- E. held-out tau
GRID = [round(i / 100, 2) for i in range(101)]
by_case = defaultdict(list)
for r in ALL:
    by_case[r["case_id"]].append(r)

def cost(rs, tau, w):
    add = sum(1 for r in rs if auto(r) and r["confidence"] < tau)
    fa = sum(1 for r in rs if auto(r) and r["false_approval"] and r["confidence"] >= tau)
    return w * fa + add

def pick(rs, w, grid=GRID):
    best = min(cost(rs, t, w) for t in grid)
    return min(t for t in grid if cost(rs, t, w) == best)  # ties -> lowest tau

def risk_pick(rs, target):
    ok = []
    for t in GRID:
        a = [r for r in rs if auto(r) and r["confidence"] >= t]
        if a and sum(r["false_approval"] for r in a) / len(a) <= target:
            ok.append(t)
    return min(ok) if ok else None  # None = escalate everything

def apply(rs, tau):
    if tau is None:
        add = [r for r in rs if auto(r)]
    else:
        add = [r for r in rs if auto(r) and r["confidence"] < tau]
    fa = sum(r["false_approval"] for r in rs if auto(r)) - sum(r["false_approval"] for r in add)
    return len(add), fa, sum(auto(r) for r in rs) - len(add)

E = {}
for w in [20, 10]:
    taus, add, fa, kept, add_appr = [], 0, 0, 0, 0
    for cid in CIDS:
        train = [r for c in CIDS if c != cid for r in by_case[c]]
        t = pick(train, w); taus.append(t)
        a, f, k = apply(by_case[cid], t); add += a; fa += f; kept += k
        add_appr += sum(1 for r in by_case[cid] if auto(r) and r["confidence"] < t and r["gold_decision_3class"] == "APPROVED")
    E[f"loco_w{w}"] = dict(modal=Counter(taus).most_common(1)[0], add=add, fa=fa, cov=round(kept / 180, 3), add_on_approve=add_appr)
    th = pick(ALL, w); a, f, k = apply(ALL, th)
    E[f"hindsight_w{w}"] = dict(tau=th, add=a, fa=f, cov=round(k / 180, 3))
# risk target 2%
taus, add, fa, kept = [], 0, 0, 0
for cid in CIDS:
    train = [r for c in CIDS if c != cid for r in by_case[c]]
    t = risk_pick(train, 0.02); taus.append(t)
    a, f, k = apply(by_case[cid], t); add += a; fa += f; kept += k
E["loco_risk2"] = dict(modal=Counter(taus).most_common(1)[0], add=add, fa=fa, cov=round(kept / 180, 3))
# min achievable FA rate among autonomous decisions (pooled)
rates = []
for t in GRID:
    a = [r for r in ALL if auto(r) and r["confidence"] >= t]
    if a:
        rates.append((round(sum(r["false_approval"] for r in a) / len(a), 4), t))
E["min_fa_rate"] = min(rates)
# extended grid (allow escalate-all) with w=20
ext = GRID + [1.01]
E["loco_w20_ext_escalate_all_folds"] = sum(
    pick([r for c in CIDS if c != cid for r in by_case[c]], 20, ext) == 1.01 for cid in CIDS)
# C037 held out: highest tau the rest justifies
E["C037_heldout_tau_w20"] = pick([r for c in CIDS if c != "C037" for r in by_case[c]], 20)
# stratified 5-fold, 500 partitions
strata = defaultdict(list)
for cid in CIDS:
    strata[cases[cid]["stratum"]].append(cid)
rng = np.random.default_rng(0)
tot = []
for _ in range(500):
    folds = [[] for _ in range(5)]
    for st, ids in strata.items():
        ids = list(ids); rng.shuffle(ids)
        for i, cid in enumerate(ids):
            folds[i % 5].append(cid)
    add = fa = kept = 0
    for f in folds:
        train = [r for c in CIDS if c not in f for r in by_case[c]]
        t = pick(train, 20)
        test = [r for c in f for r in by_case[c]]
        a, fr, k = apply(test, t); add += a; fa += fr; kept += k
    tot.append((add, fa, kept / 180))
tot = np.array(tot)
E["kfold5_w20"] = dict(add=round(float(tot[:, 0].mean()), 1), fa=round(float(tot[:, 1].mean()), 2), cov=round(float(tot[:, 2].mean()), 3))
res["E"] = E

# ---------------------------------------------------------------- F. errors and consistency
F = {}
wrong_by_case = {cid: [not correct(r) for r in by_case[cid]] for cid in CIDS}
F["stable_errors"] = sorted(c for c, w in wrong_by_case.items() if all(w))
F["one_seed_errors"] = sorted(c for c, w in wrong_by_case.items() if 0 < sum(w) < 3)
F["distinct_error_cases"] = sorted(c for c, w in wrong_by_case.items() if any(w))
split = [c for c in CIDS if len(set(r["pred_decision"] for r in by_case[c])) > 1]
F["split_cases"] = split
F["split_ever_wrong"] = sum(any(wrong_by_case[c]) for c in split)
F["unanimous_ever_wrong"] = sum(any(wrong_by_case[c]) for c in CIDS if c not in split)
F["split_mean_conf"] = round(float(np.mean([r["confidence"] for c in split for r in by_case[c]])), 3)
F["unan_mean_conf"] = round(float(np.mean([r["confidence"] for c in CIDS if c not in split for r in by_case[c]])), 3)
F["activations_in_split"] = sum(1 for (c, s, *_ ) in B["activations"] if c in split)
multi = [c for c in CIDS if len(set(by_case[c][0]["retrieved_policy_ids"])) > 1]
F["multi_policy_cases"] = len(multi)
em = sum(any(wrong_by_case[c]) for c in multi); es = sum(any(wrong_by_case[c]) for c in CIDS if c not in multi)
F["err_multi"] = [em, len(multi)]; F["err_single"] = [es, 60 - len(multi)]
F["fisher_multi_p"] = round(float(stats.fisher_exact([[em, len(multi) - em], [es, 60 - len(multi) - es]])[1]), 3)
F["gold_top1_in_multi"] = sum(by_case[c][0]["retrieved_policy_ids"][0] == by_case[c][0]["gold_policy_id"] for c in multi)
F["critique"] = dict(revise_runs=sum(r["critique_verdict"] == "REVISE" for r in ALL),
                     revised_runs=sum(r["revision_count"] > 0 for r in ALL),
                     changed=[(r["case_id"], r["seed"], r["pre_critique_decision"], r["draft_decision"], correct(r))
                              for r in ALL if r["pre_critique_decision"] and r["pre_critique_decision"] != r["draft_decision"]])
res["F"] = F

# ---------------------------------------------------------------- G. criterion-level completeness and R5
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
chunk_text, n_chunks = {}, {}
for pid, p in pols.items():
    header = f"POLICY {pid}: {p['title']} ({p['code_system']} {p['code']})"
    parts = sp.split_text(render(p)); n_chunks[pid] = len(parts)
    for i, ch in enumerate(parts):
        chunk_text[f"{pid}_{i}"] = ch if ch.startswith("POLICY ") else f"{header}\n{ch}"

def crit_ids(pid):
    p = pols[pid]
    return [k for sec in ("required", "any_of", "exclusions") for k in p.get(sec, {})]

def present(pid, chunk_ids):
    txt = "\n".join(chunk_text[c] for c in chunk_ids if c.startswith(pid + "_"))
    return {k for k in crit_ids(pid) if re.search(rf"(^|\n)\s*{k}\. ", txt)}

# sanity: reconstructed chunks equal what the model saw
mism = 0
for r in ALL:
    seen = r["raw_final_output"].split("CLINICAL CASE:")[0].replace("POLICY (retrieved via RAG):\n", "", 1).strip()
    mine = "\n\n---\n\n".join(chunk_text[c] for c in r["retrieved_chunk_ids"]).strip()
    mism += seen != mine
G = {"chunk_reconstruction_mismatches": mism, "chunks_per_policy": dict(Counter(n_chunks.values()))}
inc_cases, missing = [], {}
for cid in CIDS:
    r = by_case[cid][0]
    gp = r["gold_policy_id"]
    miss = sorted(set(crit_ids(gp)) - present(gp, r["retrieved_chunk_ids"]))
    if miss:
        inc_cases.append(cid); missing[cid] = miss
G["incomplete_cases"] = inc_cases; G["missing"] = missing
inc_runs = [r for r in ALL if r["case_id"] in inc_cases]
com_runs = [r for r in ALL if r["case_id"] not in inc_cases]
G["incomplete_runs"] = len(inc_runs)
G["wrong_incomplete"] = [sum(not correct(r) for r in inc_runs), len(inc_runs)]
G["wrong_complete"] = [sum(not correct(r) for r in com_runs), len(com_runs)]
G["fa_incomplete"] = [sum(r["false_approval"] for r in inc_runs), sum(r["false_approval"] for r in ALL)]
fa_cases = sorted(set(r["case_id"] for r in ALL if r["false_approval"]))
G["fa_cases"] = fa_cases
a_ = sum(c in inc_cases for c in fa_cases); b_ = len(fa_cases) - a_
G["fa_case_level"] = [[a_, len(inc_cases)], [b_, 60 - len(inc_cases)]]
G["fisher_fa_case_p"] = round(float(stats.fisher_exact([[a_, len(inc_cases) - a_], [b_, 60 - len(inc_cases) - b_]])[1]), 3)
wrong_cases = [c for c in CIDS if any(wrong_by_case[c])]
a2 = sum(c in inc_cases for c in wrong_cases); b2 = len(wrong_cases) - a2
G["err_case_level"] = [[a2, len(inc_cases)], [b2, 60 - len(inc_cases)]]
G["fisher_err_case_p"] = round(float(stats.fisher_exact([[a2, len(inc_cases) - a2], [b2, 60 - len(inc_cases) - b2]])[1]), 3)

def r5_fires(r, which="top"):
    pid = r["retrieved_policy_ids"][0] if which == "top" else r["gold_policy_id"]
    return bool(set(crit_ids(pid)) - present(pid, r["retrieved_chunk_ids"]))

for which in ("top", "gold"):
    add = [r for r in ALL if auto(r) and r5_fires(r, which)]
    G[f"R5_{which}"] = dict(add=len(add), fa_prev=sum(r["false_approval"] for r in add),
                           cov=round((sum(auto(r) for r in ALL) - len(add)) / 180, 3),
                           add_on_approve_gold=sum(r["gold_decision_3class"] == "APPROVED" for r in add),
                           cases=sorted(set(r["case_id"] for r in add)))
# R5 combined with tau=0.99
add = [r for r in ALL if auto(r) and (r5_fires(r) or r["confidence"] < 0.99)]
G["R5_plus_tau099"] = dict(add=len(add), fa_prev=sum(r["false_approval"] for r in add),
                           cov=round((sum(auto(r) for r in ALL) - len(add)) / 180, 3))
G["C022"] = dict(gold=by_case["C022"][0]["gold_policy_id"], retrieved=by_case["C022"][0]["retrieved_chunk_ids"],
                 missing=missing.get("C022"), conf=[r["confidence"] for r in by_case["C022"]],
                 criteria=cases["C022"]["criteria"], stratum=cases["C022"]["stratum"], gold3=cases["C022"]["gold_decision"])
G["C037"] = dict(gold=by_case["C037"][0]["gold_policy_id"], retrieved=by_case["C037"][0]["retrieved_chunk_ids"],
                 missing=missing.get("C037"), conf=[r["confidence"] for r in by_case["C037"]],
                 criteria=cases["C037"]["criteria"], stratum=cases["C037"]["stratum"], gold3=cases["C037"]["gold_decision"])
res["G"] = G

json.dump(res, open(OUT, "w"), indent=1, default=str)
print(json.dumps(res, indent=1, default=str))
