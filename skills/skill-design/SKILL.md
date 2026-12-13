---
name: skill-design
description: "Design, audit, and empirically benchmark agent skills — names, descriptions, catalog routing entropy, collisions, and missed triggers — using a fast decision model over real local sessions (Claude Code, Codex, T3 Code, Gemini), production threads, or test prompts. Use when authoring a SKILL.md, fixing missed or noisy triggers, or auditing a skill catalog; not for installing skills (find-skills), general session retros (session-retro), or app/formal verification skills."
---

# Skill Design

A skill's `(name, description, tags)` is a **semantic trigger**, not documentation. Do not tune triggers by intuition or by running 100 slow end-to-end agent trajectories — use a **fast decision model** (a System One model like Jev, a calibrated classifier, or a small fast LLM returning probabilities) as a sub-second inner loop, then spot-check winners in the real harness.

## 1. Separate trigger fidelity from behavioral lift $\Delta(s, M, r)$

Before tuning a trigger, check whether the skill actually earns its tokens over the bare model — and remember lift depends on **(model $M$, reasoning effort $r$)**:

- **Private / local truth** (internal tools, org boundaries, repo conventions, personal taste) — durable across models; often gains lift on stronger models.
- **Capability scaffolding** (defensive checklists, procedural rails compensating for model weaknesses) — helps weaker/low-effort tiers, decays every generation, and often turns **net-negative** on frontier / high-reasoning models.

Do not polish triggers for dead weight or parasites. Qualify lift judgments by `(model, effort)` and delete scaffolding the base model has outgrown.

## 2. Audit real usage before inventing prompts

Whether on a **developer's machine** (local Claude Code / Codex / T3 Code / Gemini / Antigravity transcripts) or a **production system** (thread telemetry, search logs, routing evals), extract real `(prompt x, observed_skills S_obs)` pairs — including mid/late-session turns, not just first prompts, and turns where the user had to manually name or correct a skill.

Score the real sibling catalog $S$ (plus `none`) with **two complementary probes** over the same prompts:

1. **Catalog competition (`choice` probability distribution $p_i$)** — gives **decision margin** (`P(expected) - max P(wrong)`) and **conditional routing entropy** $H(S \mid x) = -\sum_i p_i \log_2 p_i$ (`0` bits = crisp, `1.0` bit = coin flip, `>1.5` bits = pileup).
2. **Independent activation (`boolean` per skill)** — exposes "magnetic" over-broad descriptions hidden by single-winner `choice` and supports multi-skill prompts.

Compute catalog health from those probabilities:
- **Mutual information $I(X; S) = H(S) - H(S \mid X)$**: high marginal usage $H(S)$ (few dead skills) minus low routing ambiguity $H(S \mid X)$.
- **Pairwise confusion & co-activation**: separate **intentional composition** (skills genuinely needed together) from **unintended duplication** (merge or delete — topic similarity alone is fine if $H(S \mid x) \approx 0$).
- **Trigger gap (`predicted` vs. `S_obs`)**: high predicted $p$ with zero observed loads reveals missed triggers / hidden gems; loaded skills followed by user pushback reveal misfires or weak bodies.

## 3. Benchmark putative candidates on the Pareto frontier

Test 3–5 structurally distinct `(name, description)` candidates (plus baseline) on a **held-out** split covering positives, jargon-free paraphrases, sibling confusers, and hard negatives — plus the harness's lexical search if it uses one.

Rank by: **held-out decision margin & $H(S \mid x)$**, **max false-positive `boolean` leakage**, and **metadata length** (shorter wins ties — long descriptions burn prompt budget, risk truncation, and often hurt precision). Fix structural collisions (merge/delete/rename generic handles) before wordsmithing, and always re-score neighboring skills after an edit.

## 4. Guardrails

- **Fast proxy, not final truth:** use decision models to prune bloat, expose collisions, and rank candidates — never as an automated hill-climber without periodic real-harness spot-checks (invocation reluctance still varies by model).
- **Online / runtime routing (production):** treat any System One pre-filter as versioned policy-as-data, log every routing decision and entropy signal for feedback, and record a **deletion condition** if stronger/cheaper models later make in-context catalog routing strictly better.
