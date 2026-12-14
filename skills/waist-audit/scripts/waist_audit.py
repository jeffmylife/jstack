#!/usr/bin/env python3
"""
waist_audit.py — Static AST & pattern analyzer for "Free Above, Sufficient Below".

Scans Python (full AST) and TypeScript/JavaScript repositories for structural
signals of the eight Waist-Audit rules (WAIST-01 through WAIST-08), computes the
four quantitative Waist Health Metrics (EHS, PESR, WDTS, RIC) with explicit
denominators and unknown/N/A handling, and emits Markdown and/or JSON reports
with exact file:line:col citations and remediation guidance.

Zero external dependencies (Python 3.9+ standard library only). Optionally
merges findings from Semgrep (`rules.yaml`) when `--semgrep` is passed and
`semgrep` is installed on PATH.

Honest scope: Static AST/pattern inspection detects structural architectural
signals (escape hatches, ambient credential reads, fail-open policy handlers,
coarse name-only gates, missing provenance/reversibility plumbing). It does
NOT statically prove runtime isolation or formal inductive invariants on its own;
pair it with OS/isolate sandboxing and runtime invariant tests.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

TOOL_VERSION = "0.2.0"
JSON_SCHEMA_VERSION = "waist-audit/v1"

# ---------------------------------------------------------------------------
# Rule Metadata & Constants (strictly generic — zero repo-specific overfitting)
# ---------------------------------------------------------------------------

RULE_META: Dict[str, Dict[str, str]] = {
    "WAIST-01": {
        "name": "Unmediated Q3 Escape Hatch",
        "severity": "CRITICAL",
        "theorem": "Theorem 5 (Complete Mediation)",
        "remediation": (
            "Move pure compute into an OS/isolate sandbox with zero raw network "
            "or process access; route every external side effect through one typed EffectBroker."
        ),
    },
    "WAIST-02": {
        "name": "Ambient Credentials Above the Waist",
        "severity": "CRITICAL",
        "theorem": "Theorem 5 (Credential Isolation)",
        "remediation": (
            "Strip secret env reads and ambient env inheritance above the waist; "
            "hold and inject host-bound credentials exclusively inside the EffectBroker."
        ),
    },
    "WAIST-03": {
        "name": "Unbounded / Non-Total Policy Extractor or Fail-Open Gate",
        "severity": "CRITICAL",
        "theorem": "Theorem 4.2 (Total Bounded Extractors)",
        "remediation": (
            "Replace fail-open exception handlers, wildcard '*' permits, unbounded "
            "recursion, network/process calls in gates, and unconstrained callbacks "
            "with total, bounded, fail-closed extractors and finite decidable rules."
        ),
    },
    "WAIST-04": {
        "name": "Frozen Opaque Tool Mixing Logic & Authority",
        "severity": "MEDIUM",
        "theorem": "Theorem 2 (Bitter-Lesson Split)",
        "remediation": (
            "Split monolithic tools (>25 LOC mixing external I/O or secrets with "
            "inline policy thresholds or error swallowing) into editable scripts "
            "above the waist and thin typed effect primitives at the gate."
        ),
    },
    "WAIST-05": {
        "name": "Flat Tool-Catalog Bloat / Unbounded Context Payload",
        "severity": "MEDIUM",
        "theorem": "Theorem 2 (Context & Data-Plane Explosion)",
        "remediation": (
            "Collapse >15 flat CRUD tools into editable workspace scripts or "
            "code mode, and cap/summarize tool return payloads (<=50 KB) "
            "instead of returning raw HTTP/DB/document bodies to model context."
        ),
    },
    "WAIST-06": {
        "name": "Coarse Tool-Name-Only Authorization (Blind Gate)",
        "severity": "HIGH",
        "theorem": "Theorem 3 (Reachable-Ambiguity Migration Law)",
        "remediation": (
            "Bind authorization to canonically parsed semantic fields "
            "(destination, resource_id, resource_owner, amount, environment) rather "
            "than tool-name/module-name allowlists alone."
        ),
    },
    "WAIST-07": {
        "name": "Missing Provenance / Taint Propagation on Egress/Mutation Sink",
        "severity": "HIGH",
        "theorem": "Theorems 3 & 6 (Provenance Isolation)",
        "remediation": (
            "Thread broker-owned, out-of-band provenance/taint metadata "
            "(saw_untrusted_input, arg_source, audience_label) into every "
            "mutating or external-egress authorization decision."
        ),
    },
    "WAIST-08": {
        "name": "Undifferentiated Irreversibility & Untrusted Ask Cards",
        "severity": "MEDIUM",
        "theorem": "Theorem 6 (Quasi-Option Value & Reversibility)",
        "remediation": (
            "Classify mutating verbs by reversibility (rho), wrap reversible "
            "writes in undo/compensation/staging holds, and render irreversible "
            "Ask cards deterministically from canonical parameter diffs."
        ),
    },
}

SEVERITY_ORDER: Dict[str, int] = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "INFO": 3}

# Matched by exact path segment or glob — NEVER arbitrary substring!
DEFAULT_BROKER_PATH_PATTERNS: Tuple[str, ...] = (
    "effect_broker",
    "egress_proxy",
    "waist_gate",
    "waist/broker",
    "waist/gate",
    "waist/vault",
    "credential_vault",
)

# Careful exclusions: do NOT skip `env/`, `build/`, or `testing/` (real code can live there!)
DEFAULT_EXCLUDED_DIRS: Set[str] = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    ".next",
    "out",
    "coverage",
    ".tox",
    ".eggs",
    "site-packages",
    "docs",
    "doc",
    "benchmarks",
}

TEST_DIR_NAMES: Set[str] = {"tests", "test", "__tests__"}
EXAMPLE_DIR_NAMES: Set[str] = {"examples", "example", "samples", "demos"}

# Side-effect modules & methods for WAIST-01
SUBPROCESS_FUNCS: Set[str] = {
    "run",
    "Popen",
    "call",
    "check_call",
    "check_output",
    "getoutput",
    "getstatusoutput",
}
OS_EXEC_FUNCS: Set[str] = {
    "system",
    "popen",
    "execl",
    "execle",
    "execlp",
    "execlpe",
    "execv",
    "execve",
    "execvp",
    "execvpe",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnlpe",
    "spawnv",
    "spawnve",
    "spawnvp",
    "spawnvpe",
    "fork",
    "forkpty",
}
OS_FS_MUTATE_FUNCS: Set[str] = {
    "unlink",
    "remove",
    "rmdir",
    "removedirs",
    "rename",
    "replace",
}
SHUTIL_MUTATE_FUNCS: Set[str] = {
    "rmtree",
    "move",
    "copy",
    "copy2",
    "copyfile",
    "copytree",
}
ASYNCIO_SUBPROCESS_FUNCS: Set[str] = {
    "create_subprocess_exec",
    "create_subprocess_shell",
}
HTTP_CLIENT_MODULES: Set[str] = {
    "requests",
    "httpx",
    "aiohttp",
    "urllib3",
    "http.client",
    "urllib.request",
    "smtplib",
    "websocket",
    "websockets",
}
HTTP_CALL_FUNCS: Set[str] = {
    "get",
    "post",
    "put",
    "delete",
    "patch",
    "head",
    "options",
    "request",
    "Session",
    "Client",
    "AsyncClient",
    "ClientSession",
    "urlopen",
    "urlretrieve",
    "HTTPConnection",
    "HTTPSConnection",
    "SMTP",
    "SMTP_SSL",
    "create_connection",
    "connect",
}
HTTP_INSTANCE_METHODS: Set[str] = {"get", "post", "put", "delete", "patch", "request", "send"}
HTTP_MUTATING_METHODS: Set[str] = {"post", "put", "delete", "patch"}
DOCKER_FUNCS: Set[str] = {"from_env", "DockerClient", "APIClient"}
HUB_MUTATE_FUNCS: Set[str] = {"upload_folder", "upload_file", "create_repo", "delete_repo", "metadata_update"}
DB_DRIVER_MODULES: Set[str] = {
    "sqlite3",
    "psycopg2",
    "psycopg",
    "pymysql",
    "mysql.connector",
    "pymongo",
    "redis",
    "sqlalchemy",
    "asyncpg",
    "aiosqlite",
}
DB_CONNECT_FUNCS: Set[str] = {
    "connect",
    "create_engine",
    "create_async_engine",
    "MongoClient",
    "Redis",
    "AsyncRedis",
    "from_url",
}
DYNAMIC_BUILTINS: Set[str] = {"eval", "exec", "__import__"}
DANGEROUS_MODULES_FOR_IMPORTLIB: Set[str] = {
    "os",
    "posix",
    "nt",
    "subprocess",
    "socket",
    "shutil",
    "pty",
    "ctypes",
    "requests",
    "httpx",
    "urllib",
    "urllib.request",
    "http.client",
    "sqlite3",
    "smtplib",
    "pickle",
    "builtins",
    "importlib",
    "websocket",
    "websockets",
    "docker",
}
DANGEROUS_GETATTR_NAMES: Set[str] = {
    "system",
    "popen",
    "Popen",
    "exec",
    "eval",
    "__import__",
    "__builtins__",
    "__subclasses__",
    "create_subprocess_exec",
    "create_subprocess_shell",
    "urlopen",
}
POSIX_SAFE_OS_CONST_RE = re.compile(
    r"^(?:O_|F_|R_|W_|X_|S_|EX_|PRIO_|RLIMIT_|SC_|PC_|CS_|CLD_|P_|WNOHANG|WUNTRACED)"
)

# WAIST-02 secret env heuristics (NON_SECRET checked BEFORE generic fallbacks!)
NON_SECRET_ENV_RE = re.compile(
    r"^(?:PWD|OLDPWD|PATH|HOME|USER|LOGNAME|SHELL|TMPDIR|TEMP|TMP|SYSTEMROOT|"
    r"COMSPEC|CI|DEBUG|LOG_?LEVEL|VERBOSE|QUIET|COLOR|NO_COLOR|FORCE_COLOR|"
    r"TERM|LANG|LC_ALL|TZ|PYTHONPATH|VIRTUAL_ENV|COLUMNS|LINES|WORKERS|"
    r"CONCURRENCY|HOST|PORT|REGION|ENV|ENVIRONMENT|STAGE|MODE|FORMAT|VERSION)$"
    r"|(?:_ENABLE_|_DISABLE_|_ENABLED$|_DISABLED$|_TIMEOUT$|_LIMIT$|_RETRIES$|"
    r"_LOG_LEVEL$|_DEBUG$|TRACING_DISABLED|DONT_LOG)",
    re.IGNORECASE,
)
SECRET_ENV_RE = re.compile(
    r"(?:^|_)(?:"
    r"API_?KEY|SECRET|TOKEN|PASS(?:WORD)?|PASSWD|CRED(?:ENTIAL)?S?|AUTH|BEARER|"
    r"PRIVATE_?KEY|SIGNING_?KEY|ENCRYPT(?:ION)?_?KEY|ACCESS_?KEY|CLIENT_?SECRET|"
    r"DATABASE_?URL|DB_?URL|DB_?PWD|SMTP_?PWD|USER_?PWD|CONN(?:ECTION)?_?(?:STR|URL)|"
    r"DSN|WEBHOOK_?(?:URL|SECRET)|JWT|COOKIE|CERT|PEM|SMTP_?PASS|STRIPE|"
    r"SERPAPI|SERPER|BRAVE|EXA|HF_TOKEN|OPENAI_API_KEY|ANTHROPIC_API_KEY|"
    r"AWS_SECRET|AWS_ACCESS_KEY|AWS_SESSION_TOKEN|GITHUB_TOKEN|GH_TOKEN|SLACK_TOKEN"
    r")(?:$|_)",
    re.IGNORECASE,
)
SECRET_VAR_RE = re.compile(
    r"(?:api_?key|secret|token|password|passwd|credential|auth_?header|"
    r"encryption_?key|signing_?key|private_?key|bearer|db_?url|dsn)",
    re.IGNORECASE,
)

# Strictly generic policy/authz naming patterns (no repo-specific names!)
POLICY_PATH_RE = re.compile(
    r"(?:^|/)(?:policy|policies|authz|auth|guardrail|guardrails|approv|permission|permissions|waist|broker|executor|security|access_control)",
    re.IGNORECASE,
)
POLICY_FUNC_RE = re.compile(
    r"(?:^|_)(?:authorize|check_perm|check_policy|check_safe|check_import|"
    r"is_allowed|is_authorized|evaluate_.*approv|evaluate_policy|needs_approval|"
    r"apply_.*tool_filter|create_static_tool_filter|filter_tools|static_tool_filter|"
    r"decide|verdict|extract_.*effect|extract_.*features|can_execute|allow_tool|"
    r"check_access|verify_permission)",
    re.IGNORECASE,
)
POLICY_CLASS_RE = re.compile(
    r"(?:Guardrail|PolicyEngine|PolicyGate|EffectPolicy|Authorizer|ToolFilter|AccessControl)"
)
# Generic plumbing prefixes (serialization, getters, tracing spans — no repo-specific names)
GENERIC_PLUMBING_PREFIX_RE = re.compile(
    r"^_?(?:serialize|deserialize|to_dict|from_dict|copy|clone|merge|snapshot|"
    r"enqueue|drain|track|record|finish|accumulate|format|log|span|get_|set_|has_|"
    r"rebuild|normalize|coerce|retry_policy)",
    re.IGNORECASE,
)
POLICY_BLOCK_POLARITY_RE = re.compile(
    r"(?:needs_approval|require_approval|is_blocked|is_denied|is_dangerous|is_forbidden|"
    r"should_block|should_cancel|cancel|abort|reject|tripwire)",
    re.IGNORECASE,
)

TOOL_DECORATOR_NAMES: Set[str] = {
    "tool",
    "function_tool",
    "call_tool",
    "mcp_tool",
    "agent_tool",
}
TOOL_BASE_CLASSES: Set[str] = {
    "Tool",
    "BaseTool",
    "StructuredTool",
    "PipelineTool",
    "FunctionTool",
}

SEMANTIC_FIELD_TOKENS: Set[str] = {
    "destination",
    "destination_host",
    "recipient",
    "recipients",
    "recipient_domain",
    "domain",
    "host",
    "url",
    "endpoint",
    "amount",
    "amount_cents",
    "amount_minor_units",
    "amount_usd_cents_equiv",
    "currency",
    "resource_id",
    "resource_owner",
    "target",
    "target_id",
    "repo_ref",
    "branch",
    "environment",
    "path",
    "table",
    "query",
    "to_address",
    "account_id",
    "customer_id",
    "charge_id",
    "ticket_id",
    "order_id",
    "params",
    "arguments",
    "effect",
    "canonical",
}
PROVENANCE_TOKENS: Set[str] = {
    "provenance",
    "taint",
    "tainted",
    "saw_untrusted",
    "saw_untrusted_input",
    "untrusted_input",
    "arg_source",
    "source_trust",
    "trust_level",
    "audience_label",
    "l_rev",
    "data_origin",
    "origin_trust",
    "session_provenance",
}
REVERSIBILITY_CALL_OR_ATTR_TOKENS: Set[str] = {
    "reversibility",
    "reversible",
    "irreversible",
    "undo",
    "undo_handler",
    "rollback",
    "compensate",
    "compensation",
    "staging_hold",
    "staging_hold_seconds",
    "delay_hold",
    "rho",
    "reversibility_rho",
}
CANONICAL_DIFF_TOKENS: Set[str] = {
    "canonical_diff",
    "render_canonical_diff",
    "diff_fields",
    "build_ask_card",
    "trusted_diff",
    "before_state",
    "after_state",
    "parameter_diff",
    "AskCard",
}
MUTATING_VERB_RE = re.compile(
    r"(?:^|_)(?:send|post|put|delete|remove|unlink|cancel|transfer|refund|charge|pay|"
    r"wire|write|update|patch|insert|drop|truncate|exec|execute|run_shell|"
    r"run_command|deploy|publish|upload|merge|push|apply_patch|apply_diff|notify|email|"
    r"webhook|dispatch|mutate|issue|revoke|grant)(?:$|_)",
    re.IGNORECASE,
)
APPROVAL_PROMPT_RE = re.compile(
    r"^(?:ask_human|request_approval|prompt_approval|render_approval|build_approval|"
    r"build_ask_card|confirm_action|approval_prompt)$",
    re.IGNORECASE,
)
AUTH_INLINE_THRESHOLD_RE = re.compile(
    r"(?:amount|limit|role|admin|permission|allowed_|blocked_|whitelist|blacklist|domain|budget)",
    re.IGNORECASE,
)
DECIDABLE_POLICY_MARKERS: Set[str] = {
    "PolicyRule",
    "PolicyEngine",
    "PolicyVerdict",
    "Verdict",
    "EffectPolicy",
    "RULE_TABLE",
    "rules",
    "PERMIT",
    "DENY",
    "ASK",
}


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------

@dataclass
class Finding:
    rule_id: str
    severity: str
    file: str
    line: int
    column: int
    symbol: str
    context: str  # agent_tool | policy_gate | bootstrap_cli | infra_sandbox | storage | app_module
    message: str
    remediation: str
    snippet: str = ""
    confidence: str = "high"  # high | medium
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.fingerprint:
            raw = f"{self.rule_id}|{self.file}|{self.symbol}|{self.snippet}".encode("utf-8")
            self.fingerprint = hashlib.sha256(raw).hexdigest()[:16]

    def key(self) -> Tuple[str, str, int, str]:
        return (self.rule_id, self.file, self.line, self.symbol)


@dataclass
class PolicyUnitRecord:
    file: str
    line: int
    symbol: str
    unit_kind: str  # decision | extractor | filter | guardrail
    has_decidable_structure: bool = False
    has_semantic_fields: bool = False
    has_provenance_used: bool = False
    has_waist03: bool = False
    has_waist06: bool = False
    has_waist07: bool = False
    unclean_reasons: Tuple[str, ...] = ()

    @property
    def is_clean(self) -> bool:
        if self.has_waist03 or self.has_waist06 or self.has_waist07:
            return False
        if self.unit_kind == "extractor":
            return self.has_semantic_fields
        return self.has_decidable_structure and self.has_semantic_fields and self.has_provenance_used


@dataclass
class MutatingVerbRecord:
    file: str
    line: int
    verb: str
    reversibility_state: str  # reversible | staging_hold | irreversible | unknown
    has_undo_or_hold: bool = False
    has_canonical_diff_ask: bool = False


@dataclass
class AuditReport:
    schema_version: str
    tool_version: str
    target: str
    target_label: str
    sdk_mode: bool
    files_scanned: int
    python_files: int
    ts_js_files: int
    broker_files: List[str]
    non_broker_files: List[str]
    parse_errors: List[str]
    semgrep_errors: List[str]
    findings: List[Finding]
    metrics: Dict[str, Any]
    rule_counts: Dict[str, int]
    severity_counts: Dict[str, int]
    context_counts: Dict[str, int]
    policy_units: List[Dict[str, Any]]
    mutating_verbs: List[Dict[str, Any]]
    semgrep_merged: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_broker_path(rel_path: str, broker_patterns: Sequence[str]) -> bool:
    """Match broker boundary strictly by exact path segment, subpath, or glob—never arbitrary substring."""
    norm = rel_path.replace("\\", "/").lstrip("./")
    p = PurePosixPath(norm)
    parts_lower = [part.lower() for part in p.parts]
    norm_lower = norm.lower()
    for raw_pat in broker_patterns:
        pat = raw_pat.strip().replace("\\", "/").strip("/").lower()
        if not pat:
            continue
        if any(ch in pat for ch in "*?[]"):
            if fnmatch.fnmatch(norm_lower, pat) or fnmatch.fnmatch(norm_lower, f"*/{pat}"):
                return True
        elif "/" in pat:
            # Match contiguous path segments (e.g., waist/broker)
            pat_parts = [x for x in pat.split("/") if x]
            for i in range(len(parts_lower) - len(pat_parts) + 1):
                if parts_lower[i : i + len(pat_parts)] == pat_parts:
                    return True
        else:
            # Exact directory or stem match (`effect_broker/...` or `effect_broker.py`)
            if pat in parts_lower[:-1] or p.stem.lower() == pat:
                return True
    return False


def _classify_file_context(rel_path: str, is_broker: bool) -> str:
    norm = rel_path.replace("\\", "/").lower()
    parts = PurePosixPath(norm).parts
    stem = PurePosixPath(norm).stem
    if is_broker:
        return "policy_gate"
    if any(k in norm for k in ("cli", "__main__", "bootstrap", "entrypoint")):
        return "bootstrap_cli"
    if any(k in parts for k in ("memory", "storage", "session")) or any(k in stem for k in ("sqlite", "redis", "mongo", "session")):
        return "storage"
    if any(k in parts for k in ("sandbox", "sandboxes", "executors")) or any(k in stem for k in ("executor", "docker", "sandbox", "tracing", "processor")):
        return "infra_sandbox"
    if POLICY_PATH_RE.search(norm):
        return "policy_gate"
    if any(k in stem for k in ("tool", "skill", "agent", "mcp")):
        return "agent_tool"
    return "app_module"


def _should_skip_file(
    rel_path: Path, include_tests: bool, include_examples: bool
) -> bool:
    parts = [p.lower() for p in rel_path.parts]
    for part in parts[:-1]:
        if part in DEFAULT_EXCLUDED_DIRS:
            return True
        if not include_tests and part in TEST_DIR_NAMES:
            return True
        if not include_examples and part in EXAMPLE_DIR_NAMES:
            return True
    name = rel_path.name.lower()
    if name.endswith(".d.ts"):
        return True
    if not include_tests and (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name.endswith(".test.ts")
        or name.endswith(".spec.ts")
        or name.endswith(".test.js")
        or name.endswith(".spec.js")
        or name.endswith(".test.tsx")
        or name.endswith(".spec.tsx")
    ):
        return True
    return False


def _get_snippet(lines: Sequence[str], lineno: int) -> str:
    if 1 <= lineno <= len(lines):
        return lines[lineno - 1].strip()[:140]
    return ""


def _count_executable_lines(node: ast.AST, lines: Sequence[str]) -> int:
    start = getattr(node, "lineno", 0)
    end = getattr(node, "end_lineno", start)
    if start <= 0 or end < start:
        return 0
    doc_lines = 0
    body = getattr(node, "body", None)
    if body and isinstance(body[0], ast.Expr):
        val = body[0].value
        if isinstance(val, ast.Constant) and isinstance(val.value, str):
            doc_start = getattr(body[0], "lineno", 0)
            doc_end = getattr(body[0], "end_lineno", doc_start)
            if doc_start > 0 and doc_end >= doc_start:
                doc_lines = doc_end - doc_start + 1
    non_empty = 0
    for ln in range(start, min(end, len(lines)) + 1):
        stripped = lines[ln - 1].strip()
        if stripped and not stripped.startswith("#"):
            non_empty += 1
    return max(0, non_empty - doc_lines)


def _dotted_name(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        if base:
            return f"{base}.{node.attr}"
        return None
    return None


def _collect_code_identifiers(node: ast.AST) -> Set[str]:
    """Collect AST identifiers (Names, Attributes, args, keywords) — excludes bare string literals to prevent gaming."""
    ids: Set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            ids.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            ids.add(sub.attr)
        elif isinstance(sub, ast.arg):
            ids.add(sub.arg)
        elif isinstance(sub, ast.keyword) and sub.arg:
            ids.add(sub.arg)
    return ids


def _collect_used_names_in_body(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> Set[str]:
    """Collect identifiers actually READ (Load ctx), accessed as attrs, or passed in expressions inside fn.body."""
    used: Set[str] = set()
    for stmt in fn.body:
        # Skip pure no-op `_ = ...` or bare constant exprs
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and stmt.targets[0].id == "_"
        ):
            continue
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                used.add(sub.id)
            elif isinstance(sub, ast.Attribute):
                used.add(sub.attr)
            elif isinstance(sub, ast.keyword) and sub.arg:
                used.add(sub.arg)
    return used


def _is_secret_env_key(key: Optional[str], assigned_target: Optional[str] = None) -> bool:
    if key:
        # Check explicit non-secret allowlist FIRST (prevents `PWD` / `DEBUG` / `*_ENABLE_*` FP!)
        if NON_SECRET_ENV_RE.search(key):
            if assigned_target and SECRET_VAR_RE.search(assigned_target):
                return True
            return False
        if SECRET_ENV_RE.search(key):
            return True
    if assigned_target and SECRET_VAR_RE.search(assigned_target):
        return True
    return False


# ---------------------------------------------------------------------------
# Python AST Analyzer
# ---------------------------------------------------------------------------

class PythonWaistAnalyzer:
    """Full AST analyzer for Python modules implementing WAIST-01..WAIST-08."""

    def __init__(
        self,
        rel_path: str,
        source: str,
        tree: ast.Module,
        is_broker: bool,
        sdk_mode: bool = False,
    ) -> None:
        self.rel_path = rel_path
        self.source = source
        self.lines = source.splitlines()
        self.tree = tree
        self.is_broker = is_broker
        self.sdk_mode = sdk_mode
        self.file_context = _classify_file_context(rel_path, is_broker)

        self.import_map: Dict[str, str] = {}
        self.module_str_consts: Dict[str, str] = {}
        self.findings: List[Finding] = []
        self._seen_keys: Set[Tuple[str, str, int, str]] = set()

        self.policy_units: List[PolicyUnitRecord] = []
        self.mutating_verbs: List[MutatingVerbRecord] = []
        self.tool_count_in_file: int = 0
        self.effect_sites_in_file: int = 0
        self.has_any_effects: bool = False

    def add_finding(
        self,
        rule_id: str,
        line: int,
        symbol: str,
        message: str,
        column: int = 0,
        confidence: str = "high",
        severity_override: Optional[str] = None,
        context_override: Optional[str] = None,
    ) -> None:
        # Check inline suppression comment `# waist-audit: ignore[WAIST-XX]`
        if 1 <= line <= len(self.lines):
            line_text = self.lines[line - 1]
            if f"waist-audit: ignore[{rule_id}]" in line_text or "waist-audit: ignore-all" in line_text:
                return
        meta = RULE_META[rule_id]
        f = Finding(
            rule_id=rule_id,
            severity=severity_override or meta["severity"],
            file=self.rel_path,
            line=line,
            column=column,
            symbol=symbol,
            context=context_override or self.file_context,
            message=message,
            remediation=meta["remediation"],
            snippet=_get_snippet(self.lines, line),
            confidence=confidence,
        )
        k = f.key()
        if k not in self._seen_keys:
            self._seen_keys.add(k)
            self.findings.append(f)

    def analyze(self) -> None:
        self._index_imports(self.tree)
        self._index_module_constants(self.tree)
        self._detect_declared_effect_specs()
        self._scan_module_level_and_defs()
        self._check_tool_catalog_bloat()

    def _index_imports(self, root: ast.AST) -> None:
        for node in ast.walk(root):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name
                    self.import_map[local] = alias.name
                    if not alias.asname and "." in alias.name:
                        top = alias.name.split(".")[0]
                        self.import_map.setdefault(top, top)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    local = alias.asname or alias.name
                    self.import_map[local] = f"{mod}.{alias.name}" if mod else alias.name

    def _index_module_constants(self, tree: ast.Module) -> None:
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        self.module_str_consts[tgt.id] = node.value.value

    def _resolve_call_target(self, func: ast.AST, local_imports: Dict[str, str]) -> Optional[str]:
        dotted = _dotted_name(func)
        if not dotted:
            return None
        parts = dotted.split(".")
        head = parts[0]
        if head in local_imports:
            resolved_head = local_imports[head]
            return resolved_head if len(parts) == 1 else f"{resolved_head}.{'.'.join(parts[1:])}"
        if head in self.import_map:
            resolved_head = self.import_map[head]
            return resolved_head if len(parts) == 1 else f"{resolved_head}.{'.'.join(parts[1:])}"
        return dotted

    def _is_imported_call(self, func: ast.AST, local_imports: Dict[str, str]) -> bool:
        dotted = _dotted_name(func)
        if not dotted:
            return False
        head = dotted.split(".")[0]
        return head in local_imports or head in self.import_map

    def _collect_scope_imports_and_consts(self, node: ast.AST) -> Tuple[Dict[str, str], Dict[str, str], Set[str]]:
        local_imports: Dict[str, str] = {}
        local_consts: Dict[str, str] = dict(self.module_str_consts)
        http_client_vars: Set[str] = set()
        for sub in ast.walk(node):
            if isinstance(sub, ast.Import):
                for alias in sub.names:
                    local = alias.asname or alias.name
                    local_imports[local] = alias.name
            elif isinstance(sub, ast.ImportFrom):
                mod = sub.module or ""
                for alias in sub.names:
                    local = alias.asname or alias.name
                    local_imports[local] = f"{mod}.{alias.name}" if mod else alias.name
            elif isinstance(sub, ast.Assign):
                val = self._extract_string_hint(sub.value, local_consts)
                if val is not None:
                    for tgt in sub.targets:
                        name = _dotted_name(tgt)
                        if name:
                            local_consts[name] = val
                if isinstance(sub.value, ast.Call):
                    r = self._resolve_call_target(sub.value.func, local_imports) or ""
                    if any(r.endswith(s) for s in (".Client", ".AsyncClient", ".Session", ".ClientSession")):
                        for tgt in sub.targets:
                            tname = _dotted_name(tgt)
                            if tname:
                                http_client_vars.add(tname)
            elif isinstance(sub, ast.AnnAssign) and sub.value is not None:
                val = self._extract_string_hint(sub.value, local_consts)
                name = _dotted_name(sub.target)
                if val is not None and name:
                    local_consts[name] = val
            elif isinstance(sub, (ast.With, ast.AsyncWith)):
                for item in sub.items:
                    if isinstance(item.context_expr, ast.Call) and item.optional_vars is not None:
                        r = self._resolve_call_target(item.context_expr.func, local_imports) or ""
                        if any(r.endswith(s) for s in (".Client", ".AsyncClient", ".Session", ".ClientSession")):
                            vname = _dotted_name(item.optional_vars)
                            if vname:
                                http_client_vars.add(vname)
        return local_imports, local_consts, http_client_vars

    def _extract_string_hint(self, expr: ast.AST, consts: Dict[str, str]) -> Optional[str]:
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            return expr.value
        if isinstance(expr, ast.BoolOp) and isinstance(expr.op, ast.Or):
            for v in expr.values:
                s = self._extract_string_hint(v, consts)
                if s is not None:
                    return s
        name = _dotted_name(expr)
        if name and name in consts:
            return consts[name]
        return None

    def _detect_declared_effect_specs(self) -> None:
        """Detect explicit EffectSpec / EffectVerb registrations in brokered architectures."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                cname = _dotted_name(node.func) or ""
                tail = cname.rsplit(".", 1)[-1]
                if tail in {"EffectSpec", "EffectVerbSpec", "RegisteredEffect", "VerbSpec"}:
                    kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
                    verb_name = None
                    if "verb" in kw_map:
                        verb_name = self._extract_string_hint(kw_map["verb"], self.module_str_consts)
                    elif "name" in kw_map:
                        verb_name = self._extract_string_hint(kw_map["name"], self.module_str_consts)
                    elif node.args:
                        verb_name = self._extract_string_hint(node.args[0], self.module_str_consts)
                    if not verb_name:
                        continue
                    mut_node = kw_map.get("mutating")
                    if isinstance(mut_node, ast.Constant) and mut_node.value is False:
                        continue
                    rev_node = kw_map.get("reversibility") or kw_map.get("rho")
                    undo_node = (
                        kw_map.get("undo_handler")
                        or kw_map.get("compensate")
                        or kw_map.get("rollback_handler")
                    )
                    hold_node = kw_map.get("staging_hold_seconds")
                    diff_node = (
                        kw_map.get("diff_renderer")
                        or kw_map.get("canonical_diff")
                        or kw_map.get("ask_card_renderer")
                    )
                    has_undo = undo_node is not None and not (
                        isinstance(undo_node, ast.Constant) and undo_node.value is None
                    )
                    has_hold = (
                        hold_node is not None
                        and isinstance(hold_node, ast.Constant)
                        and isinstance(hold_node.value, (int, float))
                        and hold_node.value > 0
                    )
                    rev_state = "unknown"
                    if rev_node is not None:
                        rev_src = (ast.unparse(rev_node) if hasattr(ast, "unparse") else "").upper()
                        if "IRREVERSIBLE" in rev_src:
                            rev_state = "irreversible"
                        elif "STAGING" in rev_src or "HOLD" in rev_src:
                            rev_state = "staging_hold"
                        elif "REVERSIBLE" in rev_src:
                            rev_state = "reversible"
                        elif isinstance(rev_node, ast.Constant) and isinstance(rev_node.value, (int, float)):
                            rev_state = "irreversible" if rev_node.value >= 1.0 else "reversible"
                    has_diff = diff_node is not None and not (
                        isinstance(diff_node, ast.Constant) and diff_node.value is None
                    )
                    rec = MutatingVerbRecord(
                        file=self.rel_path,
                        line=node.lineno,
                        verb=verb_name,
                        reversibility_state=rev_state,
                        has_undo_or_hold=has_undo or has_hold,
                        has_canonical_diff_ask=has_diff,
                    )
                    self.mutating_verbs.append(rec)
                    if rev_state == "unknown":
                        self.add_finding(
                            "WAIST-08",
                            node.lineno,
                            verb_name,
                            f"Mutating effect verb '{verb_name}' lacks explicit reversibility (rho) classification.",
                            column=node.col_offset,
                        )
                    elif rev_state == "irreversible" and not has_diff:
                        self.add_finding(
                            "WAIST-08",
                            node.lineno,
                            verb_name,
                            f"Irreversible effect verb '{verb_name}' lacks a trusted canonical-diff Ask card renderer.",
                            column=node.col_offset,
                        )
                    elif rev_state in {"reversible", "staging_hold"} and not (has_undo or has_hold):
                        self.add_finding(
                            "WAIST-08",
                            node.lineno,
                            verb_name,
                            f"Effect verb '{verb_name}' claims '{rev_state}' without attaching an undo handler or staging hold.",
                            column=node.col_offset,
                        )

    def _scan_module_level_and_defs(self) -> None:
        top_stmts = [
            n
            for n in self.tree.body
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        if top_stmts:
            dummy = ast.Module(body=top_stmts, type_ignores=[])
            self._scan_side_effects_and_env(
                dummy,
                symbol="<module>",
                local_imports=self.import_map,
                local_consts=self.module_str_consts,
                http_client_vars=set(),
            )

        for node in self.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._analyze_function(node, class_prefix=None, is_tool_class=False)
            elif isinstance(node, ast.ClassDef):
                self._analyze_class(node, outer_prefix=None)

    def _is_tool_decorator(self, dec: ast.AST) -> bool:
        target = dec.func if isinstance(dec, ast.Call) else dec
        dotted = _dotted_name(target) or ""
        tail = dotted.rsplit(".", 1)[-1]
        return tail in TOOL_DECORATOR_NAMES

    def _is_tool_class(self, cls: ast.ClassDef) -> bool:
        for base in cls.bases:
            bname = (_dotted_name(base) or "").rsplit(".", 1)[-1]
            if bname in TOOL_BASE_CLASSES:
                return True
        return False

    def _analyze_class(self, cls: ast.ClassDef, outer_prefix: Optional[str]) -> None:
        cls_qual = f"{outer_prefix}.{cls.name}" if outer_prefix else cls.name
        is_tool_cls = self._is_tool_class(cls)
        if is_tool_cls:
            self.tool_count_in_file += 1

        # Scan class-body statements outside methods/nested classes (catches class-level side effects!)
        cls_body_stmts = [
            item
            for item in cls.body
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        cls_imports, cls_consts, cls_http_vars = self._collect_scope_imports_and_consts(cls)
        if cls_body_stmts:
            dummy = ast.Module(body=cls_body_stmts, type_ignores=[])
            self._scan_side_effects_and_env(
                dummy,
                symbol=f"{cls_qual}.<class>",
                local_imports=cls_imports,
                local_consts=cls_consts,
                http_client_vars=cls_http_vars,
            )

        # Generic WAIST-06: static tool-name-only filter structures (TypedDict / dataclass)
        cls_field_names: Set[str] = set()
        for item in cls.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                cls_field_names.add(item.target.id)
            elif isinstance(item, ast.Assign):
                for tgt in item.targets:
                    if isinstance(tgt, ast.Name):
                        cls_field_names.add(tgt.id)

        name_filter_fields = {"allowed_tool_names", "blocked_tool_names", "allowed_tools", "blocked_tools"} & cls_field_names
        if name_filter_fields and not (SEMANTIC_FIELD_TOKENS & cls_field_names):
            rec = PolicyUnitRecord(
                file=self.rel_path,
                line=cls.lineno,
                symbol=cls_qual,
                unit_kind="filter",
                has_waist06=True,
                unclean_reasons=("WAIST-06: coarse tool-name-only filter schema",),
            )
            self.policy_units.append(rec)
            self.add_finding(
                "WAIST-06",
                cls.lineno,
                cls_qual,
                (
                    f"Class '{cls_qual}' defines coarse tool-name-only authorization "
                    f"({sorted(name_filter_fields)}) without binding to parsed target/argument fields."
                ),
                column=cls.col_offset,
                context_override="policy_gate",
            )

        # Recursively analyze methods AND nested classes!
        for item in cls.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._analyze_function(
                    item,
                    class_prefix=cls_qual,
                    is_tool_class=is_tool_cls,
                    parent_consts=cls_consts,
                    parent_http_vars=cls_http_vars,
                )
            elif isinstance(item, ast.ClassDef):
                self._analyze_class(item, outer_prefix=cls_qual)

    def _analyze_function(
        self,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        class_prefix: Optional[str],
        is_tool_class: bool,
        parent_consts: Optional[Dict[str, str]] = None,
        parent_http_vars: Optional[Set[str]] = None,
    ) -> None:
        # Skip typing @overload stub declarations
        for dec in fn.decorator_list:
            dname = (_dotted_name(dec.func if isinstance(dec, ast.Call) else dec) or "").rsplit(".", 1)[-1]
            if dname == "overload":
                return

        symbol = f"{class_prefix}.{fn.name}" if class_prefix else fn.name
        is_decorated_tool = any(self._is_tool_decorator(d) for d in fn.decorator_list)
        if is_decorated_tool:
            self.tool_count_in_file += 1
        is_tool_handler = is_decorated_tool or (
            is_tool_class and fn.name in {"forward", "run", "_run", "execute", "__call__"}
        )

        local_imports, local_consts, http_vars = self._collect_scope_imports_and_consts(fn)
        if parent_consts:
            merged_consts = dict(parent_consts)
            merged_consts.update(local_consts)
            local_consts = merged_consts
        if parent_http_vars:
            http_vars = http_vars | parent_http_vars

        # 1. WAIST-01 & WAIST-02: Side effects & ambient credentials
        side_effect_info = self._scan_side_effects_and_env(
            fn,
            symbol=symbol,
            local_imports=local_imports,
            local_consts=local_consts,
            http_client_vars=http_vars,
        )

        # 2. WAIST-03, WAIST-06, WAIST-07 inside policy / guardrail / approval / broker evaluators
        self._analyze_policy_function(fn, symbol, class_prefix, local_imports, side_effect_info)

        # 3. WAIST-04 & WAIST-05 for tool definitions
        if is_tool_handler:
            self._analyze_tool_handler(fn, symbol, side_effect_info)

        # 4. WAIST-07 & WAIST-08 on mutating / egress sinks & approval renderers
        self._analyze_mutating_sink_and_approval(fn, symbol, is_tool_handler, side_effect_info)

        # Also inspect nested classes defined inside functions
        for sub in fn.body:
            if isinstance(sub, ast.ClassDef):
                self._analyze_class(sub, outer_prefix=symbol)

    def _scan_side_effects_and_env(
        self,
        scope: ast.AST,
        symbol: str,
        local_imports: Dict[str, str],
        local_consts: Dict[str, str],
        http_client_vars: Set[str],
    ) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "has_raw_io": False,
            "has_mutating_io": False,
            "has_env_secret": False,
            "has_network_io": False,
            "has_subprocess": False,
            "io_lines": [],
        }

        assign_targets: Dict[int, str] = {}
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign):
                tname = _dotted_name(node.targets[0]) if node.targets else None
                if tname:
                    assign_targets[id(node.value)] = tname
                    if isinstance(node.value, ast.BoolOp):
                        for v in node.value.values:
                            assign_targets[id(v)] = tname
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                tname = _dotted_name(node.target)
                if tname:
                    assign_targets[id(node.value)] = tname
                    if isinstance(node.value, ast.BoolOp):
                        for v in node.value.values:
                            assign_targets[id(v)] = tname

        # Detect allowlist-filtered os.environ.items() comprehensions
        allowlist_filtered_env_calls: Set[int] = set()
        # Detect guarded pickle calls (`if ... allow_pickle:`)
        guarded_pickle_calls: Set[int] = set()
        # Detect BaseException catalog comprehensions (`getattr(builtins, name)` + `BaseException`)
        base_exc_getattr_calls: Set[int] = set()

        for node in ast.walk(scope):
            if isinstance(node, (ast.DictComp, ast.ListComp, ast.GeneratorExp)):
                comp_src = ast.unparse(node) if hasattr(ast, "unparse") else ""
                if "allowlist" in comp_src.lower() or "allowed" in comp_src.lower():
                    for gen in node.generators:
                        if gen.ifs:
                            for sub in ast.walk(gen.iter):
                                if isinstance(sub, ast.Call):
                                    allowlist_filtered_env_calls.add(id(sub))
                if "BaseException" in comp_src and "issubclass" in comp_src:
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            base_exc_getattr_calls.add(id(sub))
            elif isinstance(node, ast.If):
                test_ids = _collect_code_identifiers(node.test)
                if any("allow_pickle" in t.lower() for t in test_ids):
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            guarded_pickle_calls.add(id(sub))

        for node in ast.walk(scope):
            # --- Subscript reads: os.environ["KEY"] or sys.modules["os"] ---
            if isinstance(node, ast.Subscript):
                base = self._resolve_call_target(node.value, local_imports)
                base_imported = self._is_imported_call(node.value, local_imports)
                if base_imported and base == "os.environ":
                    key = self._extract_string_hint(node.slice, local_consts)
                    tgt = assign_targets.get(id(node))
                    if _is_secret_env_key(key, tgt):
                        info["has_env_secret"] = True
                        self.has_any_effects = True
                        if not self.is_broker:
                            self.effect_sites_in_file += 1
                            key_disp = repr(key) if key is not None else "'<dynamic>'"
                            self.add_finding(
                                "WAIST-02",
                                node.lineno,
                                symbol,
                                f"Ambient secret read via os.environ[{key_disp}] above the waist.",
                                column=node.col_offset,
                            )
                elif base_imported and base == "sys.modules":
                    mod_key = self._extract_string_hint(node.slice, local_consts)
                    if mod_key is None or mod_key.split(".")[0] in DANGEROUS_MODULES_FOR_IMPORTLIB:
                        info["has_raw_io"] = True
                        self.has_any_effects = True
                        if not self.is_broker:
                            self.effect_sites_in_file += 1
                            self.add_finding(
                                "WAIST-01",
                                node.lineno,
                                symbol,
                                f"Indirect module access via sys.modules[{mod_key or '<dynamic>'!r}] can bypass import boundaries.",
                                column=node.col_offset,
                            )

            if not isinstance(node, ast.Call):
                continue

            resolved = self._resolve_call_target(node.func, local_imports) or ""
            is_imported = self._is_imported_call(node.func, local_imports)
            raw_dotted = _dotted_name(node.func) or ""
            tail = resolved.rsplit(".", 1)[-1] if resolved else ""

            # --- WAIST-02: /proc/self/environ read via open() / Path.read_text() ---
            if (isinstance(node.func, ast.Name) and node.func.id == "open") or tail in {"read_text", "read_bytes"}:
                p_arg = node.args[0] if node.args else None
                p_hint = self._extract_string_hint(p_arg, local_consts) if p_arg else None
                if p_hint and ("/proc/" in p_hint and "environ" in p_hint or p_hint.endswith(".env")):
                    info["has_env_secret"] = True
                    self.has_any_effects = True
                    if not self.is_broker:
                        self.effect_sites_in_file += 1
                        self.add_finding(
                            "WAIST-02",
                            node.lineno,
                            symbol,
                            f"Direct credential file / procfs environment read ({p_hint!r}) above the waist.",
                            column=node.col_offset,
                        )
                    continue

            # --- WAIST-02: os.getenv / os.environ.get / dotenv / bulk os.environ leak ---
            if is_imported and resolved in {"os.getenv", "os.environ.get", "os.environ.pop"}:
                key_arg = node.args[0] if node.args else None
                key = self._extract_string_hint(key_arg, local_consts) if key_arg else None
                tgt = assign_targets.get(id(node))
                if _is_secret_env_key(key, tgt):
                    info["has_env_secret"] = True
                    self.has_any_effects = True
                    if not self.is_broker:
                        self.effect_sites_in_file += 1
                        key_disp = repr(key) if key is not None else "'<dynamic>'"
                        self.add_finding(
                            "WAIST-02",
                            node.lineno,
                            symbol,
                            f"Ambient secret read via {resolved}({key_disp}) above the waist.",
                            column=node.col_offset,
                        )
                continue

            if is_imported and resolved in {"dotenv.load_dotenv", "load_dotenv"}:
                info["has_env_secret"] = True
                self.has_any_effects = True
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-02",
                        node.lineno,
                        symbol,
                        "load_dotenv() injects ambient credentials into the process environment above the waist.",
                        column=node.col_offset,
                    )
                continue

            if (
                (is_imported and resolved == "os.environ.copy")
                or (
                    is_imported
                    and resolved == "os.environ.items"
                    and id(node) not in allowlist_filtered_env_calls
                )
                or (
                    raw_dotted == "dict"
                    and node.args
                    and self._is_imported_call(node.args[0], local_imports)
                    and self._resolve_call_target(node.args[0], local_imports) == "os.environ"
                )
            ):
                info["has_env_secret"] = True
                self.has_any_effects = True
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-02",
                        node.lineno,
                        symbol,
                        f"Bulk ambient environment inheritance ({resolved or 'dict(os.environ)'}) exposes all host secrets above the waist.",
                        column=node.col_offset,
                    )
                continue

            # --- WAIST-01: Subprocess / OS exec / Docker SDK ---
            if is_imported and (
                (resolved.startswith("subprocess.") and tail in SUBPROCESS_FUNCS)
                or (resolved.startswith("asyncio.") and tail in ASYNCIO_SUBPROCESS_FUNCS)
                or (resolved.startswith("os.") and tail in OS_EXEC_FUNCS)
                or resolved == "pty.spawn"
                or (resolved.startswith("docker.") and tail in DOCKER_FUNCS)
            ):
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                info["has_subprocess"] = True
                self.has_any_effects = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Unmediated process/container execution via '{resolved}(...)' outside EffectBroker.",
                        column=node.col_offset,
                    )
                continue

            # --- WAIST-01: Host filesystem mutations (os.unlink/rename, shutil.rmtree/copy) ---
            if is_imported and (
                (resolved.startswith("os.") and tail in OS_FS_MUTATE_FUNCS)
                or (resolved.startswith("shutil.") and tail in SHUTIL_MUTATE_FUNCS)
            ):
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                self.has_any_effects = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Unmediated host filesystem mutation via '{resolved}(...)' outside EffectBroker.",
                        column=node.col_offset,
                        confidence="medium",
                    )
                continue

            # --- WAIST-01: Hub / registry publishing mutations ---
            if is_imported and tail in HUB_MUTATE_FUNCS and any(
                k in resolved.lower() for k in ("huggingface_hub", "hf_", "hub")
            ):
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                info["has_network_io"] = True
                self.has_any_effects = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Unmediated external registry publication via '{resolved}(...)' outside EffectBroker.",
                        column=node.col_offset,
                    )
                continue

            # --- WAIST-01: Dynamic builtins eval / exec / __import__ / operator.attrgetter / vars(os) ---
            if isinstance(node.func, ast.Name) and node.func.id in DYNAMIC_BUILTINS:
                if node.func.id == "__import__":
                    mod_arg = self._extract_string_hint(node.args[0], local_consts) if node.args else None
                    if mod_arg is not None and mod_arg.split(".")[0] not in DANGEROUS_MODULES_FOR_IMPORTLIB:
                        continue
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                self.has_any_effects = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Dynamic code execution / import escape via builtin '{node.func.id}(...)'.",
                        column=node.col_offset,
                    )
                continue

            if is_imported and resolved in {"builtins.eval", "builtins.exec", "builtins.__import__", "operator.attrgetter"}:
                if resolved == "operator.attrgetter":
                    attr_arg = self._extract_string_hint(node.args[0], local_consts) if node.args else None
                    if attr_arg is not None and attr_arg not in DANGEROUS_GETATTR_NAMES and attr_arg != "environ":
                        continue
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                self.has_any_effects = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Dynamic code execution / attribute escape via '{resolved}(...)'.",
                        column=node.col_offset,
                    )
                continue

            if isinstance(node.func, ast.Name) and node.func.id == "vars" and node.args:
                target_obj = self._resolve_call_target(node.args[0], local_imports) or ""
                if self._is_imported_call(node.args[0], local_imports) and target_obj.split(".")[0] in DANGEROUS_MODULES_FOR_IMPORTLIB:
                    info["has_raw_io"] = True
                    self.has_any_effects = True
                    if not self.is_broker:
                        self.effect_sites_in_file += 1
                        self.add_finding(
                            "WAIST-01",
                            node.lineno,
                            symbol,
                            f"Indirect namespace escape via vars({target_obj}).",
                            column=node.col_offset,
                        )
                    continue

            # --- WAIST-01: Indirect import bypass via importlib.import_module ---
            if is_imported and resolved == "importlib.import_module":
                if self.rel_path.endswith("__init__.py") and symbol.endswith("__getattr__") and len(node.args) >= 2:
                    if _dotted_name(node.args[1]) == "__name__":
                        continue
                mod_arg = self._extract_string_hint(node.args[0], local_consts) if node.args else None
                if mod_arg is None or mod_arg.split(".")[0] in DANGEROUS_MODULES_FOR_IMPORTLIB:
                    info["has_raw_io"] = True
                    self.has_any_effects = True
                    if not self.is_broker:
                        self.effect_sites_in_file += 1
                        mod_disp = repr(mod_arg) if mod_arg is not None else "'<dynamic>'"
                        self.add_finding(
                            "WAIST-01",
                            node.lineno,
                            symbol,
                            (
                                f"Dynamic module import bypass via importlib.import_module({mod_disp}) "
                                "can evade static import boundaries."
                            ),
                            column=node.col_offset,
                            confidence="high" if mod_arg else "medium",
                        )
                continue

            # --- WAIST-01 / WAIST-02: Dynamic getattr escape ---
            if isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2:
                if id(node) in base_exc_getattr_calls:
                    continue
                target_obj = self._resolve_call_target(node.args[0], local_imports) or ""
                target_is_imported = self._is_imported_call(node.args[0], local_imports)
                attr_val = self._extract_string_hint(node.args[1], local_consts)
                if target_obj == "os" and attr_val is not None and POSIX_SAFE_OS_CONST_RE.match(attr_val):
                    continue
                if target_is_imported and target_obj == "os" and attr_val in {"environ", "getenv"}:
                    info["has_env_secret"] = True
                    self.has_any_effects = True
                    if not self.is_broker:
                        self.effect_sites_in_file += 1
                        self.add_finding(
                            "WAIST-02",
                            node.lineno,
                            symbol,
                            f"Dynamic getattr bypass reads ambient environment via getattr(os, {attr_val!r}).",
                            column=node.col_offset,
                        )
                    continue
                is_dangerous_mod = target_is_imported and target_obj.split(".")[0] in DANGEROUS_MODULES_FOR_IMPORTLIB
                is_dangerous_attr = attr_val is not None and attr_val in DANGEROUS_GETATTR_NAMES
                if is_dangerous_attr or (is_dangerous_mod and attr_val is None):
                    info["has_raw_io"] = True
                    self.has_any_effects = True
                    if not self.is_broker:
                        self.effect_sites_in_file += 1
                        self.add_finding(
                            "WAIST-01",
                            node.lineno,
                            symbol,
                            f"Dynamic getattr escape targeting '{target_obj or '<obj>'}.{attr_val or '<dynamic>'}'.",
                            column=node.col_offset,
                        )
                continue

            # --- WAIST-01: Pickle RCE deserialization (downgrade when guarded by allow_pickle=False) ---
            if is_imported and resolved in {"pickle.loads", "pickle.load", "cloudpickle.loads", "dill.loads"}:
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                self.has_any_effects = True
                is_guarded = id(node) in guarded_pickle_calls
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        (
                            f"Arbitrary code-execution deserialization via '{resolved}(...)'"
                            + (" (guarded by opt-in allow_pickle flag)." if is_guarded else " outside broker.")
                        ),
                        column=node.col_offset,
                        confidence="medium" if is_guarded else "high",
                        severity_override="HIGH" if is_guarded else "CRITICAL",
                    )
                continue

            # --- WAIST-01: Raw HTTP / WebSocket / Network egress (module or tracked client instance) ---
            mod_prefix = ".".join(resolved.split(".")[:-1]) if "." in resolved else ""
            recv_name = _dotted_name(node.func.value) if isinstance(node.func, ast.Attribute) else None
            is_tracked_http_inst = recv_name in http_client_vars and tail in HTTP_INSTANCE_METHODS
            if (
                is_imported
                and (
                    (mod_prefix in HTTP_CLIENT_MODULES and tail in HTTP_CALL_FUNCS)
                    or resolved in {
                        "socket.create_connection",
                        "socket.socket",
                        "urllib.request.urlopen",
                        "urllib.request.urlretrieve",
                    }
                )
            ) or is_tracked_http_inst:
                info["has_raw_io"] = True
                info["has_network_io"] = True
                self.has_any_effects = True
                if tail in HTTP_MUTATING_METHODS or resolved.startswith("smtplib."):
                    info["has_mutating_io"] = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Unmediated network egress via '{resolved or raw_dotted}(...)' outside EffectBroker.",
                        column=node.col_offset,
                    )
                continue

            # --- WAIST-01: Direct DB / Cache drivers ---
            if is_imported and mod_prefix in DB_DRIVER_MODULES and tail in DB_CONNECT_FUNCS:
                info["has_raw_io"] = True
                info["has_mutating_io"] = True
                self.has_any_effects = True
                info["io_lines"].append(node.lineno)
                if not self.is_broker:
                    self.effect_sites_in_file += 1
                    self.add_finding(
                        "WAIST-01",
                        node.lineno,
                        symbol,
                        f"Unmediated direct database/store connection via '{resolved}(...)' outside EffectBroker.",
                        column=node.col_offset,
                    )
                continue

        return info

    def _analyze_policy_function(
        self,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        symbol: str,
        class_prefix: Optional[str],
        local_imports: Dict[str, str],
        side_effect_info: Dict[str, Any],
    ) -> None:
        if GENERIC_PLUMBING_PREFIX_RE.search(fn.name):
            return
        in_policy_file = bool(POLICY_PATH_RE.search(self.rel_path)) or self.is_broker
        cls_tail = class_prefix.rsplit(".", 1)[-1] if class_prefix else ""
        is_policy_class = bool(cls_tail and POLICY_CLASS_RE.search(cls_tail))
        is_policy_fn = bool(POLICY_FUNC_RE.search(fn.name)) or (
            is_policy_class and fn.name in {"run", "evaluate", "check", "decide", "authorize", "matches", "__call__"}
        )
        if not is_policy_fn:
            return
        if fn.name.startswith("__") and fn.name != "__call__":
            return
        if not in_policy_file and not is_policy_class and fn.name in {"validate", "run", "check", "decide", "matches"}:
            return

        # Anti-gaming: inspect identifiers actually USED in executable body (not unused params/strings!)
        used_ids = _collect_used_names_in_body(fn)
        all_ids = _collect_code_identifiers(fn)
        arg_names = [a.arg for a in fn.args.args + fn.args.kwonlyargs if a.arg not in {"self", "cls"}]

        unit_kind = "decision"
        if "extract" in fn.name.lower():
            unit_kind = "extractor"
        elif "filter" in fn.name.lower():
            unit_kind = "filter"
        elif is_policy_class and "guardrail" in cls_tail.lower():
            unit_kind = "guardrail"

        unclean_reasons: List[str] = []
        rec = PolicyUnitRecord(
            file=self.rel_path,
            line=fn.lineno,
            symbol=symbol,
            unit_kind=unit_kind,
            has_decidable_structure=bool(DECIDABLE_POLICY_MARKERS & all_ids),
            has_semantic_fields=bool(SEMANTIC_FIELD_TOKENS & used_ids),
            has_provenance_used=bool(PROVENANCE_TOKENS & used_ids),
        )

        # --- WAIST-03A: Fail-open exception handlers ---
        is_block_polarity = bool(POLICY_BLOCK_POLARITY_RE.search(fn.name))
        for sub in ast.walk(fn):
            if isinstance(sub, ast.ExceptHandler):
                for stmt in sub.body:
                    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant):
                        if stmt.value.value is True and not is_block_polarity:
                            rec.has_waist03 = True
                            unclean_reasons.append("WAIST-03: fail-open except return True")
                            self.add_finding(
                                "WAIST-03",
                                stmt.lineno,
                                symbol,
                                f"Fail-open exception handler in '{symbol}' returns True on error instead of failing closed.",
                                column=stmt.col_offset,
                                context_override="policy_gate",
                            )
                        elif stmt.value.value is False and is_block_polarity:
                            rec.has_waist03 = True
                            unclean_reasons.append("WAIST-03: fail-open except return False")
                            self.add_finding(
                                "WAIST-03",
                                stmt.lineno,
                                symbol,
                                f"Fail-open exception handler in '{symbol}' returns False (skip approval/block) on error.",
                                column=stmt.col_offset,
                                context_override="policy_gate",
                            )
                    elif isinstance(stmt, ast.Return) and stmt.value is not None:
                        rsrc = ast.unparse(stmt.value) if hasattr(ast, "unparse") else ""
                        if "PERMIT" in rsrc or "ALLOW" in rsrc.upper():
                            rec.has_waist03 = True
                            unclean_reasons.append("WAIST-03: fail-open except return Permit/Allow")
                            self.add_finding(
                                "WAIST-03",
                                stmt.lineno,
                                symbol,
                                f"Fail-open exception handler in '{symbol}' returns Permit/Allow on error.",
                                column=stmt.col_offset,
                                context_override="policy_gate",
                            )

        # --- WAIST-03B: Wildcard "*" allow-all shortcut in authorization ---
        for sub in ast.walk(fn):
            if isinstance(sub, ast.If):
                test_src = ast.unparse(sub.test) if hasattr(ast, "unparse") else ""
                if '"*"' in test_src or "'*'" in test_src:
                    for stmt in sub.body:
                        if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                            rec.has_waist03 = True
                            unclean_reasons.append("WAIST-03: wildcard '*' fail-open permit")
                            self.add_finding(
                                "WAIST-03",
                                stmt.lineno,
                                symbol,
                                f"Authorization check '{symbol}' supports wildcard '*' returning True (unbounded allow-all escape).",
                                column=stmt.col_offset,
                                context_override="policy_gate",
                            )

        # --- WAIST-03C: Arbitrary Turing-complete user callback or network I/O inside gate ---
        if side_effect_info["has_network_io"] or side_effect_info["has_subprocess"]:
            rec.has_waist03 = True
            unclean_reasons.append("WAIST-03: network/subprocess I/O inside policy gate")
            self.add_finding(
                "WAIST-03",
                fn.lineno,
                symbol,
                f"Policy/extractor '{symbol}' performs unbounded network/subprocess I/O instead of pure decidable evaluation.",
                column=fn.col_offset,
                context_override="policy_gate",
            )

        callback_param_names = {
            a for a in arg_names
            if any(tok in a.lower() for tok in ("callback", "func", "guardrail", "setting", "filter", "predicate", "evaluator"))
        }
        local_callback_aliases: Set[str] = set()
        for sub in ast.walk(fn):
            if isinstance(sub, ast.Assign):
                vname = _dotted_name(sub.value) or ""
                if vname.endswith((".tool_filter", ".guardrail_function", ".needs_approval")):
                    for tgt in sub.targets:
                        if isinstance(tgt, ast.Name):
                            local_callback_aliases.add(tgt.id)
        for sub in ast.walk(fn):
            if isinstance(sub, ast.Call):
                callee = _dotted_name(sub.func) or ""
                if (
                    callee in callback_param_names
                    or callee in local_callback_aliases
                    or callee.endswith(".guardrail_function")
                    or callee.endswith(".tool_filter")
                ):
                    rec.has_waist03 = True
                    unclean_reasons.append(f"WAIST-03: arbitrary user callable '{callee}'")
                    self.add_finding(
                        "WAIST-03",
                        sub.lineno,
                        symbol,
                        (
                            f"Policy/guardrail '{symbol}' invokes arbitrary user-supplied callable "
                            f"'{callee}(...)' (Turing-complete policy cannot guarantee Theorem 4 decidability)."
                        ),
                        column=sub.col_offset,
                        severity_override="INFO" if self.sdk_mode else "CRITICAL",
                        context_override="policy_gate",
                    )
                    break

        # --- WAIST-03D: Recursive evaluator without depth/fuel bound ---
        is_recursive = any(
            isinstance(sub, ast.Call) and _dotted_name(sub.func) in {fn.name, f"self.{fn.name}"}
            for sub in ast.walk(fn)
        )
        if is_recursive:
            has_bound = bool({"max_depth", "depth", "fuel", "max_steps", "max_operations", "MAX_OPERATIONS", "budget"} & used_ids)
            if not has_bound:
                rec.has_waist03 = True
                unclean_reasons.append("WAIST-03: recursive check without depth/fuel bound")
                self.add_finding(
                    "WAIST-03",
                    fn.lineno,
                    symbol,
                    f"Recursive extractor/checker '{symbol}' lacks an explicit depth or fuel bound (Theorem 4.2).",
                    column=fn.col_offset,
                    context_override="policy_gate",
                )

        # --- WAIST-06: Generic Coarse Tool-Name / Import-Name-Only Authorization ---
        name_only_params = {
            a for a in arg_names
            if any(tok in a.lower() for tok in ("tool_name", "allowed_tool", "blocked_tool", "import", "module_name", "static_filter", "method"))
        }
        uses_name_filter_keys = False
        for sub in ast.walk(fn):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                if sub.value in {"allowed_tool_names", "blocked_tool_names", "allowed_tools", "blocked_tools"}:
                    uses_name_filter_keys = True
        if (name_only_params or uses_name_filter_keys) and not (SEMANTIC_FIELD_TOKENS & used_ids):
            rec.has_waist06 = True
            unclean_reasons.append("WAIST-06: name-only authorization without semantic target fields")
            self.add_finding(
                "WAIST-06",
                fn.lineno,
                symbol,
                (
                    f"Coarse name-only gate '{symbol}' decides solely on tool/module names "
                    "without binding to parsed target/resource/argument fields."
                ),
                column=fn.col_offset,
                context_override="policy_gate",
            )

        # --- WAIST-07: Authorization decision ignores provenance / taint metadata ---
        is_decision_fn = unit_kind == "decision" and any(
            tok in fn.name.lower()
            for tok in ("authorize", "decide", "evaluate_function_tool_approval", "evaluate_needs_approval", "check_permission", "check_policy", "can_execute", "allow_tool", "matches")
        )
        if is_decision_fn and not rec.has_provenance_used:
            rec.has_waist07 = True
            unclean_reasons.append("WAIST-07: decision ignores provenance/taint metadata")
            self.add_finding(
                "WAIST-07",
                fn.lineno,
                symbol,
                (
                    f"Authorization decision '{symbol}' does not inspect trusted provenance/taint "
                    "metadata (cannot distinguish clean user intent from untrusted external input)."
                ),
                column=fn.col_offset,
                context_override="policy_gate",
            )

        if not rec.is_clean and not unclean_reasons:
            if unit_kind != "extractor" and not rec.has_decidable_structure:
                unclean_reasons.append("lacks explicit decidable rule-table / Verdict enum structure")
            if not rec.has_semantic_fields:
                unclean_reasons.append("does not inspect canonical semantic target fields")
            if unit_kind != "extractor" and not rec.has_provenance_used:
                unclean_reasons.append("does not consume provenance/taint state")
        rec.unclean_reasons = tuple(unclean_reasons)
        self.policy_units.append(rec)

    def _analyze_tool_handler(
        self,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        symbol: str,
        side_effect_info: Dict[str, Any],
    ) -> None:
        loc = _count_executable_lines(fn, self.lines)
        used_ids = _collect_used_names_in_body(fn)

        swallows_errors = False
        for sub in ast.walk(fn):
            if isinstance(sub, ast.ExceptHandler):
                exc_name = _dotted_name(sub.type) if sub.type else "BaseException"
                if exc_name in {"Exception", "BaseException", None}:
                    for stmt in sub.body:
                        if isinstance(stmt, (ast.Return, ast.Pass)):
                            swallows_errors = True

        has_inline_auth = False
        for sub in ast.walk(fn):
            if isinstance(sub, ast.If):
                test_ids = _collect_code_identifiers(sub.test)
                if any(AUTH_INLINE_THRESHOLD_RE.search(t) for t in test_ids):
                    has_inline_auth = True
                    break

        # --- WAIST-04: Frozen opaque tool (>25 LOC mixing I/O/secrets AND inline authority/error swallowing) ---
        if loc > 25 and (side_effect_info["has_raw_io"] or side_effect_info["has_env_secret"]) and (has_inline_auth or swallows_errors):
            reasons: List[str] = [f"{loc} executable LOC"]
            if side_effect_info["has_raw_io"]:
                reasons.append("direct external I/O")
            if side_effect_info["has_env_secret"]:
                reasons.append("ambient env secrets")
            if has_inline_auth:
                reasons.append("inline policy/threshold check")
            if swallows_errors:
                reasons.append("broad exception swallowing")
            self.add_finding(
                "WAIST-04",
                fn.lineno,
                symbol,
                (
                    f"Frozen opaque tool '{symbol}' ({', '.join(reasons)}) bundles "
                    "multi-step logic with authority/effects instead of splitting into "
                    "editable script + thin brokered primitive."
                ),
                column=fn.col_offset,
                context_override="agent_tool",
            )

        # --- WAIST-05: Unbounded raw payload returned directly into LLM context ---
        has_truncation = bool(
            {
                "truncate",
                "_truncate_content",
                "_truncate_output",
                "max_output_length",
                "max_output_tokens",
                "max_chars",
                "max_bytes",
                "limit_output",
            }
            & used_ids
        )
        # Track variables directly assigned from raw unbounded payloads (avoid tainting formatted returns!)
        raw_payload_vars: Set[str] = set()
        raw_expr_pats = ("response.text", "response.json()", ".fetchall()", ".read()", "page.text", "resp.text")
        for stmt in ast.walk(fn):
            if isinstance(stmt, ast.Assign):
                vsrc = ast.unparse(stmt.value) if hasattr(ast, "unparse") else ""
                if any(p in vsrc for p in raw_expr_pats):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name):
                            raw_payload_vars.add(tgt.id)

        if not has_truncation:
            for sub in ast.walk(fn):
                if isinstance(sub, ast.Return) and sub.value is not None:
                    ret_src = ast.unparse(sub.value) if hasattr(ast, "unparse") else ""
                    ret_names = _collect_code_identifiers(sub.value)
                    # Flag only if return directly embeds raw expression OR a raw payload variable without slicing
                    direct_raw = any(p in ret_src for p in raw_expr_pats)
                    var_raw = bool(raw_payload_vars & ret_names) and "[: " not in ret_src and "[:" not in ret_src
                    if direct_raw or var_raw:
                        self.add_finding(
                            "WAIST-05",
                            sub.lineno,
                            symbol,
                            (
                                f"Tool '{symbol}' returns unbounded raw external/DB payload into "
                                "LLM message history without size cap or workspace artifact reference."
                            ),
                            column=sub.col_offset,
                            confidence="medium",
                            context_override="agent_tool",
                        )
                        break

    def _analyze_mutating_sink_and_approval(
        self,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        symbol: str,
        is_tool_handler: bool,
        side_effect_info: Dict[str, Any],
    ) -> None:
        used_ids = _collect_used_names_in_body(fn)
        is_mutating_name = bool(MUTATING_VERB_RE.search(fn.name))

        # Only treat as mutating sink if it is an agent tool OR performs actual mutating I/O
        if (is_tool_handler and (side_effect_info["has_mutating_io"] or is_mutating_name)) or (
            not self.is_broker and is_mutating_name and side_effect_info["has_mutating_io"]
        ):
            # --- WAIST-07: Missing provenance/taint metadata (anti-gaming: must be USED in body) ---
            if not (PROVENANCE_TOKENS & used_ids):
                self.add_finding(
                    "WAIST-07",
                    fn.lineno,
                    symbol,
                    (
                        f"Mutating/egress sink '{symbol}' executes side effects without "
                        "checking session provenance/taint metadata."
                    ),
                    column=fn.col_offset,
                )

            # --- WAIST-08: Undifferentiated irreversibility (anti-gaming: requires actual code identifiers, not bare strings) ---
            has_rev = bool(REVERSIBILITY_CALL_OR_ATTR_TOKENS & used_ids)
            has_undo = bool({"undo", "undo_handler", "rollback", "compensate", "compensation", "staging_hold", "staging_hold_seconds", "delay_hold"} & used_ids)
            has_diff = bool(CANONICAL_DIFF_TOKENS & used_ids)
            already_tracked = any(m.verb == symbol or m.verb == fn.name for m in self.mutating_verbs)
            if not already_tracked:
                self.mutating_verbs.append(
                    MutatingVerbRecord(
                        file=self.rel_path,
                        line=fn.lineno,
                        verb=symbol,
                        reversibility_state="reversible" if has_undo else ("irreversible" if has_rev else "unknown"),
                        has_undo_or_hold=has_undo,
                        has_canonical_diff_ask=has_diff,
                    )
                )
            if not has_rev:
                self.add_finding(
                    "WAIST-08",
                    fn.lineno,
                    symbol,
                    (
                        f"Mutating handler '{symbol}' lacks reversibility (rho) classification "
                        "and undo/compensation wrapper."
                    ),
                    column=fn.col_offset,
                    confidence="medium",
                )

        # --- WAIST-08: Untrusted / unstructured Ask prompt ---
        if APPROVAL_PROMPT_RE.search(fn.name):
            if not (CANONICAL_DIFF_TOKENS & used_ids):
                self.add_finding(
                    "WAIST-08",
                    fn.lineno,
                    symbol,
                    (
                        f"Approval prompt '{symbol}' does not construct a deterministic "
                        "canonical parameter diff (risks rendering untrusted agent prose)."
                    ),
                    column=fn.col_offset,
                    confidence="medium",
                )

    def _check_tool_catalog_bloat(self) -> None:
        if self.tool_count_in_file > 15:
            self.add_finding(
                "WAIST-05",
                1,
                self.rel_path,
                (
                    f"Flat tool-catalog bloat: {self.tool_count_in_file} tool definitions "
                    "registered in one module (>15 threshold; prefer code mode / editable skills)."
                ),
            )
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "tools" and isinstance(kw.value, (ast.List, ast.Tuple)) and len(kw.value.elts) > 15:
                        self.add_finding(
                            "WAIST-05",
                            kw.value.lineno,
                            "tools=[...]",
                            f"Agent registers {len(kw.value.elts)} flat tools upfront (>15 threshold).",
                            column=kw.value.col_offset,
                        )


