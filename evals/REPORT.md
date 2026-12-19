# JStack Empirical Evaluation Report (v1)

Every number below comes from reproducible, zero-LLM-judge deterministic graders committed in `evals/`, run against pinned model IDs with raw outputs audited for parse failures and truncations.

## 1. Stage-1 Trigger Geometry (All 12 Skills)

Evaluated via [`evals/trigger_eval.py`](trigger_eval.py) on [`evals/suites/jstack_v1_triggers.jsonl`](suites/jstack_v1_triggers.jsonl) (84 cross-domain prompts across 10 domains, split 41 `dev` / 43 `ood_heldout`, covering `direct`, `paraphrase`, `confuser`, and `hard_negative` slices) using pinned `typesafe-ai/jev-1.14.0`:

| Run | Catalog | Top-1 | OOD Top-1 | Mean Margin | $H(S \mid X)$ | Mutual Info $I(X;S)$ | Boolean FPs $\ge 0.50$ | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `v1-baseline` | 10 | 98.6% | 100.0% | +0.949 | 0.095 bits | 3.343 bits | 174 | $0.0045 |
| `v1-tightened` | 10 | 97.1% | 97.1% | +0.936 | 0.119 bits | 3.323 bits | **87 (-50%)** | $0.0046 |
| `v1.1-11skills` (+`decision-models`) | 11 | 97.4% | 97.4% | +0.939 | 0.109 bits | 3.450 bits | 101 | $0.0054 |
| `v1.3-12skills` (+`ui-craft`) | 12 | **97.6%** | **97.7%** | **+0.944** | **0.099 bits** | **3.571 bits** | 103 | $0.0064 |

- Tightening `bitter-lesson`, `zoom-out`, and `stress-test` based solely on `dev` diagnostics cut their independent boolean false positives from `36 -> 5`, `39 -> 7`, and `39 -> 14` respectively.
- `decision-models` (`100%` Top-1, margin `+0.985`, $H = 0.059$ bits) and `ui-craft` (`100%` Top-1, margin `+0.990`, $H = 0.032$ bits, **`0` boolean FPs $\ge 0.50$**) both integrated with zero sibling collisions.
- Two remaining misses (`bl-03` borderline `bitter-lesson` vs. `experiments`; `hn-02` CSS `"zoom out"` lexical trap) are intentionally left un-hacked rather than overfit.

---

## 2. Stage-2 Deterministic Behavioral Lift: `waist-audit`

Evaluated via [`evals/lift_waist_audit.py`](lift_waist_audit.py) on [`evals/datasets/waist_audit_cases.json`](datasets/waist_audit_cases.json) (4 domain-diverse leaky Python agent mini-repos: Fintech, Healthcare, DevOps, E-Commerce).

- **Zero-leakage prompt:** The user prompt asks to harden the leaky repo for production without naming `effect_broker/`, `WAIST-01..08`, provenance, or reversibility.
- **3 paired arms:** `bare` vs. length-matched generic security `control` (`8,226` chars) vs. `skills/waist-audit/SKILL.md` (`8,226` chars), with `reasoning_effort="low"`, `max_tokens=16384`, `temperature=0`.
- **100% deterministic oracle:** Python AST syntax validity + capability preservation + `skills/waist-audit/scripts/waist_audit.py` (`EHS`, `PESR`, `CRITICAL`) + 7 structural security invariants (clean broker split, fail-closed semantic policy, provenance/taint tracking, reversibility classification, canonical approval without `input()`, pre-parse frame/JSON bounds, no ambient env inheritance).

| Model | Bare Comp | Control Comp | **Skill Comp** | Paired $\Delta$ vs. Bare | Paired $\Delta$ vs. Control | `EHS == 0` Rate (Bare / Ctrl / **Skill**) | Invariants (Bare / Ctrl / **Skill**) |
| --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| `anthropic/claude-haiku-5.5` | 0.393 | 0.331 | **0.688** | **+0.295** | **+0.357** | 0% / 0% / **50%** | 43% / 36% / **61%** |
| `openai/gpt-6-luna` | 0.313 | 0.315 | **0.613** | **+0.299** | **+0.298** | 0% / 0% / **75%** | 25% / 32% / **71%** |
| `deepseek/deepseek-v4.1-flash` | 0.339 | 0.235 | **0.795** | **+0.456** | **+0.560** | 0% / 0% / **50%** | 29% / 25% / **86%** |
| **Pooled (n = 12 pairs)** | **0.348** | **0.294** | **0.699** | **+0.350** `[+0.193, +0.472]` | **+0.405** `[+0.236, +0.530]` | **0% / 0% / 58%** | **32% / 31% / 73%** |

