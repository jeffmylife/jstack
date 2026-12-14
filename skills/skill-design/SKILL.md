---
name: skill-design
description: "Design, audit, and benchmark agent skills (names, descriptions, routing entropy, collisions, and behavioral lift) using fast decision models, real transcripts, and cross-domain held-out suites."
---

# Skill Design

A skill's `(name, description, tags)` is a **semantic trigger**, not documentation. Do not tune triggers by intuition or by running 100 slow end-to-end trajectories — use a **fast decision model** (a System One model like Jev, a calibrated classifier, or a small fast LLM returning probabilities) as a sub-second structural linter, then spot-check winners in the real harness.

## 1. Separate trigger fidelity from behavioral lift $\Delta(s, M, r)$

Before tuning a trigger, check whether the skill actually earns its tokens over the bare model — and remember lift depends on **(model $M$, reasoning effort $r$)**:

- **Unindexed private / local truth** (internal tools, org boundaries, repo conventions, personal taste) — durable across generations; often gains lift on stronger models.
- **Explicit architectural tradeoff rules** (authorizing non-default optimizations, strict governance boundaries, or verification standards cautious models won't assume) — stays high-lift on frontier reasoning models.
- **Public generic capability scaffolding** (defensive checklists, public framework recipes) — decays fast via training-corpus absorption within a generation and often turns **net-negative** on frontier models.

Do not polish triggers for dead weight or parasites. Qualify lift judgments by `(model, effort)` and delete scaffolding the base model has outgrown.

## 2. Trigger writing rules (empirically grounded)

- **Declarative, never imperative:** Avoid imperative commands (`MUST`, `ALWAYS`, `NEVER`) in trigger descriptions. Imperative wording causally degrades strict instruction-following routers and multiplies false positives across siblings, while declarative wording matches or beats it everywhere.
- **Keep triggers tight (`<= 200` chars target):** Cutting description bloat consistently improves frontier-model routing accuracy and lowers prompt tax. Note a **compression divergence**: aggressive compression helps frontier models while hurting lightweight routers — treat fast decision models as **structural linters** (collisions, imperative traps, missing state), not micro-optimizers for compression.
- **Pass trajectory state for terse mid-session turns:** When user prompts are short ("ship it", "check that"), no description rewrite fixes missing phase context — feed neutral raw harness telemetry (recent tools, git diff/branch state) into routing rather than stuffing keywords into `SKILL.md`.

## 3. Audit real usage + cross-domain held-out cases

Combine two sources so triggers neither miss real work nor **overfit to one developer's vocabulary**:
1. **Real transcripts / telemetry:** Extract `(prompt x, observed_skills S_obs)` across local sessions or production logs — including mid/late-session turns and manual user corrections.
2. **Cross-domain use-case suite (anti-overfitting):** Generate held-out prompts across unfamiliar stacks, domains, personas, jargon-free paraphrases, sibling confusers, and hard negatives (keyword traps).

Score the real sibling catalog $S$ (plus `none`) with **two complementary probes**:
1. **Catalog competition (`choice` distribution $p_i$):** Measures **decision margin** (`P(expected) - max P(wrong)`) and **conditional routing entropy** $H(S \mid x) = -\sum_i p_i \log_2 p_i$ (`0` bits = crisp, `1.0` bit = coin flip, `>1.5` bits = pileup).
2. **Independent activation (`boolean` per skill):** Exposes "magnetic" over-broad descriptions hidden by single-winner `choice` and catches cumulative family-wise crowding as catalog size $N$ grows.

Track catalog health: **mutual information** $I(X; S) = H(S) - H(S \mid X)$, **pairwise confusion** (intentional composition vs. unintended duplication — merge/delete duplicates before wordsmithing), and **trigger gap** (`predicted` vs. `S_obs`).

## 4. Benchmark candidates on the Pareto frontier

Test 3–5 structurally distinct `(name, description)` candidates (plus baseline) on the **held-out** split — plus lexical search if the harness uses one. Rank by held-out decision margin & $H(S \mid x)$, max false-positive `boolean` leakage, cross-domain generalization, and metadata length (shorter wins ties). Always re-score neighboring skills after any edit.

## 5. Guardrails

- **Fast proxy, not final truth:** Use decision models to prune bloat, expose collisions, and catch imperative traps — always spot-check Pareto winners in real agent harnesses across heterogeneous model families.
- **Online / runtime routing:** Treat any System One pre-filter as versioned policy-as-data, log routing decisions and entropy signals, and record a **deletion condition** if stronger/cheaper models make in-context routing strictly better.