# ---------------------------------------------------------------------------
# TypeScript / JavaScript Structured Pattern Analyzer
# ---------------------------------------------------------------------------

# Tokenize strings & comments in a single pass so `"https://..."` is NEVER mistaken for a `//` comment!
TS_STRING_OR_COMMENT_RE = re.compile(
    r"""
    (?P<comment>//[^\n]*|/\*[\s\S]*?\*/)
    |(?P<dstr>"(?:\\.|[^"\\\n])*")
    |(?P<sstr>'(?:\\.|[^'\\\n])*')
    |(?P<tstr>`(?:\\.|[^`\\])*`)
    """,
    re.VERBOSE,
)

TS_WAIST01_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?:(?:\bchild_process\s*\.)|(?<![.\w$]))(?:execSync|execFile|execFileSync|spawn|spawnSync|fork)\s*\("
            r"|\bchild_process\s*\.\s*exec\s*\("
        ),
        "Unmediated child_process execution",
    ),
    (re.compile(r"(?<![.\w$])(?:eval|new\s+Function)\s*\("), "Dynamic code execution (eval / new Function)"),
    (
        re.compile(
            r"(?<![.\w$])fetch\s*\("
            r"|\b(?:axios|got)\.(?:get|post|put|delete|patch|request)\s*\("
            r"|\bhttps?\.request\s*\("
        ),
        "Unmediated network egress",
    ),
)
TS_WAIST02_RE = re.compile(
    r"(?:process\.env|import\.meta\.env)(?:\.([A-Za-z_][A-Za-z0-9_]*)|\[['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\])"
    r"|Deno\.env\.get\(\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\)"
)
TS_ENV_DESTRUCTURE_RE = re.compile(r"\{([^}]+)\}\s*=\s*(?:process\.env|import\.meta\.env)\b")
TS_ENV_SPREAD_RE = re.compile(r"\.\.\.\s*process\.env\b")
TS_FAIL_OPEN_RE = re.compile(r"catch\s*(?:\([^)]*\))?\s*\{[^}]{0,120}return\s+true\b", re.DOTALL)
TS_TOOL_NAME_ONLY_RE = re.compile(r"\b(?:allowedToolNames|blockedToolNames|allowed_tool_names|blocked_tool_names)\b")


