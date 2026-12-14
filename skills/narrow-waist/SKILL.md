---
name: narrow-waist
description: "Design late-bound AI runtimes where agents author code, workflows, or apps behind one governed door: three Rice capability tiers, decidable policy-as-data, computed views, and bounded effects."
---

# Narrow-Waist Architecture (Late Binding with Guarantees)

When a model can author behavior on demand, the core architectural question is **where the freeze line sits**: fix behavior as late as you can afford, enforce every hard promise at one narrow waist, and route anything that needs first-class runtime support through that waist.

Three principles sit beneath every decision:

1. **Freeze only what has to hold.** Separate the hard scaffold (**plumbing & guarantees**: authority, audit, spend, isolation, undo) from fluid **late-bound behavior** (code, views, and rules the model writes and updates).
2. **Data is the code.** A small generic runtime executes versioned rows the model writes; every guarantee lives at the narrow door effects cross.
3. **Hard-code the envelope, not the path.** Code enforces bounds (budget, pace, quiet hours, who may read or act); the model picks the path inside them.

## Three capability tiers (why Rice's theorem splits the stack)

Rice's theorem: no static checker can decide interesting semantic properties of an arbitrary program. Give each problem the **least authority it needs**, in three tiers:

| Tier | What it is | Typical shape |
| --- | --- | --- |
| **1. Pure code (0 effects)** | Deterministic functions that read only their input and return a host-checked result. No ambient state, I/O, clock, or randomness. | **Verifiers & evaluators as code:** eval graders, validation checks, pricing or scoring hooks — run in a fast pure-mode sandbox with strict CPU and result-size caps. |
| **2. Effect-bounded code subset** | A language models already write well, stripped of ambient authority, statically gated at save time, and metered at runtime through one door. | **Agent-authored programs & sandboxes:** constrained interpreter or isolated container (memory/CPU/time caps, shimmed & journaled clock/randomness, no ambient credentials, proxy-only egress). Closed generated type definitions + **conservatively closed save gate** (refuse anything it cannot statically resolve) + **one governed door** (proxy, policy engine, spend/rate limits, journal, approvals) + proof on real runs (dry-run, shadow, replay). |
| **3. Decidable policy-as-data** | Deliberately non-Turing-complete so equivalence, non-widening, and caching are statically decidable. | **The door itself:** declarative policy engines (e.g., Cedar with symbolic verification and exact caching) and closed-vocabulary store/permission schemas where widening is computed, never merely described. |

## Rules

1. **A promise that needs the program's cooperation is not a promise.** If access, audit, spend, dedupe, rate limits, or undo only hold when generated code (or a prompt) behaves politely, move the promise to the door.
2. **First-class runtime support must cross the door.** Make it a declared effect or primitive (e.g., a journaled `step()` or typed store schema), never a convention. An annotation can name a box; it can never add one.
3. **People never read code; compute the picture from it.** Render a graph, form, or table directly from the stored program with real runs overlaid so the view cannot disagree with the code. Edits go through the agent and owner approval.
4. **The model writes permissions; only a person grants them.** Grants are fixed at creation, and automated or agent-proposed edits may only narrow them unless a human approves a widening.
5. **One sandbox, one door, reused.** New agent-authored code reuses the same guest runtime, static save gate, and governed proxy — never a second interpreter, checker, or credential path.
6. **Policy is data.** Who may do what, fail-closed defaults, data catalogs, and changing thresholds are versioned rows in your policy/data store — never constants or env-var flags in a deploy. A thousand tenants = a thousand rows.
7. **Fixed code is a cache, not a commitment.** When cost or latency forces frozen behavior, have the model write it, store it as a versioned row, and log the deletion condition so a better model can rewrite or delete it without a deploy.

## Before adding a step type, builder, tool, or flag

- **Count the tail:** which real requests fall outside this fixed menu on real data? If you can't count, say so.
- **Check the door first:** can the model write this against existing declared effects (or in pure mode)? If an effect is missing, add the effect, not the feature.
- **Audit every promise:** enforced at the door, or relies on the program/prompt behaving? Every "relies" is a design bug.
- **Name the proof before building:** replay of real runs or a graded task with deterministic checks.

## Check before claiming it's bounded

- Guest CPU limits don't bound wall-clock time waiting on external calls. Bound loops and event-driven work via pace caps, daily/run limits, and spend budgets on every execution path.
- Watch effect breadth: a single open-ended effect (like free-text SQL or arbitrary shell/HTTP) can have unbounded reach — pair it with a governed data catalog or scoped allowlist at the door so the boundary actually holds.
