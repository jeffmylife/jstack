#!/usr/bin/env node
/**
 * ui-craft-metrics / diff-metrics.mjs (v3 — Sound CI & Regression Gate)
 *
 * Generates concise Markdown or JSON reports from probe-ui.mjs output:
 *   - Single file mode:   node diff-metrics.mjs baseline/metrics.json
 *   - Before/After diff:  node diff-metrics.mjs baseline/metrics.json after/metrics.json
 *   - Greenfield CI gate: node diff-metrics.mjs after/metrics.json --fail-on-invariant
 *   - Brownfield CI gate: node diff-metrics.mjs baseline/metrics.json after/metrics.json --fail-on-regression
 *
 * Soundness guarantees (v3):
 *   - Tri-state status: PASS | FAIL | INCONCLUSIVE
 *   - Empty screen arrays, errored/timed-out captures, or missing baseline screens
 *     ALWAYS resolve to INCONCLUSIVE and exit 1 under --fail-on-invariant / --fail-on-regression.
 *   - Zero directional Goodhart warnings (⚠) on density/structural context metrics.
 */

import { readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { parseArgs } from "node:util";

function printHelp() {
  console.log(`ui-craft-metrics diff-metrics.mjs (v3)

Usage:
  node diff-metrics.mjs <metrics.json>                        # Single-run audit report
  node diff-metrics.mjs <before.json> <after.json> [options]  # Before/After comparison

Options:
  --json                 Output structured JSON instead of Markdown
  --out <path>           Write report to a file in addition to stdout
  --fail-on-invariant    Exit 1 if any target screen has P0 Broken failures or INCONCLUSIVE (or 0 screens)
  --fail-on-p1           Exit 1 if any target screen has P0 Broken OR P1 Visual Complexity/Craft findings
  --fail-on-regression   Exit 1 if any target screen is INCONCLUSIVE, missing from baseline, or introduces new P0 defects
  --help                 Show this help
`);
}

function normalizeRecord(item, idx) {
  const screenName = item?.screenName || `screen-${idx + 1}`;
  const vw = item?.viewport?.width ?? item?.viewport?.vw ?? item?.dom?.viewport?.vw ?? null;
  const viewportLabel = item?.viewportLabel || (vw != null ? (vw <= 500 ? "mobile" : "desktop") : "unknown");

  // Explicit capture error or malformed record -> INCONCLUSIVE (NEVER silent PASS!)
  if (!item || item.error || item.status === "INCONCLUSIVE") {
    const reasons = item?.inconclusiveReasons || [item?.error || "Malformed or incomplete capture record"];
    return {
      screenName,
      viewportLabel,
      status: "INCONCLUSIVE",
      inconclusiveReasons: reasons,
      tickets: item?.tickets || reasons.map((r) => ({ kind: "capture-error", severity: "fail", selector: "page", detail: r })),
      advisories: item?.advisories || [],
      coverage: item?.coverage || {},
      structuralContext: item?.structuralContext || {},
      runtime: item?.runtime || {},
      invariants: { passed: false, status: "INCONCLUSIVE", failures: reasons },
    };
  }

  // Schema v3 native record
  if (Array.isArray(item.tickets) && item.status) {
    return {
      screenName,
      viewportLabel,
      status: item.status,
      inconclusiveReasons: item.inconclusiveReasons || [],
      tickets: item.tickets,
      p1Tickets: item.p1Tickets || item.advisories || [],
      advisories: item.advisories || [],
      coverage: item.coverage || {},
      structuralContext: item.structuralContext || {},
      runtime: item.runtime || {},
      invariants: item.invariants || {
        passed: item.status === "PASS",
        status: item.status,
        failures: item.tickets.map((t) => `[${t.kind}] ${t.selector}: ${t.detail}`),
      },
    };
  }

  // Schema v1/v2 backward compatibility (strict: requires real measured blocks!)
  if (item.dom && item.layoutCraft && item.ergonomics) {
    const failures = item.invariants?.failures || [];
    const apcaZeroSuspect = (item.dom.visibleWordCount ?? 0) > 10 && (item.ergonomics.apcaCheckedCount ?? 0) === 0;
    const status = apcaZeroSuspect ? "INCONCLUSIVE" : item.invariants?.passed ? "PASS" : "FAIL";
    const tickets = failures.map((f) => ({ kind: "legacy-invariant", severity: "fail", selector: "page", detail: f }));
    return {
      screenName,
      viewportLabel,
      status,
      inconclusiveReasons: apcaZeroSuspect ? ["0 APCA text nodes checked on non-empty page"] : [],
      tickets,
      advisories: [],
      coverage: {
        apcaCheckedCount: item.ergonomics.apcaCheckedCount ?? null,
        apcaMinAbsLc: item.ergonomics.apcaMinAbsLc ?? null,
        focusTested: 0,
        focusVisible: 0,
        capabilitiesTotal: 0,
        capabilitiesPassed: 0,
      },
      structuralContext: {
        viewportScreens: item.dom.viewportScreens,
        interactiveCount: item.dom.interactiveCount,
        borderedBoxCount: item.dom.borderedBoxCount,
        repeatedBadges: item.dom.repeatedBadges || [],
        jpegBytesPerKpx: item.vision?.jpegBytesPerKpx ?? null,
        domCompressionRatio: null,
        componentReusePct: null,
        styleTupleRatio: null,
      },
      runtime: {
        cls: item.ergonomics.cls ?? 0,
        horizontalOverflowPx: item.layoutCraft.horizontalOverflowPx ?? 0,
        tablistOverflowPx: item.layoutCraft.tablistOverflowPx ?? 0,
      },
      invariants: { passed: status === "PASS", status, failures },
    };
  }

  // Unknown incomplete object -> INCONCLUSIVE (never fake PASS!)
  return {
    screenName,
    viewportLabel,
    status: "INCONCLUSIVE",
    inconclusiveReasons: ["Record missing required measurement schema"],
    tickets: [{ kind: "schema-error", severity: "fail", selector: "page", detail: "Record missing required measurement schema" }],
    advisories: [],
    coverage: {},
    structuralContext: {},
    runtime: {},
    invariants: { passed: false, status: "INCONCLUSIVE", failures: ["Record missing required measurement schema"] },
  };
}

function normalizeDataset(raw) {
  const list = Array.isArray(raw) ? raw : Array.isArray(raw?.screens) ? raw.screens : [];
  return list.map((item, idx) => normalizeRecord(item, idx));
}

function keyOf(s) {
  return `${s.screenName}::${s.viewportLabel}`;
}

function ticketFingerprint(t) {
  return `${t.kind}::${t.selector || ""}`;
}

function fmtVal(v, suffix = "") {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v}${suffix}`;
}

function fmtNeutralDelta(before, after, suffix = "") {
  if (before == null || after == null) return `${fmtVal(before, suffix)} → ${fmtVal(after, suffix)}`;
  const diff = Number((after - before).toFixed(3));
  if (diff === 0) return `${after}${suffix} (=)`;
  const sign = diff > 0 ? "+" : "";
  return `${before}${suffix} → ${after}${suffix} (${sign}${diff}${suffix})`;
}

function evaluateRun(beforeList, afterList) {
  const target = afterList || beforeList;
  const missingFromAfter = [];
  const regressions = [];

  if (target.length === 0) {
    return {
      overallStatus: "INCONCLUSIVE",
      reasons: ["No screens recorded in target dataset (0 captures)"],
      missingFromAfter,
      regressions,
    };
  }

  if (afterList) {
    const afterMap = new Map(afterList.map((s) => [keyOf(s), s]));
    const beforeMap = new Map(beforeList.map((s) => [keyOf(s), s]));

    for (const b of beforeList) {
      if (!afterMap.has(keyOf(b))) {
        missingFromAfter.push({ screen: b.screenName, viewport: b.viewportLabel });
      }
    }

    for (const a of afterList) {
      const b = beforeMap.get(keyOf(a));
      if (!b) {
        if (a.status !== "PASS") {
          regressions.push({ screen: a.screenName, viewport: a.viewportLabel, reason: `New screen has status ${a.status} (${a.tickets.length} tickets)` });
        }
        continue;
      }
      const bSet = new Map();
      for (const t of b.tickets) {
        const k = ticketFingerprint(t);
        bSet.set(k, (bSet.get(k) || 0) + 1);
      }
      const aSet = new Map();
      for (const t of a.tickets) {
        const k = ticketFingerprint(t);
        aSet.set(k, (aSet.get(k) || 0) + 1);
      }
      const newTickets = [];
      for (const [k, cnt] of aSet.entries()) {
        if (cnt > (bSet.get(k) || 0)) newTickets.push(`${k} (+${cnt - (bSet.get(k) || 0)})`);
      }
      if (newTickets.length > 0) {
        regressions.push({ screen: a.screenName, viewport: a.viewportLabel, newTickets });
      }
    }
  }

  const anyInconclusive = target.some((s) => s.status === "INCONCLUSIVE") || missingFromAfter.length > 0;
  const anyFail = target.some((s) => s.status === "FAIL");
  const overallStatus = anyInconclusive ? "INCONCLUSIVE" : anyFail ? "FAIL" : "PASS";

  const reasons = [];
  if (missingFromAfter.length) {
    reasons.push(`Missing ${missingFromAfter.length} baseline screen(s): ${missingFromAfter.map((m) => `${m.screen}/${m.viewport}`).join(", ")}`);
  }
  for (const s of target) {
    if (s.status === "INCONCLUSIVE") reasons.push(`${s.screenName} (${s.viewportLabel}) INCONCLUSIVE: ${s.inconclusiveReasons.join("; ")}`);
  }

  return { overallStatus, reasons, missingFromAfter, regressions };
}

function renderSingleMarkdown(list, evalRes) {
  const lines = [
    `# UI Verification Compiler Report — **${evalRes.overallStatus}**`,
    "",
    `## 1. Visual-DOM Constraints & Coverage`,
    "",
    `| Screen | Viewport | Status | P0 Broken | P1 Complexity & Craft | APCA Min | Focus | Capabilities | Pattern Reuse |`,
    `| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |`,
  ];
  for (const s of list) {
    const c = s.coverage || {};
    const st = s.structuralContext || {};
    const p1 = s.p1Tickets || s.advisories || [];
    const apcaStr = c.apcaCheckedCount ? `${fmtVal(c.apcaMinAbsLc)} (${c.apcaCheckedCount})` : "0";
    const focStr = c.focusTested ? `${c.focusVisible}/${c.focusTested}` : "—";
    const capStr = c.capabilitiesTotal ? `${c.capabilitiesPassed}/${c.capabilitiesTotal}` : "—";
    lines.push(
      `| ${s.screenName} | ${s.viewportLabel} | **${s.status}** | ${s.tickets.length} | ${p1.length} | ` +
        `${apcaStr} | ${focStr} | ${capStr} | ${fmtVal(st.componentReusePct, "%")} (${fmtVal(st.domCompressionRatio)}) |`,
    );
  }

  lines.push("");
  lines.push(`## 2. Structural Complexity Breakdown`);
  lines.push("");
  lines.push(`| Screen | Viewport | Boxes (Nest) | Solid CTAs | Parallel Lines (Intersections) | Pattern Reuse | DOM Comp. | Controls |`);
  lines.push(`| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |`);
  for (const s of list) {
    const st = s.structuralContext || {};
    const lineStr = st.parallelBunchPairs != null ? `${st.parallelBunchPairs} pairs (${fmtVal(st.intersectionCount)} int)` : "—";
    lines.push(
      `| ${s.screenName} | ${s.viewportLabel} | ${fmtVal(st.borderedBoxCount)} (${fmtVal(st.maxBoxNesting)} deep) | ` +
        `${fmtVal(st.solidPrimaryCtaCount)} | ${lineStr} | ` +
        `${fmtVal(st.componentReusePct, "%")} | ${fmtVal(st.domCompressionRatio)} | ${fmtVal(st.interactiveCount)} |`,
    );
  }

  const withFindings = list.filter((s) => s.tickets.length > 0 || (s.p1Tickets || s.advisories || []).length > 0 || s.status === "INCONCLUSIVE");
  if (withFindings.length) {
    lines.push("");
    lines.push(`## Plain-English Findings (P0 Broken + P1 Visual Complexity & Craft)`);
    for (const s of withFindings) {
      const p1 = s.p1Tickets || s.advisories || [];
      lines.push(`### ${s.screenName} (${s.viewportLabel}) — ${s.status} (${s.tickets.length} P0, ${p1.length} P1)`);
      for (const [idx, t] of s.tickets.slice(0, 12).entries()) {
        lines.push(`- **P0 Broken #${idx + 1} (${t.kind}):** ${t.detail}`);
      }
      for (const [idx, t] of p1.slice(0, 12).entries()) {
        lines.push(`- **P1 Complexity/Craft #${idx + 1} (${t.kind}):** ${t.detail}`);
      }
    }
  }
  return lines.join("\n") + "\n";
}

