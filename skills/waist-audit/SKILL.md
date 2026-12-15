---
name: waist-audit
description: "Audit and refactor agent repositories for boundary leaks, ambient secrets, fail-open gates, and frozen tools using the bundled static AST analyzer and Semgrep ruleset (WAIST-01..08)."
---

# Waist Audit

Turn the **"Free Above, Sufficient Below"** narrow-waist architecture into a repeatable static audit and refactoring loop for any agent application or SDK (Python full AST + TypeScript/JavaScript patterns).

Bundled tooling in this skill directory:
- `scripts/waist_audit.py` — zero-dependency Python 3.9+ AST & pattern analyzer (`WAIST-01..08` + `EHS / PESR / WDTS / RIC` scorecard, Markdown & JSON reports).
- `scripts/rules.yaml` — companion 14-rule Semgrep ruleset (auto-discovered by `waist_audit.py --semgrep`).

> **Honest scope:** Static inspection detects *structural* signals (unmediated I/O, ambient credential reads, fail-open policy handlers, coarse name-only gates, missing provenance/reversibility plumbing). It does **not** statically prove runtime isolation, termination bounds, or formal inductive invariants — pair it with OS/microVM/isolate sandboxing and runtime invariant tests.

## 1. The Eight Rules (`WAIST-01` – `WAIST-08`)

### A. Seal the Boundary (Complete Mediation)
- **`WAIST-01` Unmediated Escape Hatch:** Direct calls outside the designated broker boundary to subprocess/shell/Docker, host FS mutations, `eval`/`exec`/`__import__`/`pickle.loads`, raw HTTP/WebSocket/DB clients, or dynamic bypasses (`importlib.import_module`, `sys.modules[...]`, `operator.attrgetter`, `getattr` on privileged modules). → Move compute into an OS/microVM/isolate sandbox with zero direct network/host access; route all side effects through one typed `EffectBroker` over serialized frames.
- **`WAIST-02` Ambient Credentials Above the Waist:** Secret env reads (`os.environ`, `process.env`, `Deno.env`), import-time `load_dotenv()`, bulk env inheritance (`os.environ.copy()`, `{ ...process.env }`), or direct `.env` reads outside the broker/vault. → Spawn workers with a stripped minimal env; hold and inject host-bound credentials exclusively inside the broker after authorization, never logging raw auth headers.
- **`WAIST-03` Unbounded / Fail-Open Policy Gates:** Policy/authz/guardrail functions with fail-open `except` handlers (`return True` / `PERMIT`), `"*"` allow-all shortcuts, network/subprocess calls inside a gate, unbounded recursion, or arbitrary user-supplied callbacks. → Use total, bounded, pure extractors checking raw byte-frame size *before* parsing (rejecting duplicate JSON keys, `NaN`/`Infinity`, floats where integer minor units belong, CR/LF header chars, URL userinfo `@`, and extra keys) feeding a finite decidable policy table that fails closed.

### B. Separate Logic From Authority (Bitter Lesson)
- **`WAIST-04` Frozen Opaque Tool Mixing Logic & Authority:** Monolithic `@tool` handlers (>25 executable lines) bundling raw external I/O or secrets together with inline thresholds (`if amount > 500`) or broad `except Exception` swallowing. → Expose thin typed effect primitives at the broker gate; move multi-step business logic into editable pure scripts/skills above the waist.
- **`WAIST-05` Flat Tool-Catalog Bloat / Unbounded Payloads:** >15 fine-grained CRUD tool wrappers in one module or handlers returning raw unbounded HTTP/DB/document bodies directly into model context. → Collapse CRUD wrappers into sandboxed scripts/code-mode over a workspace and return bounded, allowlisted summaries/references.

### C. Shrink Mixed Boxes Without Losing Safety
- **`WAIST-06` Coarse Tool-Name-Only Authorization (Blind Gate):** Authz deciding solely on tool/module names (`allowed_tool_names`, `authorized_imports`) without canonically extracted semantic fields. → Bind policy to canonical target fields (`destination_host`, `resource_id`, `resource_owner`, `recipient_domain`, `amount_minor_units`, `environment`) plus authoritative ledger ownership checks.
- **`WAIST-07` Missing Provenance / Taint Propagation:** Authz or mutating/egress sinks ignoring trusted provenance/taint metadata (`saw_untrusted_input`, `arg_source`, `audience_label`). → Keep a sticky, upward-only, broker-owned `SessionProvenance` outside the worker's address space; stamp taint and confidentiality labels *before* releasing reads above the waist and enforce audience limits across all sinks (including search queries and drafts).
- **`WAIST-08` Undifferentiated Irreversibility & Untrusted Ask Cards:** Mutating verbs lacking explicit reversibility classification (`REVERSIBLE`, `STAGING_HOLD`, `IRREVERSIBLE`) or approval prompts rendering unstructured free-form agent prose. → Classify every mutating verb in one `EffectSpec` table with optimistic versioned undo, clock-enforced hold expiry, and presence-explicit canonical diffs bound to one-use expiring nonces + state versions.