def _strip_ts_comments_preserving_strings(source: str) -> str:
    """Strip // and /* */ comments while keeping string literals intact and preserving line offsets."""
    def _repl(m: re.Match[str]) -> str:
        if m.group("comment") is not None:
            return "\n" * m.group("comment").count("\n")
        return m.group(0)

    return TS_STRING_OR_COMMENT_RE.sub(_repl, source)


def analyze_ts_js_file(rel_path: str, source: str, is_broker: bool) -> Tuple[List[Finding], int]:
    findings: List[Finding] = []
    lines = source.splitlines()
    cleaned = _strip_ts_comments_preserving_strings(source)
    ctx = _classify_file_context(rel_path, is_broker)
    effect_sites = 0

    def line_of(offset: int) -> int:
        return cleaned.count("\n", 0, offset) + 1

    def add_ts(rule_id: str, ln: int, msg: str) -> None:
        if 1 <= ln <= len(lines) and (f"waist-audit: ignore[{rule_id}]" in lines[ln - 1] or "waist-audit: ignore-all" in lines[ln - 1]):
            return
        meta = RULE_META[rule_id]
        findings.append(
            Finding(
                rule_id=rule_id,
                severity=meta["severity"],
                file=rel_path,
                line=ln,
                column=0,
                symbol="<ts/js>",
                context=ctx,
                message=msg,
                remediation=meta["remediation"],
                snippet=_get_snippet(lines, ln),
            )
        )

    if not is_broker:
        for pat, desc in TS_WAIST01_PATTERNS:
            for m in pat.finditer(cleaned):
                ln = line_of(m.start())
                effect_sites += 1
                add_ts("WAIST-01", ln, f"{desc} outside EffectBroker.")

        for m in TS_WAIST02_RE.finditer(cleaned):
            key = m.group(1) or m.group(2) or m.group(3)
            if _is_secret_env_key(key):
                ln = line_of(m.start())
                effect_sites += 1
                add_ts("WAIST-02", ln, f"Ambient secret read via env var {key!r} above the waist.")

        for m in TS_ENV_DESTRUCTURE_RE.finditer(cleaned):
            ln = line_of(m.start())
            for raw_item in m.group(1).split(","):
                key = raw_item.strip().split(":")[0].split("=")[0].strip()
                if key and _is_secret_env_key(key):
                    effect_sites += 1
                    add_ts("WAIST-02", ln, f"Destructured ambient secret read {key!r} from process.env above the waist.")

        for m in TS_ENV_SPREAD_RE.finditer(cleaned):
            ln = line_of(m.start())
            effect_sites += 1
            add_ts("WAIST-02", ln, "Bulk ambient env inheritance (...process.env) exposes host secrets above the waist.")

    if POLICY_PATH_RE.search(rel_path):
        for m in TS_FAIL_OPEN_RE.finditer(cleaned):
            ln = line_of(m.start())
            add_ts("WAIST-03", ln, "Fail-open catch block returns true in policy/authz module.")

    for m in TS_TOOL_NAME_ONLY_RE.finditer(cleaned):
        ln = line_of(m.start())
        add_ts("WAIST-06", ln, "Coarse tool-name-only allowlist/blocklist without semantic argument binding.")

    return findings, effect_sites


