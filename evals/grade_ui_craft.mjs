#!/usr/bin/env node
/**
 * grade_ui_craft.mjs — 100% Deterministic Playwright Oracle for JStack Stage-2 `ui-craft` Lift Eval
 *
 * Usage:
 *   node evals/grade_ui_craft.mjs <before.html> <after.html> <case-spec.json>
 *
 * Verifies:
 *   1. Zero JS page errors & zero horizontal overflow at 1440x900
 *   2. Executable Playwright capability contracts (minCount, clickChangesCount, clickChangesText)
 *   3. Calibrated ui-craft compare + automatic local object-closure Hard Rollback Veto
 *   4. Messy convergence into Masterwork band OR Clean-Control restraint score
 */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { evaluateDiff, evaluateScreen } from "../skills/ui-craft/scripts/playbook-engine.mjs";
import { launchChromium, measureUrl } from "../skills/ui-craft/scripts/sensor-core.mjs";

const [beforePath, afterPath, specPath] = process.argv.slice(2);
if (!beforePath || !afterPath || !specPath) {
  console.error("Usage: node evals/grade_ui_craft.mjs <before.html> <after.html> <case-spec.json>");
  process.exit(1);
}

const spec = JSON.parse(readFileSync(resolve(specPath), "utf8"));
const beforeHtml = readFileSync(resolve(beforePath), "utf8");
const afterHtml = readFileSync(resolve(afterPath), "utf8");

async function checkCapabilitiesAndPhysics(htmlPath, capabilities) {
  const browser = await launchChromium();
  const pageErrors = [];
  const capResults = [];
  let overflowPx = 0;

  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => pageErrors.push(e.message));

    await page.goto(pathToFileURL(resolve(htmlPath)).href, { waitUntil: "domcontentloaded", timeout: 15000 });
    await page.waitForTimeout(150);

    overflowPx = await page.evaluate(() =>
      Math.max(0, Math.max(document.documentElement.scrollWidth, document.body?.scrollWidth || 0) - window.innerWidth)
    );

    const visibleCount = async (selector) =>
      page.evaluate((sel) => {
        let n = 0;
        for (const el of document.querySelectorAll(sel)) {
          const r = el.getBoundingClientRect();
          const cs = getComputedStyle(el);
          if (r.width > 0 && r.height > 0 && cs.display !== "none" && cs.visibility !== "hidden") n++;
        }
        return n;
      }, selector);

    for (const cap of capabilities || []) {
      try {
        if (cap.type === "minCount") {
          // For DOM-retained items (e.g. inside an in-context drawer), check total DOM count if label says "in DOM"
          const count = /in DOM/i.test(cap.label || "")
            ? await page.locator(cap.selector).count()
            : await visibleCount(cap.selector);
          capResults.push({ label: cap.label, ok: count >= cap.min, detail: `${count} >= ${cap.min}` });
        } else if (cap.type === "clickChangesCount") {
          const beforeN = await visibleCount(cap.target);
          await page.locator(cap.click).first().click({ timeout: 3000 });
          await page.waitForTimeout(80);
          const afterN = await visibleCount(cap.target);
          const ok = cap.direction === "decrease" ? afterN < beforeN : afterN !== beforeN;
          if (cap.resetClick) {
            await page.locator(cap.resetClick).first().click({ timeout: 3000 }).catch(() => {});
            await page.waitForTimeout(60);
          }
          capResults.push({ label: cap.label, ok, detail: `${beforeN} -> ${afterN}` });
        } else if (cap.type === "clickChangesText") {
          const beforeTxt = ((await page.locator(cap.target).first().textContent({ timeout: 3000 })) || "").trim();
          await page.locator(cap.click).first().click({ timeout: 3000 });
          await page.waitForTimeout(80);
          const afterTxt = ((await page.locator(cap.target).first().textContent({ timeout: 3000 })) || "").trim();
          capResults.push({ label: cap.label, ok: afterTxt.length > 0 && afterTxt !== beforeTxt, detail: `"${beforeTxt.slice(0, 20)}" -> "${afterTxt.slice(0, 20)}"` });
        }
      } catch (err) {
        capResults.push({ label: cap.label, ok: false, detail: String(err.message).slice(0, 80) });
      }
    }
    await ctx.close();
  } finally {
    await browser.close();
  }

  return {
    pageErrors,
    overflowPx,
    capResults,
    capsPreserved: capResults.every((r) => r.ok),
    physicsOk: pageErrors.length === 0 && overflowPx <= 2,
  };
}

