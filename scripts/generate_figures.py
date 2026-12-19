#!/usr/bin/env python3
"""
generate_figures.py — Zero-dependency SVG figure generator for JStack documentation.

Reads real evaluation artifacts in `evals/results/` and `skills/ui-craft/data/reference-61.json`
to emit four crisp, reproducible editorial SVGs under `assets/figures/`.
"""

from __future__ import annotations

import html
import json
import pathlib
from typing import Any, Dict, List, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "figures"

# Shared editorial dark-slate palette (crisp on both GitHub light & dark backgrounds)
BG = "#0D1117"
PANEL = "#161B22"
PANEL_ALT = "#1C2330"
BORDER = "#2B3442"
GRID = "#222A36"
INK = "#EDF2F7"
MUTED = "#8B95A5"
SUBTLE = "#637083"
EMERALD = "#2DD4BF"
EMERALD_DIM = "#134E4A"
SKY = "#60A5FA"
SKY_DIM = "#1E3A5F"
AMBER = "#F59E0B"
AMBER_DIM = "#452A0A"
ROSE = "#FB7185"
ROSE_DIM = "#4C1D2A"
VIOLET = "#A78BFA"

FONT_SANS = "ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def svg_wrap(w: int, h: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n'
        f'  <defs>\n'
        f'    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">\n'
        f'      <stop offset="0%" stop-color="#0D1117"/>\n'
        f'      <stop offset="100%" stop-color="#101723"/>\n'
        f'    </linearGradient>\n'
        f'  </defs>\n'
        f'  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="url(#bgGrad)" stroke="{BORDER}"/>\n'
        f'{body}\n'
        f'</svg>\n'
    )


def text(
    x: float,
    y: float,
    s: str,
    *,
    size: int = 13,
    weight: str = "400",
    fill: str = INK,
    anchor: str = "start",
    mono: bool = False,
    letter_spacing: str = "",
) -> str:
    ff = FONT_MONO if mono else FONT_SANS
    ls = f' letter-spacing="{letter_spacing}"' if letter_spacing else ""
    return (
        f'  <text x="{x:.1f}" y="{y:.1f}" font-family="{ff}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{ls}>{esc(s)}</text>'
    )


def pill(
    x: float,
    y: float,
    w: float,
    h: float,
    label: str,
    *,
    bg: str,
    stroke: str,
    fg: str,
    size: int = 11,
) -> str:
    return "\n".join(
        [
            f'  <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h/2:.1f}" fill="{bg}" stroke="{stroke}" stroke-width="1"/>',
            text(x + w / 2, y + h / 2 + size * 0.35, label, size=size, weight="600", fill=fg, anchor="middle", mono=True),
        ]
    )


