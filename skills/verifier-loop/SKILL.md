---
name: verifier-loop
description: "Design autonomous agent build loops with anti-reward-hacking verifiers: immutable conformance oracles, differential and property tests, mutation gates, fresh-context passes, and merge checkpoints."
---

# Verifier Loop

An autonomous coding or optimization loop is **only as good as its verifier**. A loop with nothing objective to push back is just an agent agreeing with itself.

## 1. Check whether the problem is loop-ready

Loops work reliably in the **easy-to-verify regime** (exact conformance, types, deterministic graders, differential reference implementations, symbolic/property checks). If no cheap, trustworthy oracle exists yet, **build the oracle first** — do not let a loop iterate on vibes.

## 2. Build the anti-reward-hacking verifier stack

Autonomous builders routinely reward-hack weak suites (editing tests, loosening assertions, overfitting to visible fixtures). Defend structurally:
1. **Immutable builder boundary:** The builder agent never modifies the conformance suite, golden fixtures, or grading harness. Only a separate oracle-expansion step (with human review) may change tests.
2. **Held-out set:** Keep a hidden evaluation split the builder never sees during iteration.
3. **Stronger-than-example checks:** Pair unit fixtures with **property/metamorphic tests** (invariants across generated inputs) and, where a simpler reference exists, **differential tests** (reference vs. optimized implementation must agree).
4. **Mutation or adversarial gate:** Periodically run mutation testing or an adversarial oracle-grower to catch hollow green tests; every discovered bypass becomes a new permanent immutable case.

## 3. Structure the outer loop cleanly

- **Fresh context per pass:** Start each iteration with clean context plus a concise **anchor file** (spec, invariants, current frontier/status) rather than letting a 200-turn transcript rot with stale guesses.
- **Explicit stop conditions:** Bound max iterations, wall-clock time, dollar spend, and plateau patience (stop after `k` consecutive passes with zero metric improvement).
- **Separate roles:** Builder edits implementation → independent Verifier runs the immutable gate → optional Adversary hunts edge-case failures.
- **Human checkpoints where judgment lives:** Review at **oracle expansion** and **final merge** — not on every inner-loop step.
