# JStack Evals

Empirical evaluation harness for JStack, split into two stages:

1. **Stage 1 — Fast Trigger Geometry (`trigger_eval.py`, ~$0.01–$0.03/run):**
   - Evaluates the full `skills/*/SKILL.md` catalog (+ `none`) in one pinned decision-model call per prompt (`choice` distribution for decision margin & conditional routing entropy $H(S \mid x)$ + independent `boolean` per skill for false-positive leakage).
   - Uses a cross-domain, domain-family-split prompt suite ([suites/jstack_v1_triggers.jsonl](suites/jstack_v1_triggers.jsonl)) covering `direct`, `paraphrase` (jargon-free), `confuser` (sibling boundary), and `hard_negative` (keyword trap) slices across `dev` and `ood_heldout` domain families.
2. **Stage 2 — Deterministic Behavioral Lift (`lift_skill_design.py`, `lift_waist_audit.py`):**
   - Paired `(bare vs. length-matched control vs. skill)` evaluation on committed, public-reproducible datasets under [`evals/datasets/`](datasets/) scored by 100% deterministic oracles (pinned Jev on hidden held-out prompts; `waist_audit.py` + Python AST security invariants).
   - Full results, confidence intervals, cost ledger, and honest caveats live in [`evals/REPORT.md`](REPORT.md).

## Quick start

```bash
chmod +x evals/trigger_eval.py
python3 evals/trigger_eval.py --label v1-baseline
```

Reads `AI_GATEWAY_API_KEY` from the environment (or `~/.keys/AI_GATEWAY_API_KEY`), uses zero external dependencies (Python 3.9+ stdlib), writes full details to `evals/results/trigger_eval_latest.json`, and appends summary rows to `evals/results/ledger.jsonl`.