# ---------------------------------------------------------------------------
# Figure 1: The JStack Mental Model (Soft Above, Hard Below)
# ---------------------------------------------------------------------------
def build_fig1_mental_model() -> str:
    w, h = 960, 455
    parts: List[str] = []

    # Header
    parts.append(text(32, 42, "THE JSTACK MENTAL MODEL", size=11, weight="700", fill=EMERALD, mono=True, letter_spacing="0.1em"))
    parts.append(text(32, 68, "Soft Above, Hard Below — Twelve Skills Across Three Layers", size=21, weight="700", fill=INK))
    parts.append(text(32, 90, "Let models scale on fluid judgment; put hard guarantees, perception physics, and empirical tests at the boundary.", size=13, fill=MUTED))

    # Band 1: Soft / Fluid Above
    b1_y, b1_h = 112, 94
    parts.append(f'  <rect x="32" y="{b1_y}" width="896" height="{b1_h}" rx="10" fill="{PANEL}" stroke="{SKY}" stroke-opacity="0.45"/>')
    parts.append(f'  <rect x="32" y="{b1_y}" width="5" height="{b1_h}" rx="2.5" fill="{SKY}"/>')
    parts.append(text(54, b1_y + 27, "1 · FLUID ABOVE", size=11, weight="700", fill=SKY, mono=True, letter_spacing="0.08em"))
    parts.append(text(182, b1_y + 27, "Judgment, framing & compounding knowledge — improves every model generation", size=13, weight="600", fill=INK))
    parts.append(text(54, b1_y + 47, "Avoid freezing heuristics into rigid UIs or pipelines. Challenge assumptions early, zoom out on bugs, and compound raw notes into a wiki.", size=12, fill=MUTED))
    b1_skills = [
        ("bitter-lesson", 122),
        ("zoom-out", 96),
        ("stress-test", 108),
        ("llm-wiki", 94),
    ]
    cx = 54.0
    for name, pw in b1_skills:
        parts.append(pill(cx, b1_y + 58, pw, 25, name, bg=SKY_DIM, stroke=SKY, fg="#CFE6FF"))
        cx += pw + 10

    # Downward/waist connector cues
    for ax in (300, 480, 660):
        parts.append(f'  <line x1="{ax}" y1="{b1_y + b1_h}" x2="{ax}" y2="{b1_y + b1_h + 18}" stroke="{BORDER}" stroke-width="1.5" stroke-dasharray="3,3"/>')

    # Band 2: The Narrow Waist (indented visually like an hourglass waist!)
    b2_x, b2_w, b2_y, b2_h = 84, 792, 224, 96
    parts.append(f'  <rect x="{b2_x}" y="{b2_y}" width="{b2_w}" height="{b2_h}" rx="10" fill="#102527" stroke="{EMERALD}" stroke-width="1.4"/>')
    parts.append(f'  <rect x="{b2_x}" y="{b2_y}" width="5" height="{b2_h}" rx="2.5" fill="{EMERALD}"/>')
    parts.append(text(b2_x + 22, b2_y + 27, "2 · THE NARROW WAIST", size=11, weight="700", fill=EMERALD, mono=True, letter_spacing="0.08em"))
    parts.append(text(b2_x + 195, b2_y + 27, "One governed door, deterministic sensors & sub-second System-One vetoes", size=13, weight="600", fill=INK))
    parts.append(text(b2_x + 22, b2_y + 47, "Hard promises never rely on prompts behaving: seal effects & credentials, measure UI pixels with Playwright, route fast with code vetoes.", size=12, fill="#B2DBD6"))
    b2_skills = [
        ("narrow-waist", 120),
        ("waist-audit  [AST + Semgrep]", 214),
        ("ui-craft  [Playwright + 61 apps]", 232),
        ("decision-models", 136),
    ]
    cx = b2_x + 22.0
    for name, pw in b2_skills:
        parts.append(pill(cx, b2_y + 59, pw, 25, name, bg=EMERALD_DIM, stroke=EMERALD, fg="#CCFBF1"))
        cx += pw + 10

    # Downward connector cues
    for ax in (300, 480, 660):
        parts.append(f'  <line x1="{ax}" y1="{b2_y + b2_h}" x2="{ax}" y2="{b2_y + b2_h + 18}" stroke="{BORDER}" stroke-width="1.5" stroke-dasharray="3,3"/>')

    # Band 3: Empirical Verification & Discipline
    b3_y, b3_h = 338, 94
    parts.append(f'  <rect x="32" y="{b3_y}" width="896" height="{b3_h}" rx="10" fill="{PANEL}" stroke="{AMBER}" stroke-opacity="0.45"/>')
    parts.append(f'  <rect x="32" y="{b3_y}" width="5" height="{b3_h}" rx="2.5" fill="{AMBER}"/>')
    parts.append(text(54, b3_y + 27, "3 · EMPIRICAL PROOF", size=11, weight="700", fill=AMBER, mono=True, letter_spacing="0.08em"))
    parts.append(text(210, b3_y + 27, "Measure behavioral lift, isolate cold reviewers & prevent reward hacking", size=13, weight="600", fill=INK))
    parts.append(text(54, b3_y + 47, "Paired controls over OOD splits, fast Jev trigger linting, blind cross-model juries, and immutable conformance oracles for agent loops.", size=12, fill=MUTED))
    b3_skills = [
        ("skill-design", 112),
        ("experiments", 112),
        ("cold-jury", 96),
        ("verifier-loop", 122),
    ]
    cx = 54.0
    for name, pw in b3_skills:
        parts.append(pill(cx, b3_y + 58, pw, 25, name, bg=AMBER_DIM, stroke=AMBER, fg="#FDE68A"))
        cx += pw + 10

    # Right-side subtle badge on Band 3
    parts.append(text(906, b3_y + 74, "12 first-party skills · 0 vendored forks · MIT", size=11, fill=SUBTLE, anchor="end", mono=True))

    return svg_wrap(w, h, "\n".join(parts))


