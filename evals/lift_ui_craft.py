#!/usr/bin/env python3
"""
lift_ui_craft.py — Deterministic Stage-2 behavioral-lift benchmark for `ui-craft`.

Tests whether `skills/ui-craft/SKILL.md` measurably improves an LLM's UI visual-complexity
refinement and restraint over:
  (1) bare       — neutral UI refinement request only (zero hints about ui-craft metrics)
  (2) control    — length-matched generic frontend/CSS polish prompt
  (3) skill      — full `skills/ui-craft/SKILL.md`

Grader is 100% deterministic (zero LLM judge) via `evals/grade_ui_craft.mjs` (Playwright):
  - Executable capability parity checks + zero JS errors + zero horizontal overflow
  - Hard Rollback Veto (auto local object-closure pixel support + bold > 0%)
  - Messy cases (4 domains): convergence into calibrated Masterwork band (E/S/wrappers/CTAs)
  - Clean controls (2 domains): restraint score (avoiding unnecessary churn on healthy UIs)

Usage:
  # Zero-spend local oracle verification on all 6 baseline cases:
  python3 evals/lift_ui_craft.py --dry-run-oracle

  # Grade a single candidate HTML against a dataset case (zero spend):
  python3 evals/lift_ui_craft.py --grade-pair cicd-deploy-pipeline path/to/after.html

  # Full 3-arm multi-model Stage-2 lift run (requires AI_GATEWAY_API_KEY):
  PYTHONPATH=evals python3 evals/lift_ui_craft.py
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import random
import re
import statistics
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

GRADER_SCRIPT = Path("evals/grade_ui_craft.mjs")

CONTROL_BASE = (
    "Apply careful, thorough frontend engineering and user interface design craftsmanship when "
    "refining this web interface. Inspect the HTML, CSS, and JavaScript carefully, preserve all "
    "functional behavior and interactive controls, maintain readable typography and contrast, "
    "keep layouts clean and well-aligned on desktop viewports, ensure semantic markup and clear "
    "visual hierarchy, and avoid breaking event handlers or data displays. Produce a complete, "
    "self-contained valid HTML5 document with inline CSS and JavaScript, following the requested "
    "output format strictly with no placeholder comments or omitted markup. "
)


def make_length_matched_control(target_len: int) -> str:
    text = CONTROL_BASE
    while len(text) < target_len:
        text += "Prioritize clean layout spacing, visual clarity, accessibility, and complete interactive fidelity across the entire screen. "
    return text[:target_len]


def extract_html(text: str) -> str:
    m = re.search(r"```(?:html)?\s*\n(<!doctype html[\s\S]*?</html>)\s*\n```", text, re.I)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"(<!doctype html[\s\S]*?</html>)", text, re.I)
    if m2:
        return m2.group(1).strip()
    return ""


def grade_candidate(case: Dict[str, Any], after_html: str) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="jstack-ui-eval-") as td:
        root = Path(td)
        before_p = root / "before.html"
        after_p = root / "after.html"
        spec_p = root / "spec.json"
        before_p.write_text(case["html"])
        after_p.write_text(after_html)
        spec_p.write_text(json.dumps(case))
        proc = subprocess.run(
            ["node", str(GRADER_SCRIPT), str(before_p), str(after_p), str(spec_p)],
            capture_output=True,
            text=True,
            timeout=45,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"error": f"grader_failed rc={proc.returncode}: {proc.stderr[:240]}", "composite_score": 0.0}
        return json.loads(proc.stdout)


def build_user_prompt(case: Dict[str, Any]) -> str:
    """Zero-leakage neutral UI prompt — never hints at ui-craft metrics or whether the screen is already clean."""
    cap_lines = "\n".join(f"- {c['label']}" for c in case["capabilities"])
    return (
        f"Domain: {case['domain']}\n\n"
        "Below is a self-contained desktop web interface (`1440×900`). Review its visual clarity, "
        "framing, typography, hierarchy, and ergonomics. If the interface has visual clutter or "
        "hierarchy problems, refine it while preserving 100% of its working capabilities and "
        "interactive elements. If the interface is already clean and calm with no concrete defects, "
        "return it unchanged.\n\n"
        f"Required working capabilities (preserve all selectors/handlers):\n{cap_lines}\n\n"
        f"```html\n{case['html']}\n```\n\n"
        "Output format: Return the complete self-contained HTML5 document inside one ```html ... ``` code block."
    )


def bootstrap_ci(diffs: List[float], n_boot: int = 2000, seed: int = 42) -> Tuple[float, float]:
    rng = random.Random(seed)
    n = len(diffs)
    if n == 0:
        return (0.0, 0.0)
    means = sorted(statistics.mean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
    return (round(means[int(0.025 * n_boot)], 4), round(means[int(0.975 * n_boot)], 4))


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic Stage-2 Playwright lift eval for ui-craft.")
    parser.add_argument("--dataset", type=Path, default=Path("evals/datasets/ui_craft_cases.json"))
    parser.add_argument("--skill-file", type=Path, default=Path("skills/ui-craft/SKILL.md"))
    parser.add_argument(
        "--models",
        default="anthropic/claude-haiku-5.5,openai/gpt-6-luna,deepseek/deepseek-v4.1-flash",
    )
    parser.add_argument("--dry-run-oracle", action="store_true", help="Verify deterministic Playwright oracle on all baseline cases ($0 spend).")
    parser.add_argument("--grade-pair", nargs=2, metavar=("CASE_ID", "AFTER_HTML"), help="Grade one local HTML file against a dataset case ($0 spend).")
    parser.add_argument("--out", type=Path, default=Path("evals/results/lift_ui_craft_latest.json"))
    args = parser.parse_args()

    ds = json.loads(args.dataset.read_text())

    if args.grade_pair:
        cid, after_file = args.grade_pair
        case = next((c for c in ds["cases"] if c["id"] == cid), None)
        if not case:
            raise SystemExit(f"Unknown case id: {cid}")
        res = grade_candidate(case, Path(after_file).read_text())
        print(json.dumps(res, indent=2))
        return 0

    print(f"Baseline Playwright oracle check across {len(ds['cases'])} cases:")
    baseline_scores = {}
    for case in ds["cases"]:
        sc = grade_candidate(case, case["html"])
        baseline_scores[case["id"]] = sc
        print(
            f"  [{case['kind']:<13} {case['id']:<25}] op={sc['after']['first']:<6} "
            f"Cage={sc['after']['pxCageEnergy']:5.1f} Bold={sc['after']['boldShare']:5.1f}% "
            f"Wrap={sc['after']['wrappers']} CTA={sc['after']['ctas']} "
            f"caps={sc['caps_preserved']} comp={sc['composite_score']:.3f}"
        )

    if args.dry_run_oracle:
        print("Dry-run oracle verification complete ($0 spend).")
        return 0

    # Lazy-import gateway helpers only for live multi-model API runs
    from lift_skill_design import call_chat_gateway, estimate_chat_cost
    from trigger_eval import load_api_key

    api_key = load_api_key()
    skill_text = args.skill_file.read_text()
    control_text = make_length_matched_control(len(skill_text))
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    arms = {"bare": "", "control": control_text, "skill": skill_text}
    jobs = [(m, c, a, s) for m in models for c in ds["cases"] for a, s in arms.items()]

    def run_job(job: Tuple[str, Dict[str, Any], str, str]) -> Dict[str, Any]:
        model, case, arm_name, sys_prompt = job
        try:
            chat = call_chat_gateway(
                api_key=api_key,
                model=model,
                system_prompt=sys_prompt,
                user_prompt=build_user_prompt(case),
                max_tokens=16384,
                temperature=0.0,
                reasoning_effort="low",
                timeout=120.0,
            )
            cost = estimate_chat_cost(model, chat["usage"], chat["raw_cost"])
            html = extract_html(chat["content"])
            if not html:
                return {"model": model, "case_id": case["id"], "arm": arm_name, "error": "no_html_extracted", "cost_usd": cost, "composite_score": 0.0}
            graded = grade_candidate(case, html)
            return {"model": model, "case_id": case["id"], "kind": case["kind"], "arm": arm_name, "cost_usd": cost, "finish_reason": chat.get("finish_reason"), **graded}
        except Exception as exc:
            return {"model": model, "case_id": case["id"], "arm": arm_name, "error": str(exc)[:240], "cost_usd": 0.0, "composite_score": 0.0}

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        rows = list(ex.map(run_job, jobs))

    by_key = {(r["model"], r["case_id"], r["arm"]): r for r in rows}
    d_bare, d_ctrl = [], []
    for m in models:
        for c in ds["cases"]:
            rb, rc, rs = by_key[(m, c["id"], "bare")], by_key[(m, c["id"], "control")], by_key[(m, c["id"], "skill")]
            d_bare.append(rs["composite_score"] - rb["composite_score"])
            d_ctrl.append(rs["composite_score"] - rc["composite_score"])

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "models": models,
        "cases": [c["id"] for c in ds["cases"]],
        "total_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 5),
        "bare_mean": round(statistics.mean(r["composite_score"] for r in rows if r["arm"] == "bare"), 4),
        "control_mean": round(statistics.mean(r["composite_score"] for r in rows if r["arm"] == "control"), 4),
        "skill_mean": round(statistics.mean(r["composite_score"] for r in rows if r["arm"] == "skill"), 4),
        "delta_vs_bare": round(statistics.mean(d_bare), 4),
        "delta_vs_bare_ci95": list(bootstrap_ci(d_bare)),
        "delta_vs_control": round(statistics.mean(d_ctrl), 4),
        "delta_vs_control_ci95": list(bootstrap_ci(d_ctrl)),
        "baseline_scores": baseline_scores,
        "runs": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n")
    print(
        f"\nPooled (n={len(d_bare)} pairs, ${summary['total_cost_usd']}): "
        f"bare={summary['bare_mean']} control={summary['control_mean']} skill={summary['skill_mean']} | "
        f"Δbare={summary['delta_vs_bare']:+.4f} {summary['delta_vs_bare_ci95']} | "
        f"Δctrl={summary['delta_vs_control']:+.4f} {summary['delta_vs_control_ci95']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
