# CI Gate & Regression Patterns (v3)

Once a screen passes interactive verification, graduate its checks into automated CI so visual-DOM physics and user capabilities never regress.

---

## 1. Greenfield vs. Brownfield CI Modes

- **Greenfield (`--fail-on-invariant`):** Exits `1` if any screen is `FAIL` or `INCONCLUSIVE` (or if `0` screens were captured). Use for new pages, prototypes, and greenfield apps.
  ```bash
  node scripts/probe-ui.mjs --config ./ux-audit/screens.json --out ./ux-audit/pr
  node scripts/diff-metrics.mjs ./ux-audit/pr/metrics.json --fail-on-invariant --json
  ```
- **Brownfield (`--fail-on-regression`):** Compares `baseline/metrics.json` against `pr/metrics.json` and exits `1` on:
  - any `INCONCLUSIVE` screen,
  - any baseline screen missing from `pr/metrics.json`, or
  - any **new** Tier 1 defect ticket or capability failure introduced in the PR (allowing pre-existing baseline tech debt while blocking regressions).
  ```bash
  node scripts/diff-metrics.mjs ./ux-audit/baseline/metrics.json ./ux-audit/pr/metrics.json --fail-on-regression
  ```

---

## 2. Writing Durable Capability Contracts

Always pair visual-DOM physics with behavioral capabilities in `screens.json` so refactors cannot quietly drop features:

1. **Data presence:** `minCount` on primary rows/cards/items (prevents empty-shell false passes).
2. **Interactive state transitions:** `clickChangesCount` on filters and `clickChangesText` on row-to-inspector selection.
3. **Keyboard continuity:** `focusSurvivesToggle` on row checkboxes/toggles (catches full-DOM re-renders that silently kick keyboard users back to `document.body`).
4. **Capture coverage:** `diff-metrics.mjs` automatically enforces that every screen in `baseline/metrics.json` still exists in `pr/metrics.json` and did not time out or evaluate `0` APCA text nodes.

---

## 3. Native Playwright CI Assertion Snippet

For repos with an existing Playwright test suite, you can also run `probe-ui.mjs` as a CI step and upload `*-annotated.png` and `*-fold.png` on failure:

```yaml
- name: Run UI Verification Compiler
  run: |
    node scripts/probe-ui.mjs --config ./ux-audit/screens.json --out ./ux-audit/pr --continue-on-error
    node scripts/diff-metrics.mjs ./ux-audit/baseline/metrics.json ./ux-audit/pr/metrics.json --fail-on-regression --out ./ux-audit/pr/report.md
- name: Upload Defect Overlays on Failure
  if: failure()
  uses: actions/upload-artifact@v4
  with:
    name: ui-verification-overlays
    path: ./ux-audit/pr/
```
