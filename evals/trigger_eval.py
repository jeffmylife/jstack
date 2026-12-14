#!/usr/bin/env python3
"""
trigger_eval.py — Fast, low-cost catalog routing-entropy & boolean-leakage audit for JStack.

Scores every skill in `skills/*/SKILL.md` (plus `none`) across a cross-domain prompt suite
using a pinned System One decision model (default: `typesafe-ai/jev-1.14.0` via Vercel AI Gateway).

Zero external dependencies (Python 3.9+ standard library only).

Usage:
  python3 evals/trigger_eval.py
  python3 evals/trigger_eval.py --suite evals/suites/jstack_v1_triggers.jsonl --model typesafe-ai/jev-1.14.0
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_MODEL = "typesafe-ai/jev-1.14.0"
DEFAULT_BASE_URL = "https://ai-gateway.vercel.sh/v4/ai"


def load_api_key() -> str:
    if os.environ.get("AI_GATEWAY_API_KEY"):
        return os.environ["AI_GATEWAY_API_KEY"].strip()
    key_file = Path.home() / ".keys" / "AI_GATEWAY_API_KEY"
    if key_file.exists():
        raw = key_file.read_text().strip()
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                line = line.split("=", 1)[1].strip().strip('"').strip("'")
            if line:
                return line
    raise RuntimeError(
        "Missing AI_GATEWAY_API_KEY (set env var or store in ~/.keys/AI_GATEWAY_API_KEY)."
    )


def load_catalog(skills_dir: Path) -> List[Dict[str, str]]:
    skills = []
    for d in sorted(skills_dir.iterdir()):
        sm = d / "SKILL.md"
        if not d.is_dir() or not sm.exists():
            continue
        lines = sm.read_text().splitlines()
        if not lines or lines[0].strip() != "---":
            raise ValueError(f"{sm}: missing YAML frontmatter")
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
        fm = "\n".join(lines[1:end])
        m_name = re.search(r'^name:\s*"?([^"\n]+)"?\s*$', fm, re.M)
        m_desc = re.search(r'^description:\s*"?(.+?)"?\s*$', fm, re.M)
        if not m_name or not m_desc:
            raise ValueError(f"{sm}: missing name or description")
        skills.append(
            {
                "name": m_name.group(1).strip(),
                "description": m_desc.group(1).strip(),
            }
        )
    return skills


def load_suite(suite_path: Path) -> List[Dict[str, Any]]:
    rows = []
    for line in suite_path.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def shannon_entropy(probs: Dict[str, float]) -> float:
    h = 0.0
    for p in probs.values():
        if p > 1e-12:
            h -= p * math.log2(p)
    return h


def call_gateway_decide(
    *,
    api_key: str,
    base_url: str,
    model: str,
    state_text: str,
    questions: Dict[str, Any],
    timeout: float = 30.0,
) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/decision-model"
    payload = {
        "stateParts": [{"type": "text", "text": state_text}],
        "questions": questions,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "ai-gateway-protocol-version": "0.0.1",
            "ai-gateway-auth-method": "api-key",
            "ai-decision-model-specification-version": "4",
            "ai-model-id": model,
        },
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e
    elapsed_ms = round((time.perf_counter() - t0) * 1000)
    return {"body": body, "ms": elapsed_ms}


def build_state_and_questions(
    catalog: List[Dict[str, str]], prompt: str
) -> Tuple[str, Dict[str, Any]]:
    state_text = f"User request:\n{prompt}"

    criteria = {s["name"]: s["description"] for s in catalog}
    criteria["none"] = (
        "No specialized skill clearly applies; answer directly with normal coding or general assistance."
    )
    questions: Dict[str, Any] = {
        "route": {
            "type": "choice",
            "instructions": (
                "Select the single best agent skill to load for this user request, "
                "or select 'none' if no skill clearly applies."
            ),
            "criteria": criteria,
        }
    }
    for s in catalog:
        questions[f"bool__{s['name']}"] = {
            "type": "boolean",
            "instructions": (
                f"Should the '{s['name']}' skill be loaded for this user request? "
                f"Skill description: {s['description']}"
            ),
        }
    return state_text, questions


def eval_case(
    case: Dict[str, Any],
    catalog: List[Dict[str, str]],
    api_key: str,
    base_url: str,
    model: str,
) -> Dict[str, Any]:
    state_text, questions = build_state_and_questions(catalog, case["prompt"])
    last_err = None
    for attempt in range(2):
        try:
            res = call_gateway_decide(
                api_key=api_key,
                base_url=base_url,
                model=model,
                state_text=state_text,
                questions=questions,
            )
            body = res["body"]
            answers = body["answers"]
            route = answers["route"]
            probs: Dict[str, float] = route.get("probabilities") or {}
            choice = route.get("choice")
            expected = case["expected"]

            p_exp = float(probs.get(expected, 0.0))
            wrong_probs = {k: float(v) for k, v in probs.items() if k != expected}
            runner_up = max(wrong_probs, key=wrong_probs.get) if wrong_probs else None
            p_runner = wrong_probs[runner_up] if runner_up else 0.0
            margin = p_exp - p_runner
            entropy = shannon_entropy(probs)

            booleans = {
                s["name"]: float(answers[f"bool__{s['name']}"]["probability"])
                for s in catalog
            }
            cost_raw = (body.get("providerMetadata") or {}).get("gateway", {}).get("cost")
            cost_usd = float(cost_raw) if cost_raw is not None else 0.0
            in_tok = int((body.get("usage") or {}).get("inputTokens") or 0)

            return {
                "id": case["id"],
                "expected": expected,
                "slice": case["slice"],
                "split": case["split"],
                "domain": case["domain"],
                "sibling_trap": case.get("sibling_trap", "none"),
                "prompt": case["prompt"],
                "choice": choice,
                "correct": choice == expected,
                "p_expected": round(p_exp, 4),
                "runner_up": runner_up,
                "p_runner_up": round(p_runner, 4),
                "margin": round(margin, 4),
                "entropy_bits": round(entropy, 4),
                "probs": {k: round(float(v), 4) for k, v in probs.items()},
                "booleans": {k: round(v, 4) for k, v in booleans.items()},
                "ms": res["ms"],
                "input_tokens": in_tok,
                "cost_usd": cost_usd,
                "model_returned": body.get("model", model),
                "error": None,
            }
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            time.sleep(0.5 * (attempt + 1))

    return {
        "id": case["id"],
        "expected": case["expected"],
        "slice": case["slice"],
        "split": case["split"],
        "domain": case["domain"],
        "prompt": case["prompt"],
        "correct": False,
        "error": last_err,
        "cost_usd": 0.0,
    }


def summarize(rows: List[Dict[str, Any]], catalog: List[Dict[str, str]]) -> Dict[str, Any]:
    ok = [r for r in rows if not r.get("error")]
    errs = [r for r in rows if r.get("error")]
    skill_names = [s["name"] for s in catalog]
    all_labels = skill_names + ["none"]

    # Marginal distribution H(S) and conditional H(S|X) -> MI I(X;S)
    mean_probs = {
        lbl: sum(r["probs"].get(lbl, 0.0) for r in ok) / len(ok)
        for lbl in all_labels
    } if ok else {}
    h_s = shannon_entropy(mean_probs) if ok else 0.0
    h_s_given_x = statistics.mean(r["entropy_bits"] for r in ok) if ok else 0.0
    mi = h_s - h_s_given_x

    def slice_stats(subset: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not subset:
            return {"n": 0}
        return {
            "n": len(subset),
            "top1_acc": round(sum(r["correct"] for r in subset) / len(subset), 4),
            "mean_margin": round(statistics.mean(r["margin"] for r in subset), 4),
            "min_margin": round(min(r["margin"] for r in subset), 4),
            "mean_entropy_bits": round(statistics.mean(r["entropy_bits"] for r in subset), 4),
            "max_entropy_bits": round(max(r["entropy_bits"] for r in subset), 4),
        }

    by_slice = {
        sl: slice_stats([r for r in ok if r["slice"] == sl])
        for sl in ["direct", "paraphrase", "confuser", "hard_negative"]
    }
    by_split = {
        sp: slice_stats([r for r in ok if r["split"] == sp])
        for sp in ["dev", "ood_heldout"]
    }

    per_skill: Dict[str, Any] = {}
    for name in skill_names:
        pos = [r for r in ok if r["expected"] == name]
        neg = [r for r in ok if r["expected"] != name]
        pos_bool = [r["booleans"][name] for r in pos]
        neg_bool = [r["booleans"][name] for r in neg]
        hard_neg_bool = [r["booleans"][name] for r in ok if r["expected"] == "none"]
        worst_fp_row = max(neg, key=lambda r: r["booleans"][name]) if neg else None
        per_skill[name] = {
            **slice_stats(pos),
            "mean_tp_bool": round(statistics.mean(pos_bool), 4) if pos_bool else None,
            "mean_fp_bool": round(statistics.mean(neg_bool), 4) if neg_bool else None,
            "max_fp_bool": round(max(neg_bool), 4) if neg_bool else None,
            "max_fp_case": worst_fp_row["id"] if worst_fp_row else None,
            "max_fp_expected": worst_fp_row["expected"] if worst_fp_row else None,
            "fp_bool_ge_050": sum(1 for p in neg_bool if p >= 0.5),
            "max_hard_neg_bool": round(max(hard_neg_bool), 4) if hard_neg_bool else None,
        }

    # Pairwise confusion (runner-up / wrong mass >= 0.10)
    confusions = []
    pair_mass: Dict[Tuple[str, str], List[float]] = defaultdict(list)
    for r in ok:
        exp = r["expected"]
        for k, v in r["probs"].items():
            if k != exp and v >= 0.08:
                pair_mass[(exp, k)].append(v)
        if not r["correct"] or r["entropy_bits"] >= 0.65 or r["margin"] < 0.5:
            confusions.append(
                {
                    "id": r["id"],
                    "expected": exp,
                    "choice": r["choice"],
                    "p_expected": r["p_expected"],
                    "runner_up": r["runner_up"],
                    "p_runner_up": r["p_runner_up"],
                    "margin": r["margin"],
                    "entropy_bits": r["entropy_bits"],
                    "slice": r["slice"],
                    "split": r["split"],
                    "domain": r["domain"],
                    "prompt": r["prompt"],
                }
            )
    confusions.sort(key=lambda x: x["margin"])

    top_pairs = sorted(
        [
            {
                "expected": k[0],
                "confused_with": k[1],
                "cases": len(vals),
                "max_mass": round(max(vals), 4),
                "sum_mass": round(sum(vals), 4),
            }
            for k, vals in pair_mass.items()
        ],
        key=lambda x: -x["sum_mass"],
    )

    return {
        "overall": slice_stats(ok),
        "errors": len(errs),
        "H_S_bits": round(h_s, 4),
        "H_S_given_X_bits": round(h_s_given_x, 4),
        "MI_bits": round(mi, 4),
        "by_slice": by_slice,
        "by_split": by_split,
        "per_skill": per_skill,
        "top_confusion_pairs": top_pairs[:15],
        "flagged_cases": confusions,
        "total_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6),
        "median_ms": round(statistics.median(r["ms"] for r in ok)) if ok else None,
        "mean_input_tokens": round(statistics.mean(r["input_tokens"] for r in ok)) if ok else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run cheap Jev routing-entropy audit on JStack.")
    parser.add_argument("--skills-dir", type=Path, default=Path("skills"))
    parser.add_argument("--suite", type=Path, default=Path("evals/suites/jstack_v1_triggers.jsonl"))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--out", type=Path, default=Path("evals/results/trigger_eval_latest.json"))
    parser.add_argument("--ledger", type=Path, default=Path("evals/results/ledger.jsonl"))
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    api_key = load_api_key()
    catalog = load_catalog(args.skills_dir)
    cases = load_suite(args.suite)
    if args.limit > 0:
        cases = cases[: args.limit]

    rows: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futs = [
            pool.submit(eval_case, c, catalog, api_key, args.base_url, args.model)
            for c in cases
        ]
        for fut in concurrent.futures.as_completed(futs):
            rows.append(fut.result())

    order = {c["id"]: idx for idx, c in enumerate(cases)}
    rows.sort(key=lambda r: order[r["id"]])

    summary = summarize(rows, catalog)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "label": args.label,
        "model": args.model,
        "suite": str(args.suite),
        "catalog_size": len(catalog),
        "catalog": catalog,
        "summary": summary,
        "cases": rows,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    with args.ledger.open("a") as fh:
        fh.write(
            json.dumps(
                {
                    "timestamp": report["timestamp"],
                    "label": args.label,
                    "model": args.model,
                    "suite": str(args.suite),
                    "catalog_size": len(catalog),
                    "overall": summary["overall"],
                    "by_split": summary["by_split"],
                    "H_S_bits": summary["H_S_bits"],
                    "H_S_given_X_bits": summary["H_S_given_X_bits"],
                    "MI_bits": summary["MI_bits"],
                    "errors": summary["errors"],
                    "total_cost_usd": summary["total_cost_usd"],
                }
            )
            + "\n"
        )

    ov = summary["overall"]
    print(f"=== JStack Trigger Audit ({args.label}) | {args.model} ===")
    if ov["n"] == 0:
        print(f"All {summary['errors']} calls failed. Sample error: {rows[0].get('error')}")
        return 1
    print(
        f"Cases: {ov['n']} (errors={summary['errors']}) | Top-1: {ov['top1_acc']*100:.1f}% | "
        f"Margin: {ov['mean_margin']:+.3f} (min {ov['min_margin']:+.3f}) | "
        f"H(S|X): {summary['H_S_given_X_bits']:.3f} bits | MI: {summary['MI_bits']:.3f} bits"
    )
    print(
        f"Cost: ${summary['total_cost_usd']:.5f} | Median latency: {summary['median_ms']} ms | "
        f"Mean input tokens: {summary['mean_input_tokens']}"
    )
    print("\nBy split:")
    for sp, st in summary["by_split"].items():
        if st["n"] == 0:
            continue
        print(
            f"  {sp:<12} n={st['n']:>2}  top1={st['top1_acc']*100:5.1f}%  "
            f"margin={st['mean_margin']:+.3f}  H={st['mean_entropy_bits']:.3f}"
        )
    print("\nBy slice:")
    for sl, st in summary["by_slice"].items():
        if st["n"] == 0:
            continue
        print(
            f"  {sl:<14} n={st['n']:>2}  top1={st['top1_acc']*100:5.1f}%  "
            f"margin={st['mean_margin']:+.3f}  H={st['mean_entropy_bits']:.3f}"
        )
    print("\nPer skill (choice + independent boolean leakage):")
    print(
        f"  {'Skill':<16} {'Top1':>6} {'Margin':>7} {'H(S|x)':>7} {'TP_bool':>8} {'FP_bool':>8} {'MaxFP':>7} {'FP>=.5':>6}  WorstFP"
    )
    for name, st in summary["per_skill"].items():
        if st["n"] == 0:
            continue
        print(
            f"  {name:<16} {st['top1_acc']*100:5.1f}% {st['mean_margin']:+7.3f} "
            f"{st['mean_entropy_bits']:7.3f} {st['mean_tp_bool']:8.3f} {st['mean_fp_bool']:8.3f} "
            f"{st['max_fp_bool']:7.3f} {st['fp_bool_ge_050']:>6}  {st['max_fp_case']}({st['max_fp_expected']})"
        )
    if summary["flagged_cases"]:
        print(f"\nFlagged cases (wrong, margin < 0.50, or H >= 0.65): {len(summary['flagged_cases'])}")
        for c in summary["flagged_cases"][:12]:
            print(
                f"  [{c['id']}] exp={c['expected']} -> got={c['choice']} "
                f"(p_exp={c['p_expected']:.2f}, runner={c['runner_up']}:{c['p_runner_up']:.2f}, "
                f"margin={c['margin']:+.2f}, H={c['entropy_bits']:.2f}, {c['slice']}/{c['split']})"
            )
    return 0 if summary["errors"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
