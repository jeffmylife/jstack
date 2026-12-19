#!/usr/bin/env node
/**
 * playbook-engine.mjs — Calibrated A -> B -> C -> D UI Improvement Decision Engine (v4.1)
 *
 * Pure zero-dependency Node library + CLI backed by ../data/reference-61.json.
 * Calibrated on 61 uniform 1440x900@1x sophisticated apps (27 Masterworks, 26 Legacy, 8 AI)
 * with 11.1% Masterwork alarm rate (24/27 STOP or POLISH).
 */

import { readFileSync } from "node:fs";

const REF_DATA = JSON.parse(
  readFileSync(new URL("../data/reference-61.json", import.meta.url), "utf8")
);

export const CUTS = REF_DATA.cuts;
export const MEDIANS = REF_DATA.medians;
export const REFERENCE_SCREENS = REF_DATA.screens;

const CORE_FIELDS = ["boldShare", "loudControlShare", "pxRuleLen", "pxCageEnergy"];
export const SAFETY_CHECKS = [
  "capabilities",
  "directAccess",
  "criticalCues",
  "objectClosure",
  "contrastPreserved",
  "contextReturn",
  "accessibility",
  "taskOutcome",
];

const round = (x, digits = 3) => +Number(x).toFixed(digits);

/**
 * Compute mean midrank percentile across boldShare, loudControlShare, and pxRuleLen
 * against the frozen 61-screen reference pool (exact match to Round 3 & Round 4).
 */
export function scoreInflation3(metrics, base = REFERENCE_SCREENS) {
  for (const k of CORE_FIELDS) {
    const v = metrics[k];
    if (!Number.isFinite(v) || v < 0 || (k.endsWith("Share") && v > 100)) {
      throw new Error(`Invalid metric ${k}=${v} (expected finite number${k.endsWith("Share") ? " in [0,100]" : " >= 0"})`);
    }
  }
  const ranks = CORE_FIELDS.slice(0, 3).map((k) => {
    let acc = 0;
    for (const b of base) {
      if (b[k] < metrics[k]) acc += 1;
      else if (b[k] === metrics[k]) acc += 0.5;
    }
    return (100 * acc) / base.length;
  });
  return round(ranks.reduce((a, b) => a + b, 0) / 3, 1);
}

export function normalizeGraph(g) {
  if (!g) return null;
  for (const k of ["n1", "n2In", "n3"]) {
    if (!Number.isInteger(g[k]) || g[k] < 0) {
      throw new Error(`Invalid graph.${k}=${g[k]} (expected non-negative integer)`);
    }
  }
  if (g.n2Jump != null && (!Number.isInteger(g.n2Jump) || g.n2Jump < 0)) {
    throw new Error(`Invalid graph.n2Jump=${g.n2Jump}`);
  }
  const ratio = g.n1 > 0 ? round((g.n1 + g.n2In + g.n3) / g.n1, 4) : null;
  return { ...g, ratio };
}

/**
 * Hard Rollback Veto: runs BEFORE and AFTER every UI change.
 */
export function runSafetyVeto(audit = {}) {
  const failures = [];
  const pending = [];

  for (const k of SAFETY_CHECKS) {
    if (audit[k] === false) failures.push(`failed safety check: ${k}`);
    else if (audit[k] !== true) pending.push(k);
  }

  if (audit.sideSupport) {
    const vals = Object.values(audit.sideSupport).flat();
    if (!vals.length || !vals.every((x) => Number.isFinite(x) && x >= 0 && x <= 1)) {
      throw new Error("Invalid audit.sideSupport: expected fractions in [0, 1]");
    }
    const minVal = Math.min(...vals);
    if (minVal < 1) {
      failures.push(`protected object contour dropped below 100% (min ${(minVal * 100).toFixed(0)}%)`);
    }
  }

  if (audit.protectedDepth) {
    for (const [label, depth] of Object.entries(audit.protectedDepth)) {
      if (depth !== 1) failures.push(`protected entry "${label}" moved from depth 1 to depth ${depth}`);
    }
  }

  if (Array.isArray(audit.removed) && audit.removed.length) {
    for (const cap of audit.removed) failures.push(`missing capability: ${cap}`);
  }

  if (Array.isArray(audit.bleachingFailures) && audit.bleachingFailures.length) {
    for (const msg of audit.bleachingFailures) failures.push(msg);
  }

  const status = failures.length ? "STOP / ROLLBACK" : pending.length ? "UNVERIFIED" : "PASS";
  return { status, failures, pending };
}

