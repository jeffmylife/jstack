---
name: skill-design
description: "Author, ablate, and benchmark agent skills (both SKILL.md bodies and triggers): behavioral lift over bare/controls, bundled scripts, routing entropy, collisions, and cross-domain held-out evals."
---

# Skill Design

A skill has two coupled halves: a **body** that must earn real behavioral lift $\Delta(s, M, r)$ over the bare model, and a **semantic trigger** `(name, description)` that must fire reliably without colliding with siblings. Never polish triggers for a weak body, and never ship a strong body behind a noisy trigger.

## 1. Decide if the skill earns its tokens: behavioral lift $\Delta(s, M, r)$

Lift depends on **(model $M$, reasoning effort $r$)** — always measure across **both flagship and fast tiers**:
- **Unindexed local truth** (exact internal tokens, schemas, APIs, repo conventions, personal taste) — zero decay across model generations; often gains lift on stronger models.
- **Explicit permission to break conservative defaults** (authorizing non-default optimizations, strict invariants, or tradeoff assumptions cautious reasoning models otherwise refuse) — creates *emergent* lift on frontier models.
- **Public generic capability scaffolding** (defensive checklists, public framework recipes) — absorbed into next-gen weights within one cycle; when bare pass rate is already `>80%`, generic checklists frequently turn **net-negative** (degrading fast and flagship tiers alike).

## 2. Design the skill body (behavioral diff, not a textbook)

- **Write only the diff over the bare model:** Assume a capable model knows the basics. Cut anything the bare model already does unprompted, and avoid pinning fast-moving model or CLI version names that rot.
- **Lead with a Signal → Action table:** Open with a compact routing/disambiguation table mapping user intents or edge signals to exact commands, branches, or sibling skills instead of narrative preamble.
- **Read machine-generated contracts from disk; never hand-copy volatile specs:** Keep schemas, `.d.ts` interfaces, tokens, and starter templates codegen-synced in `references/` and instruct the agent to read them before writing — hand-copied enums and flags drift silently.
- **Prefer high-signal primitives over prose walls:** Combine exact mapping tables, **one realistic end-to-end worked example**, concrete **Bad vs. Good** code snippets (including error-preserving patterns that print raw error bodies rather than swallowing them), and a short **"What Does NOT Work"** list (retired formats, tempting bad flags, destructive shortcuts).
- **Wire a bounded verification loop + honest handoffs:** For output-producing skills, enforce `build → deterministic checker (non-zero exit on hard defects) → compact inspection artifact (e.g., single contact sheet) → fix (capped at ≤3 rounds)`. Require relaying non-fatal warnings and stating explicitly what a dry run or stub did *not* exercise.
- **Keep guarantees in code, not prose (and respect restriction asymmetry):** Enforce permissions, budgets, and approvals in scripts/APIs, not prompt admonitions. Note that restrictive prose reliably overrides base defaults, whereas permissive prose ("ignore noise/safety rules") rarely loosens strict system prompts — and harness modes can silently override skill "ask the user" steps.
- **Progressive disclosure — Announce-or-Hoist + cache reuse:** Keep `SKILL.md` tight (25–150 lines), split heavy specs into `references/`, and bundle checkable rules in `scripts/`. **Don't over-split:** silent omission hides cross-cutting invariants (*the model can't know what it can't see*; skipped global files yielded `0/65` passes). Either **(a) announce scope explicitly** in every `references/*.md` index line (`GLOBAL: applies to ALL ...` — lifted executable accuracy `+38.9 pp` and drove `100%` reads; lint your index pre-flight with a fast System-One boolean `P(open file | prompt, index)`, `r = 0.81`), or **(b) hoist compact global invariants** into root `SKILL.md` with an explicit completeness boundary (*"Complete global invariants; skip `references/X.md` unless configuring Y"* — cuts extra reads to `0%` and cold cost up to `64%`). Choose flat vs. hoisted by reuse horizon: under high warm prompt-cache reuse on flagship models, a shared flat spec beats dynamic tool-call replay past `R ≈ 3–13` reuses.
- **Internal coherence & portability:** Audit for step-ordering contradictions or duplicate recaps, validate every cross-skill reference, and strip personal/org lock-in from portable skills.

