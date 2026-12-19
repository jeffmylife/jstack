#!/usr/bin/env node
/**
 * ui-craft.mjs — Unified CLI for UI Craft Metrics v4.1
 *
 * Subcommands:
 *   audit <url-or-file>                  Measure 1440x900 screen, localize exact CSS culprits & run A->B->C->D engine
 *   compare <before> <after>             Diff before/after (JSON or live URL) with auto object-closure Rollback Veto
 *   decide                               Score a JSON metrics payload from stdin (zero browser needed)
 *   physics [args...]                    Run the full P0 Broken Physics compiler (probe-ui.mjs)
 *   diff [args...]                       Run P0/P1 probe diffs (diff-metrics.mjs)
 *   self-test [--live]                   Verify calibration, prescriptions, auto-culprits, and rollback vetoes
 */

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import {
  CUTS,
  MEDIANS,
  REFERENCE_SCREENS,
  evaluateDiff,
  evaluateScreen,
  scoreInflation3,
} from "./playbook-engine.mjs";
import { measureUrl, normalizeTargetUrl } from "./sensor-core.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const USE_COLOR = process.stdout.isTTY && !process.env.NO_COLOR;
const c = {
  b: (s) => (USE_COLOR ? `\x1b[1m${s}\x1b[0m` : s),
  dim: (s) => (USE_COLOR ? `\x1b[2m${s}\x1b[0m` : s),
  red: (s) => (USE_COLOR ? `\x1b[31m${s}\x1b[0m` : s),
  green: (s) => (USE_COLOR ? `\x1b[32m${s}\x1b[0m` : s),
  yellow: (s) => (USE_COLOR ? `\x1b[33m${s}\x1b[0m` : s),
  cyan: (s) => (USE_COLOR ? `\x1b[36m${s}\x1b[0m` : s),
};

function badge(action) {
  if (action === "STOP / ROLLBACK") return c.red(`[${action}]`);
  if (action === "STOP" || action === "POLISH" || action === "KEEP" || action === "PASS") return c.green(`[${action}]`);
  return c.yellow(`[${action}]`);
}

function parseFlags(argv) {
  const pos = [];
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith("--")) {
      const k = a.slice(2);
      const next = argv[i + 1];
      if (!next || next.startsWith("--")) flags[k] = true;
      else { flags[k] = next; i++; }
    } else {
      pos.push(a);
    }
  }
  return { pos, flags };
}

function parseJsonFlag(val, name) {
  if (!val || val === true) return {};
  try { return JSON.parse(val); }
  catch (e) { throw new Error(`Invalid JSON for --${name}: ${e.message}`); }
}

function printHelp() {
  console.log(`${c.b("ui-craft")} — UI Craft Metrics v4.1 (Calibrated A → B → C → D Improvement Engine)

${c.b("Usage:")}
  node scripts/ui-craft.mjs ${c.cyan("audit")} <url-or-file> [options]
  node scripts/ui-craft.mjs ${c.cyan("compare")} <before-url-or-json> <after-url-or-json> [options]
  node scripts/ui-craft.mjs ${c.cyan("decide")} [--json] < metrics.json
  node scripts/ui-craft.mjs ${c.cyan("physics")} [--url ... --out ...]
  node scripts/ui-craft.mjs ${c.cyan("diff")} <before-metrics.json> <after-metrics.json> [flags]  ${c.dim("(use matching --name across physics runs)")}
  node scripts/ui-craft.mjs ${c.cyan("self-test")} [--live]

${c.b("Audit / Compare Options:")}
  --out <dir>              Write report.json, capture.png, and annotated.png to <dir>
  --objects <css>          Override auto-detected sibling groups for local object-closure check
  --storage-state <file>   Playwright storageState JSON for authenticated apps
  --graph                  Run safe read-only in-context depth-2 disclosure probe
  --notes <json>           Optional task notes: '{"setupBeforeWork":true}'
  --audit <json>           Safety check booleans/maps: '{"capabilities":true,"protectedDepth":{"Approve":1}}'
  --strip <css>            Hide test-harness selectors before capture (comma-separated)
  --wait <ms>              Post-load settle delay in ms (default: 450)
  --json                   Emit machine-readable JSON only

${c.b("Exit Codes:")}
  0  Success (PASS / KEEP / POLISH / STOP)
  2  Hard Rollback Veto fired (STOP / ROLLBACK)
  1  Usage or runtime error`);
}

