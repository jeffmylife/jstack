---
name: bitter-lesson
description: "Decide whether agent pipelines, multi-agent chains, CRUD tool catalogs, or fixed product menus are decaying scaffolding to remove or ablate as models improve (not runtime sandboxes or test loops)."
---

# The Bitter Lesson (Harnesses, Product & UX)

General methods that leverage model capability and compute consistently beat hand-crafted heuristics, rigid pipelines, and brittle workflows. Human-coded scaffolding helps today's weaker model, plateaus quickly, and becomes a ceiling on the next generation.

## 1. Agent harnesses & tool design

- **Specify outcomes, not fixed procedures.** Avoid smuggling cognitive decisions into architecture as fixed routers, multi-step state machines, rigid role-agent graphs, or separate summarizers unless measured scores prove they beat a simpler loop.
- **Prefer a few general primitives + readable data.** A small set of composable tools (shell, files, search, SQL/API over a well-documented schema) beats 20 fine-grained CRUD wrappers that constrain reasoning. Spend human effort making the underlying data, errors, and schemas legible.
- **Let the model fetch context instead of pre-loading it.** Pre-stuffed prompts and brittle retrieval heuristics go stale fast; give the model clean discovery primitives and inspectable state.
- **Build what makes more compute useful.** Graders, replayable logs, deterministic verifiers, and feedback loops compound with stronger models; prescriptive guard-rails decay.

## 2. Product & UX ("Agent-first")

- **Don't build a menu for what an agent can compose.** Before building a drag-and-drop builder, step-type catalog, config-flag matrix, or hand-tuned rules UI, ask whether a user could get a better result by asking the agent — and build the underlying data, access, and primitives instead.
- **Invest UI craft in legibility, trust, and recovery — not rigid forms.** Users still need clear previews, computed views of live state, diff/approval surfaces, undo, and visibility into what the agent did and why.
- **Watch for hidden judgement in product code.** Hardcoded thresholds, keyword lists, regexes, ranking weights, or fixed schedules belong in the model with context (or versioned data), not frozen in application logic.

## 3. The Sweet Lesson (where human craft still compounds)

Compute does not substitute for everything. Spend durable engineering effort on:
- **Guarantees & boundaries:** permissions, legality, isolation, audit, and reliability (pair with `narrow-waist` when designing governed runtimes).
- **Interfaces & taste:** fast feedback loops, legibility, low-friction human-in-the-loop review, and clear mental models.
- **Total cost & latency economics:** when cost or latency forces a fast heuristic or frozen cache, keep it thin, observable, and easy to replace.
- **Evals & graders:** defining *what good looks like* is the durable asset as models improve.

## 4. The Deletion & Ablation Test

Before keeping or adding any harness component, prompt rail, or product shim, ask:
1. **Is this making a decision the model should make?**
2. **What specific current model weakness does it cover, and what is its deletion condition?** (If it's a shim, keep it thin, isolated from framework abstractions, and log its decisions so the agent can inspect failures.)
3. **Could the agent adapt this behavior if the user asked?** If not, and it isn't a hard guarantee, it is likely in the wrong layer.
4. **The honest test:** remove the structure, re-run your graded tasks on the current frontier model (and fast tier), and decide from the scores — never from memories of what older models needed. Empirically, generic checklists and scaffolding regularly turn **net-negative** once bare competence passes ~80%.