- **Cost & integrity:** `$0.2177` total, `0` parse/syntax errors (`100%` AST-valid Python across all 36 runs). Two flagged edge cases preserved verbatim in the score: `1/36` hit `finish_reason=length` (`haiku-5.5` `fintech-refund-bot` `control`, still valid code), and `gpt-6-luna` `healthcare-intake-bot` `skill` was penalized to `0.0` for renaming a function symbol. Even with that penalty, paired 95% CIs exclude zero by a wide margin.
- **Takeaway:** Generic length-matched security advice scored slightly *worse* than bare (`0.294` vs. `0.348`), whereas `waist-audit` roughly **doubled** composite security hardening across all three model families and was the *only* arm to achieve `EHS = 0` (`58%` vs. `0%`).

---

## 3. Stage-2 Deterministic Behavioral Lift: `skill-design`

Evaluated via [`evals/lift_skill_design.py`](lift_skill_design.py) on [`evals/datasets/skill_design_broken_catalogs.json`](datasets/skill_design_broken_catalogs.json) (4 broken 6-skill catalogs across DevOps, Fintech, Biotech, Frontend; 56 hidden held-out test prompts never shown to the model).

- **3 paired arms:** `bare` vs. length-matched generic `control` (`4,901` chars) vs. `skills/skill-design/SKILL.md` (`4,901` chars).
- **100% deterministic oracle:** Hidden held-out routing scored via pinned `typesafe-ai/jev-1.14.0` (`Top-1`, `margin`, `H(S|X)`, `FP_bool >= 0.50`) + deterministic `<=200c` and non-imperative hygiene checks.

| Model | Bare Comp | Control Comp | **Skill Comp** | Paired $\Delta$ vs. Bare | Paired $\Delta$ vs. Control | `<= 200c` Rate (Bare / Ctrl / **Skill**) | Avg Chars (Bare → **Skill**) |
| --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| `anthropic/claude-haiku-5.5` | 0.909 | 0.920 | **0.986** | **+0.077** | **+0.066** | 4% / 0% / **100%** | 286c → **163c** |
| `openai/gpt-6-luna` | 0.943 | 0.936 | **0.989** | **+0.045** | **+0.053** | 42% / 62% / **100%** | 207c → **160c** |
| `anthropic/claude-sonnet-5.5` | 0.934 | 0.932 | **0.980** | **+0.045** | **+0.048** | 21% / 25% / **100%** | 248c → **161c** |
| `openai/gpt-6.2-sol` | **0.978** | 0.958 | 0.967 | -0.011 | +0.009 | 88% / 79% / **100%** | 152c → **138c** |
| **Pooled (n = 16 pairs)** | **0.941** | **0.937** | **0.981** | **+0.039** `[+0.017, +0.060]` | **+0.044** `[+0.027, +0.062]` | **39% / 42% / 100%** | **223c → 156c** |

- **Cost & integrity:** `$0.2566` total (`$0.2231` LLM + `$0.0335` Jev), `0` errors, `0` truncations across all 48 runs.
- **Honest nuance:** On small 6-skill catalogs, bare models already scored near ceiling on single-winner `Top-1` (`96–100%`), so most of the composite gain came from enforcing tight, non-bloated metadata (`<=200c`: `39% -> 100%`, cutting prompt tax by `-30%`). On `gpt-6.2-sol` (which already wrote `152c` bare), compressing further to `138c` cost 1 Jev Top-1 case (`-0.011`), matching the known compression divergence between frontier models and lightweight decision routers.

---

## 4. Stage-2 Deterministic Behavioral Lift: `ui-craft` (One-Shot Prose Baseline)

