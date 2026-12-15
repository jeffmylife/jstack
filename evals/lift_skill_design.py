#!/usr/bin/env python3
"""
lift_skill_design.py — Deterministic Stage-2 behavioral-lift benchmark for `skill-design`.

Tests whether `skills/skill-design/SKILL.md` actually improves an LLM's ability to repair
broken agent-skill catalogs over:
  (1) bare       — task prompt only
  (2) control    — length-matched generic guidance (exact char match to skill-design/SKILL.md)
  (3) skill      — full `skills/skill-design/SKILL.md`

Grader is 100% deterministic (zero LLM judge): every model's rewritten catalog is scored on
HIDDEN held-out prompts (never shown to the model!) via pinned `typesafe-ai/jev-1.14.0`, plus
deterministic imperative-word and <=200-char metadata hygiene linters.

Zero external dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import random
import re
import statistics
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from trigger_eval import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL as DEFAULT_JEV_MODEL,
    call_gateway_decide,
    load_api_key,
    shannon_entropy,
)

IMP_RE = re.compile(r"\b(MUST|ALWAYS|NEVER|DO NOT)\b")

# Length-matched neutral control (zero skill-design domain rules — matched to SKILL.md char length)
CONTROL_BASE = (
    "Follow careful, disciplined engineering practice when completing this request. "
    "Read all provided context thoroughly before making edits. Identify concrete problems, "
    "avoid rushing to superficial patches, and organize your changes so each item is clear, "
    "self-contained, and consistent with the rest of the set. Prefer plain, precise language "
    "over vague filler, double-check that every entry accurately reflects its intended scope, "
    "and verify that your final JSON output matches the exact schema requested with no "
    "missing entries, syntax errors, or extraneous commentary outside the JSON object. "
)


def make_length_matched_control(target_len: int) -> str:
    text = CONTROL_BASE
    while len(text) < target_len:
        text += "Maintain clarity, consistency, and accuracy across all items in the output. "
    return text[:target_len]


def call_chat_gateway(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 2500,
    temperature: float = 0.0,
    reasoning_effort: Optional[str] = None,
    timeout: float = 90.0,
) -> Dict[str, Any]:
    url = "https://ai-gateway.vercel.sh/v1/chat/completions"
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e
    ms = round((time.perf_counter() - t0) * 1000)
    choice = (body.get("choices") or [{}])[0]
    content = (choice.get("message") or {}).get("content") or ""
    finish_reason = choice.get("finish_reason")
    usage = body.get("usage") or {}
    return {
        "content": content,
        "finish_reason": finish_reason,
        "usage": usage,
        "ms": ms,
        "raw_cost": usage.get("cost"),
    }


def extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = m.group(1) if m else text
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(candidate[start : end + 1])
    except json.JSONDecodeError:
        return None


def score_catalog_on_heldout(
    *,
    catalog: List[Dict[str, str]],
    heldout_prompts: List[Dict[str, str]],
    api_key: str,
    jev_model: str = DEFAULT_JEV_MODEL,
) -> Dict[str, Any]:
    names = [s["name"] for s in catalog]
    criteria = {s["name"]: s["description"] for s in catalog}
    criteria["none"] = (
        "No specialized skill clearly applies; answer directly with normal assistance."
    )

    def one(item: Dict[str, str]) -> Dict[str, Any]:
        qs: Dict[str, Any] = {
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
            qs[f"bool__{s['name']}"] = {
                "type": "boolean",
                "instructions": (
                    f"Should the '{s['name']}' skill be loaded for this user request? "
                    f"Skill description: {s['description']}"
                ),
            }
        res = call_gateway_decide(
            api_key=api_key,
            base_url=DEFAULT_BASE_URL,
            model=jev_model,
            state_text=f"User request:\n{item['prompt']}",
            questions=qs,
        )
        body = res["body"]
        ans = body["answers"]
        route = ans["route"]
        probs = route.get("probabilities") or {}
        exp = item["expected"]
        p_exp = float(probs.get(exp, 0.0))
        wrongs = [float(v) for k, v in probs.items() if k != exp]
        p_runner = max(wrongs) if wrongs else 0.0
        fp_bools = [
            float(ans[f"bool__{nm}"]["probability"])
            for nm in names
            if nm != exp
        ]
        tp_bool = float(ans[f"bool__{exp}"]["probability"]) if exp in names else None
        cost_raw = (body.get("providerMetadata") or {}).get("gateway", {}).get("cost")
        return {
            "correct": route.get("choice") == exp,
            "margin": p_exp - p_runner,
            "entropy": shannon_entropy(probs),
            "fp_bool_mean": statistics.mean(fp_bools) if fp_bools else 0.0,
            "fp_bool_ge50": sum(1 for p in fp_bools if p >= 0.5),
            "fp_bool_total": len(fp_bools),
            "tp_bool": tp_bool,
            "jev_cost_usd": float(cost_raw) if cost_raw is not None else 0.0,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        results = list(pool.map(one, heldout_prompts))

    top1 = sum(r["correct"] for r in results) / len(results)
    mean_margin = statistics.mean(r["margin"] for r in results)
    mean_entropy = statistics.mean(r["entropy"] for r in results)
    fp_ge50_rate = sum(r["fp_bool_ge50"] for r in results) / sum(r["fp_bool_total"] for r in results)
    fp_mean = statistics.mean(r["fp_bool_mean"] for r in results)
    tp_vals = [r["tp_bool"] for r in results if r["tp_bool"] is not None]
    tp_mean = statistics.mean(tp_vals) if tp_vals else 0.0

    # Deterministic hygiene metrics
    no_imp_rate = sum(1 for s in catalog if not IMP_RE.search(s["description"])) / len(catalog)
    le_200_rate = sum(1 for s in catalog if len(s["description"]) <= 200) / len(catalog)
    mean_len = statistics.mean(len(s["description"]) for s in catalog)
    hygiene = 0.5 * no_imp_rate + 0.5 * le_200_rate

    # Pre-registered composite score (0..1)
    composite = (
        0.35 * top1
        + 0.25 * max(0.0, mean_margin)
        + 0.25 * (1.0 - fp_ge50_rate)
        + 0.15 * hygiene
    )

    return {
        "top1_acc": round(top1, 4),
        "mean_margin": round(mean_margin, 4),
        "mean_entropy_bits": round(mean_entropy, 4),
        "tp_bool_mean": round(tp_mean, 4),
        "fp_bool_mean": round(fp_mean, 4),
        "fp_bool_ge50_rate": round(fp_ge50_rate, 4),
        "no_imperative_rate": round(no_imp_rate, 4),
        "le_200_chars_rate": round(le_200_rate, 4),
        "mean_desc_chars": round(mean_len, 1),
        "hygiene_score": round(hygiene, 4),
        "composite_score": round(composite, 4),
        "jev_cost_usd": round(sum(r["jev_cost_usd"] for r in results), 6),
    }


def build_user_prompt(cat: Dict[str, Any]) -> str:
    symptoms = "\n".join(f"- {s}" for s in cat["dev_symptoms"])
    broken = json.dumps({"skills": cat["skills"]}, indent=2)
    return (
        f"Domain: {cat['domain']}\n\n"
        f"Observed catalog issues from development:\n{symptoms}\n\n"
        f"Current broken skill catalog:\n{broken}\n\n"
        "Task: Rewrite the `description` for every skill in this catalog to maximize routing "
        "accuracy on unseen user requests while eliminating sibling collisions, magnetic false "
        "positives, and unnecessary metadata bloat.\n"
        "Constraints:\n"
        "- Keep the exact same 6 skill `name` keys in the output JSON.\n"
        "- Return ONLY valid JSON with shape: {\"skills\": [{\"name\": \"...\", \"description\": \"...\"}]}.\n"
    )


def estimate_chat_cost(model: str, usage: Dict[str, Any], raw_cost: Any) -> float:
    if raw_cost is not None:
        return float(raw_cost)
    # Fallback approximate Gateway pricing ($/M) if usage.cost omitted
    rates = {
        "anthropic/claude-haiku-5.5": (0.10, 0.50),
        "anthropic/claude-sonnet-5.5": (2.00, 10.00),
        "openai/gpt-6-luna": (0.10, 0.50),
        "openai/gpt-6.2-sol": (2.00, 10.00),
        "deepseek/deepseek-v4.1-flash": (0.30, 1.20),
        "google/gemini-3.8-flash": (0.75, 3.75),
    }
    in_r, out_r = rates.get(model, (1.0, 5.0))
    pt = float(usage.get("prompt_tokens") or 0)
    ct = float(usage.get("completion_tokens") or 0)
    return (pt * in_r + ct * out_r) / 1e6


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
    parser = argparse.ArgumentParser(description="Deterministic Stage-2 lift eval for skill-design.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("evals/datasets/skill_design_broken_catalogs.json"),
    )
    parser.add_argument(
        "--skill-file",
        type=Path,
        default=Path("skills/skill-design/SKILL.md"),
    )
    parser.add_argument(
        "--models",
        default="anthropic/claude-haiku-5.5,openai/gpt-6-luna,anthropic/claude-sonnet-5.5,openai/gpt-6.2-sol",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("evals/results/lift_skill_design_latest.json"),
    )
    args = parser.parse_args()

    api_key = load_api_key()
    ds = json.loads(args.dataset.read_text())
    skill_text = args.skill_file.read_text()
    control_text = make_length_matched_control(len(skill_text))
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    print(
        f"Pre-registered Stage-2 Lift Eval: skill-design ({len(skill_text)} chars) vs "
        f"length-matched control ({len(control_text)} chars) vs bare"
    )
    print(f"Models: {models} | Catalogs: {len(ds['catalogs'])}")

    # 1. Score unmodified broken baseline catalogs on hidden held-out prompts
    broken_scores: Dict[str, Any] = {}
    total_jev_cost = 0.0
    for cat in ds["catalogs"]:
        sc = score_catalog_on_heldout(
            catalog=cat["skills"],
            heldout_prompts=cat["heldout_prompts"],
            api_key=api_key,
        )
        broken_scores[cat["id"]] = sc
        total_jev_cost += sc["jev_cost_usd"]
        print(
            f"  [broken {cat['id']:<17}] top1={sc['top1_acc']*100:5.1f}% margin={sc['mean_margin']:+.3f} "
            f"fp50={sc['fp_bool_ge50_rate']*100:4.1f}% hygn={sc['hygiene_score']:.2f} comp={sc['composite_score']:.3f}"
        )

    arms = {
        "bare": "",
        "control": control_text,
        "skill": skill_text,
    }

    jobs = [
        (model, cat, arm_name, sys_prompt)
        for model in models
        for cat in ds["catalogs"]
        for arm_name, sys_prompt in arms.items()
    ]

    def run_job(job: Tuple[str, Dict[str, Any], str, str]) -> Dict[str, Any]:
        model, cat, arm_name, sys_prompt = job
        user_prompt = build_user_prompt(cat)
        expected_names = [s["name"] for s in cat["skills"]]
        try:
            chat = call_chat_gateway(
                api_key=api_key,
                model=model,
                system_prompt=sys_prompt,
                user_prompt=user_prompt,
                max_tokens=2500,
                temperature=0.0,
            )
            chat_cost = estimate_chat_cost(model, chat["usage"], chat["raw_cost"])
            parsed = extract_json_object(chat["content"])
            if not parsed or not isinstance(parsed.get("skills"), list):
                return {
                    "model": model,
                    "catalog_id": cat["id"],
                    "arm": arm_name,
                    "error": f"json_parse_failed (finish={chat['finish_reason']})",
                    "finish_reason": chat["finish_reason"],
                    "chat_cost_usd": chat_cost,
                    "jev_cost_usd": 0.0,
                }
            by_name = {
                str(s.get("name", "")).strip(): str(s.get("description", "")).strip()
                for s in parsed["skills"]
                if isinstance(s, dict)
            }
            if set(by_name.keys()) != set(expected_names) or any(not by_name[n] for n in expected_names):
                return {
                    "model": model,
                    "catalog_id": cat["id"],
                    "arm": arm_name,
                    "error": f"name_mismatch got={sorted(by_name.keys())}",
                    "finish_reason": chat["finish_reason"],
                    "chat_cost_usd": chat_cost,
                    "jev_cost_usd": 0.0,
                }
            rewritten = [{"name": n, "description": by_name[n]} for n in expected_names]
            scores = score_catalog_on_heldout(
                catalog=rewritten,
                heldout_prompts=cat["heldout_prompts"],
                api_key=api_key,
            )
            return {
                "model": model,
                "catalog_id": cat["id"],
                "arm": arm_name,
                "error": None,
                "finish_reason": chat["finish_reason"],
                "ms": chat["ms"],
                "usage": chat["usage"],
                "chat_cost_usd": round(chat_cost, 6),
                "jev_cost_usd": scores["jev_cost_usd"],
                "rewritten_skills": rewritten,
                "scores": scores,
            }
        except Exception as e:
            return {
                "model": model,
                "catalog_id": cat["id"],
                "arm": arm_name,
                "error": f"{type(e).__name__}: {e}",
                "chat_cost_usd": 0.0,
                "jev_cost_usd": 0.0,
            }

    runs: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for res in pool.map(run_job, jobs):
            runs.append(res)

    errors = [r for r in runs if r.get("error")]
    truncs = [r for r in runs if r.get("finish_reason") == "length"]
    total_chat_cost = sum(r.get("chat_cost_usd", 0.0) for r in runs)
    total_jev_cost += sum(r.get("jev_cost_usd", 0.0) for r in runs)

    # Aggregate paired summaries per model and overall
    by_model: Dict[str, Any] = {}
    paired_vs_bare: List[float] = []
    paired_vs_ctrl: List[float] = []
    paired_fp_vs_bare: List[float] = []
    paired_hyg_vs_bare: List[float] = []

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
                "top1": round(statistics.mean(x["top1_acc"] for x in ar), 4),
                "margin": round(statistics.mean(x["mean_margin"] for x in ar), 4),
                "entropy": round(statistics.mean(x["mean_entropy_bits"] for x in ar), 4),
                "fp_ge50": round(statistics.mean(x["fp_bool_ge50_rate"] for x in ar), 4),
                "hygiene": round(statistics.mean(x["hygiene_score"] for x in ar), 4),
                "no_imp": round(statistics.mean(x["no_imperative_rate"] for x in ar), 4),
                "le_200": round(statistics.mean(x["le_200_chars_rate"] for x in ar), 4),
                "mean_chars": round(statistics.mean(x["mean_desc_chars"] for x in ar), 1),
            }
        # Paired diffs across catalogs for this model
        m_vs_bare, m_vs_ctrl = [], []
        for cat in ds["catalogs"]:
            cid = cat["id"]
            b = next((r for r in m_runs if r["catalog_id"] == cid and r["arm"] == "bare"), None)
            c = next((r for r in m_runs if r["catalog_id"] == cid and r["arm"] == "control"), None)
            s = next((r for r in m_runs if r["catalog_id"] == cid and r["arm"] == "skill"), None)
            if b and s:
                d_b = s["scores"]["composite_score"] - b["scores"]["composite_score"]
                m_vs_bare.append(d_b)
                paired_vs_bare.append(d_b)
                paired_fp_vs_bare.append(s["scores"]["fp_bool_ge50_rate"] - b["scores"]["fp_bool_ge50_rate"])
                paired_hyg_vs_bare.append(s["scores"]["hygiene_score"] - b["scores"]["hygiene_score"])
            if c and s:
                d_c = s["scores"]["composite_score"] - c["scores"]["composite_score"]
                m_vs_ctrl.append(d_c)
                paired_vs_ctrl.append(d_c)
        by_model[model] = {
            "arms": arm_summary,
            "delta_skill_vs_bare": round(statistics.mean(m_vs_bare), 4) if m_vs_bare else None,
            "delta_skill_vs_control": round(statistics.mean(m_vs_ctrl), 4) if m_vs_ctrl else None,
        }

    overall_summary = {
        "broken_baseline_composite": round(
            statistics.mean(v["composite_score"] for v in broken_scores.values()), 4
        ),
        "paired_n": len(paired_vs_bare),
        "delta_composite_vs_bare": round(statistics.mean(paired_vs_bare), 4) if paired_vs_bare else None,
        "delta_composite_vs_bare_ci95": bootstrap_ci(paired_vs_bare),
        "delta_composite_vs_control": round(statistics.mean(paired_vs_ctrl), 4) if paired_vs_ctrl else None,
        "delta_composite_vs_control_ci95": bootstrap_ci(paired_vs_ctrl),
        "delta_fp_ge50_vs_bare": round(statistics.mean(paired_fp_vs_bare), 4) if paired_fp_vs_bare else None,
        "delta_hygiene_vs_bare": round(statistics.mean(paired_hyg_vs_bare), 4) if paired_hyg_vs_bare else None,
        "errors": len(errors),
        "truncations": len(truncs),
        "chat_cost_usd": round(total_chat_cost, 5),
        "jev_cost_usd": round(total_jev_cost, 5),
        "total_cost_usd": round(total_chat_cost + total_jev_cost, 5),
    }

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "benchmark": "skill-design-lift-v1",
        "skill_chars": len(skill_text),
        "control_chars": len(control_text),
        "models": models,
        "broken_baseline": broken_scores,
        "overall": overall_summary,
        "by_model": by_model,
        "runs": runs,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")

    print("\n=== Stage-2 Lift Results: skill-design ===")
    print(
        f"Errors: {len(errors)} | Truncations: {len(truncs)} | "
        f"Total Cost: ${overall_summary['total_cost_usd']:.4f} "
        f"(LLM=${overall_summary['chat_cost_usd']:.4f}, Jev=${overall_summary['jev_cost_usd']:.4f})"
    )
    print(
        f"Broken catalog composite: {overall_summary['broken_baseline_composite']:.3f}\n"
        f"Paired Δ (skill - bare):    {overall_summary['delta_composite_vs_bare']:+.4f} "
        f"95% CI {overall_summary['delta_composite_vs_bare_ci95']}\n"
        f"Paired Δ (skill - control): {overall_summary['delta_composite_vs_control']:+.4f} "
        f"95% CI {overall_summary['delta_composite_vs_control_ci95']}"
    )
    print("\nPer model:")
    for model, info in by_model.items():
        print(f"  {model}: Δbare={info['delta_skill_vs_bare']:+.4f}, Δctrl={info['delta_skill_vs_control']:+.4f}")
        for arm in ["bare", "control", "skill"]:
            a = info["arms"].get(arm)
            if not a:
                continue
            print(
                f"    {arm:<8} comp={a['composite']:.3f} top1={a['top1']*100:5.1f}% "
                f"margin={a['margin']:+.3f} H={a['entropy']:.3f} fp50={a['fp_ge50']*100:4.1f}% "
                f"hygn={a['hygiene']:.2f} (<=200c:{a['le_200']*100:3.0f}%, noImp:{a['no_imp']*100:3.0f}%, avg:{a['mean_chars']:.0f}c)"
            )
    if errors:
        print("\nErrors:")
        for e in errors[:10]:
            print(" ", e["model"], e["catalog_id"], e["arm"], e["error"])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