function printAuditReport(report) {
  const e = report.decision;
  const m = e.metrics;
  console.log(`\n${c.b("UI Craft Audit")}  ${badge(e.first)}  ${c.dim(report.title || report.url || e.id)}`);
  console.log(c.dim("─".repeat(76)));
  console.log(`  ${c.b("Cage:")}  ${String(m.pxCageEnergy).padEnd(6)} ${c.dim(`(M med ${MEDIANS.M.pxCageEnergy}, Q3 ${CUTS.cage}, P90 ${CUTS.cageTail})`)}`);
  console.log(`  ${c.b("Bold:")}  ${String(m.boldShare + "%").padEnd(6)} ${c.dim(`(M med ${MEDIANS.M.boldShare}%, Q3 ${CUTS.bold}%, review <${CUTS.boldReview}%)`)}`);
  console.log(
    `  ${c.b("Loud:")}  ${String(m.loudControlShare + "%").padEnd(6)} ${c.dim(`(M med ${MEDIANS.M.loudControlShare}%, Q3 ${CUTS.loud}%)`)}` +
      (report.extra?.solidPrimaryCount != null ? `   ${c.b("Solid CTAs:")} ${report.extra.solidPrimaryCount}` : "")
  );
  console.log(`  ${c.b("Rules:")} ${String(m.pxRuleLen + "px").padEnd(8)} ${c.dim(`(M med ${MEDIANS.M.pxRuleLen}, Q3 ${CUTS.rule}, P90 ${CUTS.ruleTail})`)}`);
  console.log(
    `  ${c.b("Infl3:")} ${String(m.inflation3).padEnd(6)} ${c.dim(`(M med ${MEDIANS.M.inflation3}, P90 ${CUTS.inflationTail})`)}` +
      (report.extra ? `   ${c.b("SalGini:")} ${report.extra.salienceGini}` : "")
  );

  if (report.contrast) {
    const k = report.contrast;
    const badgeTxt = k.badgeCount ? ` · badges=${k.badgeCount} (ΔL ${k.badgeMedianDeltaL}, C ${k.badgeMedianChroma})` : "";
    console.log(
      `  ${c.b("Punch:")} sigLc=${k.signalLc ?? "n/a"} (p25 ${k.signalLcP25 ?? "n/a"}) · topΔL=${k.topAnchorDeltaL}${badgeTxt} · sat=${k.satSharePct}%`
    );
  }
  if (report.graph) {
    console.log(`  ${c.b("Graph:")} n1=${report.graph.n1} in2=${report.graph.n2In} d3=${report.graph.n3} ratio=${e.graph?.ratio ?? "n/a"}`);
  }

  // Culprits section (only render if at least one actionable culprit line applies!)
  const cul = report.culprits;
  const culpritLines = [];
  if (cul?.wrappers?.length) {
    for (const w of cul.wrappers.slice(0, 3)) {
      culpritLines.push(
        `    ${c.yellow("Wrapper:")} ${w.selector} encloses ${w.childCount} boxed ${w.childSelector} (${w.childCoveragePct}% area, ${w.perimeterPx}px perimeter)`
      );
    }
  }
  if (cul?.borders?.length && (m.pxCageEnergy > CUTS.cage || m.pxRuleLen > CUTS.rule)) {
    const list = cul.borders.slice(0, 4).map((b) => `${b.selector}(${b.nodes}×, ${b.borderPx}px)`).join(", ");
    culpritLines.push(`    ${c.yellow("Top borders:")} ${list}`);
  }
  if (cul?.primaries?.length >= 3) {
    const list = cul.primaries.slice(0, 5).map((p) => `${p.selector}("${p.text}")`).join(", ");
    culpritLines.push(`    ${c.yellow("Solid CTAs:")} ${cul.primaries.length} detected → ${list}`);
  }
  if (cul?.bold?.length && m.boldShare > CUTS.bold) {
    const list = cul.bold.slice(0, 4).map((b) => `${b.selector}(${b.nodes}×, ${b.shareOfBoldPct}%)`).join(", ");
    culpritLines.push(`    ${c.yellow("Top bold:")}   ${list}`);
  }
  if (culpritLines.length) {
    console.log(c.dim("─".repeat(76)));
    console.log(`  ${c.b("Localized Culprits (where to inspect):")}`);
    for (const line of culpritLines) console.log(line);
  }

  if (report.objectClosure?.count) {
    const oc = report.objectClosure;
    const status = oc.allClosed ? c.green("ALL CLOSED") : c.red("BROKEN CONTOUR");
    console.log(
      `  ${c.b("Objects:")} ${oc.count} tracked (${oc.source}) · ${status} · min side support ${(oc.minSideSupport * 100).toFixed(0)}%`
    );
    for (const o of oc.objects.slice(0, 6)) {
      const icon = o.closed ? c.green("✓") : c.red("✗");
      console.log(`    ${icon} ${o.label.padEnd(28)} sides=${Math.round(o.sideSupport * 100)}%  top/bot=${Math.round(o.tbSupport * 100)}%`);
    }
    if (oc.objects.length > 6) console.log(c.dim(`    … +${oc.objects.length - 6} more objects`));
  }

  console.log(c.dim("─".repeat(76)));
  console.log(`  ${c.b("Prescription:")} ${e.prescription.step}`);
  if (e.queue.length) {
    for (const op of e.queue) console.log(`  ${c.yellow("• Trigger " + op + ":")} ${e.reasons[op]}`);
  }
  console.log(`  ${c.b("Smallest edit:")} ${e.prescription.smallestEdit}`);
  console.log(`  ${c.b("Stop when:")}     ${e.prescription.stopWhen}`);

  if (e.safety.failures.length) {
    console.log(`  ${c.red("VETO FAILURES:")}`);
    for (const f of e.safety.failures) console.log(`    ${c.red("✗")} ${f}`);
  }
  if (report.capturePath) console.log(c.dim(`\n  Saved capture:   ${report.capturePath}`));
  if (report.annotatedPath) console.log(c.dim(`  Saved annotated: ${report.annotatedPath}`));
  console.log("");
}