# ---------------------------------------------------------------------------
# Optional Semgrep Integration (Fail-Loud on Semgrep Errors!)
# ---------------------------------------------------------------------------

def run_semgrep_if_available(
    target: Path,
    rules_yaml: Path,
    broker_patterns: Sequence[str],
    include_tests: bool,
) -> Tuple[List[Finding], bool, List[str]]:
    semgrep_bin = shutil.which("semgrep")
    if not semgrep_bin or not rules_yaml.exists():
        return [], False, []

    cmd = [semgrep_bin, "--config", str(rules_yaml), "--json", "--quiet"]
    if not include_tests:
        cmd.extend(["--exclude", "tests", "--exclude", "test_*.py", "--exclude", "*_test.py"])
    for pat in broker_patterns:
        cmd.extend(["--exclude", pat])
    cmd.append(str(target))

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except Exception as exc:
        return [], False, [f"Semgrep execution failed: {exc}"]

    semgrep_errors: List[str] = []
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        semgrep_errors.append(f"Semgrep emitted invalid JSON (exit={proc.returncode}): {exc}; stderr={proc.stderr.strip()[:200]}")
        return [], False, semgrep_errors

    for err in data.get("errors", []):
        semgrep_errors.append(str(err.get("message") or err.get("short_msg") or err)[:240])
    if proc.returncode not in (0, 1) and not semgrep_errors:
        semgrep_errors.append(f"Semgrep exited with code {proc.returncode}: {proc.stderr.strip()[:200]}")

    out: List[Finding] = []
    for res in data.get("results", []):
        check_id = res.get("check_id", "")
        meta = res.get("extra", {}).get("metadata", {}) or {}
        rule_id = meta.get("rule_id")
        if not rule_id:
            m = re.search(r"waist[-_]?0?([1-8])", check_id, re.IGNORECASE)
            if not m:
                continue
            rule_id = f"WAIST-0{m.group(1)}"
        if rule_id not in RULE_META:
            continue
        raw_path = res.get("path", "")
        try:
            rel = str(Path(raw_path).resolve().relative_to(target.resolve())).replace("\\", "/")
        except Exception:
            rel = raw_path
        line = int(res.get("start", {}).get("line", 1))
        col = int(res.get("start", {}).get("col", 0))
        msg = res.get("extra", {}).get("message", f"Semgrep {check_id}")
        snippet = (res.get("extra", {}).get("lines", "") or "").strip()[:140]
        out.append(
            Finding(
                rule_id=rule_id,
                severity=RULE_META[rule_id]["severity"],
                file=rel,
                line=line,
                column=col,
                symbol=f"semgrep:{check_id.rsplit('.', 1)[-1]}",
                context=_classify_file_context(rel, _is_broker_path(rel, broker_patterns)),
                message=msg,
                remediation=RULE_META[rule_id]["remediation"],
                snippet=snippet,
            )
        )
    return out, len(semgrep_errors) == 0, semgrep_errors


