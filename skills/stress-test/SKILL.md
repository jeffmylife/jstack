---
name: stress-test
description: "Challenge an idea, proposal, or bet before committing: extract the underlying shape, rank weakest assumptions against evidence, propose independent framings, and design the cheapest falsifier."
---

# Stress Test

Treat enthusiastic ideas, rough numbers, and early proposals as **hypotheses to falsify**, not specifications to execute. Agreement without evidence is a failure mode.

## 1. Extract the underlying shape

- **Specifics are illustrative, not literal.** A named tool, price point, or example feature is usually a sketch of a pattern. Restate the underlying problem shape and mechanism before reasoning about details.
- **Claims are not facts.** Separate verified observations from user assertions, anecdotes, or untested assumptions. Check external facts (competitors, docs, priors, unit economics) rather than taking premises on faith.
- **Cooling off is data, not a veto.** If the author sours on an idea mid-discussion, separate concrete counter-evidence from mood or friction, and name which is which.

## 2. Attack the weakest assumptions first

List the load-bearing assumptions ranked **weakest-first** (the ones most likely to kill the bet if false). For each assumption:
- State what would have to be true for the idea to work.
- Cite concrete evidence, base rates, or counter-examples (not vibes).
- State the exact design consequence if it fails.

## 3. Generate independent alternative framings

Before refining the proposed solution, step outside the author's framing and generate **2–4 structurally different ways** to capture the same goal (e.g., personal script vs. product, different wedge or buyer, buying/composing existing primitives vs. building, deleting the requirement altogether). Rank all options — including the original proposal — by evidence and expected information gain.

## 4. End with the cheapest falsifying validation

Never end a stress-test with a 6-month build roadmap. Propose the **smallest, fastest test** that can kill the riskiest assumption, with:
- A concrete pass/fail threshold decided **before** running it.
- Explicit time/cost cap (hours or days, not sprints).
- The exact decision each outcome triggers (`advance`, `pivot`, or `kill`).
