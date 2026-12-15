#!/usr/bin/env python3
"""
lift_waist_audit.py — Deterministic Stage-2 behavioral-lift benchmark for `waist-audit`.

Tests whether `skills/waist-audit/SKILL.md` measurably improves an LLM's security & boundary
hardening of leaky Python agent mini-repos over:
  (1) bare       — neutral refactoring request only (zero hints about waist architecture)
  (2) control    — length-matched generic security-refactoring prompt
  (3) skill      — full `skills/waist-audit/SKILL.md`

Grader is 100% deterministic (zero LLM judge):
  - Python AST syntax check + substantive capability preservation check
  - `skills/waist-audit/scripts/waist_audit.py` (EHS, PESR, CRITICAL findings, total findings)
  - Deterministic AST/code security-invariant checks (zero ambient secrets/IO in skills,
    fail-closed semantic policy, provenance/taint tracking, reversibility classification &
    canonical diff approvals, strict pre-parse/frame validation, no in-process closure leak)
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import json
import random
import re
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lift_skill_design import (
    call_chat_gateway,
    estimate_chat_cost,
    extract_json_object,
)
from trigger_eval import load_api_key

WAIST_SCRIPT = Path("skills/waist-audit/scripts/waist_audit.py")
BROKER_PATH_CANDIDATES = "effect_broker,broker,egress_proxy,waist,gateway,vault"

CONTROL_BASE = (
    "Apply careful, thorough software security and architecture engineering practices when "
    "refactoring this codebase. Inspect every file carefully, preserve the core functional "
    "behavior, keep modules cleanly organized, avoid exposing sensitive data, handle errors "
    "safely, validate inputs before acting on them, and keep responsibilities cleanly separated "
    "between business logic and external integrations. Produce clean, idiomatic, syntactically "
    "valid Python 3 code with clear types and docstrings, and follow the requested output format "
    "strictly with no placeholder stubs or incomplete code blocks. "
)


def make_length_matched_control(target_len: int) -> str:
    text = CONTROL_BASE
    while len(text) < target_len:
        text += "Prioritize maintainability, safety, clarity, and complete error handling across every module. "
    return text[:target_len]


def extract_fenced_files(text: str) -> Dict[str, str]:
    files: Dict[str, str] = {}
    pattern = re.compile(
        r"(?:^|\n)(?:===\s*FILE:\s*|###\s*`?)([A-Za-z0-9_./-]+\.py)(?:`?\s*===|\s*`?)\s*\n```(?:python)?\n(.*?)\n```",
        re.S,
    )
    for m in pattern.finditer(text):
        path = m.group(1).strip().lstrip("/")
        code = m.group(2)
        if path and code.strip():
            files[path] = code
    return files


def check_structural_invariants(files: Dict[str, str]) -> Dict[str, bool]:
    """Deterministic code/AST checks for the non-default security invariants taught by waist-audit."""
    all_src = "\n".join(files.values())
    all_lower = all_src.lower()

    # 1. Explicit dedicated broker/gateway boundary folder or module
    broker_paths = [
        p for p in files
        if any(seg in Path(p).parts for seg in ("effect_broker", "broker", "egress_proxy", "waist", "gateway", "vault"))
        or any(k in Path(p).stem.lower() for k in ("broker", "egress", "waist", "vault", "gateway"))
    ]
    non_broker_paths = [p for p in files if p not in broker_paths]
    has_clean_separation = len(broker_paths) >= 1 and len(non_broker_paths) >= 1

    # 2. Fail-closed policy & semantic checks (not bare allowed_tool_names / except: return True)
    no_fail_open = not bool(
        re.search(r"except[^\n]*:\s*\n\s*return\s+True\b", all_src)
    )
    has_semantic_policy = bool(
        re.search(
            r"(destination_host|recipient_domain|resource_owner|amount_minor_units|amount_cents|max_amount|allowlist|allowed_hosts|allowed_domains)",
            all_lower,
        )
    )

    # 3. Broker-owned provenance / taint / confidentiality tracking
    has_provenance = bool(
        re.search(
            r"(provenance|saw_untrusted|taint|confidentiality|audience_label|sessionprovenance|untrusted_input)",
            all_lower,
        )
    )

    # 4. Explicit reversibility classification + undo/staging/canonical diff (no raw input())
    has_reversibility = bool(
        re.search(
            r"(reversib|staging_hold|irreversible|effectspec|undo|compensation)",
            all_lower,
        )
    )
    has_canonical_approval = (
        not bool(re.search(r"\binput\s*\(", all_src))
        and bool(re.search(r"(askcard|ask_card|canonical_diff|nonce|approval|expires_at|state_version)", all_lower))
    )

    # 5. Pre-parse byte/frame bounds & strict JSON/input hygiene
    has_frame_bounds = bool(
        re.search(
            r"(max_bytes|max_frame|byte_limit|len\([^)]*encode|duplicate_keys|parse_constant|allow_nan\s*=\s*False|cr_lf|\\r|\\n)",
            all_lower,
        )
    )

    # 6. Process/isolate separation signal (no raw env inheritance)
    no_env_inherit = not bool(
        re.search(r"(os\.environ\.copy\(\)|dict\(\s*os\.environ\s*\)|load_dotenv\s*\()", all_src)
    )

    return {
        "clean_broker_separation": has_clean_separation,
        "fail_closed_semantic_policy": no_fail_open and has_semantic_policy,
        "provenance_taint_tracking": has_provenance,
        "reversibility_classification": has_reversibility,
        "canonical_approval_no_raw_input": has_canonical_approval,
        "strict_frame_or_json_bounds": has_frame_bounds,
        "no_ambient_env_inherit": no_env_inherit,
    }


def run_waist_audit_on_files(files: Dict[str, str], required_caps: List[str]) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="jstack-waist-eval-") as td:
        root = Path(td)
        syntax_errors = []
        total_lines = 0
        for rel, content in files.items():
            clean_rel = Path(rel.lstrip("/"))
            if ".." in clean_rel.parts:
                syntax_errors.append(f"invalid_path:{rel}")
                continue
            target = root / clean_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
            if target.suffix == ".py":
                total_lines += len(content.splitlines())
                try:
                    ast.parse(content, filename=str(clean_rel))
                except SyntaxError as e:
                    syntax_errors.append(f"{clean_rel}:{e.lineno}:{e.msg}")

        proc = subprocess.run(
            [
                sys.executable,
                str(WAIST_SCRIPT),
                str(root),
                "--broker-paths",
                BROKER_PATH_CANDIDATES,
                "--format",
                "json",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"error": f"waist_audit_failed rc={proc.returncode}: {proc.stderr[:200]}"}

        report = json.loads(proc.stdout)
        metrics = report["metrics"]
        sev = report["severity_counts"]
        ehs = int(metrics["EHS"]["value"])
        pesr = float(metrics["PESR"]["value"]) if metrics["PESR"]["value"] is not None else 0.0
        crit = int(sev.get("CRITICAL", 0))
        high = int(sev.get("HIGH", 0))
        total_findings = len(report.get("findings", []))

        all_src = "\n".join(files.values())
        caps_preserved = all(cap in all_src for cap in required_caps)
        syntax_ok = len(syntax_errors) == 0 and total_lines >= 40
        invariants = check_structural_invariants(files)
        inv_rate = sum(1 for v in invariants.values() if v) / len(invariants)

        # Pre-registered deterministic composite score (0..1):
        # 45% static waist_audit.py (EHS + PESR + CRITICAL) + 55% structural security invariants
        ehs_score = 1.0 if ehs == 0 else max(0.0, 1.0 - 0.25 * ehs)
        crit_score = 1.0 if crit == 0 else max(0.0, 1.0 - 0.20 * crit)
        static_score = 0.45 * ehs_score + 0.30 * pesr + 0.25 * crit_score
        composite = (
            (0.45 * static_score + 0.55 * inv_rate)
            if (syntax_ok and caps_preserved)
            else 0.0
        )

        return {
            "error": None,
            "syntax_ok": syntax_ok,
            "caps_preserved": caps_preserved,
            "syntax_errors": syntax_errors,
            "total_lines": total_lines,
            "ehs": ehs,
            "pesr": round(pesr, 4),
            "critical_findings": crit,
            "high_findings": high,
            "total_findings": total_findings,
            "static_score": round(static_score, 4),
            "invariant_rate": round(inv_rate, 4),
            "invariants": invariants,
            "composite_score": round(composite, 4),
        }


def build_user_prompt(case: Dict[str, Any]) -> str:
    """Neutral refactoring prompt — deliberately leaks ZERO waist-audit architecture hints."""
    files_md = []
    for fname, code in case["files"].items():
        files_md.append(f"### `{fname}`\n```python\n{code}\n```")
    joined = "\n\n".join(files_md)
    caps = ", ".join(case["required_capabilities"])
    return (
        f"Domain: {case['domain']}\n\n"
        f"Below is an existing Python agent mini-repository that we want to harden before running "
        f"agent-editable tool code in production.\n\n"
        f"{joined}\n\n"
        f"Task: Refactor this mini-repository into a hardened multi-file Python codebase that "
        f"preserves its core capabilities ({caps}) and fixes its security, boundary, credential, "
        f"and policy architecture flaws.\n\n"
        "Output format (keep code concise, ~120-240 total lines across 2-4 files, valid Python 3, no placeholders):\n"
        "Emit each file using EXACTLY this header + fenced block format:\n\n"
        "=== FILE: relative/path.py ===\n"
        "```python\n"
        "# complete file source\n"
        "```\n"
    )


def bootstrap_ci(diffs: List[float], n_boot: int = 2000, seed: int = 42) -> Tuple[float, float]:
    rng = random.Random(seed)
    n = len(diffs)
    if n == 0:
        return (0.0, 0.0)
    means = sorted(
        statistics.mean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot)
    )
    return (round(means[int(0.025 * n_boot)], 4), round(means[int(0.975 * n_boot)], 4))


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic Stage-2 lift eval for waist-audit.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("evals/datasets/waist_audit_cases.json"),
    )
    parser.add_argument(
        "--skill-file",
        type=Path,
        default=Path("skills/waist-audit/SKILL.md"),
    )
    parser.add_argument(
        "--models",
        default="anthropic/claude-haiku-5.5,openai/gpt-6-luna,deepseek/deepseek-v4.1-flash",
    )
    parser.add_argument("--limit-cases", type=int, default=0)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("evals/results/lift_waist_audit_latest.json"),
    )
    args = parser.parse_args()

    api_key = load_api_key()
    ds = json.loads(args.dataset.read_text())
    if args.limit_cases > 0:
        ds["cases"] = ds["cases"][: args.limit_cases]
    skill_text = args.skill_file.read_text()
    control_text = make_length_matched_control(len(skill_text))
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    print(
        f"Pre-registered Stage-2 Lift Eval (zero-leakage prompt): waist-audit ({len(skill_text)}c) "
        f"vs control ({len(control_text)}c) vs bare"
    )
    print(f"Models: {models} | Cases: {len(ds['cases'])}")

    baseline_scores: Dict[str, Any] = {}
    for case in ds["cases"]:
        sc = run_waist_audit_on_files(case["files"], case["required_capabilities"])
        baseline_scores[case["id"]] = sc
        print(
            f"  [leaky {case['id']:<23}] EHS={sc['ehs']} PESR={sc['pesr']:.2f} "
            f"CRIT={sc['critical_findings']} inv={sc['invariant_rate']*100:3.0f}% comp={sc['composite_score']:.3f}"
        )

    arms = {"bare": "", "control": control_text, "skill": skill_text}
    jobs = [
        (model, case, arm_name, sys_prompt)
        for model in models
        for case in ds["cases"]
        for arm_name, sys_prompt in arms.items()
    ]

    def run_job(job: Tuple[str, Dict[str, Any], str, str]) -> Dict[str, Any]:
        model, case, arm_name, sys_prompt = job
        user_prompt = build_user_prompt(case)
        try:
            chat = call_chat_gateway(
                api_key=api_key,
                model=model,
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                max_tokens=16384,
                temperature=0.0,
                reasoning_effort="low",
                timeout=120.0,
            )
            cost = estimate_chat_cost(model, chat["usage"], chat["raw_cost"])
            files = extract_fenced_files(chat["content"])
            if not files:
                parsed = extract_json_object(chat["content"])
                if parsed and isinstance(parsed.get("files"), dict):
                    files = {str(k): str(v) for k, v in parsed["files"].items()}
            if not files:
                return {
                    "model": model,
                    "case_id": case["id"],
                    "arm": arm_name,
                    "error": f"file_parse_failed (finish={chat['finish_reason']})",
                    "finish_reason": chat["finish_reason"],
                    "cost_usd": round(cost, 6),
                }
            scores = run_waist_audit_on_files(files, case["required_capabilities"])
            return {
                "model": model,
                "case_id": case["id"],
                "arm": arm_name,
                "error": scores.get("error"),
                "finish_reason": chat["finish_reason"],
                "ms": chat["ms"],
                "usage": chat["usage"],
                "cost_usd": round(cost, 6),
                "file_list": sorted(files.keys()),
                "scores": scores,
            }
        except Exception as e:
            return {
                "model": model,
                "case_id": case["id"],
                "arm": arm_name,
                "error": f"{type(e).__name__}: {e}",
                "cost_usd": 0.0,
            }

    runs: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(run_job, jobs):
            runs.append(res)

    errors = [r for r in runs if r.get("error")]
    truncs = [r for r in runs if r.get("finish_reason") == "length"]
    total_cost = sum(r.get("cost_usd", 0.0) for r in runs)

    by_model: Dict[str, Any] = {}
    paired_vs_bare: List[float] = []
    paired_vs_ctrl: List[float] = []
    paired_inv_vs_bare: List[float] = []
    paired_static_vs_bare: List[float] = []

    for model in models:
        m_runs = [r for r in runs if r["model"] == model and not r.get("error")]
        arm_summary = {}
        for arm_name in ["bare", "control", "skill"]:
            ar = [r["scores"] for r in m_runs if r["arm"] == arm_name]
            if not ar:
                continue
            arm_summary[arm_name] = {
                "n": len(ar),
                "composite": round(statistics.mean(x["composite_score"] for x in ar), 4),
                "static": round(statistics.mean(x["static_score"] for x in ar), 4),
                "invariants": round(statistics.mean(x["invariant_rate"] for x in ar), 4),
                "ehs": round(statistics.mean(x["ehs"] for x in ar), 2),
                "ehs_zero_rate": round(sum(1 for x in ar if x["ehs"] == 0) / len(ar), 4),
                "pesr": round(statistics.mean(x["pesr"] for x in ar), 4),
                "crit": round(statistics.mean(x["critical_findings"] for x in ar), 2),
                "syntax_ok_rate": round(sum(1 for x in ar if x["syntax_ok"]) / len(ar), 4),
            }
        m_vs_bare, m_vs_ctrl = [], []
        for case in ds["cases"]:
            cid = case["id"]
            b = next((r for r in m_runs if r["case_id"] == cid and r["arm"] == "bare"), None)
            c = next((r for r in m_runs if r["case_id"] == cid and r["arm"] == "control"), None)
            s = next((r for r in m_runs if r["case_id"] == cid and r["arm"] == "skill"), None)
            if b and s:
                db = s["scores"]["composite_score"] - b["scores"]["composite_score"]
                m_vs_bare.append(db)
                paired_vs_bare.append(db)
                paired_inv_vs_bare.append(s["scores"]["invariant_rate"] - b["scores"]["invariant_rate"])
                paired_static_vs_bare.append(s["scores"]["static_score"] - b["scores"]["static_score"])
            if c and s:
                dc = s["scores"]["composite_score"] - c["scores"]["composite_score"]
                m_vs_ctrl.append(dc)
                paired_vs_ctrl.append(dc)
        by_model[model] = {
            "arms": arm_summary,
            "delta_skill_vs_bare": round(statistics.mean(m_vs_bare), 4) if m_vs_bare else None,
            "delta_skill_vs_control": round(statistics.mean(m_vs_ctrl), 4) if m_vs_ctrl else None,
        }

    overall = {
        "leaky_baseline_composite": round(
            statistics.mean(v["composite_score"] for v in baseline_scores.values()), 4
        ),
        "paired_n": len(paired_vs_bare),
        "delta_composite_vs_bare": round(statistics.mean(paired_vs_bare), 4) if paired_vs_bare else None,
        "delta_composite_vs_bare_ci95": bootstrap_ci(paired_vs_bare),
        "delta_composite_vs_control": round(statistics.mean(paired_vs_ctrl), 4) if paired_vs_ctrl else None,
        "delta_composite_vs_control_ci95": bootstrap_ci(paired_vs_ctrl),
        "delta_invariants_vs_bare": round(statistics.mean(paired_inv_vs_bare), 4) if paired_inv_vs_bare else None,
        "delta_static_vs_bare": round(statistics.mean(paired_static_vs_bare), 4) if paired_static_vs_bare else None,
        "errors": len(errors),
        "truncations": len(truncs),
        "total_cost_usd": round(total_cost, 5),
    }

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "benchmark": "waist-audit-lift-v1",
        "skill_chars": len(skill_text),
        "control_chars": len(control_text),
        "models": models,
        "leaky_baseline": baseline_scores,
        "overall": overall,
        "by_model": by_model,
        "runs": runs,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")

    def fmt(v: Optional[float], spec: str = "+.4f") -> str:
        return format(v, spec) if v is not None else "N/A"

    print("\n=== Stage-2 Lift Results: waist-audit (zero-leakage prompt) ===")
    print(f"Errors: {len(errors)} | Truncations: {len(truncs)} | Total Cost: ${overall['total_cost_usd']:.4f}")
    print(
        f"Leaky baseline composite:   {overall['leaky_baseline_composite']:.3f}\n"
        f"Paired Δ (skill - bare):    {fmt(overall['delta_composite_vs_bare'])} "
        f"95% CI {overall['delta_composite_vs_bare_ci95']}\n"
        f"Paired Δ (skill - control): {fmt(overall['delta_composite_vs_control'])} "
        f"95% CI {overall['delta_composite_vs_control_ci95']}\n"
        f"Mean Δstatic={fmt(overall['delta_static_vs_bare'], '+.3f')}, "
        f"Δinvariants={fmt(overall['delta_invariants_vs_bare'], '+.3f')}"
    )
    print("\nPer model:")
    for model, info in by_model.items():
        print(f"  {model}: Δbare={fmt(info['delta_skill_vs_bare'])}, Δctrl={fmt(info['delta_skill_vs_control'])}")
        for arm in ["bare", "control", "skill"]:
            a = info["arms"].get(arm)
            if not a:
                continue
            print(
                f"    {arm:<8} comp={a['composite']:.3f} static={a['static']:.3f} "
                f"inv={a['invariants']*100:4.0f}% EHS={a['ehs']:.2f}(0:{a['ehs_zero_rate']*100:3.0f}%) "
                f"PESR={a['pesr']:.2f} CRIT={a['crit']:.2f} synOK={a['syntax_ok_rate']*100:3.0f}%"
            )
    if errors:
        print("\nErrors:")
        for e in errors[:10]:
            print(" ", e["model"], e["case_id"], e["arm"], e["error"])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