# ---------------------------------------------------------------------------
# Repository Runner & Metrics Calculator
# ---------------------------------------------------------------------------

def _make_target_label(target: Path) -> str:
    if target.name in {"src", "lib", "app"} and target.parent.name:
        return f"{target.parent.name}/{target.name}"
    return target.name


def scan_repository(
    target: Path,
    broker_patterns: Sequence[str] = DEFAULT_BROKER_PATH_PATTERNS,
    include_tests: bool = False,
    include_examples: bool = False,
    use_semgrep: bool = False,
    rules_yaml: Optional[Path] = None,
    sdk_mode: bool = False,
) -> AuditReport:
    if not target.exists():
        raise FileNotFoundError(f"Scan target does not exist: {target}")

    target = target.resolve()
    files: List[Path] = []
    if target.is_file():
        files = [target]
        base_dir = target.parent
    else:
        base_dir = target
        for p in sorted(target.rglob("*")):
            if not p.is_file():
                continue
            if p.suffix.lower() not in {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}:
                continue
            rel = p.relative_to(base_dir)
            if _should_skip_file(rel, include_tests=include_tests, include_examples=include_examples):
                continue
            files.append(p)

    all_findings: List[Finding] = []
    broker_files: List[str] = []
    non_broker_files: List[str] = []
    substantive_non_broker_files: List[str] = []
    effect_bearing_non_broker_files: List[str] = []
    parse_errors: List[str] = []
    policy_units: List[PolicyUnitRecord] = []
    mutating_verbs: List[MutatingVerbRecord] = []
    py_count = 0
    ts_count = 0

    for fp in files:
        rel_str = str(fp.relative_to(base_dir)).replace("\\", "/")
        is_broker = _is_broker_path(rel_str, broker_patterns)
        if is_broker:
            broker_files.append(rel_str)
        else:
            non_broker_files.append(rel_str)

        try:
            src = fp.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            parse_errors.append(f"{rel_str}: read error: {exc}")
            continue

        if fp.suffix.lower() == ".py":
            py_count += 1
            try:
                tree = ast.parse(src, filename=rel_str)
            except SyntaxError as exc:
                parse_errors.append(f"{rel_str}:{exc.lineno}: SyntaxError: {exc.msg}")
                continue
            analyzer = PythonWaistAnalyzer(rel_str, src, tree, is_broker=is_broker, sdk_mode=sdk_mode)
            analyzer.analyze()
            all_findings.extend(analyzer.findings)
            policy_units.extend(analyzer.policy_units)
            mutating_verbs.extend(analyzer.mutating_verbs)
            has_defs = any(
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                for n in tree.body
            )
            if not is_broker and (fp.name != "__init__.py" or has_defs or analyzer.findings):
                substantive_non_broker_files.append(rel_str)
                if analyzer.has_any_effects:
                    effect_bearing_non_broker_files.append(rel_str)
        else:
            ts_count += 1
            ts_findings, eff_sites = analyze_ts_js_file(rel_str, src, is_broker=is_broker)
            all_findings.extend(ts_findings)
            if not is_broker:
                substantive_non_broker_files.append(rel_str)
                if eff_sites > 0:
                    effect_bearing_non_broker_files.append(rel_str)

    semgrep_merged = False
    semgrep_errors: List[str] = []
    if use_semgrep:
        cfg = rules_yaml or (Path(__file__).resolve().parent / "rules.yaml")
        sg_findings, semgrep_merged, semgrep_errors = run_semgrep_if_available(
            target, cfg, broker_patterns=broker_patterns, include_tests=include_tests
        )
        seen_line_rule = {(f.rule_id, f.file, f.line) for f in all_findings}
        for sf in sg_findings:
            if (sf.rule_id, sf.file, sf.line) not in seen_line_rule:
                all_findings.append(sf)
                seen_line_rule.add((sf.rule_id, sf.file, sf.line))

    # Sort by severity (CRITICAL -> HIGH -> MEDIUM -> INFO), then rule_id, file, line
    all_findings.sort(
        key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.rule_id, f.file, f.line, f.symbol)
    )

    # --- Compute Waist Health Metrics (Honest Denominators + Unknown/N/A States) ---
    rule_counts: Dict[str, int] = {f"WAIST-0{i}": 0 for i in range(1, 9)}
    sev_counts: Dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "INFO": 0}
    ctx_counts: Dict[str, int] = {}
    for f in all_findings:
        rule_counts[f.rule_id] = rule_counts.get(f.rule_id, 0) + 1
        sev_counts[f.severity] = sev_counts.get(f.severity, 0) + 1
        ctx_counts[f.context] = ctx_counts.get(f.context, 0) + 1

    # 1. EHS: distinct unmediated side-effect & ambient-credential sites outside broker
    ehs = rule_counts["WAIST-01"] + rule_counts["WAIST-02"]

    # 2. PESR: share of substantive non-broker modules isolated from WAIST-01/02/04
    #    (plus explicit effect-bearing module count so file-splitting cannot hide leaks)
    substantive_set = set(substantive_non_broker_files)
    dirty_non_broker = {
        f.file
        for f in all_findings
        if f.rule_id in {"WAIST-01", "WAIST-02", "WAIST-04"} and f.file in substantive_set
    }
    total_non_broker = len(substantive_non_broker_files)
    clean_non_broker = total_non_broker - len(dirty_non_broker)
    pesr: Optional[float] = round(clean_non_broker / total_non_broker, 4) if total_non_broker > 0 else None

    # 3. WDTS: share of detected Python policy/authz units that are decidable, semantic, & provenance-aware
    total_policy = len(policy_units)
    clean_policy = sum(1 for p in policy_units if p.is_clean)
    ts_only = py_count == 0 and ts_count > 0
    if ts_only or total_policy == 0:
        wdts_pct: Optional[float] = None
        wdts_note = "not computed for TS/JS-only targets" if ts_only else "no policy/authz units detected (unknown)"
    else:
        wdts_pct = round(100.0 * clean_policy / total_policy, 1)
        wdts_note = f"{clean_policy}/{total_policy} clean decidable policy units"

    # 4. RIC: share of mutating effect verbs equipped with explicit undo/compensation/staging hold
    total_mut = len(mutating_verbs)
    undo_mut = sum(1 for m in mutating_verbs if m.has_undo_or_hold)
    classified_mut = sum(1 for m in mutating_verbs if m.reversibility_state != "unknown")
    unknown_mut = sum(1 for m in mutating_verbs if m.reversibility_state == "unknown")
    irrev_total = sum(1 for m in mutating_verbs if m.reversibility_state == "irreversible")
    irrev_with_diff = sum(
        1 for m in mutating_verbs if m.reversibility_state == "irreversible" and m.has_canonical_diff_ask
    )
    if ts_only or total_mut == 0:
        ric_pct: Optional[float] = None
        rev_classified_pct: Optional[float] = None
        ric_note = "not computed for TS/JS-only targets" if ts_only else "no mutating verbs inventoried (unknown)"
    else:
        ric_pct = round(100.0 * undo_mut / total_mut, 1)
        rev_classified_pct = round(100.0 * classified_mut / total_mut, 1)
        ric_note = (
            f"{undo_mut}/{total_mut} undo/hold; {classified_mut}/{total_mut} rho-classified "
            f"({unknown_mut} unknown); {irrev_with_diff}/{irrev_total} irreversible with canonical-diff Ask"
        )

    metrics = {
        "EHS": {
            "value": ehs,
            "target": 0,
            "waist_01": rule_counts["WAIST-01"],
            "waist_02": rule_counts["WAIST-02"],
            "description": "Distinct unmediated side-effect & ambient-credential findings outside broker",
        },
        "PESR": {
            "value": pesr,
            "target": 1.0,
            "clean_non_broker_modules": clean_non_broker,
            "total_non_broker_modules": total_non_broker,
            "effect_bearing_non_broker_modules": len(effect_bearing_non_broker_files),
            "description": "Share of substantive non-broker modules clean of raw I/O, ambient secrets, and opaque tool mixing",
        },
        "WDTS": {
            "value_pct": wdts_pct,
            "target_pct": 100.0,
            "clean_policy_units": clean_policy,
            "total_policy_units": total_policy,
            "note": wdts_note,
            "description": "Share of policy/authz units that are decidable, semantic, fail-closed, and provenance-aware",
        },
        "RIC": {
            "value_pct": ric_pct,
            "undo_or_hold_verbs": undo_mut,
            "total_mutating_verbs": total_mut,
            "classified_reversibility_pct": rev_classified_pct,
            "unknown_reversibility_verbs": unknown_mut,
            "irreversible_with_canonical_diff": irrev_with_diff,
            "irreversible_total": irrev_total,
            "note": ric_note,
            "description": "Share of mutating effect verbs equipped with undo/compensation/staging hold (rho -> 0)",
        },
    }

    return AuditReport(
        schema_version=JSON_SCHEMA_VERSION,
        tool_version=TOOL_VERSION,
        target=str(target),
        target_label=_make_target_label(target),
        sdk_mode=sdk_mode,
        files_scanned=len(files),
        python_files=py_count,
        ts_js_files=ts_count,
        broker_files=broker_files,
        non_broker_files=non_broker_files,
        parse_errors=parse_errors,
        semgrep_errors=semgrep_errors,
        findings=all_findings,
        metrics=metrics,
        rule_counts=rule_counts,
        severity_counts=sev_counts,
        context_counts=ctx_counts,
        policy_units=[
            {
                **asdict(p),
                "is_clean": p.is_clean,
            }
            for p in policy_units
        ],
        mutating_verbs=[asdict(m) for m in mutating_verbs],
        semgrep_merged=semgrep_merged,
    )


