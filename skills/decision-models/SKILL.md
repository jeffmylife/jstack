---
name: decision-models
description: "Refactor brittle heuristics or slow LLM loops into sub-second workflows combining parallel typed decision-model primitives (choice, boolean, score — e.g. Jev), cheap LLMs, and code vetoes."
---

# Decision-Model Workflows (System One + Code Veto + Cheap LLM)

Use typed decision models (System One models such as Jev that return calibrated probabilities over `choice`, `boolean`, and `score` primitives) to simplify two opposite failure modes:
- **Brittle heuristics in code** (regexes, keyword tables, fragile scoring formulas, nested `if/else` routers) that break on real-world phrasing.
- **Slow, expensive multi-turn LLM loops** burning generative tokens and fragile JSON parsing on classification, gating, routing, or triage.

## 1. The three-layer instantaneous pattern

Split an agentic workflow into three clean layers instead of one monolithic prompt or brittle script:

1. **Parallel System One (`choice` / `boolean` / `score`):** Pack all independent state questions (intent choice, safety/precondition booleans, urgency/quality scores) into **one parallel decision call** over shared state. Text, structured JSON, and supported images (PNG/JPEG) pass directly with no intermediate captioning step — returning calibrated probabilities in ~250–400 ms at fractions of a cent and zero JSON-parse errors.
2. **Deterministic code veto & state machine:** Application code owns state transitions, impossible-action vetoes, rate/budget bounds, and **margin/entropy gating** (`margin = P(top1) - P(top2)`). Execute confident branches immediately; escalate or abstain only on the ambiguous tail (`margin < τ`).
3. **Cheap fast LLM (generation & tail synthesis only):** Invoke a small fast generative model *only* when free-form prose, complex extraction, or candidate-action synthesis is required (or escalate to a frontier model solely on low-margin tail cases).

## 2. Where this pattern shines (audit existing code for these shapes)

- **Multi-step agent triage & branching:** Replace multi-turn ReAct loops that mostly classify state, check preconditions, and pick the next state-machine transition.
- **Realtime / voice / UI control:** Cheap fast LLM proposes candidate actions; parallel decision primitives verify slot/safety booleans; deterministic code vetoes impossible transitions before execution.
- **Fuzzy filters & scoring tables:** Replace keyword lists, regex routers, and hand-tuned lead/alert/moderation/support scoring rules with calibrated `boolean` + `score` calls.
- **Multimodal & visual routing:** Direct image-in-state classification or quality gating without a separate vision-to-text LLM hop.
- **Semantic routing & pre-filtering:** Sub-second candidate reranking or catalog routing with continuous margin and conditional entropy signals.

## 3. Guardrails & honest limits

- **Pin model versions:** Always pin an explicit version (e.g., `typesafe-ai/jev-1.14.0`, never a floating alias) so calibrated decision thresholds do not silently drift.
- **Never skip the deterministic veto:** Decision probabilities are signals, not hard guarantees — enforce invariants, schema checks, and impossible-action blocks in code.
- **Calibrate thresholds on held-out data:** Measure cost, abstention rate, and false-action harms against a simple deterministic baseline and a cheap LLM baseline on identical inputs. Watch for range restriction and over-applied text profiles.
- **Know when not to use it:** Not for open-ended prose generation, multi-hop code synthesis, or open-world tool discovery — keep those in generative models.
- **Log decisions and record a deletion condition:** Record probabilities, margins, and escalations so you can re-check whether a newer/cheaper unified model makes the separate decision hop redundant.