const PRESCRIPTIONS = {
  E: {
    step: "A → B · Emphasis De-Inflation",
    smallestEdit: "Demote competing solid primary CTAs or quiet secondary bold labels (dt, nav chrome, pills) while freezing layout, borders, and safety cues.",
    stopWhen: "At most 1 competing solid primary per independent decision zone, or only protected safety cues remain. Review any bold drop below 1.5%.",
  },
  S: {
    step: "B → C · Structural Un-Caging",
    smallestEdit: "Trace each line to a purpose and remove one redundant outer card/board perimeter while keeping 1 crisp local contour around each discrete object.",
    stopWhen: "No duplicate outer wrapper remains, or at the first sign of lost object grouping (require intact protected contours; never chase a global cage floor).",
  },
  D: {
    step: "C → D · In-Context Progressive Disclosure",
    smallestEdit: "Keep the returning-user working object visible at depth 1; move one infrequent or setup workflow behind a single local opener that restores selection, scroll, and focus on close.",
    stopWhen: "Zero missing tasks, zero hidden daily filters, zero lost context. Stop if task-time saving fails to pay for the added click.",
  },
  POLISH: {
    step: "Hold · Optional Surgical Polish",
    smallestEdit: "Default to zero edits. At least one upper-quartile metric is elevated, but no multi-signal operator fired.",
    stopWhen: "Only edit if you verify a concrete user-task defect or obvious visual clash.",
  },
  STOP: {
    step: "Hold · Stop Editing",
    smallestEdit: "No visual complexity or disclosure operator triggered. Leave the layout alone.",
    stopWhen: "Reopen only on a demonstrated user task failure or product change.",
  },
  "STOP / ROLLBACK": {
    step: "Veto · Roll Back Change",
    smallestEdit: "Revert the edit that caused the hard safety failure before making any further aesthetic tweaks.",
    stopWhen: "All protected capabilities, depth-1 entries, local object contours, and accessibility checks pass.",
  },
};

/**
 * Evaluate a single screen measurement against the Round-4 calibrated decision tree,
 * optionally enriched with automatic DOM culprits (wrappers & competing solid primaries).
 */
export function evaluateScreen(metrics, options = {}) {
  const {
    id = "screen",
    graph: rawGraph = null,
    notes = {},
    audit = {},
    culprits = null,
    cuts = CUTS,
    base = REFERENCE_SCREENS,
  } = options;

  const inflation3 = scoreInflation3(metrics, base);
  const graph = normalizeGraph(rawGraph);
  const safety = runSafetyVeto(audit);

  if (audit.beforeBoldShare > 0 && metrics.boldShare === 0) {
    safety.failures.push("all existing bold weight removed (0%)");
    safety.status = "STOP / ROLLBACK";
  } else if (
    audit.beforeBoldShare >= cuts.boldReview &&
    metrics.boldShare < cuts.boldReview &&
    audit.criticalCues !== true
  ) {
    safety.pending.push("inspect headings/exceptions before further bold reduction (<1.5%)");
  }

  const flags = {
    bold: metrics.boldShare > cuts.bold,
    loud: metrics.loudControlShare > cuts.loud,
    rule: metrics.pxRuleLen > cuts.rule,
    cage: metrics.pxCageEnergy > cuts.cage,
  };
  const warnings = Object.keys(flags).filter((k) => flags[k]);
  const reasons = {};

  // E: Emphasis De-Inflation (calibrated + auto-detected competing solid/black primaries)
  if ((flags.bold || flags.loud) && inflation3 > cuts.inflationTail) {
    reasons.E = `Emphasis above Masterwork Q3 (bold>${cuts.bold}% or loud>${cuts.loud}%) with Inflation3 ${inflation3} > ${cuts.inflationTail}`;
  }
  const autoPrimaries = culprits?.primaries || [];
  if (!reasons.E && notes.competingPrimaries !== false) {
    if (autoPrimaries.length >= 5 || (autoPrimaries.length >= 4 && (flags.bold || inflation3 > 56))) {
      reasons.E = `${autoPrimaries.length} competing high-contrast solid CTAs detected in viewport`;
    }
  }
  if (notes.competingPrimaries === true) {
    reasons.E = "Confirmed competing nonessential primary CTAs in one decision zone";
  }

  // S: Structural Un-Caging (calibrated + auto-detected box-in-box redundant wrappers)
  const autoWrappers = culprits?.wrappers || [];
  const hasAutoWrapper = notes.redundantWrapper !== false && autoWrappers.length >= 1;
  if (metrics.pxCageEnergy > cuts.cageTail) {
    reasons.S = `Visual cage ${metrics.pxCageEnergy} > Masterwork P90 (${cuts.cageTail})`;
  } else if (flags.cage && metrics.pxRuleLen > cuts.ruleTail) {
    reasons.S = `High cage (${metrics.pxCageEnergy} > ${cuts.cage}) with extreme rule length (${metrics.pxRuleLen} > ${cuts.ruleTail})`;
  } else if ((flags.cage || flags.rule) && notes.redundantWrapper === true) {
    reasons.S = "High framing with a confirmed redundant outer wrapper";
  } else if ((flags.cage || flags.rule) && hasAutoWrapper) {
    const top = autoWrappers[0];
    reasons.S = `High framing with auto-detected box-in-box wrapper (${top.selector} enclosing ${top.childCount} boxed children, ${top.perimeterPx}px perimeter)`;
  }

  // D: In-Context Disclosure
  if (graph && !graph.occluded && graph.ratio != null) {
    if (graph.ratio < cuts.depthLow && graph.n2Jump != null && graph.n2Jump > graph.n2In) {
      reasons.D = `Shallow local depth (${graph.ratio} < ${cuts.depthLow}) with more page jumps (${graph.n2Jump}) than in-place discoveries (${graph.n2In})`;
    } else if (graph.n1 > cuts.surfaceHigh && graph.ratio < cuts.depthMin) {
      reasons.D = `High surface count (${graph.n1} > ${cuts.surfaceHigh}) with depth ratio (${graph.ratio}) below reference minimum (${round(cuts.depthMin, 2)})`;
    }
  }
  if (notes.setupBeforeWork === true) {
    reasons.D = "Secondary setup/onboarding flow precedes primary returning-user work";
  }
  if (notes.observedOverload === true) {
    reasons.D = "Observed user search failure caused by secondary actions";
  }

  const queue = Object.keys(reasons);
  const first = safety.failures.length
    ? "STOP / ROLLBACK"
    : queue[0] ?? (warnings.length ? "POLISH" : "STOP");

  return {
    id,
    metrics: {
      boldShare: round(metrics.boldShare, 1),
      loudControlShare: round(metrics.loudControlShare, 2),
      pxRuleLen: Math.round(metrics.pxRuleLen),
      pxCageEnergy: round(metrics.pxCageEnergy, 1),
      inflation3,
    },
    graph,
    notes,
    warnings,
    reasons,
    queue,
    first,
    prescription: PRESCRIPTIONS[first],
    safety,
  };
}