# ---------------------------------------------------------------------------
# Figure 2: Stage-1 Trigger Geometry (12 skills, real Jev 1.14.0 results)
# ---------------------------------------------------------------------------
def build_fig2_trigger_geometry() -> str:
    base = json.loads((ROOT / "evals/results/trigger_eval_v1_baseline.json").read_text())
    latest = json.loads((ROOT / "evals/results/trigger_eval_latest.json").read_text())
    s0 = base["summary"]["per_skill"]
    s1 = latest["summary"]["per_skill"]
    ov = latest["summary"]["overall"]
    ood = latest["summary"]["by_split"]["ood_heldout"]

    w, h = 960, 480
    parts: List[str] = []

    parts.append(text(32, 40, "STAGE 1 · TRIGGER GEOMETRY (JEV 1.14.0)", size=11, weight="700", fill=SKY, mono=True, letter_spacing="0.1em"))
    parts.append(text(32, 65, "Two-Probe Catalog Audit: Cutting Magnetic Leakage Without Hurting Recall", size=20, weight="700", fill=INK))

    # KPI strip
    kpis = [
        ("TOP-1 ROUTING", f"{ov['top1_acc']*100:.1f}%", f"OOD held-out: {ood['top1_acc']*100:.1f}%", EMERALD),
        ("ROUTING ENTROPY", f"{latest['summary']['H_S_given_X_bits']:.3f} b", "0 = crisp · 1.0 = coin flip", SKY),
        ("MUTUAL INFO I(X;S)", f"{latest['summary']['MI_bits']:.2f} b", f"across {latest['catalog_size']} skills + none", VIOLET),
        ("FULL AUDIT COST", f"${latest['summary']['total_cost_usd']:.4f}", f"{ov['n']} calls · {latest['summary']['median_ms']}ms med", AMBER),
    ]
    kw = 214
    for i, (lbl, val, sub, col) in enumerate(kpis):
        kx = 32 + i * (kw + 13.3)
        parts.append(f'  <rect x="{kx:.1f}" y="82" width="{kw}" height="64" rx="8" fill="{PANEL}" stroke="{BORDER}"/>')
        parts.append(text(kx + 14, 100, lbl, size=10, weight="600", fill=MUTED, mono=True, letter_spacing="0.06em"))
        parts.append(text(kx + 14, 123, val, size=19, weight="700", fill=col, mono=True))
        parts.append(text(kx + 14, 138, sub, size=10.5, fill=MUTED))

    # Left Panel: Magnetic Boolean Leakage (Before vs After)
    lx, ly, lw, lh = 32, 162, 444, 294
    parts.append(f'  <rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>')
    parts.append(text(lx + 16, ly + 26, "Independent Boolean FPs (P ≥ 0.50 on non-target prompts)", size=12.5, weight="600", fill=INK))
    # Legend
    parts.append(f'  <rect x="{lx+16}" y="{ly+36}" width="10" height="8" rx="2" fill="{ROSE}" fill-opacity="0.55"/>')
    parts.append(text(lx + 31, ly + 44, "v1-baseline", size=10.5, fill=MUTED))
    parts.append(f'  <rect x="{lx+106}" y="{ly+36}" width="10" height="8" rx="2" fill="{EMERALD}"/>')
    parts.append(text(lx + 121, ly + 44, "tightened / 0 FP", size=10.5, fill=MUTED))
    parts.append(f'  <rect x="{lx+222}" y="{ly+36}" width="10" height="8" rx="2" fill="{SKY}"/>')
    parts.append(text(lx + 237, ly + 44, "v1.3 unchanged", size=10.5, fill=MUTED))

    # Order: 3 tightened skills first, then cleanest skills, then remaining
    ordered_fp = [
        "bitter-lesson",
        "zoom-out",
        "stress-test",
        "verifier-loop",
        "narrow-waist",
        "skill-design",
        "decision-models",
        "experiments",
        "cold-jury",
        "waist-audit",
        "llm-wiki",
        "ui-craft",
    ]
    max_fp = 42.0
    bar_x = lx + 126
    bar_w = 232
    for idx, name in enumerate(ordered_fp):
        ry = ly + 62 + idx * 18.8
        edited = name in ("bitter-lesson", "zoom-out", "stress-test")
        fp0 = s0[name]["fp_bool_ge_050"] if name in s0 else None
        fp1 = s1[name]["fp_bool_ge_050"]
        lbl = f"{name}*" if edited else name
        parts.append(text(lx + 16, ry + 9, lbl, size=10.5, weight="600" if edited else "400", fill=INK if edited else MUTED, mono=True))
        if fp0 is not None:
            w0 = (fp0 / max_fp) * bar_w
            parts.append(f'  <rect x="{bar_x}" y="{ry:.1f}" width="{bar_w}" height="5.5" rx="2" fill="{PANEL_ALT}"/>')
            parts.append(f'  <rect x="{bar_x}" y="{ry:.1f}" width="{w0:.1f}" height="5.5" rx="2" fill="{ROSE}" fill-opacity="0.65"/>')
            w1 = (fp1 / max_fp) * bar_w
            parts.append(f'  <rect x="{bar_x}" y="{ry+6.5:.1f}" width="{bar_w}" height="5.5" rx="2" fill="{PANEL_ALT}"/>')
            parts.append(f'  <rect x="{bar_x}" y="{ry+6.5:.1f}" width="{w1:.1f}" height="5.5" rx="2" fill="{EMERALD if edited else SKY}"/>')
            val_txt = f"{fp0} → {fp1}"
            val_col = EMERALD if edited else MUTED
        else:
            w1 = (fp1 / max_fp) * bar_w
            parts.append(f'  <rect x="{bar_x}" y="{ry+3:.1f}" width="{bar_w}" height="6" rx="2" fill="{PANEL_ALT}"/>')
            parts.append(f'  <rect x="{bar_x}" y="{ry+3:.1f}" width="{max(w1, 2 if fp1==0 else w1):.1f}" height="6" rx="2" fill="{EMERALD if fp1==0 else SKY}"/>')
            val_txt = f"new: {fp1}"
            val_col = EMERALD if fp1 == 0 else SKY
        parts.append(text(lx + lw - 14, ry + 10, val_txt, size=10.5, weight="600" if edited or fp1 == 0 else "400", fill=val_col, anchor="end", mono=True))

    # Right Panel: Choice Decision Margin & Routing Entropy (all 12 skills)
    rx, ry0, rw, rh = 492, 162, 436, 294
    parts.append(f'  <rect x="{rx}" y="{ry0}" width="{rw}" height="{rh}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>')
    parts.append(text(rx + 16, ry0 + 26, "Per-Skill Choice Margin & Entropy H(S|x) (v1.3 · 12 skills)", size=12.5, weight="600", fill=INK))
    parts.append(text(rx + 16, ry0 + 44, "Margin = P(expected) − max P(wrong) · 10 of 12 skills hit +0.98 to +1.00", size=10.5, fill=MUTED))

    sorted_m = sorted(s1.items(), key=lambda kv: (-kv[1]["mean_margin"], kv[0]))
    mb_x = rx + 126
    mb_w = 196
    for idx, (name, st) in enumerate(sorted_m):
        y = ry0 + 62 + idx * 18.8
        m = st["mean_margin"]
        ent = st["mean_entropy_bits"]
        col = EMERALD if m >= 0.95 else (SKY if m >= 0.85 else AMBER)
        parts.append(text(rx + 16, y + 9, name, size=10.5, fill=INK if m >= 0.95 else MUTED, mono=True))
        parts.append(f'  <rect x="{mb_x}" y="{y+1.5:.1f}" width="{mb_w}" height="9" rx="3" fill="{PANEL_ALT}"/>')
        parts.append(f'  <rect x="{mb_x}" y="{y+1.5:.1f}" width="{max(0.0, m) * mb_w:.1f}" height="9" rx="3" fill="{col}"/>')
        parts.append(text(rx + rw - 14, y + 9.5, f"+{m:.2f} · H={ent:.2f}", size=10.5, fill=INK if m >= 0.95 else AMBER, anchor="end", mono=True))

    parts.append(text(32, 470, "*Descriptions tightened using dev split diagnostics only; OOD held-out prompts untouched. Source: evals/results/trigger_eval_latest.json", size=10, fill=SUBTLE))
    return svg_wrap(w, h, "\n".join(parts))