function renderDiffMarkdown(beforeList, afterList, evalRes) {
  const beforeMap = new Map(beforeList.map((s) => [keyOf(s), s]));
  const lines = [
    `# UI Verification Diff — **${evalRes.overallStatus}**`,
    "",
    `## 1. Constraints & Regression Check`,
    "",
    `| Screen | Viewport | Status | Fail Tickets (Before → After) | APCA Min | Focus | Capabilities |`,
    `| :--- | :--- | :--- | :--- | :--- | :--- | :--- |`,
  ];

  for (const a of afterList) {
    const b = beforeMap.get(keyOf(a));
    const c = a.coverage || {};
    const ticketDelta = b ? `${b.tickets.length} → ${a.tickets.length}` : `new (${a.tickets.length})`;
    const focStr = c.focusTested ? `${c.focusVisible}/${c.focusTested}` : "—";
    const capStr = c.capabilitiesTotal ? `${c.capabilitiesPassed}/${c.capabilitiesTotal}` : "—";
    lines.push(
      `| ${a.screenName} | ${a.viewportLabel} | **${a.status}** | ${ticketDelta} | ${fmtVal(c.apcaMinAbsLc)} | ${focStr} | ${capStr} |`,
    );
  }
  for (const m of evalRes.missingFromAfter) {
    lines.push(`| ${m.screen} | ${m.viewport} | **INCONCLUSIVE (MISSING)** | baseline screen missing | — | — | — |`);
  }

  lines.push("");
  lines.push(`## 2. Neutral Structural Context Diff *(no directional targets)*`);
  lines.push("");
  lines.push(`| Screen | Viewport | Controls | Boxes | DOM Comp. | Comp. Reuse | JPEG B/kpx |`);
  lines.push(`| :--- | :--- | :--- | :--- | :--- | :--- | :--- |`);
  for (const a of afterList) {
    const b = beforeMap.get(keyOf(a));
    const bs = b?.structuralContext || {};
    const as = a.structuralContext || {};
    lines.push(
      `| ${a.screenName} | ${a.viewportLabel} | ` +
        `${fmtNeutralDelta(bs.interactiveCount, as.interactiveCount)} | ` +
        `${fmtNeutralDelta(bs.borderedBoxCount, as.borderedBoxCount)} | ` +
        `${fmtNeutralDelta(bs.domCompressionRatio, as.domCompressionRatio)} | ` +
        `${fmtNeutralDelta(bs.componentReusePct, as.componentReusePct, "%")} | ` +
        `${fmtNeutralDelta(bs.jpegBytesPerKpx, as.jpegBytesPerKpx)} |`,
    );
  }

  if (evalRes.regressions.length) {
    lines.push("");
    lines.push(`## Regressions vs. Baseline`);
    for (const r of evalRes.regressions) {
      lines.push(`- **${r.screen} (${r.viewport}):** ${r.reason || r.newTickets.join(", ")}`);
    }
  }
  if (evalRes.reasons.length) {
    lines.push("");
    lines.push(`## Inconclusive Reasons`);
    for (const r of evalRes.reasons) lines.push(`- ${r}`);
  }

  return lines.join("\n") + "\n";
}