/**
 * Compare a BEFORE report against an AFTER report and enforce the Hard Rollback Veto.
 */
export function evaluateDiff(beforeReport, afterReport, options = {}) {
  const bm = beforeReport.metrics || beforeReport;
  const am = afterReport.metrics || afterReport;

  const audit = { ...(options.audit || {}), beforeBoldShare: bm.boldShare };

  // Fuse explicit OR auto-detected local object closure regression checks
  if (afterReport.objectClosure && Array.isArray(afterReport.objectClosure.objects) && afterReport.objectClosure.objects.length) {
    const beforeObjs = beforeReport.objectClosure?.objects || [];
    const afterObjs = afterReport.objectClosure.objects;
    const supportFracs = afterObjs.map((o, idx) => {
      const prev = beforeObjs[idx];
      if (prev && prev.sideSupport >= 0.45) {
        const drop = prev.sideSupport - o.sideSupport;
        return o.sideSupport >= 0.35 && drop < 0.4 ? 1 : o.sideSupport;
      }
      if (!beforeObjs.length) return o.sideSupport >= 0.45 ? 1 : o.sideSupport;
      return 1;
    });
    audit.sideSupport = { ...(audit.sideSupport || {}), measured: supportFracs };
    if (supportFracs.every((x) => x >= 1) && audit.objectClosure === undefined) {
      audit.objectClosure = true;
    }
  }

  // Anti-Bleaching Contrast Veto: prevent washing dark anchors to white, bleaching rich semantic badges into pale pastels, or washing out text signalLc
  const bc = beforeReport.contrast || null;
  const ac = afterReport.contrast || null;
  if (bc && ac) {
    const bleach = [];
    if (bc.topAnchorDeltaL >= 30 && ac.topAnchorDeltaL < 12) {
      bleach.push(
        `bleached top landmark anchor (topΔL* ${bc.topAnchorDeltaL} → ${ac.topAnchorDeltaL}; keep strong header anchor instead of whitening it to lower Cage)`
      );
    }
    if (
      bc.badgeCount >= 3 &&
      bc.badgeMedianDeltaL >= 18 &&
      bc.badgeMedianChroma >= 0.08 &&
      ac.badgeCount >= 3 &&
      ac.badgeMedianDeltaL != null &&
      ac.badgeMedianDeltaL < 12 &&
      ac.badgeMedianChroma != null &&
      ac.badgeMedianChroma < 0.06
    ) {
      bleach.push(
        `bleached semantic badges into pale pastels (ΔL* ${bc.badgeMedianDeltaL} → ${ac.badgeMedianDeltaL}, chroma ${bc.badgeMedianChroma} → ${ac.badgeMedianChroma}; darken fills to rich high-contrast inks with white text instead)`
      );
    }
    if (
      bc.signalLc != null &&
      ac.signalLc != null &&
      bc.signalLc >= 75 &&
      (ac.signalLc < 65 || (bc.signalLc - ac.signalLc >= 18 && ac.signalLc < 75))
    ) {
      bleach.push(
        `bleached primary text contrast (signalLc ${bc.signalLc} → ${ac.signalLc}; preserve crisp ink contrast)`
      );
    }
    if (bleach.length) {
      audit.bleachingFailures = [...(audit.bleachingFailures || []), ...bleach];
      audit.contrastPreserved = false;
    } else if (audit.contrastPreserved === undefined) {
      audit.contrastPreserved = true;
    }
  }

  const beforeInter = beforeReport.density?.interactive ?? null;
  const afterInter = afterReport.density?.interactive ?? null;

  const beforeEval = evaluateScreen(bm, {
    id: beforeReport.id || "before",
    graph: beforeReport.graph || null,
    notes: beforeReport.notes || {},
    culprits: beforeReport.culprits || null,
  });
  const afterEval = evaluateScreen(am, {
    id: afterReport.id || "after",
    graph: afterReport.graph || null,
    notes: options.notes ?? afterReport.notes ?? {},
    culprits: afterReport.culprits || null,
    audit,
  });

  const deltas = {
    pxCageEnergy: round(afterEval.metrics.pxCageEnergy - beforeEval.metrics.pxCageEnergy, 1),
    boldShare: round(afterEval.metrics.boldShare - beforeEval.metrics.boldShare, 1),
    pxRuleLen: afterEval.metrics.pxRuleLen - beforeEval.metrics.pxRuleLen,
    loudControlShare: round(afterEval.metrics.loudControlShare - beforeEval.metrics.loudControlShare, 2),
    inflation3: round(afterEval.metrics.inflation3 - beforeEval.metrics.inflation3, 1),
    salienceGini:
      beforeReport.extra?.salienceGini != null && afterReport.extra?.salienceGini != null
        ? round(afterReport.extra.salienceGini - beforeReport.extra.salienceGini, 3)
        : null,
    signalLc:
      bc?.signalLc != null && ac?.signalLc != null ? round(ac.signalLc - bc.signalLc, 1) : null,
    topAnchorDeltaL:
      bc?.topAnchorDeltaL != null && ac?.topAnchorDeltaL != null
        ? round(ac.topAnchorDeltaL - bc.topAnchorDeltaL, 1)
        : null,
    badgeMedianDeltaL:
      bc?.badgeMedianDeltaL != null && ac?.badgeMedianDeltaL != null
        ? round(ac.badgeMedianDeltaL - bc.badgeMedianDeltaL, 1)
        : null,
    interactiveDelta: beforeInter != null && afterInter != null ? afterInter - beforeInter : null,
  };

  let verdict = "KEEP";
  if (afterEval.first === "STOP / ROLLBACK") verdict = "STOP / ROLLBACK";
  else if (afterEval.safety.status === "UNVERIFIED" && options.strictVerify) verdict = "UNVERIFIED";

  return {
    verdict,
    before: { first: beforeEval.first, queue: beforeEval.queue, metrics: beforeEval.metrics },
    after: {
      first: afterEval.first,
      queue: afterEval.queue,
      metrics: afterEval.metrics,
      reasons: afterEval.reasons,
      prescription: afterEval.prescription,
      safety: afterEval.safety,
    },
    deltas,
  };
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const raw = readFileSync(0, "utf8").trim();
  if (!raw) {
    console.error("Pipe a JSON object with { boldShare, loudControlShare, pxRuleLen, pxCageEnergy } to stdin.");
    process.exit(1);
  }
  const input = JSON.parse(raw);
  const res = evaluateScreen(input, {
    id: input.id || "stdin",
    graph: input.graph || null,
    notes: input.notes || {},
    audit: input.audit || {},
    culprits: input.culprits || null,
  });
  console.log(JSON.stringify(res, null, 2));
}