function printDiffReport(diff, afterReport) {
  const d = diff.deltas;
  const fmt = (v, unit = "", digits = 1) => {
    const n = Number(v);
    const s = (n > 0 ? "+" : "") + n.toFixed(digits) + unit;
    return n < 0 ? c.green(s) : n > 0 ? c.yellow(s) : c.dim("±0");
  };
  console.log(`\n${c.b("UI Craft Compare (Before → After)")}  ${badge(diff.verdict)}`);
  console.log(c.dim("─".repeat(76)));
  console.log(`  ${c.b("Operator:")} ${badge(diff.before.first)} → ${badge(diff.after.first)}`);
  console.log(`  ${c.b("Cage:")}     ${diff.before.metrics.pxCageEnergy} → ${diff.after.metrics.pxCageEnergy} (${fmt(d.pxCageEnergy)})`);
  console.log(`  ${c.b("Bold:")}     ${diff.before.metrics.boldShare}% → ${diff.after.metrics.boldShare}% (${fmt(d.boldShare, "%")})`);
  console.log(`  ${c.b("Rules:")}    ${diff.before.metrics.pxRuleLen} → ${diff.after.metrics.pxRuleLen} (${fmt(d.pxRuleLen, "px", 0)})`);
  console.log(`  ${c.b("Infl3:")}    ${diff.before.metrics.inflation3} → ${diff.after.metrics.inflation3} (${fmt(d.inflation3)})`);
  if (afterReport?.contrast) {
    const k = afterReport.contrast;
    const parts = [`sigLc=${k.signalLc ?? "n/a"}`, `topΔL=${k.topAnchorDeltaL}`];
    if (k.badgeCount) parts.push(`badges=${k.badgeCount}(ΔL ${k.badgeMedianDeltaL}, C ${k.badgeMedianChroma})`);
    console.log(`  ${c.b("Punch:")}    ${parts.join(" · ")}`);
  }
  if (afterReport?.objectClosure?.count) {
    const oc = afterReport.objectClosure;
    console.log(
      `  ${c.b("Objects:")}  ${oc.count} checked (${oc.source}) · min side support ${(oc.minSideSupport * 100).toFixed(0)}% · ${oc.allClosed ? c.green("INTACT") : c.red("BROKEN")}`
    );
  }
  if (diff.after.safety.failures.length) {
    console.log(c.dim("─".repeat(76)));
    console.log(`  ${c.red("HARD ROLLBACK VETO:")}`);
    for (const f of diff.after.safety.failures) console.log(`    ${c.red("✗")} ${f}`);
  } else {
    console.log(c.dim("─".repeat(76)));
    console.log(`  ${c.b("Next:")} ${diff.after.prescription.step} — ${diff.after.prescription.smallestEdit}`);
    if (diff.after.safety.pending.length) {
      console.log(`  ${c.dim("Manual checks still pending: " + diff.after.safety.pending.join(", "))}`);
    }
  }
  if (afterReport?.capturePath) console.log(c.dim(`\n  Saved capture:   ${afterReport.capturePath}`));
  if (afterReport?.annotatedPath) console.log(c.dim(`  Saved annotated: ${afterReport.annotatedPath}`));
  console.log("");
}