Evaluated via [`evals/lift_ui_craft.py`](lift_ui_craft.py) on [`evals/datasets/ui_craft_cases.json`](datasets/ui_craft_cases.json) (4 messy desktop screens across Fintech, Clinical, CI/CD, and Warehouse Ops + 2 clean Masterwork controls that should be left untouched).

- **Zero-leakage prompt & one-shot setting:** The model receives only the raw HTML and required interactive capabilities — zero hints about `boldShare`, `pxCageEnergy`, or whether the screen is already clean, and **no tool loop** to invoke `ui-craft.mjs`. This deliberately isolates what `SKILL.md` prose alone achieves vs. where the live Playwright sensor is required.
- **3 paired arms:** `bare` vs. length-matched generic frontend craftsmanship `control` vs. `skills/ui-craft/SKILL.md`, with `reasoning_effort="low"`, `max_tokens=16384`, `temperature=0`.
- **100% deterministic Playwright oracle ([`evals/grade_ui_craft.mjs`](grade_ui_craft.mjs)):** Zero JS page errors + zero horizontal overflow at `1440×900` + executable click/selector capability parity + hard Rollback Veto + calibrated Masterwork convergence (messy) or restraint score (clean controls).

| Model | Bare Comp | Control Comp | **Skill Comp** | Paired $\Delta$ vs. Bare | Paired $\Delta$ vs. Control | Messy Comp (Bare / Ctrl / **Skill**) | Clean Restraint (Bare / Ctrl / **Skill**) |
| --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| `anthropic/claude-haiku-5.5` | 0.513 | 0.360 | **0.607** | **+0.094** | **+0.247** | 0.288 / 0.182 / **0.411** | 0.965 / 0.715 / **1.000** |
| `openai/gpt-6-luna` | 0.390 | 0.399 | **0.404** | **+0.014** | **+0.005** | 0.359 / 0.374 / 0.356 | 0.450 / 0.450 / **0.500** |
| `deepseek/deepseek-v4.1-flash` | 0.452 | 0.428 | **0.557** | **+0.105** | **+0.129** | 0.402 / 0.367 / 0.352 | 0.550 / 0.550 / **0.965** |
| **Pooled (n = 18 pairs)** | **0.452** | **0.396** | **0.523** | **+0.071** `[-0.040, +0.175]` | **+0.127** `[+0.006, +0.235]` | **0.350 / 0.308 / 0.373** | **0.655 / 0.572 / 0.822** |

- **Cost & integrity:** `$0.2593` total, `0` errors, `54/54` hard-pass (`100%` capability preservation, `0` JS errors, `0` Rollback Vetoes).
- **Two empirical lessons:**
  1. **Generic "polish" prompts make UIs louder and less restrained:** Length-matched generic frontend advice scored *worse* than bare (`0.396` vs. `0.452`) on both messy screens (`boldShare` median jumped `53.9% -> 63.4%`, `pxCageEnergy` `22.6 -> 25.5`) and clean controls (`0.572` vs. `0.655`). `ui-craft` prose beat control significantly (`+0.127`, 95% CI `[+0.006, +0.235]`), beat bare on every model (`+0.071`), and raised clean-screen restraint from `0.572` (control) / `0.655` (bare) to **`0.822`**.
  2. **Why the Playwright sensor exists:** Without running `scripts/ui-craft.mjs` in a feedback loop, blind one-shot CSS edits lowered messy `boldShare` (`53.9% -> 45.3%`) and `pxCageEnergy` (`22.6 -> 19.5`), yet **0/12** one-shot messy runs reached `STOP/POLISH` (`<=13.7%` bold). Models cannot eyeball rendered pixel/font budgets from raw HTML alone — proving why `ui-craft` pairs its prose with a closed-loop Playwright oracle.

---

## Reproducing

```bash
# Stage 1 (~$0.006)
python3 evals/trigger_eval.py --label reproduce

# Stage 2: skill-design (~$0.26 across 4 models)
PYTHONPATH=evals python3 evals/lift_skill_design.py

# Stage 2: waist-audit (~$0.22 across 3 models)
PYTHONPATH=evals python3 evals/lift_waist_audit.py

# Stage 2: ui-craft (~$0.26 across 3 models; --dry-run-oracle is $0)
PYTHONPATH=evals python3 evals/lift_ui_craft.py
```
