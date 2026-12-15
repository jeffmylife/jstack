---
name: skill-design
description: "Author, ablate, and benchmark agent skills (both SKILL.md bodies and triggers): behavioral lift over bare/controls, bundled scripts, routing entropy, collisions, and cross-domain held-out evals."
---

# Skill Design

A skill has two coupled halves: a **body** that must earn real behavioral lift $\Delta(s, M, r)$ over the bare model, and a **semantic trigger** `(name, description)` that must fire reliably without colliding with siblings. Never polish triggers for a weak body, and never ship a strong body behind a noisy trigger.

## 1. Decide if the skill earns its tokens: behavioral lift $\Delta(s, M, r)$

Lift depends on **(model $M$, reasoning effort $r$)**:
- **Unindexed private / local truth** (internal tools, org boundaries, schemas, personal taste) — durable across generations; often gains lift on stronger models.
- **Explicit architectural tradeoff rules** (authorizing non-default optimizations, strict invariants, or verification standards cautious models won't assume) — stays high-lift on frontier reasoning models.
- **Public generic capability scaffolding** (defensive checklists, public framework recipes) — decays via training-corpus absorption within one release cycle and often turns **net-negative** on frontier models.

Delete scaffolding the base model has outgrown rather than tuning its trigger.

## 2. Design the skill body (behavioral diff, not a textbook)

- **Write the diff over the bare model:** Assume a capable base model already knows the basics. Every paragraph should change a concrete decision, encode local truth, or prevent a specific failure mode. Cut anything the bare model already does unprompted.
- **Encode invariants and rejected shortcuts, not rigid scripts:** Prescriptive 15-step recipes rot fast and break on edge cases. State what must hold, explicit failure modes/shortcuts to avoid, and honest scope limits (what the skill does *not* prove or cover).
- **Use progressive disclosure and executable tools:** Keep `SKILL.md` short (~25–75 lines) so it doesn't crowd context. Put heavy reference material in `references/` (loaded on demand) and move checkable rules into zero-dependency scripts in `scripts/` so the agent verifies deterministically instead of guessing in prose.
- **Keep portable skills generic:** Separate universal principles from repo-local conventions; strip personal paths, org jargon, and single-stack assumptions unless the skill is explicitly repo-scoped.
- **Measure and ablate the body:** Evaluate **paired `(bare vs. length-matched neutral control vs. skill)`** on unseen/out-of-domain tasks using deterministic graders (or planted-defect blind binary checklists) stratified by `(model, effort)`. Subtract sections to verify every part earns its keep; when a cheap grader yields rich failure traces, evolve the body reflectively across a domain-stratified Pareto frontier (e.g., GEPA) gated by locked OOD tasks and a length penalty.

## 3. Design the semantic trigger (`name`, `description`)

- **Declarative, never imperative:** Avoid imperative directives (`MUST`, `ALWAYS`, `NEVER`) in trigger descriptions. Imperative wording causally degrades strict instruction-following routers and multiplies false positives, while declarative wording matches or beats it everywhere.
- **Keep triggers tight (`<= 200` chars target):** Cutting bloat improves frontier-model routing and lowers prompt tax. Note **compression divergence**: aggressive compression helps frontier models while hurting lightweight routers — treat fast decision models as **structural linters** (collisions, imperative traps, missing state), not micro-optimizers for compression.
- **Pass trajectory state for terse mid-session turns:** When user prompts are short ("ship it", "check that"), feed neutral raw harness telemetry (recent tools, git diff/branch state) into routing rather than stuffing keywords into `SKILL.md`.

## 4. Audit the sibling catalog and benchmark triggers

Combine **real transcripts/telemetry** `(prompt x, observed_skills S_obs)` (including mid-session turns and user corrections) with a **cross-domain held-out suite** (unfamiliar stacks/domains, jargon-free paraphrases, sibling confusers, hard negatives) so triggers don't overfit one developer's vocabulary.

Score the real sibling catalog $S$ (plus `none`) with a fast decision model (e.g., Jev) using **two complementary probes**:
1. **Catalog competition (`choice` distribution $p_i$):** Measures **decision margin** (`P(expected) - max P(wrong)`) and **conditional routing entropy** $H(S \mid x) = -\sum_i p_i \log_2 p_i$ (`0` bits = crisp, `1.0` bit = coin flip, `>1.5` bits = pileup).
2. **Independent activation (`boolean` per skill):** Exposes magnetic over-broad descriptions hidden by single-winner `choice` and catches cumulative family-wise crowding as catalog size $N$ grows.

Track **mutual information** $I(X; S) = H(S) - H(S \mid X)$, **pairwise confusion** (merge/delete unintended duplicates before wordsmithing), and **trigger gap** (`predicted` vs. `S_obs`). Test 3–5 structurally distinct candidates on the held-out split, rank by margin, $H(S \mid x)$, max boolean FP leakage, and length (shorter wins ties), and re-score neighboring skills after every edit.

## 5. Guardrails

- **Fast proxy, not final truth:** Spot-check Pareto winners in real agent harnesses across heterogeneous model families (invocation reluctance and body compliance still vary by model).
- **Online / runtime routing:** Treat any System One pre-filter as versioned policy-as-data, log routing decisions and entropy signals, and record a **deletion condition** if stronger/cheaper models make in-context routing strictly better.
