# AutoAuth

A confidence-gated agentic RAG system for clinical prior authorization, and the
benchmark used to show that its confidence gate does no work.

Prior authorization is a natural fit for selective prediction: decide the easy
cases, escalate the rest. The usual design keys the escalation gate to the
model's self-reported confidence. This repository contains such a system, the
benchmark built to test it, and the finding that the gate never changed an
outcome.

## The finding

Across three seeds and 180 case-runs, the confidence gate at a threshold of 0.80
activated twice, and in both instances a structural rule had already escalated
the case. It never caused an escalation that would not have happened without it.
Eighty-eight of eighty-nine escalations came from a single rule that does not
read the confidence value at all.

The reason is not that the signal is uninformative. Confidence separates cases
with missing documentation from every other stratum, replicating across all
three seeds at z between -3.92 and -4.59 (tie-corrected). But the boundary at
which it discriminates sits at 0.95, and the gate sat at 0.80, at the bottom
edge of the range in which the signal varies. The failure is threshold placement, not degeneracy.

Raising the threshold to 0.99 does buy safety: five of eight false approvals
prevented, at thirty-two additional reviews and a fall in autonomous coverage
from 0.506 to 0.328. Three false approvals survive a threshold of 0.99, and two
of them were emitted at confidence 1.0, so no threshold catches them.

Six of the eight false approvals came from cases where a criterion of the
governing policy never reached the model, even though the right policy was
always retrieved. A completeness check evaluated by code catches those six at
seventeen additional reviews (see `analysis/`).

## The system

Six nodes: `redact`, `retrieve`, `reason`, `tools`, `critique`, `finalize`.

Identifier redaction runs before retrieval and before any network call. Policies
are chunked at 300 characters with 50-character overlap, embedded with
all-MiniLM-L6-v2 into 384 dimensions, and indexed in a flat FAISS index. The
drafter runs a ReAct loop with CPT and ICD-10 lookup tools; a second model call
audits the draft and cannot rewrite it.

Four escalation rules apply in order. Two are structural, evaluated by code on
the parsed output:

- **R1** an adverse recommendation becomes `pending-review`. The automated
  action space contains no denial at all.
- **R3** an unparseable decision field escalates, never defaulting to approval.

Two are probabilistic, resting on the model's assessment of itself:

- **R2** confidence below the threshold escalates.
- **R4** a surviving critique objection escalates.

The distinction is the design claim: R1 and R3 hold under any model behaviour,
and survived a mid-study change of model, vendor generation, and parameter count
without modification. A threshold calibrated against the withdrawn model would
not have.

## SynthPA-60

Sixty cases over twelve synthetic payer policies, five strata, frozen under
published SHA-256 hashes.

Each case begins as a criteria vector assigning every criterion true, false, or
absent. A published function computes the gold label from that vector by a fixed
rule. Only then is a clinical note written to realise it. Generating in this
direction keeps the label a function of a declared intermediate representation
rather than an annotator's reading of an ambiguous note.

An audit script tests all 280 criterion assignments. It caught a real defect: a
case asserting a documented apnoea-hypopnoea index where no sleep study had been
performed. That vector was corrected and the label re-derived. Every record
carries its audit outcome.

**No clinician has reviewed any case.** Every record carries
`human_validation: not performed`. Until sampled clinician verification exists,
treat the labels as internally consistent rather than as validated ground truth.

## Measured behaviour

| | |
|---|---|
| Action accuracy | 0.917 mean across three seeds |
| Retrieval hit@3 | 1.000, bit-identical across seeds |
| Escalation recall, confidence gate alone | 0.000 |
| Autonomous denials | 0 in 180 case-runs |
| Full names or record numbers surviving redaction | 0 in 180 case-runs |
| Partial surnames surviving redaction | 57 of 180 case-runs (hyphenated names) |
| Median end-to-end latency | 2.3s, p95 6.6s |

Headline error capture is reported decomposed, not aggregate. The output
contract admits only `approved` and `denied` and cannot express
`more-info`, so every documentation-gap case counts as a drafter error by
construction. The aggregate figure reflects that artifact more than it reflects
error detection.

## Limitations

The benchmark is synthetic, single-author, English-only, and unreviewed by
clinicians. Real prior authorization requests arrive as messy multi-document
records, not 150-word notes, so these results bound feasibility rather than
establish clinical readiness. With nine genuine decision errors across three
seeds, every error-conditioned statistic here is underpowered. Confidence is
elicited rather than measured: token log-probabilities are not read. Redaction
is pattern-based and is not de-identification; the name pattern stops at a
hyphen, so the second half of a hyphenated surname survives (19 of 60 notes).
The decision parser checks for an approval line before a denial line, so a
draft containing both would bypass the no-autonomous-denial rule (this did not
happen in any run). The three runs are unseeded repeats, not reproducible seeds.

## Paper

A paper describing this system and the negative result is under review.