## 2. Quantitative Waist Health Scorecard

Always report visible denominators and honest `N/A` whenever a denominator is empty or a language lacks full AST coverage (e.g., TS/JS regex-only mode reports `WDTS`/`RIC = N/A`):

1. **Escape-Hatch Surface (`EHS`, target `0`):** Distinct `WAIST-01` + `WAIST-02` findings outside exact segment/glob `--broker-paths` (never substring exclusions).
2. **Pure-vs-Effect Separation Ratio (`PESR`, target `→ 1.00`):** `clean_substantive_non_broker_modules / total_substantive_non_broker_modules`, reported alongside `effect_bearing_non_broker_modules`.
3. **Waist Decidability & Totality Score (`WDTS`, target `100%`):** Share of policy/extractor/guardrail units passing `WAIST-03/06/07` and actively consuming decidable rules, semantic target fields, and provenance.
4. **Reversible Interior Coverage (`RIC`):** Share of inventoried mutating verbs equipped with undo or staging holds, alongside `% classified` and `irreversible_with_canonical_diff / irreversible_total`.

## 3. Running the Analyzer

```bash
# Application repo audit (Markdown + JSON, fail CI on CRITICAL or parse errors)
python3 scripts/waist_audit.py path/to/repo \
  --broker-paths effect_broker,egress_proxy \
  --fail-on critical --strict \
  --out-md waist-report.md --out-json waist-report.json

# Agent SDK / framework audit (classifies callable extension hooks as INFO)
python3 scripts/waist_audit.py path/to/sdk/src --sdk-mode

# Merge bundled Semgrep rules (fails loud on Semgrep rule/parse errors)
python3 scripts/waist_audit.py path/to/repo --semgrep
```

Suppress audited, intentional exceptions inline with `# waist-audit: ignore[WAIST-02]`.

## 4. Five-Step Refactoring Loop

1. **Map the effect surface:** Run `waist_audit.py` (with `--sdk-mode` for libraries) to inventory every external effect and secret read tagged by context (`agent_tool`, `policy_gate`, `infra_sandbox`, `bootstrap_cli`, `storage`).
2. **Triage baseline findings:** Separate agent-reachable escape hatches (`load_dotenv()` at import, forwarded `os.environ`, raw `requests.*` inside tools) from trusted host bootstrap code.
3. **Seal the waist first (separate address space):** Introduce one narrow broker holding the credential vault and mediating effects over size-bounded serialized IPC frames. **Never run untrusted/editable skills in-process with a closure over the broker** (e.g., Python `fn.__closure__` leaks vault/provenance state) — run them in a separate OS process, container, microVM, or V8 isolate with an empty env.
4. **Upgrade extractors, policy, and skills:** Enforce pre-parse byte-frame bounds + strict JSON validation (`WAIST-03`), semantic target + ledger checks (`WAIST-06`), broker-owned provenance (`WAIST-07`), editable pure skills above the waist (`WAIST-04/05`), and versioned undo / canonical `AskCard` diffs (`WAIST-08`).
5. **Re-score and test runtime invariants:** Re-run `waist_audit.py --fail-on critical --strict` and write runtime tests proving: (a) empty worker env & host-bound vault injection, (b) complete mediation even under buggy skills, (c) fail-closed malformed-frame handling, and (d) prompt-injection, TOCTOU/nonce-replay, and optimistic-undo conflict safety. **Self-hosting rule:** treat any agent edit to the broker, extractor, policy engine, or vault itself as an irreversible governance change requiring explicit human diff review.

## 5. What does NOT work (rejected shortcuts)

- Running editable Python skills in-process with a closure over the broker (`fn.__closure__` leaks `_vault` and `_provenance`).
- Substring exclusions in `--broker-paths` (use exact path segments/globs only) or hiding secrets via `load_dotenv()` inside tool modules.
- Fail-open `except Exception: return True` policy fallbacks, tool-name-only allowlists (`if tool_name in ALLOWED`), or free-form `input(...)` approval prompts.
