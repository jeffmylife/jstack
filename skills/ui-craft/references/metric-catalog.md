# Metric & Sensor Catalog (v3)

This catalog documents every sensor emitted by `scripts/probe-ui.mjs` (schemaVersion `3`), separating **Tier 1 Compiler Constraints** (fail-closed defects) from **Neutral Structural Context** (informational only, never gated).

---

## 1. Tier 1 Visual-DOM Fusion Constraints (Localized Defect Tickets)

Every Tier 1 finding is emitted as a localized ticket with `{ kind, severity, selector, rect?, detail }` and drawn as a numbered bounding box on `*-annotated.png`.

| Ticket `kind` | Sensor Mechanism | Threshold / Trigger |
| :--- | :--- | :--- |
| `horizontal-overflow` | Compares `max(doc.scrollWidth, body.scrollWidth, window.innerWidth) - targetVw` (defeats Chromium `isMobile` zoom-out) | `> 0px` |
| `tablist-clip` | Checks visible `[role="tablist"]` for `scrollWidth - clientWidth` | `> 2px` |
| `apca-contrast` | **Pixel-sampled APCA W3 0.0.98G-4g**: samples actual rendered PNG pixels behind each visible text box via isolated offscreen canvas (accurate over `<canvas>`, `<img>`, gradients, opacity). Uses real size×weight floor (`35`–`55 |Lc|`). Skips disabled, occluded, and `aria-hidden` nodes. | Below size×weight hard floor (`55` small body, `52` 15–17px, `48` 18–23px, `42` 24–35px, `35` 36px+ / heavy display) |
| `severe-truncation` | Visible `text-overflow: ellipsis` text (non-code) where `scrollWidth > clientWidth + 2` | `text.length >= 6` AND (`< 5` visible chars OR `< 42%` width with `< 8` visible chars) |
| `silent-clip` | Visible non-scrollable `overflow: hidden\|clip` text without `ellipsis` | `scrollWidth > clientWidth + 2` |
| `occluded-control` | Hit-tests center of visible interactive controls via `document.elementsFromPoint(cx, cy)` | Top hit element is unrelated and covers control |
| `invisible-focus-ring` | Real keyboard `Tab` walk + pixel diff in `+8px` padded crop around focused element (desktop) | `< 12` pixels changed with `Δ >= 16` |
| `focused-element-occluded` | Hit-tests `document.activeElement` during keyboard `Tab` walk | Focused element covered by sticky header / overlay |
| `small-touch-target` | WCAG 2.2 AA 2.5.8 target size on mobile viewports (`width <= 500px`), exempting inline `<a href>` inside prose | `< 24×24px` (`< 23.5px`) |
| `unnamed-control` | Visible interactive element lacking text, `aria-label`, `aria-labelledby`, `title`, `placeholder`, `<label>`, or `<img alt>` | Any visible control |
| `svg-text-overlap` / `svg-text-clip` | Bounding-box intersection / overflow across visible `<svg><text>` nodes | Overlap `> 12px²` or outside SVG bounds `> 3px` |
| `axe-*` | `@axe-core/playwright` scoped strictly to `wcag2a`, `wcag2aa`, `wcag21aa`, `wcag22aa` (excluding duplicate `color-contrast` and pedantic `best-practice` rules) | `critical` or `serious` violations |
| `broken-image` | Visible `<img>` with `complete && naturalWidth === 0` | Any visible broken image |
| `raw-token-leak` | Visible non-code text matching `undefined`, `NaN`, or `[object Object]` | Any match |
| `console-error` / `page-error` | Browser `console.error` or uncaught runtime exception during load/interaction | Any error |
| `cls` | `PerformanceObserver` `layout-shift` (excluding input-driven shifts) | `> 0.05` (configurable via `--cls-threshold`) |
| `capability-*` / `focus-lost-on-update` | Executable `capabilities[]` assertions from `--config` | Any failed capability check |

### P1 · Visual Complexity & Craft Detectors (Amber Overlay Boxes, Optional `--fail-on-p1` Gate)

Every P1 detector targets concrete structural visual complexity that can be fixed by simplifying visual grammar — **never** by deleting real user features:

