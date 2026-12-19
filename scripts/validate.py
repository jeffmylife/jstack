#!/usr/bin/env python3
"""
validate.py — Zero-dependency CI validator for JStack.

Checks:
1. Every skills/<name>/SKILL.md conforms to agentskills.io + JStack hygiene:
   - valid YAML frontmatter with name == directory name (lowercase alphanumeric + hyphens, <=64c)
   - non-empty declarative description (<=200c, zero imperative MUST/ALWAYS/NEVER/DO NOT)
   - LF line endings only
2. Plugin manifests (.claude-plugin/marketplace.json, .claude-plugin/plugin.json,
   .cursor-plugin/plugin.json, skills.sh.json) parse as valid JSON and cover every skill.
3. Bundled scripts/waist_audit.py executes cleanly with valid JSON output.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
IMP_RE = re.compile(r"\b(MUST|ALWAYS|NEVER|DO NOT)\b")


def main() -> int:
    errors: list[str] = []
    skill_names: list[str] = []

    for d in sorted(SKILLS_DIR.iterdir()):
        if not d.is_dir():
            continue
        sm = d / "SKILL.md"
        if not sm.exists():
            errors.append(f"{d.name}: missing SKILL.md")
            continue
        raw = sm.read_bytes()
        if b"\r" in raw:
            errors.append(f"{d.name}: contains CR (\\r) line endings")
        text = raw.decode("utf-8")
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            errors.append(f"{d.name}: missing YAML frontmatter")
            continue
        try:
            end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
        except StopIteration:
            errors.append(f"{d.name}: unterminated YAML frontmatter")
            continue
        fm = "\n".join(lines[1:end])
        m_name = re.search(r'^name:\s*"?([^"\n]+)"?\s*$', fm, re.M)
        m_desc = re.search(r'^description:\s*"?(.+?)"?\s*$', fm, re.M)
        name = m_name.group(1).strip() if m_name else ""
        desc = m_desc.group(1).strip() if m_desc else ""

        if name != d.name:
            errors.append(f"{d.name}: frontmatter name '{name}' != directory '{d.name}'")
        if not NAME_RE.match(name) or len(name) > 64:
            errors.append(f"{d.name}: invalid agentskills.io name '{name}'")
        if not desc or len(desc) > 200:
            errors.append(f"{d.name}: description length {len(desc)} outside 1..200")
        if IMP_RE.search(desc):
            errors.append(f"{d.name}: imperative directive in description: {desc}")
        skill_names.append(d.name)

    # Validate manifests
    for rel in [
        ".claude-plugin/marketplace.json",
        ".claude-plugin/plugin.json",
        ".cursor-plugin/plugin.json",
        "skills.sh.json",
    ]:
        p = ROOT / rel
        if not p.exists():
            errors.append(f"missing manifest: {rel}")
            continue
        try:
            data = json.loads(p.read_text())
        except json.JSONDecodeError as e:
            errors.append(f"{rel}: invalid JSON: {e}")
            continue

        if rel == ".claude-plugin/plugin.json":
            listed = sorted(s.removeprefix("./skills/") for s in data.get("skills", []))
            if listed != skill_names:
                errors.append(f"{rel}: skills mismatch listed={listed} actual={skill_names}")
        elif rel == "skills.sh.json":
            grouped = sorted(
                s for g in data.get("groupings", []) for s in g.get("skills", [])
            )
            if grouped != skill_names:
                errors.append(f"{rel}: grouped skills mismatch grouped={grouped} actual={skill_names}")

    # Smoke-test bundled waist_audit.py
    waist_py = SKILLS_DIR / "waist-audit" / "scripts" / "waist_audit.py"
    proc = subprocess.run(
        [sys.executable, str(waist_py), str(waist_py), "--format", "json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        errors.append(f"waist_audit.py failed rc={proc.returncode}: {proc.stderr[:200]}")
    else:
        try:
            parsed = json.loads(proc.stdout)
            if parsed.get("schema_version") != "waist-audit/v1":
                errors.append(f"waist_audit.py unexpected schema: {parsed.get('schema_version')}")
        except json.JSONDecodeError as e:
            errors.append(f"waist_audit.py invalid JSON output: {e}")

    # Smoke-test bundled ui-craft self-test (zero-browser deterministic check)
    ui_craft_mjs = SKILLS_DIR / "ui-craft" / "scripts" / "ui-craft.mjs"
    if ui_craft_mjs.exists():
        proc_ui = subprocess.run(
            ["node", str(ui_craft_mjs), "self-test"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc_ui.returncode != 0:
            errors.append(f"ui-craft.mjs self-test failed rc={proc_ui.returncode}: {proc_ui.stderr[:200]}")

    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"OK: {len(skill_names)} skills, 4 manifests, waist_audit.py, and ui-craft.mjs validated cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