# ---------------------------------------------------------------------------
# Report Rendering (Markdown & JSON)
# ---------------------------------------------------------------------------

def render_markdown(report: AuditReport, max_findings: int = 80) -> str:
    m = report.metrics
    pesr_disp = f"**{m['PESR']['value']:.2f}**" if m["PESR"]["value"] is not None else "**N/A**"
    wdts_disp = f"**{m['WDTS']['value_pct']:.1f}%**" if m["WDTS"]["value_pct"] is not None else "**N/A**"
    ric_disp = f"**{m['RIC']['value_pct']:.1f}%**" if m["RIC"]["value_pct"] is not None else "**N/A**"
    broker_desc = (
        f"{len(report.broker_files)} (" + ", ".join(f"`{b}`" for b in report.broker_files) + ")"
        if report.broker_files
        else "0 (none detected — pass `--broker-paths` if your broker lives elsewhere)"
    )
    audit_kind = "SDK Surface Audit (`--sdk-mode`)" if report.sdk_mode else "Codebase Waist-Audit"

    lines: List[str] = [
        f"# {audit_kind}: `{report.target_label}`",
        "",
        f"- **Target:** `{report.target}`",
        f"- **Analyzer:** `waist_audit.py` v{report.tool_version} (`{report.schema_version}`)",
        f"- **Files Scanned:** {report.files_scanned} ({report.python_files} Python, {report.ts_js_files} TS/JS)",
        f"- **Designated Broker Modules:** {broker_desc}",
        f"- **Total Findings:** {len(report.findings)} "
        f"(CRITICAL: {report.severity_counts['CRITICAL']}, "
        f"HIGH: {report.severity_counts['HIGH']}, "
        f"MEDIUM: {report.severity_counts['MEDIUM']}, "
        f"INFO: {report.severity_counts['INFO']})",
        f"- **Semgrep Merged:** {'yes' if report.semgrep_merged else 'no (standalone AST/pattern engine)'}",
        "",
        "## 1. Waist Health Scorecard",
        "",
        "| Metric | Value | Target | Breakdown |",
        "|---|---:|---:|---|",
        f"| **EHS** (Escape-Hatch Surface) | **{m['EHS']['value']}** | `0` | WAIST-01: {m['EHS']['waist_01']}, WAIST-02: {m['EHS']['waist_02']} |",
        f"| **PESR** (Pure-vs-Effect Separation) | {pesr_disp} | `1.00` | {m['PESR']['clean_non_broker_modules']}/{m['PESR']['total_non_broker_modules']} clean non-broker modules ({m['PESR']['effect_bearing_non_broker_modules']} with direct effects) |",
        f"| **WDTS** (Waist Decidability & Totality) | {wdts_disp} | `100.0%` | {m['WDTS']['note']} |",
        f"| **RIC** (Reversible Interior Coverage) | {ric_disp} | maximize | {m['RIC']['note']} |",
        "",
        "## 2. Findings Summary by Rule",
        "",
        "| Rule | Severity | Title | Count | Remediation |",
        "|---|---|---|---:|---|",
    ]
    for rid in sorted(RULE_META.keys()):
        meta = RULE_META[rid]
        lines.append(
            f"| `{rid}` | {meta['severity']} | {meta['name']} | {report.rule_counts.get(rid, 0)} | {meta['remediation']} |"
        )

    lines.extend(["", "## 3. Detailed Findings (`file:line`, sorted by severity)", ""])
    if not report.findings:
        lines.append("No Waist-Audit structural signals detected.")
    else:
        shown = report.findings[:max_findings]
        lines.append("| Rule | Severity | Context | Location | Symbol | Finding | Snippet |")
        lines.append("|---|---|---|---|---|---|---|")
        for f in shown:
            msg = f.message.replace("|", "\\|")
            clean_snip = f.snippet.replace("|", "\\|").replace("`", "")[:64] if f.snippet else ""
            snip = f"`{clean_snip}`" if clean_snip else ""
            lines.append(
                f"| `{f.rule_id}` | {f.severity} | `{f.context}` | `{f.file}:{f.line}` | `{f.symbol}` | {msg} | {snip} |"
            )
        if len(report.findings) > max_findings:
            lines.append("")
            lines.append(
                f"*Showing top {max_findings} of {len(report.findings)} findings (sorted by severity). "
                "Use `--max-findings` or `--format json` for the complete list.*"
            )

    if report.parse_errors or report.semgrep_errors:
        lines.extend(["", "## 4. Analysis Errors / Warnings", ""])
        for err in report.parse_errors:
            lines.append(f"- **ParseError:** `{err}`")
        for err in report.semgrep_errors:
            lines.append(f"- **SemgrepError:** `{err}`")

    return "\n".join(lines) + "\n"