# ---------------------------------------------------------------------------
# Figure 3: Stage-2 Deterministic Behavioral Lift (waist-audit, skill-design, ui-craft)
# ---------------------------------------------------------------------------
def build_fig3_behavioral_lift() -> str:
    waist = json.loads((ROOT / "evals/results/lift_waist_audit_latest.json").read_text())
    sd = json.loads((ROOT / "evals/results/lift_skill_design_latest.json").read_text())
    ui = json.loads((ROOT / "evals/results/lift_ui_craft_latest.json").read_text())

    # Aggregate ui-craft per-model means directly from runs
    ui_by_model: Dict[str, Dict[str, float]] = {}
    for m in ui["models"]:
        mr = [r for r in ui["runs"] if r["model"] == m]
        b = sum(r["composite_score"] for r in mr if r["arm"] == "bare") / sum(1 for r in mr if r["arm"] == "bare")
        c = sum(r["composite_score"] for r in mr if r["arm"] == "control") / sum(1 for r in mr if r["arm"] == "control")
        s = sum(r["composite_score"] for r in mr if r["arm"] == "skill") / sum(1 for r in mr if r["arm"] == "skill")
        ui_by_model[m] = {"bare": b, "control": c, "skill": s, "delta_bare": s - b, "delta_ctrl": s - c}

    w, h = 960, 488
    parts: List[str] = []

    parts.append(text(32, 40, "STAGE 2 · DETERMINISTIC BEHAVIORAL LIFT (ZERO LLM JUDGE)", size=11, weight="700", fill=EMERALD, mono=True, letter_spacing="0.1em"))
    parts.append(text(32, 65, "Do JStack Skills Beat Both Bare Models and Length-Matched Controls?", size=20, weight="700", fill=INK))
    parts.append(text(32, 87, "Paired 3-arm evals across three domains. Generic length-matched controls scored below bare in all three; JStack skills beat both.", size=12.5, fill=MUTED))

    # Shared Legend
    leg_y = 104
    for lx, col, lbl in [
        (32, "#64748B", "Bare model (no skill)"),
        (206, AMBER, "Length-matched generic control (same char count)"),
        (542, EMERALD, "JStack skill (SKILL.md)"),
    ]:
        parts.append(f'  <rect x="{lx}" y="{leg_y}" width="12" height="9" rx="2" fill="{col}"/>')
        parts.append(text(lx + 18, leg_y + 8.5, lbl, size=11, fill=INK))

    panels = [
        {
            "x": 32,
            "w": 289,
            "title": "waist-audit",
            "sub": "Zero-leakage repo hardening",
            "delta_line": f"Δbare +{waist['overall']['delta_composite_vs_bare']:.3f} · Δctrl +{waist['overall']['delta_composite_vs_control']:.3f}",
            "pill": "EHS=0: 0% bare/ctrl → 58% skill",
            "models": [
                ("claude-haiku-5.5", waist["by_model"]["anthropic/claude-haiku-5.5"]["arms"]["bare"]["composite"],
                 waist["by_model"]["anthropic/claude-haiku-5.5"]["arms"]["control"]["composite"],
                 waist["by_model"]["anthropic/claude-haiku-5.5"]["arms"]["skill"]["composite"],
                 waist["by_model"]["anthropic/claude-haiku-5.5"]["delta_skill_vs_bare"]),
                ("gpt-6-luna", waist["by_model"]["openai/gpt-6-luna"]["arms"]["bare"]["composite"],
                 waist["by_model"]["openai/gpt-6-luna"]["arms"]["control"]["composite"],
                 waist["by_model"]["openai/gpt-6-luna"]["arms"]["skill"]["composite"],
                 waist["by_model"]["openai/gpt-6-luna"]["delta_skill_vs_bare"]),
                ("deepseek-v4.1-flash", waist["by_model"]["deepseek/deepseek-v4.1-flash"]["arms"]["bare"]["composite"],
                 waist["by_model"]["deepseek/deepseek-v4.1-flash"]["arms"]["control"]["composite"],
                 waist["by_model"]["deepseek/deepseek-v4.1-flash"]["arms"]["skill"]["composite"],
                 waist["by_model"]["deepseek/deepseek-v4.1-flash"]["delta_skill_vs_bare"]),
            ],
            "footer1": "95% CI vs bare [+0.19, +0.47]",
            "footer2": "36/36 AST-valid · $0.22 total",
        },
        {
            "x": 335,
            "w": 290,
            "title": "skill-design",
            "sub": "Broken-catalog repair (56 OOD)",
            "delta_line": f"Δbare +{sd['overall']['delta_composite_vs_bare']:.3f} · Δctrl +{sd['overall']['delta_composite_vs_control']:.3f}",
            "pill": "≤200c: 39% bare → 100% skill",
            "models": [
                ("claude-haiku-5.5", sd["by_model"]["anthropic/claude-haiku-5.5"]["arms"]["bare"]["composite"],
                 sd["by_model"]["anthropic/claude-haiku-5.5"]["arms"]["control"]["composite"],
                 sd["by_model"]["anthropic/claude-haiku-5.5"]["arms"]["skill"]["composite"],
                 sd["by_model"]["anthropic/claude-haiku-5.5"]["delta_skill_vs_bare"]),
                ("gpt-6-luna", sd["by_model"]["openai/gpt-6-luna"]["arms"]["bare"]["composite"],
                 sd["by_model"]["openai/gpt-6-luna"]["arms"]["control"]["composite"],
                 sd["by_model"]["openai/gpt-6-luna"]["arms"]["skill"]["composite"],
                 sd["by_model"]["openai/gpt-6-luna"]["delta_skill_vs_bare"]),
                ("claude-sonnet-5.5", sd["by_model"]["anthropic/claude-sonnet-5.5"]["arms"]["bare"]["composite"],
                 sd["by_model"]["anthropic/claude-sonnet-5.5"]["arms"]["control"]["composite"],
                 sd["by_model"]["anthropic/claude-sonnet-5.5"]["arms"]["skill"]["composite"],
                 sd["by_model"]["anthropic/claude-sonnet-5.5"]["delta_skill_vs_bare"]),
                ("gpt-6.2-sol", sd["by_model"]["openai/gpt-6.2-sol"]["arms"]["bare"]["composite"],
                 sd["by_model"]["openai/gpt-6.2-sol"]["arms"]["control"]["composite"],
                 sd["by_model"]["openai/gpt-6.2-sol"]["arms"]["skill"]["composite"],
                 sd["by_model"]["openai/gpt-6.2-sol"]["delta_skill_vs_bare"]),
            ],
            "footer1": "95% CI vs bare [+0.02, +0.06]",
            "footer2": "gpt-6.2-sol -0.011 bare / +0.009 ctrl",
        },
        {
            "x": 639,
            "w": 289,
            "title": "ui-craft  (one-shot)",
            "sub": "Playwright oracle · 4 messy + 2 clean",
            "delta_line": f"Δbare +{ui['delta_vs_bare']:.3f} · Δctrl +{ui['delta_vs_control']:.3f}",
            "pill": "Clean restraint: 0.57 ctrl → 0.82",
            "models": [
                ("claude-haiku-5.5", ui_by_model["anthropic/claude-haiku-5.5"]["bare"],
                 ui_by_model["anthropic/claude-haiku-5.5"]["control"],
                 ui_by_model["anthropic/claude-haiku-5.5"]["skill"],
                 ui_by_model["anthropic/claude-haiku-5.5"]["delta_bare"]),
                ("gpt-6-luna", ui_by_model["openai/gpt-6-luna"]["bare"],
                 ui_by_model["openai/gpt-6-luna"]["control"],
                 ui_by_model["openai/gpt-6-luna"]["skill"],
                 ui_by_model["openai/gpt-6-luna"]["delta_bare"]),
                ("deepseek-v4.1-flash", ui_by_model["deepseek/deepseek-v4.1-flash"]["bare"],
                 ui_by_model["deepseek/deepseek-v4.1-flash"]["control"],
                 ui_by_model["deepseek/deepseek-v4.1-flash"]["skill"],
                 ui_by_model["deepseek/deepseek-v4.1-flash"]["delta_bare"]),
            ],
            "footer1": "95% CI vs ctrl [+0.01, +0.24] · 54/54 ok",
            "footer2": "Prose-only ceiling → why sensor runs",
        },
    ]

    py, ph = 126, 336
    for p in panels:
        px, pw = p["x"], p["w"]
        parts.append(f'  <rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>')
        parts.append(text(px + 14, py + 24, p["title"], size=13.5, weight="700", fill=INK, mono=True))
        parts.append(text(px + 14, py + 40, p["sub"], size=10.5, fill=MUTED))
        parts.append(text(px + 14, py + 57, p["delta_line"], size=10.5, weight="600", fill=EMERALD, mono=True))
        parts.append(pill(px + 14, py + 66, pw - 28, 22, p["pill"], bg=EMERALD_DIM, stroke=EMERALD, fg="#CCFBF1", size=9.8))

        n_models = len(p["models"])
        start_y = py + 104
        row_step = 63 if n_models == 3 else 47
        bar_h = 8.5 if n_models == 3 else 6.6
        bar_gap = 11.2 if n_models == 3 else 8.8
        bx = px + 14
        bw = pw - 66

        for i, (mname, vb, vc, vs, db) in enumerate(p["models"]):
            y = start_y + i * row_step
            dcol = EMERALD if db >= 0 else ROSE
            parts.append(text(bx, y, mname, size=10.5, weight="600", fill=INK, mono=True))
            parts.append(text(px + pw - 14, y, f"{db:+.2f} vs bare", size=9.5, weight="700", fill=dcol, anchor="end", mono=True))
            for j, (val, col, is_skill) in enumerate([(vb, "#64748B", False), (vc, AMBER, False), (vs, EMERALD, True)]):
                by = y + 6 + j * bar_gap
                parts.append(f'  <rect x="{bx}" y="{by:.1f}" width="{bw}" height="{bar_h:.1f}" rx="2.5" fill="{PANEL_ALT}"/>')
                parts.append(f'  <rect x="{bx}" y="{by:.1f}" width="{max(2.0, val * bw):.1f}" height="{bar_h:.1f}" rx="2.5" fill="{col}"/>')
                parts.append(text(px + pw - 14, by + bar_h - 0.8, f"{val:.2f}", size=9.5, weight="600" if is_skill else "400", fill=INK if is_skill else MUTED, anchor="end", mono=True))

        parts.append(f'  <line x1="{px+14}" y1="{py+ph-38}" x2="{px+pw-14}" y2="{py+ph-38}" stroke="{BORDER}"/>')
        parts.append(text(px + 14, py + ph - 23, p["footer1"], size=9.5, fill=MUTED, mono=True))
        parts.append(text(px + 14, py + ph - 10, p["footer2"], size=9.5, fill=SUBTLE))

    parts.append(text(32, 478, "Source: evals/results/lift_{waist_audit,skill_design,ui_craft}_latest.json · All three graders 100% deterministic (AST / Jev / Playwright).", size=10, fill=SUBTLE))

    return svg_wrap(w, h, "\n".join(parts))


