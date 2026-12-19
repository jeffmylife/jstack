# UI Craft — Empirical Calibration & Reference

## 1. Frozen 61-Screen Reference Pool (`1440×900@1x`)

Thresholds in `scripts/playbook-engine.mjs` are calibrated on `data/reference-61.json` (`27` admired sophisticated web apps, `26` legacy enterprise apps, `8` complex AI builds — zero simple documentation pages, uniform native `1440×900@1x` lossless PNGs).

| Metric | Masterwork Med (Q1–Q3) | Legacy Med | AI Builds Med | Engine Cutoffs |
| :--- | :---: | :---: | :---: | :--- |
| **`boldShare`** (% chars `fw >= 600`) | **8.3%** (`1.5%`–`13.7%`) | 7.4% | 30.4% | `> 13.7%` warning · `< 1.5%` review · `0%` veto |
| **`loudControlShare`** (% chromatic filled controls) | **0.7%** (`0%`–`4.1%`) | 0.0% | 3.3% | `> 4.1%` warning (+ auto achromatic solid CTA count `≥ 4–5`) |
| **`pxRuleLen`** (pixel-verified rule length) | **8,583 px** (`4.5k`–`13.0k`) | 14,440 px | 19,646 px | `> 13,036` warning · `> 22,856` P90 tail |
| **`pxCageEnergy`** (`Σ len × APCA Lc / area`) | **16.5** (`12.5`–`27.1`) | 29.2 | 25.9 | `> 27.114` warning · `> 46.418` P90 tail |
| **`inflation3`** (mean midrank pct: bold, loud, rules) | **42.6** (`27.9`–`56.0`) | 44.8 | 74.2 | `> 68.6` P90 tail (paired with bold/loud for `E`) |
| **In-context depth ratio** `(n1 + n2In + n3) / n1` | **2.06×** (5 clean probes) | 1.20× | — | `< 2.0` (jump `>` local) or `n1 > 33 & < 1.72` |

### Calibration Validation
- **Masterwork false-alarm rate:** `3 / 27` (`11.1%`); `24 / 27` (`88.9%`) receive `STOP` (`11`) or optional `POLISH` (`13`). Leave-one-out recalibration gives `5 / 27` (`18.5%`).
- **Pre-registered out-of-sample replication:** Emphasis Inflation replicated on 27 brand-new sophisticated apps at `AUC 0.949` (`p = 0.00001`; `0.833, p = 0.0034` after joint density + theme adjustment).
- **Live zero-flag public sanity check (10 recognizable sites):**
  - **5 / 5 admired apps held (`STOP`/`POLISH`):** GitHub PR Diff (`STOP`, Cage 27.1), TradingView (`STOP`, Cage 16.0), Grafana Play (`STOP`, Cage 10.9), Plausible (`POLISH`, Cage 11.0), Vega Editor (`STOP`, Cage 18.8).
  - **Cluttered public tools flagged zero-flag:** Swagger Petstore (`E → S`, Cage 54.1, Bold 21.4%), Mozilla Bugzilla List (`S`, Cage 72.0, Rules 29.2k), Linux Kernel Patchwork (`S`, Cage 71.0, Rules 39.5k), CoinMarketCap (`E`, 6 competing solid CTAs, Bold 23.2%).

## 2. Mechanical Anti-Goodhart Rollback Vetoes (`compare`, Exit Code `2`)

1. **Capability Parity:** Never delete filters, actions, or data fields to reduce visual counts.
2. **Local Object Closure:** Auto-detected repeated sibling objects (or `--objects`) must retain paired pixel side support (`≥ 35%`, `< 40pp` drop) so cards/stages never dissolve into floaty lines.
3. **Anti-Bleaching Figure-Ground Contrast:**
   - **Top landmark anchor (`topAnchorDeltaL`):** If baseline has a strong dark/contrasting header band (`topΔL* ≥ 30`), whitening it into the page canvas (`< 12`) fires `STOP / ROLLBACK`.
   - **Semantic badge punch (`badgeMedianDeltaL` & `badgeMedianChroma`):** If baseline has `≥ 3` rich semantic badges (`ΔL* ≥ 18`, `C ≥ 0.08`, e.g., HTTP verb chips), bleaching them into pale pastels (`ΔL* < 12`, `C < 0.06`) fires `STOP / ROLLBACK` — darken fills to rich high-contrast inks with white text (`Lc ≥ 65`) instead.
   - **Primary text ink (`signalLc`):** Dropping character-weighted text contrast below `65` (or `−18+ Lc` into `< 75`) fires `STOP / ROLLBACK`.
4. **Bold Preservation:** Stripping all bold (`boldShare === 0%` after starting `> 0%`) fires `STOP / ROLLBACK`.

## 3. Retired Metrics (Empirically Falsified)

- **Border-contrast-only (`scaffoldLc`):** Null across sophisticated apps (`Lc 20.1` vs `20.7`, `p = 0.57`).
- **Global cage floor (`Cage >= 11`):** Refuted by clean dark workbenches (`Cage 5.1–7.4`) that retain `100%` local object closure.
- **Color Gini:** Reversed to `AUC 0.467` on out-of-sample replication.
- **2D FFT `1/f` slope & thumbnail squint ratios:** Confounded by image scaling (`ρ = +0.001` at uniform resolution).
- **Control-only betting flatness:** Reversed direction (`0.965` vs `0.901`).

## 3. Honest Scope & Caveats

1. Pixel cutoffs assume `1440×900@1x`. On mobile (`390×844`), run `ui-craft physics` for P0 geometry, touch target, and contrast gates while keeping the behavioral `A → B → C → D` loop.
2. Screenshots cannot observe real task frequency ($p_i$) or error harm ($w_i$). Treat every operator call as a ranked hypothesis; verify task completion, wrong-target errors, and refusal/cancel paths before shipping high-stakes flows.
3. Verify the bundled tooling anytime with `node scripts/ui-craft.mjs self-test --live`.