async function cmdAudit(argv) {
  const { pos, flags } = parseFlags(argv);
  const target = pos[0];
  if (!target) {
    console.error("Missing <url-or-file>. Run with --help for usage.");
    process.exit(1);
  }
  const outDir = flags.out ? resolve(flags.out) : null;
  const notes = parseJsonFlag(flags.notes, "notes");
  const audit = parseJsonFlag(flags.audit, "audit");
  const stripSelectors = flags.strip ? String(flags.strip).split(",").map((s) => s.trim()).filter(Boolean) : [];

  const measured = await measureUrl(target, {
    outDir,
    objectSelector: flags.objects && flags.objects !== true ? flags.objects : null,
    withGraph: Boolean(flags.graph),
    waitMs: flags.wait ? Number(flags.wait) : 450,
    stripSelectors,
    storageState: flags["storage-state"] && flags["storage-state"] !== true ? flags["storage-state"] : null,
  });

  if (measured.objectClosure?.count && measured.objectClosure.allClosed && audit.objectClosure === undefined) {
    audit.objectClosure = true;
  }

  const decision = evaluateScreen(measured.metrics, {
    id: flags.name || measured.title || target,
    graph: measured.graph,
    notes,
    audit,
    culprits: measured.culprits,
  });

  const report = { ...measured, notes, decision };
  if (outDir) {
    mkdirSync(outDir, { recursive: true });
    writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2) + "\n");
  }

  if (flags.json) console.log(JSON.stringify(report, null, 2));
  else printAuditReport(report);

  process.exit(decision.first === "STOP / ROLLBACK" ? 2 : 0);
}