async function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      json: { type: "boolean" },
      out: { type: "string" },
      "fail-on-invariant": { type: "boolean" },
      "fail-on-p1": { type: "boolean" },
      "fail-on-regression": { type: "boolean" },
      help: { type: "boolean", short: "h" },
    },
  });

  if (values.help || positionals.length === 0 || positionals.length > 2) {
    printHelp();
    process.exit(values.help ? 0 : 1);
  }

  const readInput = async (p) => {
    const text = p === "-" ? await new Promise((res) => {
      let buf = "";
      process.stdin.setEncoding("utf8");
      process.stdin.on("data", (d) => (buf += d));
      process.stdin.on("end", () => res(buf));
    }) : await readFile(resolve(p), "utf8");
    return normalizeDataset(JSON.parse(text));
  };

  const first = await readInput(positionals[0]);
  const second = positionals.length === 2 ? await readInput(positionals[1]) : null;
  const evalRes = evaluateRun(first, second);
  const target = second || first;

  let output;
  if (values.json) {
    output =
      JSON.stringify(
        {
          mode: second ? "diff" : "single",
          status: evalRes.overallStatus,
          allInvariantsPassed: evalRes.overallStatus === "PASS",
          inconclusiveReasons: evalRes.reasons,
          missingBaselineScreens: evalRes.missingFromAfter,
          regressions: evalRes.regressions,
          screens: target.map((s) => ({
            screen: s.screenName,
            viewport: s.viewportLabel,
            status: s.status,
            failTicketCount: s.tickets.length,
            advisoryCount: s.advisories.length,
            tickets: s.tickets,
          })),
        },
        null,
        2,
      ) + "\n";
  } else {
    output = second ? renderDiffMarkdown(first, second, evalRes) : renderSingleMarkdown(first, evalRes);
  }

  if (values.out) await writeFile(resolve(values.out), output, "utf8");
  process.stdout.write(output);

  if (values["fail-on-invariant"] && evalRes.overallStatus !== "PASS") {
    process.exit(1);
  }
  if (values["fail-on-p1"] && (evalRes.overallStatus !== "PASS" || target.some((s) => (s.p1Tickets || s.advisories || []).length > 0))) {
    process.exit(1);
  }
  if (values["fail-on-regression"] && (evalRes.overallStatus === "INCONCLUSIVE" || evalRes.regressions.length > 0)) {
    process.exit(1);
  }
}

main().catch((err) => {
  console.error(`[ui-craft-metrics diff v3] Error: ${err.message || err}`);
  process.exit(1);
});
