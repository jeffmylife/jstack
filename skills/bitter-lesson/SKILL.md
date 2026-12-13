---
name: bitter-lesson
description: How to encode behavior as data in AI-native systems — pure code verifiers, effect-bounded code behind one governed door, and decidable policy-as-data. Use before designing anything people or an agent customise (builders, step types, rules engines, tools, schedules, config flags, pages, or stores), or when asked whether a design is "bitter lesson pilled".
---

# The bitter lesson, as an architecture

Three principles sit beneath every decision here:

1. **Judgement in the model.** Code moves data (**plumbing**) and keeps promises (**guarantees**). The model decides what matters, what to do, and when (**judgement**). Hand-written heuristics stay as smart as the day you wrote them; a capable model with context and tools improves every generation without a deploy.
2. **Agent first.** If a person could get it by asking the agent, don't build it as a feature — build what the agent needs to do it well (the data, the access, the primitive).
3. **Data is the code.** A small generic runtime executes versioned rows the model writes; every guarantee lives at the narrow door effects cross.

## Three capability tiers (why Rice's theorem splits the stack)

Rice's theorem: no tool can decide interesting properties of an arbitrary program. So give each problem the **least authority it needs**, in three tiers:

| Tier | What it is | Typical shape |
| --- | --- | --- |
| **1. Pure code (0 effects)** | Deterministic functions that read only their input and return a host-checked result. No ambient state, I/O, clock, or randomness. | **Verifiers & evaluators as code:** eval graders, validation checks, pricing or scoring hooks — run in a fast pure-mode sandbox with strict CPU and result-size caps. |
| **2. Effect-bounded code subset** | A language models already write well, stripped of ambient authority, statically gated at save time, and metered at runtime through one door. | **Agent-authored programs & sandboxes:** constrained interpreter or isolated container (memory/CPU/time caps, shimmed & journaled clock/randomness, no ambient credentials, proxy-only egress). Closed generated type definitions + **conservatively closed save gate** (refuse anything it cannot statically resolve) + **one governed door** (proxy, policy engine, spend/rate limits, journal, approvals) + proof on real runs (dry-run, shadow, replay). |
| **3. Decidable policy-as-data** | Deliberately non-Turing-complete so equivalence, non-widening, and caching are statically decidable. | **The door itself:** declarative policy engines (e.g., Cedar with symbolic verification and exact caching) and closed-vocabulary store/permission schemas where widening is computed, never merely described. |

## Rules

1. **Hard-code the envelope, not the path.** Code sets bounds (budget, pace, quiet hours, who may read or act); the model picks the path inside them.
2. **A promise that needs the program's cooperation is not a promise.** If access, audit, spend, dedupe, rate limits, or undo only hold when generated code (or a prompt) behaves politely, move the promise to the door.
3. **First-class runtime support must cross the door.** Make it a declared effect or primitive (e.g., a journaled `step()` or a typed store schema), never a convention. An annotation can name a box; it can never add one.
4. **People never read code; compute the picture from it.** Render a graph, form, or table directly from the stored program with real runs overlaid so the view cannot disagree with the code. Edits go through the agent and owner approval.
5. **The model writes permissions; only a person grants them.** Grants are fixed at creation, and automated or agent-proposed edits may only narrow them unless a human approves a widening.
6. **One sandbox, one door, reused.** New agent-authored code reuses the same guest runtime, static save gate, and governed proxy — never a second interpreter, checker, or credential path.
7. **Policy is data.** Who may do what, fail-closed defaults, data catalogs, and changing thresholds are versioned rows in your policy/data store — never constants or env-var flags in a deploy. A thousand tenants = a thousand rows.
8. **Fixed code is a cache, not a commitment.** When cost or latency forces frozen behavior, have the model write it, store it as a versioned row, and log the deletion condition so a better model can rewrite or delete it without a deploy.

## Before you build a menu, step type, tool, or flag

- **Count the tail:** which real requests fall outside this menu on real data? If you can't count, say so.
- **Check the door first:** can the model write this against existing declared effects (or in pure mode)? If an effect is missing, add the effect, not the feature.
- **Audit every promise:** enforced at the door, or relies on the program/prompt behaving? Every "relies" is a design bug.
- **Check for hidden judgement:** thresholds, keywords, regexes, or hardcoded schedules belong in the model with context — not in application code.
- **Name the proof before building:** replay of real runs or a graded task with deterministic checks.

## The deletion test

Ask of any decision or scaffolding in code:

- If the next model were ten times smarter and cheaper, would we delete this? If yes, it's scaffolding: keep it thin, log its decisions so the agent can inspect them, and record the deletion condition.
- Could the agent change this behavior if the user asked it to? If not, and it isn't a guarantee, it's in the wrong place.
- If it decides wrongly, can the agent see that it did, and why?

## Check before claiming it's bounded

- Guest CPU limits don't bound wall-clock time waiting on external calls. Bound loops and event-driven work via pace caps, daily/run limits, and spend budgets on every execution path.
- Watch effect breadth: a single open-ended effect (like free-text SQL or arbitrary shell/HTTP) can have unbounded reach — pair it with a governed data catalog or scoped allowlist at the door so the boundary actually holds.
