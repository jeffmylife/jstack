# JStack

A curated, first-party, harness-agnostic collection of empirically audited [Agent Skills](https://agentskills.io) — inspired by `pstack`.

## Install

### Universal CLI (Claude Code, Codex, T3 Code, Cursor, Gemini CLI, OpenCode, Antigravity)

```bash
# Install the full collection
npx skills add jeffmylife/jstack

# Install a single skill
npx skills add jeffmylife/jstack --skill waist-audit
```

### Claude Code Plugin Marketplace

```text
/plugin marketplace add jeffmylife/jstack
/plugin install jstack@jeffmylife
```

## Philosophy

- **Durable taste & architectural tradeoffs over decaying scaffolding.** Skills encode judgment, architecture laws, empirical rigor, or explicit tradeoff rules that *gain* leverage on frontier models — not generic checklists absorbed into the next model generation.
- **Generic by design (anti-overfitting).** Every skill is stripped of personal, org, and repo lock-in and written to transfer across unfamiliar domains, stacks, and personas.
- **Short, declarative triggers (`<= 200` chars).** A skill's `(name, description)` is a semantic trigger, not documentation. Zero imperative directives (`MUST`/`ALWAYS`), zero keyword stuffing, and crisp boundaries across siblings.
- **Harness-agnostic.** Plain `skills/<name>/SKILL.md` Markdown (plus zero-dependency stdlib scripts where tooling helps) with zero lock-in to one agent CLI.
- **First-party only.** Every skill in `skills/` is original or materially authored here; third-party skills stay upstream via `npx skills add`.
- **Empirically audited.** Every skill earns its tokens over the bare model and length-matched controls, verified with deterministic graders in [`evals/`](evals/README.md).

## Skills

| Skill | Lines | Bundled Tools | What it owns |
| --- | ---: | --- | --- |
| [`skill-design`](skills/skill-design/SKILL.md) | 49 | — | Author, ablate, and benchmark `SKILL.md` bodies and triggers: behavioral lift over bare/controls, bundled scripts, routing entropy, and collisions. |
| [`bitter-lesson`](skills/bitter-lesson/SKILL.md) | 37 | — | Scaling-with-models lens for agent harnesses, tool catalogs, workflows, and AI product/UX: avoid decaying scaffolding, prefer general primitives and graders, ablate shims. |
| [`narrow-waist`](skills/narrow-waist/SKILL.md) | 46 | — | Design-time late-bound AI runtime architecture: three Rice capability tiers, effect-bounded code behind one governed door, decidable policy-as-data, computed views. |
| [`waist-audit`](skills/waist-audit/SKILL.md) | 71 | `waist_audit.py`, `rules.yaml` | Audit & refactor existing agent repos/SDKs for boundary leaks, ambient secrets, fail-open gates, and frozen tools (`WAIST-01..08`, `EHS/PESR/WDTS/RIC`). |
| [`ui-craft`](skills/ui-craft/SKILL.md) | 75 | `ui-craft.mjs`, `probe-ui.mjs`, `reference-61.json` | Audit & refine web UI visual complexity, framing, disclosure, and rendering physics via Playwright pixel/DOM sensors, selector culprits, and rollback vetoes. |
| [`decision-models`](skills/decision-models/SKILL.md) | 36 | — | Refactor brittle heuristics or slow LLM loops into sub-second workflows combining parallel typed decision-model primitives (`choice`/`boolean`/`score`, e.g. Jev), cheap LLMs, and code vetoes. |
| [`zoom-out`](skills/zoom-out/SKILL.md) | 19 | — | Mid-build codebase reframing: inspect sibling paths, check for overfitting to one instance, surface missing abstractions, pitch a clean-slate redesign. |
| [`stress-test`](skills/stress-test/SKILL.md) | 32 | — | Pre-commitment idea & bet vetting: extract the underlying shape, rank weakest assumptions against evidence, propose independent framings, design the cheapest falsifier. |
| [`cold-jury`](skills/cold-jury/SKILL.md) | 35 | — | Context-isolated, multi-model adversarial review of a draft artifact (PR, spec, paper, proof) reconciled on falsifiable objections. |
| [`experiments`](skills/experiments/SKILL.md) | 32 | — | Empirical eval & benchmark rigor: pre-registration, matched controls, held-out out-of-domain splits, paired statistics, output integrity auditing. |
| [`verifier-loop`](skills/verifier-loop/SKILL.md) | 27 | — | Autonomous agent build loops with anti-reward-hacking verifiers: immutable oracles, differential/property tests, mutation gates, fresh-context passes. |
| [`llm-wiki`](skills/llm-wiki/SKILL.md) | 31 | — | Structured LLM-owned repository wiki separating immutable `raw/` sources from wikilinked `wiki/` synthesis, `index.md`, `log.md`, and ingest/lint/cite loops. |

## Empirical Verification

JStack ships a reproducible, zero-dependency evaluation suite in [`evals/`](evals/README.md) with committed datasets and zero-LLM-judge deterministic graders — see [`evals/REPORT.md`](evals/REPORT.md) for full tables, paired 95% CIs, cost ledgers, and honest caveats:

- **Stage 1 (11-skill trigger geometry, Jev 1.14.0):** `97.4%` Top-1 (`97.4%` OOD), `H(S|X) = 0.109` bits, `I(X;S) = 3.450` bits (`$0.0054`/run).
- **Stage 2 (`waist-audit` lift, 3 model families, zero-leakage prompt):** paired **+0.350** `[+0.193, +0.472]` vs. bare and **+0.405** `[+0.236, +0.530]` vs. length-matched control; `EHS == 0` jumped from **0%** (bare & control) to **58%** (skill).
- **Stage 2 (`skill-design` lift, 4 models, hidden held-out prompts):** paired **+0.039** `[+0.017, +0.060]` vs. bare and **+0.044** `[+0.027, +0.062]` vs. length-matched control; `<=200c` non-imperative hygiene rose from **39% → 100%**.

## Pairs Well With

Rather than vendoring third-party skills, install complementary upstream packs directly:

```bash
# Interactive decision-tree grilling before locking a plan
npx skills add mattpocock/skills --skill grill-me
```

## Catalog Hygiene

Before adding or editing a skill:

1. Verify it passes the **durable lift test** (unindexed truth or explicit tradeoff rule, not decaying generic scaffolding).
2. Keep descriptions **declarative** and **`<= 200` characters**; fix structural sibling collisions before wordsmithing.
3. Run `python3 scripts/validate.py` and re-check trigger entropy via `python3 evals/trigger_eval.py`.

## License

[MIT](LICENSE)
