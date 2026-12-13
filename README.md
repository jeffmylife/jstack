# JStack

A personal, curated, harness-agnostic collection of high-lift [Agent Skills](https://agentskills.io) — inspired by `pstack`.

## Philosophy

- **Durable taste & local truth over decaying scaffolding.** Skills should encode judgment, architecture principles, interaction protocols, or private truth that *gains* leverage as models get stronger — not defensive checklists that turn net-negative on frontier reasoning models.
- **Minimal surface area, crisp triggers.** A skill's `(name, description)` is a semantic trigger, not documentation. Keep skills short, non-overlapping, and low-entropy across the catalog.
- **Harness-agnostic by default.** Plain `skills/<name>/SKILL.md` Markdown with zero lock-in to Claude-specific frontmatter, proprietary artifact APIs, or one agent CLI. Works across Claude Code, Codex, T3 Code, Cursor, Gemini CLI, OpenCode, and Antigravity.
- **Empirically audited.** Every skill earns its tokens against the bare model and is checked for routing entropy and false-positive leakage against its siblings (see [`skill-design`](skills/skill-design/SKILL.md)).

## Install

Once published to `github.com/jeffmylife/jstack`:

```bash
# Install the full collection
npx skills add jeffmylife/jstack

# Install a single skill
npx skills add jeffmylife/jstack --skill bitter-lesson
```

## Skills

| Skill | Lines | When to use |
| --- | ---: | --- |
| [`skill-design`](skills/skill-design/SKILL.md) | 42 | Author, audit, and empirically benchmark `SKILL.md` triggers, catalog routing entropy, collisions, and behavioral lift. |
| [`bitter-lesson`](skills/bitter-lesson/SKILL.md) | 54 | Design AI-native systems with judgment in the model, pure verifiers, effect-bounded code behind one governed door, and decidable policy-as-data. |

## Proposed Additions (Local Review Queue)

Candidates discovered on this machine for review before the first public push (not yet added to `skills/`):

| Candidate | Source | Fit | Notes |
| --- | --- | --- | --- |
| `zoom-out` | `~/Projects/knowledge-base/.claude/skills/zoom-out` | **Strong yes** | 16 lines, harness-agnostic, high-lift 5-lens reframing + mandatory clean-slate take. Currently stranded inside `knowledge-base` despite being general-purpose engineering. Check trigger boundary vs. `bitter-lesson`. |
| `grill-me` | `~/.claude/skills/grill-me` | **Yes (check attribution)** | 10 lines, harness-agnostic one-at-a-time decision-tree interrogation with recommended answers + codebase lookup. Check origin/attribution (Matt Pocock pattern) and boundary vs. `zoom-out`. |
| `swipe-review` | `~/.claude/skills/swipe-review` | **Hold / generalize** | Great decision-deck + contradiction-reconciliation workflow, but currently tied to a personal `claude.ai/artifact/...` URL, Claude `ArtifactData`, and personal references. Worth generalizing to a local harness-agnostic reviewer later. |

## Catalog Hygiene

Before adding or editing a skill:

1. Verify it passes the **lift test** (durable taste/protocol vs. model-specific scaffolding).
2. Check for **structural collisions** with sibling skills before wordsmithing.
3. Run [`skill-design`](skills/skill-design/SKILL.md)'s fast decision-model check (`choice` routing entropy $H(S \mid x)$ + independent `boolean` leakage) across the full roster.

## License

[MIT](LICENSE)