| Ticket `kind` | Plain-English Meaning | Trigger |
| :--- | :--- | :--- |
| `parallel-line-bunching` | Tightly bunched parallel borders/seams (`6–36 CSS px` apart — railroad-track borders from nested cards, pills-in-cards, double dividers). Orthogonal to JPEG (`r=0.10`) and Feature Congestion (`r=0.08`). Auto-writes `*-lines.png` overlay. | Desktop: (`parallelBunchPairs >= 50` AND `bunchedLinePct >= 70%`) OR `maxParallelStack >= 9` |
| `structural-fragmentation` | Too many one-off widget styles competing in one fold instead of reusable component patterns | `elementCount >= 40` AND `domCompressionRatio >= 0.21` AND `componentReusePct < 22%` |
| `competing-primary-ctas` | Multiple loud solid-filled primary buttons fighting for attention in one viewport | `>= 3` high-salience filled primary buttons in the fold |
| `deep-box-nesting` | Boxes nested inside boxes ("container inception") instead of whitespace & typography | `>= 3` nested bordered rounded card containers |
| `stacked-chrome-layers` | Multiple stacked tabbars/toolbars eating vertical space before main content | `>= 3` stacked horizontal control strips above the fold |
| `sloppy-truncation` | Short titles, nav items, dropdowns, or card labels cut off with `...` (e.g., `"Google C..."`, `"All spa..."`) | Non-code text `<= 64` chars with `text-overflow: ellipsis` and visible width `< 94%` |
| `technical-jargon` | Raw code/RPC slugs (`foo.bar.baz`), semver (`pkg@1.0.0`), HTTP verb dumps (`GET PUT POST`), IANA timezones (`America/New_York`), or internal enum text in main consumer copy | Regex match outside `<pre>` / `<details[open]>` |
| `badge-in-heading` | Boxed status/count pills jammed inside `h1`–`h4` headings | Rounded tinted badge inside a heading element |
| `cramped-mobile-button` / `crowded-mobile-pair` | Cramped mobile buttons or tight adjacent buttons on `390px` phone | Mobile button `24–35px` tall or `< 6px` gap between sibling interactive controls |
| `keyboard-dead-clickable` | Clickable rows/cards (`cursor: pointer`) lacking keyboard `tabindex` or ARIA role (deduped for CSS inheritance) | Non-interactive HTML element outside `<svg>` with own `cursor: pointer` |

---

## 2. Executable Capability Contract Schema (`--config`)

Add a `capabilities` array to any screen entry in `screens.json` to enforce mechanical anti-Goodhart checks on every run:

```json
{
  "baseUrl": "http://localhost:3000",
  "screens": [
    {
      "name": "ledger",
      "path": "/ledger",
      "capabilities": [
        { "type": "minCount", "selector": "tbody tr", "min": 20, "label": "20+ populated rows" },
        { "type": "minCount", "selector": "tbody input[type='checkbox']", "min": 20, "label": "bulk select checkboxes" },
        { "type": "clickChangesCount", "click": "button:has-text('Failed')", "target": "tbody tr", "direction": "decrease", "resetClick": "button:has-text('All')", "label": "Failed filter narrows rows" },
        { "type": "clickChangesText", "click": "tbody tr:nth-child(4)", "target": "aside", "label": "row click updates inspector" },
        { "type": "focusSurvivesToggle", "selector": "tbody input[type='checkbox']", "label": "checkbox toggle keeps keyboard focus" }
      ]
    }
  ]
}
```

Supported capability types: `minCount`, `textContains`, `clickChangesCount`, `clickChangesText`, `focusSurvivesToggle`.

---

## 3. Tri-State Verdict (`PASS` / `FAIL` / `INCONCLUSIVE`)

- **`PASS`**: Zero Tier 1 tickets, all configured capabilities passed, and coverage checks succeeded.
- **`FAIL`**: One or more Tier 1 defect tickets or capability failures fired.
- **`INCONCLUSIVE`**: Capture timed out or threw an error, HTTP status `>= 400`, `0` APCA text nodes were measured on a non-empty page (`> 20` visible text chars), `0` screens were recorded, or a baseline screen disappeared from `after.json`. Both `--fail-on-invariant` and `--fail-on-regression` exit `1` on `INCONCLUSIVE`.

---

## 4. Neutral Structural Context (Informational Only — Never Gated)

These numbers are reported purely as neutral context (never with directional `⚠` targets):
- **`domCompressionRatio`**: `zlib.deflateSync` compression ratio of canonical fold layout signatures (`tag:wBucket:hBucket:fontSize:radius:border`). Empirically separates dense-regular power tools (`0.05`–`0.14`, e.g., McMaster-Carr `0.05`, AG Grid `0.10`) from chaotic clutter (`0.21`–`0.33`, `0.863` ROC-AUC).
- **`componentReusePct`**: Percentage of visible fold elements sharing a repeated `(tag, size-bucket, style-tuple)` pattern (`>= 3` instances; `0.825` ROC-AUC separating dense-regular from chaotic-bad).
- **`styleTupleRatio`**: Unique quantized style tuples divided by visible elements.
- **`borderedBoxCount` & `repeatedBadges`**: Surface container count and repeated pill/chip counts (useful cues during visual review, never hard limits).
- **`jpegBytesPerKpx`**: Single coarse ink-density indicator (bytes per kilopixel at JPEG q85).