## 3. Measure, ablate, and evolve the body

- **Paired deterministic evaluation:** Benchmark **paired `(bare vs. length-matched neutral control vs. skill)`** on unseen out-of-domain tasks using executable/AST graders (or planted-defect blind binary checklists). Report **bare baseline**, **raw lift $\Delta$**, and **headroom capture** $\Delta / (1 - \text{bare})$ across both flagship and fast tiers.
- **Deterministic structural pruning before neural pruning:** When compressing technical `SKILL.md` bodies, run a zero-cost structural heuristic first (preserving backtick code spans, exact literals, rule IDs, and normative verbs `MUST`/`NEVER`) before paying for LLM or System-One clause pruning — at ~50% char budget, a frozen structural regex beat strict neural clause pruning by `+18.8 pp` (`[+8.3, +31.3]`). Keep System-One clause audits as an exploratory prose/README-fluff diagnostic (flagging high `unindexed_truth` + high `readme_fluff` bullets for manual tightening).
- **Ablate before shipping and on every model-generation bump:** Test whether a 1–5 sentence contract or stripped-down body matches the full body's lift — keep the shorter winner. Retire or prune skills whose bare baseline crosses `~90%` on your target tier.
- **Reflective Pareto evolution (when headroom exists):** When a cheap grader returns rich textual failure traces, evolve the body across a domain-stratified Pareto frontier (e.g., GEPA) gated by locked OOD tasks and a length penalty.

## 4. Design & lint the semantic trigger (`name`, `description`)

- **Declarative, never imperative:** Avoid `MUST`, `ALWAYS`, `NEVER`, `DO NOT` in trigger descriptions — imperative directives causally degrade strict instruction-following routers and multiply false positives across siblings.
- **Keep triggers tight (`<= 200` chars target):** Trimming description bloat consistently improves frontier-model routing and lowers prompt tax. Note **compression divergence**: aggressive compression helps frontier models while hurting lightweight routers — treat fast decision models as **structural linters** (collisions, imperatives, missing state), not micro-optimizers for compression.
- **Pass trajectory state for terse turns:** On short mid-session prompts ("ship it", "check that"), feed neutral raw harness telemetry (recent tools, git diff/branch state) into routing rather than stuffing keywords into `SKILL.md`.

## 5. Audit the sibling catalog and benchmark triggers

Combine **real transcripts/telemetry** `(prompt x, observed_skills S_obs)` (including mid-session turns and manual corrections) with a **cross-domain held-out suite** (unfamiliar domains/stacks, jargon-free paraphrases, sibling confusers, hard negatives).

Score the real sibling catalog $S$ (plus `none`) with a fast decision model (e.g., Jev) using **two complementary probes**:
1. **Catalog competition (`choice` distribution $p_i$):** Gives **decision margin** (`P(expected) - max P(wrong)`) and **conditional routing entropy** $H(S \mid x) = -\sum_i p_i \log_2 p_i$ (`0` bits = crisp, `1.0` bit = coin flip, `>1.5` bits = pileup).
2. **Independent activation (`boolean` per skill):** Exposes magnetic over-broad descriptions hidden by single-winner `choice` and catches cumulative family-wise crowding as catalog size $N$ grows.

Track **mutual information** $I(X; S) = H(S) - H(S \mid X)$, **pairwise confusion** (merge/delete duplicates before wordsmithing), and **trigger gap** (`predicted` vs. `S_obs`). Rank 3–5 structurally distinct candidates on held-out margin, $H(S \mid x)$, max boolean FP leakage, and length (shorter wins ties), re-score neighboring skills after any edit, and spot-check winners in real harnesses across model families. For online runtime pre-filters, store routing as versioned policy-as-data with decision/entropy logs and a **deletion condition**.