async function cmdCompare(argv) {
  const { pos, flags } = parseFlags(argv);
  const [beforeArg, afterArg] = pos;
  if (!beforeArg || !afterArg) {
    console.error("Usage: ui-craft compare <before-url-or-json> <after-url-or-json>");
    process.exit(1);
  }

  const notes = parseJsonFlag(flags.notes, "notes");
  const audit = parseJsonFlag(flags.audit, "audit");
  const outDir = flags.out ? resolve(flags.out) : null;
  const stripSelectors = flags.strip ? String(flags.strip).split(",").map((s) => s.trim()).filter(Boolean) : [];
  const explicitObjects = flags.objects && flags.objects !== true ? flags.objects : null;
  const storageState = flags["storage-state"] && flags["storage-state"] !== true ? flags["storage-state"] : null;

  const loadOrMeasure = async (arg, sub, objectSelector) => {
    if (arg.endsWith(".json")) {
      const p = resolve(arg);
      if (!existsSync(p)) throw new Error(`Report file not found: ${p}`);
      return JSON.parse(readFileSync(p, "utf8"));
    }
    return measureUrl(arg, {
      outDir: outDir ? join(outDir, sub) : null,
      objectSelector,
      withGraph: Boolean(flags.graph),
      waitMs: flags.wait ? Number(flags.wait) : 450,
      stripSelectors,
      storageState,
    });
  };

  const beforeReport = await loadOrMeasure(beforeArg, "before", explicitObjects);

  // Zero-flag magic: if --objects wasn't supplied, reuse before's auto-detected sibling selector on after!
  let afterObjectSelector = explicitObjects;
  if (!afterObjectSelector && beforeReport.objectClosure?.source?.startsWith("auto:")) {
    afterObjectSelector = beforeReport.objectClosure.source.slice(5);
  }

  const afterReport = await loadOrMeasure(afterArg, "after", afterObjectSelector);

  const diff = evaluateDiff(beforeReport, afterReport, {
    notes: Object.keys(notes).length ? notes : undefined,
    audit,
  });

  const payload = {
    before: beforeReport.url || beforeArg,
    after: afterReport.url || afterArg,
    ...diff,
    objectClosure: afterReport.objectClosure || null,
  };
  if (outDir) {
    mkdirSync(join(outDir, "after"), { recursive: true });
    writeFileSync(join(outDir, "compare.json"), JSON.stringify(payload, null, 2) + "\n");
    writeFileSync(join(outDir, "after", "report.json"), JSON.stringify({ ...afterReport, notes, decision: diff.after }, null, 2) + "\n");
  }

  if (flags.json) console.log(JSON.stringify(payload, null, 2));
  else printDiffReport(diff, afterReport);

  process.exit(diff.verdict === "STOP / ROLLBACK" ? 2 : 0);
}

function cmdDecide(argv) {
  const { flags } = parseFlags(argv);
  const raw = readFileSync(0, "utf8").trim();
  if (!raw) {
    console.error("Pipe JSON with { boldShare, loudControlShare, pxRuleLen, pxCageEnergy } to stdin.");
    process.exit(1);
  }
  const input = JSON.parse(raw);
  const decision = evaluateScreen(input, {
    id: input.id || "stdin",
    graph: input.graph || null,
    notes: input.notes || {},
    audit: input.audit || {},
    culprits: input.culprits || null,
  });
  if (flags.json) console.log(JSON.stringify(decision, null, 2));
  else printAuditReport({ title: decision.id, decision });
  process.exit(decision.first === "STOP / ROLLBACK" ? 2 : 0);
}

function forwardScript(scriptName, args) {
  const normArgs = [...args];
  if (scriptName === "probe-ui.mjs") {
    for (let i = 0; i < normArgs.length - 1; i++) {
      if (normArgs[i] === "--url" && normArgs[i + 1] && !/^(https?|file):\/\//i.test(normArgs[i + 1])) {
        normArgs[i + 1] = normalizeTargetUrl(normArgs[i + 1]);
      }
    }
  }
  const res = spawnSync(process.execPath, [join(HERE, scriptName), ...normArgs], { stdio: "inherit" });
  process.exit(res.status ?? 1);
}

