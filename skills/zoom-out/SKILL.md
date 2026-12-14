---
name: zoom-out
description: "Reframe a recurring bug or tactical code patch by inspecting sibling paths in an existing repo for overfitting and missing abstractions, plus a clean-slate rethink (not AI harnesses or PR reviews)."
---

# Zoom Out

Step back from the immediate bug, fix, or feature — do **not** stop at tactical root cause, and never settle for "this looks good, just add a small tweak." Treat what just happened as evidence that the mental model or abstraction may be wrong.

Before answering, inspect the codebase for other places with the same shape (older vs. newer subsystems, sibling channels, overlapping rules/jobs, competing state models). Ground every point in concrete files and behavior, never generic platitudes.

Answer sharply across six lenses:

1. **What is this really an instance of?** Name the broader failure class or system tension underneath the symptoms.
2. **Are we overfitting to this single instance?** Check whether the proposed fix, schema, or workflow only fits today's repo, caller, or pet example — and name two or three distinct use cases in the same class where it would break or feel awkward.
3. **How do the best systems eliminate this?** Ask honestly: *do mature systems that solved this problem even have this bug, or did a better primitive make it unrepresentable?* Compare the current design against a battle-tested architecture.
4. **Missing or leaky abstraction:** Where does the current model force special cases, opt-in safety, conventions hoping for compliance, or duplicate mechanisms? Call out collisions or blind spots in sibling code paths.
5. **The clean-slate ("boil the ocean") take — mandatory:** Even if the tactical fix is sound, pitch at least one radical or uncomfortable idea: *if we threw away the legacy baggage and started from scratch, what inversion, deleted concept, or rewritten core primitive would erase this entire category of problems?* Do not self-censor for scope or effort.
6. **Now vs. later:** Draw a crisp line between any small, high-leverage change worth folding into the current change versus bigger architectural bets worth deciding separately.
