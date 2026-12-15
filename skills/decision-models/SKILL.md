---
name: decision-models
description: "Refactor brittle heuristics or slow LLM loops into sub-second workflows combining parallel typed decision-model primitives (choice, boolean, score — e.g. Jev), cheap LLMs, and code vetoes."
---

# Decision-Model Workflows (System One + Code Veto + Cheap LLM)

Use typed decision models (System One models such as Jev that return calibrated probabilities over `choice`, `boolean`, and `score` primitives) to simplify two opposite failure modes:
- **Brittle heuristics in code** (regexes, keyword tables, fragile scoring formulas, nested `if/else` routers) that break on real-world phrasing.
- **Slow, expensive multi-turn LLM loops** burning generative tokens and fragile JSON parsing on classification, gating, routing, or triage.

## 1. The three-layer instantaneous pattern

Map each part of the workflow to the cheapest layer that owns it:

| Signal / sub-problem | Layer | Why |
| --- | --- | --- |
| Fuzzy intent, routing, safety/slot checks, rubric scoring, direct image triage | **1. Parallel System One (`choice` / `boolean` / `score`)** | One parallel call (~250–400 ms, fractions of a cent, zero JSON-parse errors, native text/JSON/PNG/JPEG state). |
| Hard invariants, impossible transitions, spend/rate bounds, margin gating | **2. Deterministic code veto & state machine** | Zero latency; executes high-margin decisions immediately and escalates only the ambiguous tail (`margin = P(top1) - P(top2) < τ`). |
| Free-form prose, complex extraction, candidate action synthesis, low-margin tail | **3. Cheap fast LLM (or frontier on tail)** | Runs *only* where generation or deep reasoning is genuinely needed. |

## 2. Where this pattern shines (audit existing code for these shapes)

- **Multi-step agent triage & branching:** Replace multi-turn ReAct loops that mostly classify state, check preconditions, and pick the next state-machine transition.
- **Realtime / voice / UI control:** Cheap fast LLM proposes candidate actions; parallel decision primitives verify slot/safety booleans; deterministic code vetoes impossible transitions before execution.
- **Fuzzy filters & scoring tables:** Replace keyword lists, regex routers, and hand-tuned lead/alert/moderation/support scoring rules with calibrated `boolean` + `score` calls.
- **Multimodal & visual routing:** Direct image-in-state classification or quality gating without a separate vision-to-text LLM hop.
- **Large-catalog semantic routing (Retrieve → Rerank → Margin-Escalate):** At `1K–20K+` tools or skills, use **dense/hybrid retrieval (Top-20) → single parallel System-One `choice` rerank (with explicit `NONE`) → deterministic code margin gate (`m = P1 - P2 < τ`) escalating only the ~15% ambiguous tail to a cheap LLM**. This beats deep multi-hop alphabetical decision-model trees by `+11–15 pp` at `5.1×` fewer tokens; margin strongly concentrates errors (AUROC `0.927`: `15.3%` tail holds `85.7%` of errors, yielding `99.1%` accuracy on the `84.8%` fast path and `96.3%` overall at `41.5×` lower cold / `5.5×` lower warm cost than flat fast-LLM routing at `N = 1,000`).

## 3. What does NOT work (avoid these traps)

- **Bad:** Trusting raw decision probabilities directly on irreversible actions (`if p_approve > 0.5: execute()`) or calling a floating model alias (`jev`).
- **Good:** Pin the exact model version (e.g., `typesafe-ai/jev-1.14.0`), pass state + parallel questions in one batch, enforce hard preconditions in a deterministic veto function, and escalate low-margin cases (`margin < τ`).
- **Wrong fit:** Open-ended prose generation, multi-hop code synthesis, or open-world tool discovery — keep those in generative models.
- **Baseline discipline:** Always benchmark simple deterministic code (regex/BM25) and dense embeddings before shipping neural body pruners or multi-hop decision-model trees — simple structural or retrieval first stages routinely beat pure neural hierarchies on both accuracy and token cost.
- **Calibration & lifecycle:** Always calibrate thresholds on held-out data (watch for range restriction and over-applied text profiles) against both a simple deterministic baseline and a cheap LLM baseline. Log probabilities, margins, and escalations, and record a deletion condition if a cheaper unified model later dominates.