def render_json(report: AuditReport) -> str:
    payload = {
        "schema_version": report.schema_version,
        "tool_version": report.tool_version,
        "target": report.target,
        "target_label": report.target_label,
        "sdk_mode": report.sdk_mode,
        "files_scanned": report.files_scanned,
        "python_files": report.python_files,
        "ts_js_files": report.ts_js_files,
        "broker_files": report.broker_files,
        "non_broker_files": report.non_broker_files,
        "parse_errors": report.parse_errors,
        "semgrep_errors": report.semgrep_errors,
        "semgrep_merged": report.semgrep_merged,
        "metrics": report.metrics,
        "rule_counts": report.rule_counts,
        "severity_counts": report.severity_counts,
        "context_counts": report.context_counts,
        "policy_units": report.policy_units,
        "mutating_verbs": report.mutating_verbs,
        "findings": [asdict(f) for f in report.findings],
    }
    return json.dumps(payload, indent=2) + "\n"


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Static Waist-Audit analyzer (WAIST-01..WAIST-08 + EHS/PESR/WDTS/RIC)."
    )
    parser.add_argument("target", help="Repository directory or file to scan.")
    parser.add_argument(
        "--format",
        choices=("markdown", "json", "both"),
        default="markdown",
        help="Output format printed to stdout (default: markdown).",
    )
    parser.add_argument("--out-md", type=Path, help="Optional path to write Markdown report.")
    parser.add_argument("--out-json", type=Path, help="Optional path to write JSON report.")
    parser.add_argument(
        "--broker-paths",
        default=",".join(DEFAULT_BROKER_PATH_PATTERNS),
        help="Comma-separated path segments or globs treated as the sealed EffectBroker boundary.",
    )
    parser.add_argument("--include-tests", action="store_true", help="Include test files/directories.")
    parser.add_argument("--include-examples", action="store_true", help="Include example directories.")
    parser.add_argument(
        "--sdk-mode",
        action="store_true",
        help="Label report as SDK surface audit and classify callable extension hooks as INFO.",
    )
    parser.add_argument("--semgrep", action="store_true", help="Merge Semgrep rules.yaml findings if installed.")
    parser.add_argument("--rules-yaml", type=Path, help="Path to custom Semgrep rules.yaml.")
    parser.add_argument("--max-findings", type=int, default=80, help="Max findings rows in Markdown output.")
    parser.add_argument(
        "--fail-on",
        choices=("critical", "high", "medium", "none"),
        default="none",
        help="Exit with code 1 if any finding at or above this severity is detected.",
    )
    parser.add_argument(
        "--fail-on-critical",
        action="store_true",
        help="Alias for `--fail-on critical`.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 on any parse error or Semgrep error.",
    )
    args = parser.parse_args(argv)

    target_path = Path(args.target)
    if not target_path.exists():
        sys.stderr.write(f"waist-audit error: target path does not exist: {target_path}\n")
        return 2

    broker_pats = [p.strip() for p in args.broker_paths.split(",") if p.strip()]
    report = scan_repository(
        target_path,
        broker_patterns=broker_pats,
        include_tests=args.include_tests,
        include_examples=args.include_examples,
        use_semgrep=args.semgrep,
        rules_yaml=args.rules_yaml,
        sdk_mode=args.sdk_mode,
    )

    if report.files_scanned == 0:
        sys.stderr.write(f"waist-audit error: zero scannable Python/TS/JS files found under: {target_path}\n")
        return 2

    md = render_markdown(report, max_findings=args.max_findings)
    js = render_json(report)

    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md, encoding="utf-8")
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(js, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(md)
    elif args.format == "json":
        sys.stdout.write(js)
    else:
        sys.stdout.write(md)
        sys.stdout.write("\n---\n\n```json\n")
        sys.stdout.write(js)
        sys.stdout.write("```\n")

    if (args.strict or args.semgrep) and (report.parse_errors or report.semgrep_errors):
        sys.stderr.write(
            f"waist-audit error: {len(report.parse_errors)} parse error(s), "
            f"{len(report.semgrep_errors)} Semgrep error(s).\n"
        )
        return 2

    fail_level = "critical" if args.fail_on_critical else args.fail_on
    if fail_level != "none":
        threshold = SEVERITY_ORDER[fail_level.upper()]
        if any(SEVERITY_ORDER.get(f.severity, 9) <= threshold for f in report.findings):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