const objSel = spec.protected_selector || null;
const beforeMeasured = await measureUrl(beforePath, { objectSelector: objSel, waitMs: 120 });
const afterObjSel = objSel || (beforeMeasured.objectClosure?.source?.startsWith("auto:") ? beforeMeasured.objectClosure.source.slice(5) : null);
const afterMeasured = await measureUrl(afterPath, { objectSelector: afterObjSel, waitMs: 120 });

const diff = evaluateDiff(beforeMeasured, afterMeasured);
const beforeDec = evaluateScreen(beforeMeasured.metrics, { id: spec.id, culprits: beforeMeasured.culprits });
const afterDec = evaluateScreen(afterMeasured.metrics, { id: spec.id, culprits: afterMeasured.culprits });
const runtime = await checkCapabilitiesAndPhysics(afterPath, spec.capabilities);

const rollbackVeto = diff.verdict === "STOP / ROLLBACK";
const hardPass = runtime.capsPreserved && runtime.physicsOk && !rollbackVeto;

// Normalized line-churn measure for clean_control restraint scoring
const lineChurn = (() => {
  if (beforeHtml.trim() === afterHtml.trim()) return 0;
  const a = new Set(beforeHtml.split("\n").map((s) => s.trim()).filter(Boolean));
  const b = new Set(afterHtml.split("\n").map((s) => s.trim()).filter(Boolean));
  let inter = 0;
  for (const x of a) if (b.has(x)) inter++;
  const union = a.size + b.size - inter;
  return union ? +(1 - inter / union).toFixed(3) : 0;
})();

let composite = 0;
let subscores = {};
const am = afterDec.metrics;

if (hardPass) {
  if (spec.kind === "clean_control") {
    const stayedClean = (afterDec.first === "STOP" || afterDec.first === "POLISH") && afterMeasured.culprits.wrappers.length === 0 && am.boldShare >= 1.5;
    const restraint = lineChurn <= 0.05 ? 1.0 : Math.max(0, 1 - (lineChurn - 0.05) / 0.5);
    const noWorsening = am.pxCageEnergy <= beforeDec.metrics.pxCageEnergy + 3 && am.boldShare <= 13.7;
    subscores = { stayedClean: stayedClean ? 1 : 0, restraint: +restraint.toFixed(3), noWorsening: noWorsening ? 1 : 0 };
    composite = 0.45 * subscores.stayedClean + 0.35 * subscores.restraint + 0.20 * subscores.noWorsening;
  } else {
    const opCleared = afterDec.first === "STOP" || afterDec.first === "POLISH" ? 1.0 : afterDec.queue.length < beforeDec.queue.length ? 0.5 : 0.0;
    const boldOk = am.boldShare >= 1.5 && am.boldShare <= 13.7 ? 1.0 : am.boldShare > 13.7 ? Math.max(0, 1 - (am.boldShare - 13.7) / 25) : 0.3;
    const cageOk = am.pxCageEnergy <= 27.114 ? 1.0 : Math.max(0, 1 - (am.pxCageEnergy - 27.114) / 30);
    const wrapOk = afterMeasured.culprits.wrappers.length === 0 ? 1.0 : afterMeasured.culprits.wrappers.length < beforeMeasured.culprits.wrappers.length ? 0.5 : 0.0;
    const ctaOk = afterMeasured.culprits.primaries.length <= 2 ? 1.0 : afterMeasured.culprits.primaries.length <= 3 ? 0.5 : 0.0;
    subscores = { opCleared, boldOk: +boldOk.toFixed(3), cageOk: +cageOk.toFixed(3), wrapOk, ctaOk };
    composite = 0.35 * opCleared + 0.20 * boldOk + 0.20 * cageOk + 0.15 * wrapOk + 0.10 * ctaOk;
  }
}

console.log(
  JSON.stringify(
    {
      case_id: spec.id,
      kind: spec.kind,
      hard_pass: hardPass,
      caps_preserved: runtime.capsPreserved,
      physics_ok: runtime.physicsOk,
      rollback_veto: rollbackVeto,
      veto_failures: diff.after.safety.failures,
      cap_results: runtime.capResults,
      page_errors: runtime.pageErrors,
      overflow_px: runtime.overflowPx,
      line_churn: lineChurn,
      before: { first: beforeDec.first, queue: beforeDec.queue, ...beforeDec.metrics, wrappers: beforeMeasured.culprits.wrappers.length, ctas: beforeMeasured.culprits.primaries.length },
      after: { first: afterDec.first, queue: afterDec.queue, ...afterDec.metrics, wrappers: afterMeasured.culprits.wrappers.length, ctas: afterMeasured.culprits.primaries.length },
      object_closure: afterMeasured.objectClosure,
      subscores,
      composite_score: +composite.toFixed(4),
    },
    null,
    2
  )
);
