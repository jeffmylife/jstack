---
name: experiments
description: "Design and audit empirical evaluations and benchmarks with pre-registration, matched controls, held-out out-of-domain splits, paired statistics, output integrity checks, and honest reporting."
---

# Experiments

Treat agent, prompt, and system evaluations like real empirical science — not demo cherry-picking.

## 1. Pre-register before spending budget

Write a short pre-registration *before* running paid evals or inspecting test outcomes:
- **Primary hypothesis & falsifier:** What exact result would prove the idea *failed*?
- **Exact arms & matched controls:** Compare apples to apples (same token/cost/length budget, same model pins, length-matched or neutral control arms so formatting or verbosity doesn't confound the signal).
- **Splits & anti-overfitting:** Separate `dev` (used to iterate) from `held-out` (touched only for final scoring), and include **out-of-domain / unseen task families** so results aren't overfit to one repo, prompt phrasing, or narrow benchmark slice.
- **Budget & sample size:** State `N`, replicates, estimated cost, and stopping rule up front.

## 2. Protect measurement integrity

- **Pin everything:** Exact model IDs, reasoning/thinking settings, temperatures, corpus commit SHAs, and prompt versions.
- **Audit raw outputs before aggregating:** Inspect parse errors, empty responses, `finish_reason == "length"` thinking-token truncations (where reasoning tokens consume `max_tokens`), timeouts, and silent fallbacks. Never silently drop failures or treat `N/A` / missing denominators as `0%` or `100%`.
- **Prevent leakage:** Keep ground-truth labels, rubrics, architectural hints, and test fixtures out of the user prompt and system under test; check for training-corpus absorption using a synthetic or unindexed control alongside public benchmarks.

## 3. Analyze with paired statistics

- Report **paired differences** on identical items with bootstrap or exact 95% confidence intervals — plus **bare baseline** and **headroom capture** $\Delta / (1 - \text{bare})$ stratified across **both fast and flagship tiers** (not single pooled averages).
- Check sensitivity to order/permutation drift, latency, and dollar cost — track the **cost–quality Pareto frontier**, not accuracy alone.
- Keep an append-only ledger of every run (parameters, cost, error counts, raw artifacts) so nothing is selectively discarded.

## 4. Report honestly

Lead with the primary pre-registered result, including null or negative outcomes. Label any post-hoc slicing or exploratory findings explicitly as **exploratory**, never as confirmed hypotheses.
