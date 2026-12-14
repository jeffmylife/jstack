---
name: cold-jury
description: "Run context-isolated, multi-model adversarial reviews on a draft artifact (PR, spec, paper, or proof) by stripping author framing and reconciling falsifiable objections across cold reviewers."
---

# Cold Jury

Never let the authoring conversation grade its own homework. Context anchoring, sunk-cost momentum, and single-model blind spots systematically hide subtle bugs, circular proofs, and leaky designs.

## 1. Prepare a cold packet (strip persuasion)

Give reviewers **only** what they need to falsify the work:
- The concrete artifact (diff, spec, manuscript, proof, or experiment pre-registration) and exact file paths / commands to verify it.
- The claims or invariants the artifact purports to satisfy.
- **Strip out** author rationale, persuasive framing, prior review history, and hints about what you hope they conclude.

## 2. Dispatch independent reviewers

- Use **fresh, context-isolated sessions** (subagents or parallel delegates with zero shared history).
- When the harness supports multiple model families, run **at least 2 heterogeneous models** in parallel (different families catch non-overlapping failure modes). If only one model family is available, run distinct adversarial roles (e.g., security/boundary attacker vs. correctness/edge-case auditor).
- Instruct each reviewer:
  - Read-only inspection; verify claims directly against code, math, or data.
  - Return **only concrete, falsifiable findings** with exact file/line/equation citations and a counterexample or reproduction — no style nits or polite filler.
  - Explicitly call out what was *not* verifiable from the artifact alone.

## 3. Reconcile by evidence, not majority vote

A single valid counterexample outvotes two reviewers who missed it:
1. Classify every finding: **verified defect** (fix now), **scope/assumption dispute** (surface to the user), or **false positive** (prove why with a concrete check).
2. Fix small verified defects directly; never spin up another reviewer just to confirm a typo.
3. For substantive rewrites, run a **fresh cold re-check** (new isolated context, never arguing with an earlier reviewer thread until it capitulates).

## 4. Report cleanly

Summarize findings by severity, cite which reviewer surfaced each issue, list exact fixes made, and preserve any unresolved disagreements with both sides' evidence.