async function cmdSelfTest(argv) {
  const { flags } = parseFlags(argv);
  let passed = 0;
  const check = (name, fn) => {
    fn();
    passed++;
    console.log(`  ${c.green("✓")} ${name}`);
  };

  console.log(`\n${c.b("UI Craft Metrics v4.1 — Self-Test Suite")}`);
  console.log(c.dim("─".repeat(64)));

  check("Frozen 61-screen reference corpus intact (27 M / 26 C / 8 A)", () => {
    assert.equal(REFERENCE_SCREENS.length, 61);
    assert.equal(REFERENCE_SCREENS.filter((x) => x.group === "M").length, 27);
    assert.equal(REFERENCE_SCREENS.filter((x) => x.group === "C").length, 26);
    assert.equal(REFERENCE_SCREENS.filter((x) => x.group === "A").length, 8);
  });

  check("Masterwork false-alarm rate stays at 11.1% (3/27)", () => {
    const masters = REFERENCE_SCREENS.filter((x) => x.group === "M");
    const flagged = masters.filter((m) => evaluateScreen(m, { id: m.id }).queue.length > 0);
    assert.equal(flagged.length, 3, `Expected 3 flagged Masterworks, got ${flagged.map((x) => x.id).join(", ")}`);
  });

  check("AI emphasis inflation caught at Step 1 (6/8 AI builds hit E)", () => {
    const ai = REFERENCE_SCREENS.filter((x) => x.group === "A");
    const eHits = ai.filter((a) => evaluateScreen(a, { id: a.id }).first === "E");
    assert.equal(eHits.length, 6);
  });

  check("Auto-detected box-in-box wrappers & solid black CTAs trigger S and E with zero --notes", () => {
    const wrapped = evaluateScreen(
      { boldShare: 14.2, loudControlShare: 0, pxRuleLen: 22285, pxCageEnergy: 26.1 },
      { culprits: { wrappers: [{ selector: "section.card", childCount: 10, perimeterPx: 2600 }], primaries: [] } }
    );
    assert.equal(wrapped.first, "S");

    const blackSpam = evaluateScreen(
      { boldShare: 10.0, loudControlShare: 0, pxRuleLen: 9000, pxCageEnergy: 15.0 },
      { culprits: { wrappers: [], primaries: Array.from({ length: 5 }, (_, i) => ({ selector: `button.p${i}`, text: "Run", kind: "achromatic-solid" })) } }
    );
    assert.equal(blackSpam.first, "E");
  });

  check("Hard Rollback Veto catches lost local object contours, missing capabilities, & bold=0", () => {
    const floaty = evaluateScreen(
      { boldShare: 5.4, loudControlShare: 5.56, pxRuleLen: 11422, pxCageEnergy: 9.8 },
      { audit: { sideSupport: { "8": [0, 0, 0] } } }
    );
    assert.equal(floaty.first, "STOP / ROLLBACK");

    const missingCap = evaluateScreen(
      { boldShare: 8.0, loudControlShare: 1.0, pxRuleLen: 9000, pxCageEnergy: 15.0 },
      { audit: { removed: ["row-cancel"], protectedDepth: { "Failed filter": 2 } } }
    );
    assert.equal(missingCap.first, "STOP / ROLLBACK");
    assert.equal(missingCap.safety.failures.length, 2);

    const strippedBold = evaluateScreen(
      { boldShare: 0, loudControlShare: 0, pxRuleLen: 8000, pxCageEnergy: 14.0 },
      { audit: { beforeBoldShare: 10.6 } }
    );
    assert.equal(strippedBold.first, "STOP / ROLLBACK");
  });

  if (flags.live) {
    const work = join(tmpdir(), `ui-craft-selftest-${Date.now()}`);
    mkdirSync(work, { recursive: true });
    try {
      const makeHtml = (wrapBorder, stageStyle) => `<!doctype html><html><body style="margin:0;padding:40px;background:#f8fafc;font-family:-apple-system,sans-serif;">
        <h1 style="margin:0 0 24px;font-size:20px;font-weight:600;color:#0f172a;">Pipeline</h1>
        <div class="board" style="${wrapBorder}padding:20px;border-radius:8px;background:#fff;">
          <div class="grid" style="display:grid;grid-template-columns:repeat(3,280px);gap:24px;">
            <section class="stage" style="${stageStyle}"><h3>Stage 1</h3><p>Ingest leads and enrich contacts cleanly.</p></section>
            <section class="stage" style="${stageStyle}"><h3>Stage 2</h3><p>Score proposals and queue follow-ups.</p></section>
            <section class="stage" style="${stageStyle}"><h3>Stage 3</h3><p>Publish daily brief to revenue team.</p></section>
          </div>
        </div></body></html>`;

      const fOrig = join(work, "orig.html");
      const fFloaty = join(work, "floaty.html");
      const fFixed = join(work, "fixed.html");
      writeFileSync(fOrig, makeHtml("border:1px solid #cbd5e1;", "background:#fff;border:1px solid #cbd5e1;border-radius:6px;padding:16px;min-height:200px;"));
      writeFileSync(fFloaty, makeHtml("border:none;background:transparent;", "background:transparent;border:none;border-top:1px solid #cbd5e1;padding:16px 0;min-height:200px;"));
      writeFileSync(fFixed, makeHtml("border:none;background:transparent;", "background:#fff;border:1px solid #d5dbe3;border-radius:6px;padding:16px;min-height:200px;"));

      // ZERO --objects flag! Test that auto-wrapper + auto-sibling closure work completely automatically!
      const mOrig = await measureUrl(fOrig, { waitMs: 80, outDir: join(work, "out") });
      const autoSel = mOrig.objectClosure.source.replace(/^auto:/, "");
      const mFloaty = await measureUrl(fFloaty, { objectSelector: autoSel, waitMs: 80 });
      const mFixed = await measureUrl(fFixed, { objectSelector: autoSel, waitMs: 80 });

      check("Zero-flag auto-culprits detect outer .board wrapper + annotated.png generated", () => {
        assert.ok(mOrig.culprits.wrappers.some((w) => w.selector.includes("board")), "Expected .board box-in-box wrapper");
        assert.equal(mFixed.culprits.wrappers.length, 0);
        assert.ok(existsSync(join(work, "out", "annotated.png")));
      });

      check("Zero-flag auto sibling-object closure detects enclosed (100%) vs floaty (0%)", () => {
        assert.ok(mOrig.objectClosure.source.startsWith("auto:"), `Expected auto source, got ${mOrig.objectClosure.source}`);
        assert.equal(mOrig.objectClosure.count, 3);
        assert.equal(mOrig.objectClosure.allClosed, true);
        assert.equal(mFloaty.objectClosure.allClosed, false);
        assert.ok(mFloaty.objectClosure.minSideSupport < 0.1);
        assert.equal(mFixed.objectClosure.allClosed, true);
      });

      check("Zero-flag evaluateDiff vetoes A → Floaty (STOP / ROLLBACK) and passes A → Fixed (KEEP)", () => {
        assert.equal(evaluateDiff(mOrig, mFloaty).verdict, "STOP / ROLLBACK");
        assert.equal(evaluateDiff(mOrig, mFixed).verdict, "KEEP");
      });

      // Anti-bleaching live Playwright test: dark topbar + rich verb badges -> bleached pastel MUST veto, rich dark inks MUST pass!
      const makeBadgeHtml = (barBg, barFg, pillStyle) => `<!doctype html><html><body style="margin:0;background:#ffffff;font-family:-apple-system,sans-serif;">
        <header style="height:56px;background:${barBg};color:${barFg};display:flex;align-items:center;padding:0 24px;font-weight:600;">API Console</header>
        <main style="padding:24px;display:flex;flex-direction:column;gap:10px;max-width:900px;">
          <div style="border:1px solid #cbd5e1;border-radius:6px;padding:10px 14px;display:flex;gap:12px;align-items:center;"><span class="verb" style="${pillStyle}">POST</span><span>/v1/orders</span></div>
          <div style="border:1px solid #cbd5e1;border-radius:6px;padding:10px 14px;display:flex;gap:12px;align-items:center;"><span class="verb" style="${pillStyle}">PUT</span><span>/v1/orders/{id}</span></div>
          <div style="border:1px solid #cbd5e1;border-radius:6px;padding:10px 14px;display:flex;gap:12px;align-items:center;"><span class="verb" style="${pillStyle}">GET</span><span>/v1/orders/{id}</span></div>
          <div style="border:1px solid #cbd5e1;border-radius:6px;padding:10px 14px;display:flex;gap:12px;align-items:center;"><span class="verb" style="${pillStyle}">DELETE</span><span>/v1/orders/{id}</span></div>
        </main></body></html>`;

      const fRichBefore = join(work, "rich-before.html");
      const fBleached = join(work, "bleached.html");
      const fRichAfter = join(work, "rich-after.html");
      writeFileSync(fRichBefore, makeBadgeHtml("#1b1b1b", "#fff", "display:inline-block;padding:4px 12px;border-radius:4px;background:#49cc90;color:#fff;font-weight:700;"));
      writeFileSync(fBleached, makeBadgeHtml("#ffffff", "#111", "display:inline-block;padding:4px 12px;border-radius:4px;background:#dcfce7;color:#166534;font-weight:600;"));
      writeFileSync(fRichAfter, makeBadgeHtml("#18181b", "#fff", "display:inline-block;padding:4px 12px;border-radius:4px;background:#15803d;color:#fff;font-weight:600;"));

      const mRichBefore = await measureUrl(fRichBefore, { waitMs: 80 });
      const mBleached = await measureUrl(fBleached, { waitMs: 80 });
      const mRichAfter = await measureUrl(fRichAfter, { waitMs: 80 });

      check("Anti-bleaching veto catches whitened top anchor + bleached pastel badges (STOP / ROLLBACK) and passes rich inks (KEEP)", () => {
        const bad = evaluateDiff(mRichBefore, mBleached);
        assert.equal(bad.verdict, "STOP / ROLLBACK");
        assert.ok(bad.after.safety.failures.some((x) => /bleached top landmark anchor/i.test(x)));
        assert.ok(bad.after.safety.failures.some((x) => /bleached semantic badges/i.test(x)));
        const good = evaluateDiff(mRichBefore, mRichAfter);
        assert.equal(good.verdict, "KEEP");
      });
    } finally {
      rmSync(work, { recursive: true, force: true });
    }
  }

  console.log(c.dim("─".repeat(64)));
  console.log(`${c.green("PASS")} · ${passed} checks passed${flags.live ? " (including live zero-flag Playwright tests)" : " (pass --live for Playwright)"}\n`);
}

const [cmd, ...rest] = process.argv.slice(2);
if (!cmd || cmd === "--help" || cmd === "-h") {
  printHelp();
  process.exit(0);
}
if (cmd === "audit") await cmdAudit(rest);
else if (cmd === "compare") await cmdCompare(rest);
else if (cmd === "decide") cmdDecide(rest);
else if (cmd === "physics") forwardScript("probe-ui.mjs", rest);
else if (cmd === "diff") forwardScript("diff-metrics.mjs", rest);
else if (cmd === "self-test") await cmdSelfTest(rest);
else {
  console.error(`Unknown subcommand "${cmd}". Run with --help.`);
  process.exit(1);
}
