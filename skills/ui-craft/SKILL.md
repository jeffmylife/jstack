---
name: ui-craft
description: "Audit and refine web UI visual complexity, framing, disclosure, and rendering physics using the bundled Playwright pixel/DOM analyzer, culprit localizer, and rollback-veto loop."
---

# UI Craft

Turn empirical pixel/DOM perception physics into a repeatable, anti-Goodhart UI improvement loop for complex web interfaces. Vision models estimate "busyness" poorly; the bundled Playwright tooling supplies exact rendered contrast, visual cage energy, offending CSS selectors, local object-closure pixel support, and hard rollback vetoes.

Bundled tooling in this skill directory:
- `scripts/ui-craft.mjs` — unified CLI (`audit`, `compare`, `decide`, `physics`, `diff`, `self-test`) backed by the frozen 61-app reference pool (`data/reference-61.json`).
- `scripts/sensor-core.mjs` & `scripts/playbook-engine.mjs` — `1440×900@1x` DOM+pixel sensor, automatic box-in-box wrapper & bold/CTA culprit localizer, automatic sibling object-closure veto, and annotated overlay renderer (`annotated.png`).
- `scripts/probe-ui.mjs` & `scripts/diff-metrics.mjs` — P0 broken-physics compiler (pixel-sampled APCA contrast, overflow, keyboard `Tab` focus-ring pixel diff, `<24px` mobile touch targets, WCAG 2.x AA, capability contracts).

> **Honest scope:** Deterministic sensors catch framing inflation, emphasis bloat, lost local contours, and broken rendering physics (`11.1%` alarm rate across 27 admired reference apps; `88.9%` get `STOP` or optional `POLISH`). They do **not** measure brand taste, task frequency ($p_i$), or error harm ($w_i$) — verify real task completion and refusal/cancel paths on populated states.

## 1. Signal → Action Routing

| Observed Signal | Operator | Smallest Safe Edit | Stop Condition |
| :--- | :---: | :--- | :--- |
| `(Bold > 13.7% or Loud > 4.1%) & Infl3 > 68.6`, or `≥ 4–5` competing solid/black CTAs | **`E` · Emphasis** | Quiet competing promotional/secondary fills and demote metadata bold (`dt`, nav chrome, badges) using `culprits.bold` & `culprits.primaries`. Freeze layout & borders. | `≤ 1` competing solid primary per decision zone; inspect any bold drop `< 1.5%`; keep danger/warning cues legible. |
| `Cage > 46.4`, or `(Cage > 27.1 & Rules > 22.9k)`, or `(Cage/Rules > Q3)` + auto-detected `culprits.wrappers` | **`S` · Structure** | Remove one redundant outer card/board perimeter (`W1..Wn` on `annotated.png`) while keeping 1 crisp local contour on each discrete child object. | No duplicate outer wrapper remains, or first loss of local grouping. **No global cage floor.** |
| Local depth ratio `< 2.0` (jumps `>` local), `n1 > 33 & ratio < 1.72`, or setup precedes returning work | **`D` · Disclosure** | Keep the returning-user working object at depth 1; move one infrequent/setup flow behind a single in-context opener restoring selection, scroll, and focus on close. | Zero missing capabilities, zero hidden daily filters, zero context loss. |
| No multi-signal operator fired | **`POLISH` / `STOP`** | **Make zero edits.** Healthy complex UIs (GitHub PR, TradingView, Grafana, Vega) land here by default. | Reopen only on a verified user-task defect or P0 physics bug. |

## 2. Hard Rollback Veto (Runs Before & After Every Edit)

Exit code `2` (`STOP / ROLLBACK`) overrides every aesthetic metric. Revert immediately if any change introduces:
1. **Missing capability** — any filter, sort, row action, search input, or data field deleted to lower counts.
2. **Deeper protected action** — any daily or high-consequence action (approve, deny, pause, revoke, retry, daily filter) pushed below depth 1.
3. **Broken local object closure** — auto-tracked sibling cards/stages/tiles (or explicit `--objects`) collapse below paired pixel side support (`100% → 0%` floaty overshoot).
4. **Bleached figure-ground contrast** — whitening a dark landmark topbar (`topΔL* ≥ 30 → < 12`), washing rich semantic status/verb badges into pale pastels (`ΔL* ≥ 18 → < 12`, `C < 0.06`), or dimming primary text `signalLc` (`< 65` or `−18+` drop).
5. **Zero-bold strip** — `boldShare` drops to `0%` after starting `> 0%`.
6. **P0 physics regression** — horizontal overflow, unreadable pixel-sampled APCA contrast, invisible keyboard focus ring, occluded control, `<24px` mobile target, or JS/WCAG AA error.

## 3. Verification Loop (Bounded ≤ 3 Rounds)

```bash
# 1. Audit baseline A (zero-flag: locates bold/wrapper/CTA culprits + writes annotated.png)
node scripts/ui-craft.mjs audit http://localhost:3000/app --out ./ux-audit/A
# Add --storage-state ./auth.json for logged-in apps, --graph for safe in-context depth probe

# 2. If verdict is STOP or POLISH and no task defect exists, STOP (zero edits).
#    Otherwise inspect annotated.png + culprits and apply ONE reversible edit (E, S, or D).

# 3. Compare A -> B (automatically re-checks A's sibling object contours; exits 2 on veto)
node scripts/ui-craft.mjs compare ./ux-audit/A/report.json http://localhost:3000/app --out ./ux-audit/B

# 4. Run P0 broken-physics check on desktop + mobile before shipping
node scripts/ui-craft.mjs physics --url http://localhost:3000/app --name app --out ./ux-audit/p0
```

Zero-browser CI/script triage: pipe `{ boldShare, loudControlShare, pxRuleLen, pxCageEnergy }` JSON into `node scripts/ui-craft.mjs decide`.

## 4. What Does NOT Work (Empirically Falsified Shortcuts)

- **Deleting controls or burying daily filters in dropdowns** to lower counts — fails capability parity and hurts task completion.
- **Dissolving card/stage surfaces into thin horizontal rules** to chase low global `Cage` — destroys local objecthood (`0%` paired side support) and triggers `STOP / ROLLBACK`.
- **Bleaching dark anchor chrome or semantic status/verb badges into pale pastels** to shave `Cage` or fix APCA — kills 1-second scan contrast. Keep strong figure-ground anchors and darken semantic badge fills to rich high-contrast inks (`Lc ≥ 65` with white text) while stripping only redundant row floods, outer wrappers, and competing chrome.
- **Chasing a global cage floor or faint border contrast (`Lc`) alone** — admired workbenches (`Lc 20.1`) and legacy enterprise apps (`Lc 20.7`) use similar border contrast; total cage energy (`length × contrast / area`) and local closure are what separate them.
- **Optimizing `Color Gini`, 2D FFT `1/f` slope, or thumbnail squint ratios** — empirically falsified on uniform-resolution out-of-sample replication.
- **Redesigning screens already at `STOP` or `POLISH`** without a demonstrated user-task failure.

## 5. References

Complete global invariants and loop rules live above; skip `references/` unless inspecting calibration tables or configuring P0/CI gates:
- Calibration distributions, cohort medians, and public benchmark reference: [references/playbook-v4.md](references/playbook-v4.md)
- P0 physics sensor specs & `capabilities[]` schema (`probe-ui.mjs`): [references/metric-catalog.md](references/metric-catalog.md)
- CI regression gates (`diff-metrics.mjs`): [references/ci-gate-patterns.md](references/ci-gate-patterns.md)
