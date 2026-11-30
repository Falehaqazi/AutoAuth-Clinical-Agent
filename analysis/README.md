# Analysis

Recomputes every number and figure in the paper from the released run records.
No model calls, no API key.

```
pip install numpy scipy matplotlib langchain-text-splitters
python analysis/recompute.py . analysis/results.json
python analysis/figures.py . analysis/
```

`recompute.py` reads `results/synthpa60_seed{0,1,2}.jsonl`, `synthpa60/cases.jsonl`
and `synthpa60/policies.jsonl` and writes `results.json`. It covers task metrics,
escalation attribution by rule, the confidence separation tests, the threshold
sweep, held-out threshold selection (leave-one-case-out and stratified 5-fold),
sampled consistency, the criterion-level completeness analysis and the replay of
the completeness rule R5.

`figures.py` writes the two plots used in the paper.

The completeness analysis rebuilds the policy chunks with the same splitter
settings as `backend/policy_store.py` (300 characters, 50 overlap) and checks
which criterion lines appear in the chunks each case retrieved.