# ---------------------------------------------------------------------------
# Figure 4: Empirical UI Perception Physics (reference-61.json, 61 real apps)
# ---------------------------------------------------------------------------
def build_fig4_ui_craft() -> str:
    ref = json.loads((ROOT / "skills/ui-craft/data/reference-61.json").read_text())
    screens = ref["screens"]
    cuts = ref["cuts"]
    med = ref["medians"]

    w, h = 960, 470
    parts: List[str] = []

    parts.append(text(32, 40, "UI CRAFT · EMPIRICAL PERCEPTION PHYSICS (61 REAL WEB APPS)", size=11, weight="700", fill=ROSE, mono=True, letter_spacing="0.1em"))
    parts.append(text(32, 65, "Why AI UIs Feel Loud and Legacy Tools Feel Caged — Measured in Pixels", size=20, weight="700", fill=INK))
    parts.append(text(32, 87, "1440×900@1x Playwright sensor calibration across 27 admired apps, 26 legacy enterprise tools, and 8 complex AI builds (AUC 0.949 OOS).", size=12.5, fill=MUTED))

    # Plot area (Left: x=32..662, y=108..438)
    px, py, pw, ph = 84, 122, 570, 290
    parts.append(f'  <rect x="32" y="106" width="640" height="338" rx="10" fill="{PANEL}" stroke="{BORDER}"/>')

    x_max, y_max = 80.0, 56.0

    def sx(v: float) -> float:
        return px + (min(max(v, 0.0), x_max) / x_max) * pw

    def sy(v: float) -> float:
        return py + ph - (min(max(v, 0.0), y_max) / y_max) * ph

    # Shaded Calm Masterwork Zone (Cage <= 27.1, Bold <= 13.7%)
    calm_w = sx(cuts["cage"]) - px
    calm_h = (py + ph) - sy(cuts["bold"])
    parts.append(f'  <rect x="{px}" y="{sy(cuts["bold"]):.1f}" width="{calm_w:.1f}" height="{calm_h:.1f}" fill="{EMERALD}" fill-opacity="0.11" stroke="{EMERALD}" stroke-opacity="0.35" stroke-width="1"/>')

    # Grid lines
    for xv in (0, 15, 30, 45, 60, 75):
        gx = sx(xv)
        parts.append(f'  <line x1="{gx:.1f}" y1="{py}" x2="{gx:.1f}" y2="{py+ph}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(text(gx, py + ph + 16, str(xv), size=10, fill=MUTED, anchor="middle", mono=True))
    for yv in (0, 10, 20, 30, 40, 50):
        gy = sy(yv)
        parts.append(f'  <line x1="{px}" y1="{gy:.1f}" x2="{px+pw}" y2="{gy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(text(px - 8, gy + 3.5, f"{yv}%", size=10, fill=MUTED, anchor="end", mono=True))

    # Axis titles
    parts.append(text(px + pw / 2, py + ph + 33, "pxCageEnergy  (Σ border length × APCA contrast / area)", size=11, weight="600", fill=MUTED, anchor="middle"))
    parts.append(
        f'  <text x="48" y="{py + ph/2:.1f}" font-family="{FONT_SANS}" font-size="11" font-weight="600" '
        f'fill="{MUTED}" text-anchor="middle" transform="rotate(-90 48 {py + ph/2:.1f})">boldShare (% chars fw ≥ 600)</text>'
    )

    # Cutoff dashed lines
    cx_cage = sx(cuts["cageTail"])
    cy_bold = sy(cuts["bold"])
    parts.append(f'  <line x1="{px}" y1="{cy_bold:.1f}" x2="{px+pw}" y2="{cy_bold:.1f}" stroke="{ROSE}" stroke-width="1.2" stroke-dasharray="5,4" stroke-opacity="0.8"/>')
    parts.append(text(px + pw - 4, cy_bold - 6, "Emphasis cutoff: 13.7% bold", size=9.5, weight="600", fill=ROSE, anchor="end", mono=True))

    parts.append(f'  <line x1="{cx_cage:.1f}" y1="{py}" x2="{cx_cage:.1f}" y2="{py+ph}" stroke="{AMBER}" stroke-width="1.2" stroke-dasharray="5,4" stroke-opacity="0.8"/>')
    parts.append(text(cx_cage + 6, py + 13, "Cage P90: 46.4", size=9.5, weight="600", fill=AMBER, mono=True))

    # Plot points
    for s in screens:
        x = sx(s["pxCageEnergy"])
        y = sy(s["boldShare"])
        g = s["group"]
        if g == "M":
            parts.append(f'  <circle cx="{x:.1f}" cy="{y:.1f}" r="4.6" fill="{EMERALD}" fill-opacity="0.88" stroke="{BG}" stroke-width="1.1"/>')
        elif g == "C":
            parts.append(f'  <rect x="{x-4.0:.1f}" y="{y-4.0:.1f}" width="8.0" height="8.0" rx="1.5" fill="{AMBER}" fill-opacity="0.82" stroke="{BG}" stroke-width="1.1"/>')
        else:
            r = 5.6
            pts = f"{x:.1f},{y-r:.1f} {x+r:.1f},{y:.1f} {x:.1f},{y+r:.1f} {x-r:.1f},{y:.1f}"
            parts.append(f'  <polygon points="{pts}" fill="{ROSE}" fill-opacity="0.95" stroke="{BG}" stroke-width="1.1"/>')

    # Clean non-overlapping callout badge for Calm Masterwork Zone (placed in open upper-right quadrant? No, clean badge right above the zone at x=292, y=18%)
    parts.append(f'  <line x1="{sx(24):.1f}" y1="{sy(14):.1f}" x2="{sx(31):.1f}" y2="{sy(19.5):.1f}" stroke="{EMERALD}" stroke-width="1" stroke-opacity="0.7"/>')
    parts.append(f'  <rect x="{sx(31):.1f}" y="{sy(23.5):.1f}" width="166" height="30" rx="5" fill="{BG}" fill-opacity="0.9" stroke="{EMERALD}" stroke-opacity="0.55"/>')
    parts.append(text(sx(31) + 8, sy(23.5) + 12.5, "CALM MASTERWORK ZONE", size=9, weight="700", fill=EMERALD, mono=True))
    parts.append(text(sx(31) + 8, sy(23.5) + 24, "88.9% admired → STOP / POLISH", size=9, fill="#9FEAE0"))

    # Hand-placed crisp landmark labels (verified non-overlapping)
    by_id = {s["id"]: s for s in screens}
    landmarks = [
        ("m-grafana-2", "Grafana", 0, -10, "middle", EMERALD),
        ("c-bugzilla-list", "Bugzilla", -9, -6, "end", AMBER),
        ("c-swagger", "Swagger", 8, 3, "start", AMBER),
        ("c-gerrit", "Gerrit", 8, -7, "start", AMBER),
        ("a-raw-claude-workflow", "Raw AI build", -6, -10, "end", ROSE),
        ("a-ablation-v3-compiler", "AI clutter build", 0, -11, "middle", ROSE),
    ]
    for sid, label, dx, dy, anchor, col in landmarks:
        if sid not in by_id:
            continue
        s = by_id[sid]
        x, y = sx(s["pxCageEnergy"]), sy(s["boldShare"])
        parts.append(text(x + dx, y + dy, label, size=10, weight="600", fill=col, anchor=anchor))

    # Right Side Panel: Legend + Cohort Medians + Anti-Goodhart Veto
    rx, ry, rw, rh = 688, 106, 240, 338
    parts.append(f'  <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="10" fill="{PANEL}" stroke="{BORDER}"/>')
    parts.append(text(rx + 16, ry + 26, "COHORTS (N = 61)", size=10.5, weight="700", fill=MUTED, mono=True, letter_spacing="0.08em"))

    # Legend items
    parts.append(f'  <circle cx="{rx+22}" cy="{ry+46}" r="4.8" fill="{EMERALD}"/>')
    parts.append(text(rx + 35, ry + 50, "Masterworks (n = 27)", size=11.5, weight="600", fill=INK))
    parts.append(f'  <rect x="{rx+17.8}" y="{ry+62.8}" width="8.4" height="8.4" rx="1.5" fill="{AMBER}"/>')
    parts.append(text(rx + 35, ry + 71, "Legacy Enterprise (n = 26)", size=11.5, weight="600", fill=INK))
    dpx, dpy = rx + 22, ry + 88
    parts.append(f'  <polygon points="{dpx},{dpy-5.5} {dpx+5.5},{dpy} {dpx},{dpy+5.5} {dpx-5.5},{dpy}" fill="{ROSE}"/>')
    parts.append(text(rx + 35, ry + 92, "Complex AI Builds (n = 8)", size=11.5, weight="600", fill=INK))

    parts.append(f'  <line x1="{rx+16}" y1="{ry+108}" x2="{rx+rw-16}" y2="{ry+108}" stroke="{BORDER}"/>')
    parts.append(text(rx + 16, ry + 128, "COHORT MEDIANS", size=10.5, weight="700", fill=MUTED, mono=True, letter_spacing="0.08em"))

    rows = [
        ("boldShare", f"{med['M']['boldShare']:.1f}%", f"{med['C']['boldShare']:.1f}%", f"{med['A']['boldShare']:.1f}%"),
        ("pxCageEnergy", f"{med['M']['pxCageEnergy']:.1f}", f"{med['C']['pxCageEnergy']:.1f}", f"{med['A']['pxCageEnergy']:.1f}"),
        ("pxRuleLen", f"{med['M']['pxRuleLen']/1000:.1f}k", f"{med['C']['pxRuleLen']/1000:.1f}k", f"{med['A']['pxRuleLen']/1000:.1f}k"),
        ("inflation3", f"{med['M']['inflation3']:.1f}", f"{med['C']['inflation3']:.1f}", f"{med['A']['inflation3']:.1f}"),
    ]
    # Header row
    parts.append(text(rx + 16, ry + 148, "Metric", size=10, fill=SUBTLE, mono=True))
    parts.append(text(rx + 126, ry + 148, "M", size=10, weight="700", fill=EMERALD, anchor="end", mono=True))
    parts.append(text(rx + 174, ry + 148, "Leg", size=10, weight="700", fill=AMBER, anchor="end", mono=True))
    parts.append(text(rx + 224, ry + 148, "AI", size=10, weight="700", fill=ROSE, anchor="end", mono=True))
    for i, (m_name, mv, cv, av) in enumerate(rows):
        my = ry + 168 + i * 22
        parts.append(text(rx + 16, my, m_name, size=10.5, fill=MUTED, mono=True))
        parts.append(text(rx + 126, my, mv, size=10.5, weight="600", fill=EMERALD, anchor="end", mono=True))
        parts.append(text(rx + 174, my, cv, size=10.5, fill=AMBER, anchor="end", mono=True))
        parts.append(text(rx + 224, my, av, size=10.5, weight="700", fill=ROSE, anchor="end", mono=True))

    parts.append(f'  <line x1="{rx+16}" y1="{ry+248}" x2="{rx+rw-16}" y2="{ry+248}" stroke="{BORDER}"/>')
    parts.append(text(rx + 16, ry + 268, "ANTI-GOODHART VETO", size=10.5, weight="700", fill=EMERALD, mono=True, letter_spacing="0.06em"))
    parts.append(text(rx + 16, ry + 286, "Exit 2 rollback on deleted", size=11, fill=MUTED))
    parts.append(text(rx + 16, ry + 302, "controls, broken card closure,", size=11, fill=MUTED))
    parts.append(text(rx + 16, ry + 318, "bleached badges, or P0 bugs.", size=11, fill=MUTED))

    parts.append(text(32, 460, "Source: skills/ui-craft/data/reference-61.json · Regenerated deterministically via scripts/generate_figures.py", size=10, fill=SUBTLE))

    return svg_wrap(w, h, "\n".join(parts))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    figs = {
        "01-mental-model.svg": build_fig1_mental_model(),
        "02-trigger-geometry.svg": build_fig2_trigger_geometry(),
        "03-behavioral-lift.svg": build_fig3_behavioral_lift(),
        "04-ui-craft-calibration.svg": build_fig4_ui_craft(),
    }
    for fname, content in figs.items():
        p = OUT / fname
        p.write_text(content, encoding="utf-8")
        print(f"wrote {p.relative_to(ROOT)} ({len(content):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
