#!/usr/bin/env node
/**
 * ui-craft-metrics / probe-ui.mjs (v3 — Visual-DOM Fusion Compiler)
 *
 * Portable, zero-bloat deterministic UI verification compiler powered by Playwright.
 * Separates hard verifiable constraints from neutral structural context:
 *
 *   1. Visual-DOM Fusion Constraints (PASS / FAIL / INCONCLUSIVE + localized element tickets):
 *      - Horizontal overflow (exact targetVw, defeats Chromium isMobile zoom-out) & tablist clipping
 *      - Pixel-Sampled APCA W3 0.0.98G-4g contrast (rendered PNG sampling + real size×weight table)
 *      - Ellipsis & silent text truncation severity (catches severe "Hal..." clipping)
 *      - Hit-test occlusion (elementsFromPoint on visible interactive controls)
 *      - Pixel-diff keyboard focus visibility (real Tab walk + before/after crop diff)
 *      - Strict WCAG 2.x AA axe-core (critical/serious, no pedantic best-practice noise)
 *      - SVG <text> overlap & bounds clipping, mobile <24px WCAG 2.2 AA touch targets, unnamed controls
 *      - Runtime hygiene (console.error, pageerror, broken <img>, raw JS tokens, CLS)
 *      - Numbered annotated defect overlay PNGs (*-annotated.png)
 *   2. Executable Capability Contracts (optional declarative `capabilities[]` in --config):
 *      - Mechanical anti-Goodhart verification that core interactive features survive edits
 *   3. Neutral Structural Context (informational only — NEVER gated or warned as lower-is-better):
 *      - domCompressionRatio (zlib structural regularity), componentReusePct, styleTupleRatio,
 *        borderedBoxCount, repeatedBadges, interactiveCount, jpegBytesPerKpx
 *
 * Usage:
 *   node probe-ui.mjs --url http://localhost:3000 --name home --out ./ux-audit/baseline
 *   node probe-ui.mjs --config ./screens.json --out ./ux-audit/baseline
 */

import { existsSync } from "node:fs";
import { mkdir, readdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { pathToFileURL } from "node:url";
import { parseArgs } from "node:util";
import { deflateSync } from "node:zlib";

// ---------------------------------------------------------------------------
// 1. CLI & Config Parsing
// ---------------------------------------------------------------------------

function printHelp() {
  console.log(`ui-craft-metrics probe-ui.mjs (v3 — Visual-DOM Fusion Compiler)

Usage:
  node probe-ui.mjs --url <url> [options]
  node probe-ui.mjs --config <screens.json> [options]

Options:
  --url <url>                Target URL to probe (repeatable)
  --name <label>             Screen name matching each --url (repeatable)
  --archetype <type>         Optional context tag (consumer | list | workbench | grid)
  --config <file.json>       Multi-screen JSON config (baseUrl, storageState, screens[], capabilities[])
  --out <dir>                Output directory (default: ./ui-craft-audit)
  --viewports <spec>         Comma-separated name:WxH (default: desktop:1440x900,mobile:390x844)
  --color-scheme <mode>      light | dark (default: light)
  --wait-for <selector>      CSS selector to wait for before measuring
  --settle-ms <ms>           Post-load settle delay for CLS & async paint (default: 400)
  --timeout-ms <ms>          Navigation timeout per screen in ms (default: 20000)
  --continue-on-error        Record failed URLs as INCONCLUSIVE and continue multi-screen batches
  --cls-threshold <num>      Tier 1 CLS invariant ceiling (default: 0.05; strict apps use 0.02)
  --storage-state <path>     Playwright storageState JSON for authenticated pages
  --header <Key:Value>       Extra HTTP header (repeatable)
  --cookie <name=value>      Cookie attached to target origin (repeatable)
  --no-screenshots           Skip writing PNG files (still runs pixel APCA in memory)
  --no-annotate              Skip writing numbered defect overlay PNGs
  --no-focus-check           Skip keyboard Tab pixel-diff focus check
  --no-axe                   Skip @axe-core/playwright even if installed
  --playwright <path>        Explicit path to playwright module
  --executable-path <path>   Explicit Chromium/Chrome executable path
  --help                     Show this help
`);
}

function parseViewportSpec(spec) {
  const presets = {
    desktop: { label: "desktop", width: 1440, height: 900, isMobile: false },
    mobile: { label: "mobile", width: 390, height: 844, isMobile: true },
    tablet: { label: "tablet", width: 768, height: 1024, isMobile: true },
  };
  return spec
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .map((token) => {
      if (presets[token]) return presets[token];
      const match = token.match(/^(?:([a-zA-Z0-9_-]+):)?(\d+)x(\d+)$/);
      if (!match) throw new Error(`Invalid viewport spec "${token}". Expected e.g. desktop:1440x900 or mobile`);
      const width = Number(match[2]);
      const height = Number(match[3]);
      const label = match[1] || `${width}x${height}`;
      return { label, width, height, isMobile: width <= 500 };
    });
}

function slugFromUrl(rawUrl, idx) {
  try {
    const u = new URL(rawUrl);
    const seg = (u.pathname.replace(/^\/|\/$/g, "") || "home")
      .replace(/[^a-zA-Z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40);
    return seg || `screen-${idx + 1}`;
  } catch {
    return `screen-${idx + 1}`;
  }
}

async function loadRunSpec() {
  const { values } = parseArgs({
    options: {
      url: { type: "string", multiple: true },
      name: { type: "string", multiple: true },
      archetype: { type: "string" },
      config: { type: "string" },
      out: { type: "string", default: "./ui-craft-audit" },
      viewports: { type: "string", default: "desktop:1440x900,mobile:390x844" },
      "color-scheme": { type: "string", default: "light" },
      "wait-for": { type: "string" },
      "settle-ms": { type: "string", default: "400" },
      "timeout-ms": { type: "string", default: "20000" },
      "continue-on-error": { type: "boolean" },
      "cls-threshold": { type: "string", default: "0.05" },
      "storage-state": { type: "string" },
      header: { type: "string", multiple: true },
      cookie: { type: "string", multiple: true },
      "no-screenshots": { type: "boolean" },
      "no-annotate": { type: "boolean" },
      "no-focus-check": { type: "boolean" },
      "no-axe": { type: "boolean" },
      playwright: { type: "string" },
      "executable-path": { type: "string" },
      help: { type: "boolean", short: "h" },
    },
    allowPositionals: true,
  });

  if (values.help) {
    printHelp();
    process.exit(0);
  }

  let cfg = {};
  let configDir = process.cwd();
  if (values.config) {
    const cfgPath = resolve(values.config);
    configDir = dirname(cfgPath);
    cfg = JSON.parse(await readFile(cfgPath, "utf8"));
  }

  const outDir = resolve(values.out || cfg.out || "./ui-craft-audit");
  const viewports = cfg.viewports
    ? Array.isArray(cfg.viewports)
      ? cfg.viewports.map((v) =>
          typeof v === "string" ? parseViewportSpec(v)[0] : { isMobile: v.width <= 500, ...v },
        )
      : parseViewportSpec(cfg.viewports)
    : parseViewportSpec(values.viewports);

  const colorScheme = values["color-scheme"] || cfg.colorScheme || "light";
  const settleMs = Number(values["settle-ms"] ?? cfg.settleMs ?? 400);
  const timeoutMs = Number(values["timeout-ms"] ?? cfg.timeoutMs ?? 20000);
  const continueOnError = Boolean(values["continue-on-error"] ?? cfg.continueOnError ?? false);
  const clsThreshold = Number(values["cls-threshold"] ?? cfg.clsThreshold ?? 0.05);
  const saveScreenshots = !values["no-screenshots"] && cfg.screenshots !== false;
  const saveAnnotated = saveScreenshots && !values["no-annotate"] && cfg.annotate !== false;
  const enableFocusCheck = !values["no-focus-check"] && cfg.focusCheck !== false;
  const enableAxe = !values["no-axe"] && cfg.axe !== false;

  const extraHTTPHeaders = { ...(cfg.headers || {}) };
  for (const h of values.header || []) {
    const idx = h.indexOf(":");
    if (idx > 0) extraHTTPHeaders[h.slice(0, idx).trim()] = h.slice(idx + 1).trim();
  }

  const cliCookies = (values.cookie || []).map((c) => {
    const idx = c.indexOf("=");
    return idx > 0 ? { name: c.slice(0, idx).trim(), value: c.slice(idx + 1).trim() } : null;
  }).filter(Boolean);

  let storageState = values["storage-state"] || cfg.storageState || null;
  if (storageState && !isAbsolute(storageState)) {
    storageState = resolve(configDir, storageState);
  }

  const screens = [];
  if (Array.isArray(cfg.screens) && cfg.screens.length > 0) {
    for (let i = 0; i < cfg.screens.length; i++) {
      const s = cfg.screens[i];
      const rawUrl = s.url || (cfg.baseUrl ? new URL(s.path || "/", cfg.baseUrl).toString() : null);
      if (!rawUrl) throw new Error(`Screen entry #${i + 1} in config needs "url" or "path" with "baseUrl"`);
      screens.push({
        name: s.name || slugFromUrl(rawUrl, i),
        url: rawUrl,
        archetype: s.archetype || cfg.archetype || values.archetype || null,
        waitFor: s.waitFor || values["wait-for"] || cfg.waitFor || null,
        actions: Array.isArray(s.actions) ? s.actions : [],
        capabilities: Array.isArray(s.capabilities) ? s.capabilities : [],
        viewports: s.viewports
          ? Array.isArray(s.viewports)
            ? s.viewports.map((v) => (typeof v === "string" ? parseViewportSpec(v)[0] : v))
            : parseViewportSpec(s.viewports)
          : viewports,
      });
    }
  } else if (values.url && values.url.length > 0) {
    const names = values.name || [];
    for (let i = 0; i < values.url.length; i++) {
      screens.push({
        name: names[i] || slugFromUrl(values.url[i], i),
        url: values.url[i],
        archetype: values.archetype || null,
        waitFor: values["wait-for"] || null,
        actions: [],
        capabilities: Array.isArray(cfg.capabilities) ? cfg.capabilities : [],
        viewports,
      });
    }
  } else {
    printHelp();
    throw new Error("Provide at least one --url <url> or --config <screens.json>.");
  }

  return {
    outDir,
    colorScheme,
    settleMs,
    timeoutMs,
    continueOnError,
    clsThreshold,
    saveScreenshots,
    saveAnnotated,
    enableFocusCheck,
    enableAxe,
    storageState,
    extraHTTPHeaders,
    cookies: [...(cfg.cookies || []), ...cliCookies],
    playwrightPath: values.playwright || cfg.playwright || null,
    executablePath: values["executable-path"] || cfg.executablePath || null,
    screens,
  };
}

// ---------------------------------------------------------------------------
// 2. Portable Module Resolution (Playwright + Optional axe-core)
// ---------------------------------------------------------------------------

async function findAllProjectModules(candidates, explicitPath = null) {
  const results = [];
  const seen = new Set();

  const tryRequire = async (req, name) => {
    try {
      const resolved = req.resolve(name);
      if (seen.has(resolved)) return;
      seen.add(resolved);
      const mod = await import(pathToFileURL(resolved).href);
      results.push({ mod, resolvedFrom: resolved });
    } catch {}
  };

  if (explicitPath) {
    const resolved = resolve(explicitPath);
    const mod = await import(pathToFileURL(resolved).href);
    return [{ mod, resolvedFrom: resolved }];
  }

  const startDirs = [process.cwd()];
  let cur = process.cwd();
  for (let i = 0; i < 6; i++) {
    const parent = dirname(cur);
    if (parent === cur) break;
    startDirs.push(parent);
    cur = parent;
  }

  const walkForNodeModules = async (root, maxDepth = 3) => {
    const found = [];
    const queue = [{ dir: root, depth: 0 }];
    const skip = new Set(["node_modules", ".git", ".next", "dist", "build", ".turbo", "out", "coverage"]);
    while (queue.length > 0) {
      const { dir, depth } = queue.shift();
      if (existsSync(join(dir, "node_modules"))) found.push(dir);
      if (depth >= maxDepth) continue;
      let entries;
      try {
        entries = await readdir(dir, { withFileTypes: true });
      } catch {
        continue;
      }
      for (const e of entries) {
        if (!e.isDirectory() || skip.has(e.name) || e.name.startsWith(".")) continue;
        queue.push({ dir: join(dir, e.name), depth: depth + 1 });
      }
    }
    return found;
  };

  const nestedDirs = await walkForNodeModules(process.cwd(), 3);
  const allDirs = [...new Set([...startDirs, ...nestedDirs])];

  for (const dir of allDirs) {
    const req = createRequire(join(dir, "package.json"));
    for (const pkg of candidates) {
      await tryRequire(req, pkg);
    }
  }
  return results;
}

function hasInstalledChromium(chromium) {
  try {
    const exe = typeof chromium.executablePath === "function" ? chromium.executablePath() : null;
    return Boolean(exe && existsSync(exe));
  } catch {
    return false;
  }
}

async function launchChromiumWithFallback(chromium, explicitExe = null) {
  if (explicitExe) return chromium.launch({ headless: true, executablePath: explicitExe });
  try {
    return await chromium.launch({ headless: true });
  } catch (err) {
    const systemBrowsers = [
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Chromium.app/Contents/MacOS/Chromium",
      "/usr/bin/google-chrome",
      "/usr/bin/chromium",
      "/usr/bin/chromium-browser",
    ];
    for (const exe of systemBrowsers) {
      if (existsSync(exe)) {
        return chromium.launch({ headless: true, executablePath: exe });
      }
    }
    throw err;
  }
}

async function loadPlaywright(explicitPath) {
  const candidates = await findAllProjectModules(["playwright", "playwright-core", "@playwright/test"], explicitPath);
  if (!candidates.length) {
    throw new Error(
      `Could not find "playwright" or "playwright-core" in ${process.cwd()} (or parent/child packages). ` +
        `Run from a workspace with Playwright installed or pass --playwright <path>.`,
    );
  }
  const usable = [];
  for (const c of candidates) {
    const chromium = c.mod.chromium ?? c.mod.default?.chromium;
    if (chromium) usable.push({ chromium, resolvedFrom: c.resolvedFrom, hasBin: hasInstalledChromium(chromium) });
  }
  const best = usable.find((u) => u.hasBin) || usable[0];
  if (!best) throw new Error(`Loaded Playwright candidates, but none exported chromium.`);
  return { chromium: best.chromium, resolvedFrom: best.resolvedFrom };
}

async function loadAxe() {
  const found = await findAllProjectModules(["@axe-core/playwright"]);
  for (const f of found) {
    const AxeBuilder = f.mod.AxeBuilder ?? f.mod.default?.AxeBuilder ?? f.mod.default;
    if (typeof AxeBuilder === "function") return { AxeBuilder, resolvedFrom: f.resolvedFrom };
  }
  return null;
}

// ---------------------------------------------------------------------------
// 3. CLS Observer Init Script
// ---------------------------------------------------------------------------

function clsInitScript() {
  window.__uiCraftCls = { value: 0, shifts: [] };
  if (typeof PerformanceObserver === "undefined") return;
  try {
    const obs = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (!entry.hadRecentInput && typeof entry.value === "number") {
          window.__uiCraftCls.value += entry.value;
          window.__uiCraftCls.shifts.push({ value: Number(entry.value.toFixed(4)), startTimeMs: Math.round(entry.startTime) });
        }
      }
    });
    obs.observe({ type: "layout-shift", buffered: true });
  } catch {}
}

// ---------------------------------------------------------------------------
// 4. In-Page DOM Snapshot Collector (Geometry, Truncation, Occlusion, Structural)
// ---------------------------------------------------------------------------

function collectDomSnapshot(targetVw = 0) {
  const vw = targetVw > 0 ? targetVw : window.innerWidth;
  const vh = window.innerHeight;
  const round1 = (n) => Math.round(n * 10) / 10;

  const isVisible = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) < 0.05) return false;
    if (el.getAttribute("aria-hidden") === "true") return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    if (r.width <= 2 && r.height <= 2 && (cs.overflow === "hidden" || cs.clip !== "auto" || cs.clipPath !== "none")) return false;
    return true;
  };

  const getEffectiveOpacity = (el) => {
    let op = 1;
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const o = parseFloat(getComputedStyle(cur).opacity);
      if (!Number.isNaN(o)) op *= o;
      if (op < 0.05) return 0;
      cur = cur.parentElement;
    }
    return op;
  };

  const isDisabledOrHiddenAncestor = (el) => {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      if (cur.hasAttribute("disabled") || cur.getAttribute("aria-disabled") === "true" || cur.getAttribute("aria-hidden") === "true") return true;
      cur = cur.parentElement;
    }
    return false;
  };

  const colorCache = new Map();
  const cCanvas = document.createElement("canvas");
  cCanvas.width = 1;
  cCanvas.height = 1;
  const cCtx = cCanvas.getContext("2d", { willReadFrequently: true });
  const parseColor = (str) => {
    if (!str || str === "transparent") return { r: 0, g: 0, b: 0, a: 0 };
    if (colorCache.has(str)) return colorCache.get(str);
    let out = null;
    const m = str.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/i);
    if (m) {
      let a = 1;
      if (m[4] !== undefined) a = m[4].endsWith("%") ? parseFloat(m[4]) / 100 : parseFloat(m[4]);
      out = { r: Math.round(parseFloat(m[1])), g: Math.round(parseFloat(m[2])), b: Math.round(parseFloat(m[3])), a };
    } else if (cCtx) {
      cCtx.clearRect(0, 0, 1, 1);
      cCtx.fillStyle = "rgba(0,0,0,0)";
      cCtx.fillStyle = str;
      cCtx.fillRect(0, 0, 1, 1);
      const d = cCtx.getImageData(0, 0, 1, 1).data;
      out = { r: d[0], g: d[1], b: d[2], a: d[3] / 255 };
    }
    colorCache.set(str, out);
    return out;
  };

  const shortSel = (el) => {
    if (!el || !el.tagName) return "";
    let s = el.tagName.toLowerCase();
    if (el.id && /^[a-zA-Z0-9_-]{1,30}$/.test(el.id)) s += "#" + el.id;
    else if (typeof el.className === "string" && el.className.trim()) {
      const cls = el.className.trim().split(/\s+/).filter((c) => !c.includes(":") && c.length <= 24).slice(0, 2);
      if (cls.length) s += "." + cls.join(".");
    }
    return s;
  };

  const INTERACTIVE_SEL =
    'a[href], button, input:not([type="hidden"]), select, textarea, summary, [role="button"], [role="link"], [role="tab"], [role="menuitem"], [role="checkbox"], [role="radio"], [role="switch"], [role="combobox"], [role="option"], [tabindex]:not([tabindex="-1"])';

  const allEls = Array.from(document.body ? document.body.querySelectorAll("*") : []);
  const scrollHeightPx = Math.round(Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0));

  // 1. Horizontal overflow (against exact targetVw — defeats Chromium isMobile zoom-out)
  const horizontalOverflowPx = Math.max(
    0,
    Math.round(Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0, window.innerWidth) - vw),
  );

  // 2. Tablist horizontal clip
  let tablistOverflowPx = 0;
  const tablistTickets = [];
  for (const tl of document.querySelectorAll('[role="tablist"]')) {
    if (!isVisible(tl)) continue;
    const diff = Math.round(tl.scrollWidth - tl.clientWidth);
    if (diff > 2) {
      tablistOverflowPx = Math.max(tablistOverflowPx, diff);
      const r = tl.getBoundingClientRect();
      tablistTickets.push({
        kind: "tablist-clip",
        severity: "fail",
        selector: shortSel(tl),
        rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
        detail: `Tablist clips horizontally by +${diff}px (scrollWidth ${tl.scrollWidth} > clientWidth ${tl.clientWidth})`,
      });
    }
  }

  const textSamples = [];
  const truncationTickets = [];
  const silentClippedTickets = [];
  const brokenImages = [];
  const rawTokenTickets = [];
  const occlusionTickets = [];
  const unnamedTickets = [];
  const touchTickets = [];
  const svgTickets = [];
  const p1Tickets = [];
  const seenP1Keys = new Set();
  const pushP1 = (t) => {
    const k = `${t.kind}::${t.selector}::${t.rect ? `${Math.round(t.rect.x / 8)},${Math.round(t.rect.y / 8)}` : t.detail.slice(0, 30)}`;
    if (seenP1Keys.has(k)) return;
    seenP1Keys.add(k);
    p1Tickets.push({ severity: "p1", ...t });
  };

  const isMobile = vw <= 500;
  const RAW_TOKEN_RE = /\b(undefined|NaN|\[object Object\])\b/;
  const JARGON_PATTERNS = [
    { re: /\b[a-z][a-z0-9_-]*\.[a-z][a-z0-9_-]*\.[a-z][a-z0-9_-]*\b/, why: "raw RPC/method slug" },
    { re: /\b[a-z][a-z0-9_-]+@\d+\.\d+\.\d+\b/, why: "raw package@version string" },
    { re: /\b(GET|POST|PUT|PATCH|DELETE)\s+(GET|POST|PUT|PATCH|DELETE)\b/, why: "raw HTTP verb dump" },
    { re: /\b(America|Europe|Asia|Pacific|Australia)\/[A-Z][a-zA-Z_]+\b/, why: "raw IANA timezone slug" },
    { re: /\b(zero-egress|provider failed|completed\s*[·•-]\s*withheld)\b/i, why: "internal engineering jargon" },
  ];

  // Neutral structural & density context collectors
  const styleTuples = new Map();
  const componentShapes = new Map();
  const badgeTextCounts = new Map();
  const layoutSigParts = [];
  let structuralElementCount = 0;
  let interactiveCount = 0;
  let borderedBoxCount = 0;
  let totalVisibleTextLen = 0;
  let maxBoxNesting = 0;
  let deepestBoxSample = null;
  const solidPrimaryCtas = [];
  const mobileInteractiveRects = [];
  const foldBadges = [];

  const isBorderedCard = (el, cs, r) => {
    if (r.width < 110 || r.height < 42 || el.matches(INTERACTIVE_SEL)) return false;
    const bTop = parseFloat(cs.borderTopWidth) || 0;
    const bLeft = parseFloat(cs.borderLeftWidth) || 0;
    const bRight = parseFloat(cs.borderRightWidth) || 0;
    const bBot = parseFloat(cs.borderBottomWidth) || 0;
    const bAlpha = parseColor(cs.borderTopColor)?.a ?? 0;
    const hasFullBorder = bTop > 0 && bRight > 0 && bBot > 0 && bLeft > 0 && bAlpha > 0.05;
    const hasCardRadius = (parseFloat(cs.borderRadius) || 0) >= 6;
    return hasFullBorder && hasCardRadius;
  };

  const countBoxAncestors = (el) => {
    let depth = 0;
    let cur = el.parentElement;
    while (cur && cur !== document.body && cur.nodeType === 1) {
      const pcs = getComputedStyle(cur);
      const pr = cur.getBoundingClientRect();
      if (isBorderedCard(cur, pcs, pr)) depth++;
      cur = cur.parentElement;
    }
    return depth;
  };

  const pageBgC = parseColor(getComputedStyle(document.body || document.documentElement).backgroundColor) || { r: 255, g: 255, b: 255, a: 1 };
  const colorDist = (a, b) => Math.hypot((a.r || 0) - (b.r || 0), (a.g || 0) - (b.g || 0), (a.b || 0) - (b.b || 0));
  const rgbSat = (c) => {
    const mx = Math.max(c.r, c.g, c.b);
    const mn = Math.min(c.r, c.g, c.b);
    return mx === 0 ? 0 : (mx - mn) / mx;
  };

  const findOccluder = (el, r) => {
    const cx = Math.min(vw - 2, Math.max(2, r.left + r.width / 2));
    const cy = Math.min(vh - 2, Math.max(2, r.top + r.height / 2));
    if (cy < 0 || cy > vh || cx < 0 || cx > vw) return null;
    const stack = document.elementsFromPoint(cx, cy);
    if (!stack.length) return null;
    const top = stack[0];
    if (top === el || el.contains(top) || top.contains(el)) return null;
    if (top.tagName === "LABEL" && (top.control === el || top.contains(el))) return null;
    if (!stack.includes(el)) return null;
    if (parseFloat(getComputedStyle(top).opacity) < 0.05) return null;

    // Exempt scrollable mid-page content temporarily sitting under a fixed bottom nav bar (e.g. mobile tabbar)
    // unless the control is near the bottom of the document where scrolling still cannot uncover it.
    let fixedAnc = top;
    while (fixedAnc && fixedAnc !== document.body && fixedAnc.nodeType === 1) {
      const fpos = getComputedStyle(fixedAnc).position;
      if (fpos === "fixed" || fpos === "sticky") {
        const fr = fixedAnc.getBoundingClientRect();
        const isBottomChrome = fr.bottom >= vh - 4 && fr.top >= vh * 0.72 && fr.height <= vh * 0.28;
        if (isBottomChrome && scrollHeightPx > vh + 20) {
          const docBottomOfEl = r.bottom + window.scrollY;
          if (docBottomOfEl < scrollHeightPx - fr.height - 8) return null;
        }
        break;
      }
      fixedAnc = fixedAnc.parentElement;
    }
    return top;
  };

  for (const el of allEls) {
    const tag = el.tagName;
    if (tag === "SCRIPT" || tag === "STYLE" || tag === "NOSCRIPT" || tag === "META" || tag === "LINK" || tag === "BR" || tag === "HR") continue;
    if (!isVisible(el)) continue;

    const r = el.getBoundingClientRect();
    const inFold = r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
    const cs = getComputedStyle(el);

    if (tag === "IMG") {
      if (el.complete && el.naturalWidth === 0 && r.width >= 8 && r.height >= 8) {
        brokenImages.push({
          kind: "broken-image",
          severity: "fail",
          selector: shortSel(el),
          rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          detail: `Broken visible image (naturalWidth=0): ${(el.getAttribute("src") || "").slice(0, 80)}`,
        });
      }
      continue;
    }

    // Neutral structural regularity & card/badge context (in fold)
    if (inFold && r.width >= 12 && r.height >= 8 && r.width < vw * 0.99) {
      structuralElementCount++;
      const fFam = (cs.fontFamily || "").split(",")[0].replace(/['"]/g, "").trim().toLowerCase().slice(0, 18);
      const fSz = Math.round((parseFloat(cs.fontSize) || 14) / 2) * 2;
      const fWt = Math.round((parseInt(cs.fontWeight, 10) || 400) / 100) * 100;
      const fgC = parseColor(cs.color) || { r: 0, g: 0, b: 0, a: 1 };
      const bgC = parseColor(cs.backgroundColor) || { r: 0, g: 0, b: 0, a: 0 };
      const q = (v) => Math.round(v / 24);
      const fgKey = `${q(fgC.r)},${q(fgC.g)},${q(fgC.b)}`;
      const bgKey = bgC.a < 0.05 ? "tr" : `${q(bgC.r)},${q(bgC.g)},${q(bgC.b)}`;
      const rad = Math.round((parseFloat(cs.borderRadius) || 0) / 4) * 4;
      const bTop = parseFloat(cs.borderTopWidth) || 0;
      const bLeft = parseFloat(cs.borderLeftWidth) || 0;
      const bRight = parseFloat(cs.borderRightWidth) || 0;
      const bBot = parseFloat(cs.borderBottomWidth) || 0;
      const hasBdr = (bTop > 0 || bLeft > 0) && (parseColor(cs.borderTopColor)?.a ?? 0) > 0.05 ? 1 : 0;

      if (isBorderedCard(el, cs, r)) {
        borderedBoxCount++;
        const depth = 1 + countBoxAncestors(el);
        if (depth > maxBoxNesting) {
          maxBoxNesting = depth;
          deepestBoxSample = {
            selector: shortSel(el),
            rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          };
        }
      }

      const tuple = `${fFam}|${fSz}|${fWt}|${fgKey}|${bgKey}|${rad}|${hasBdr}`;
      styleTuples.set(tuple, (styleTuples.get(tuple) || 0) + 1);
      const shapeKey = `${tag}|${Math.round(r.width / 24)}x${Math.round(r.height / 16)}|${tuple}`;
      componentShapes.set(shapeKey, (componentShapes.get(shapeKey) || 0) + 1);
      if (layoutSigParts.length < 600) {
        layoutSigParts.push(`${tag}:${Math.round(r.width / 24)}:${Math.round(r.height / 16)}:${fSz}:${rad}:${hasBdr}`);
      }
    }

    // Direct text node analysis
    let directText = "";
    for (const n of el.childNodes) {
      if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim()) directText += " " + n.nodeValue.trim();
    }
    directText = directText.trim();

    if (directText) totalVisibleTextLen += directText.length;

    if (directText && inFold) {
      const fSz = parseFloat(cs.fontSize) || 14;

      // Badge/pill repetition & badge-in-heading detection
      if (!el.matches(INTERACTIVE_SEL) && r.height >= 16 && r.height <= 30 && r.width <= 160 && directText.length <= 28) {
        const bgA = parseColor(cs.backgroundColor)?.a ?? 0;
        if (bgA > 0.05 && parseFloat(cs.borderRadius) >= 4) {
          badgeTextCounts.set(directText, (badgeTextCounts.get(directText) || 0) + 1);
          foldBadges.push({ text: directText, selector: shortSel(el), rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) } });
          if (el.closest("h1, h2, h3, h4")) {
            pushP1({
              kind: "badge-in-heading",
              selector: shortSel(el.closest("h1, h2, h3, h4")),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
              detail: `Status/count pill "${directText}" jammed inside a heading — adds micro-clutter; use subtle plain text count instead`,
            });
          }
        }
      }

      if (RAW_TOKEN_RE.test(directText) && tag !== "CODE" && tag !== "PRE") {
        rawTokenTickets.push({
          kind: "raw-token-leak",
          severity: "fail",
          selector: shortSel(el),
          rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          detail: `Raw JS token visible in UI: "${directText.slice(0, 60)}"`,
        });
      }

      // P1: Raw engineering jargon in consumer UI text (ignore <pre> and anything inside <details> except <summary>)
      if (tag !== "PRE" && (!el.closest("details") || el.closest("summary"))) {
        for (const jp of JARGON_PATTERNS) {
          const jm = directText.match(jp.re);
          if (jm) {
            pushP1({
              kind: "technical-jargon",
              selector: shortSel(el),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
              detail: `Technical jargon ("${jm[0]}" — ${jp.why}) shown directly in main UI copy; translate to plain language or tuck behind details`,
            });
            break;
          }
        }
      }

      // Truncation & Silent Clipping (P0 severe truncation + P1 sloppy label/title truncation like "Google C..." / "All spa...")
      const ovX = cs.overflowX;
      const isScrollable = ovX === "auto" || ovX === "scroll";
      if (!isScrollable && (ovX === "hidden" || ovX === "clip") && el.scrollWidth > el.clientWidth + 2 && el.clientWidth > 0) {
        const visibleRatio = el.clientWidth / el.scrollWidth;
        const estChars = Math.floor(directText.length * visibleRatio);
        const isCodeOrMono = tag === "CODE" || tag === "PRE" || /mono|courier/i.test(cs.fontFamily || "");
        if (cs.textOverflow === "ellipsis") {
          if (!isCodeOrMono && directText.length >= 6 && (estChars < 5 || (visibleRatio < 0.42 && estChars < 8))) {
            truncationTickets.push({
              kind: "severe-truncation",
              severity: "fail",
              selector: shortSel(el),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
              detail: `Severe ellipsis truncation (${Math.round(visibleRatio * 100)}% visible, ~${estChars} chars): "${directText.slice(0, 40)}"`,
            });
          } else if (!isCodeOrMono && directText.length <= 64 && visibleRatio < 0.94) {
            // P1: Any short UI title, nav item, card label, or subtitle awkwardly truncated with "..."
            pushP1({
              kind: "sloppy-truncation",
              selector: shortSel(el),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
              detail: `Label truncated to ${Math.round(visibleRatio * 100)}% width ("${directText.slice(0, 36)}") — card/column is too cramped`,
            });
          }
        } else if (r.width >= 20 && r.height >= 12) {
          silentClippedTickets.push({
            kind: "silent-clip",
            severity: "fail",
            selector: shortSel(el),
            rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
            detail: `Text silently clipped (+${el.scrollWidth - el.clientWidth}px, no ellipsis): "${directText.slice(0, 40)}"`,
          });
        }
      }

      // Collect text sample for Pixel-Sampled APCA
      const bgClip = cs.webkitBackgroundClip || cs.backgroundClip || "";
      const effOp = getEffectiveOpacity(el);
      if (
        !isDisabledOrHiddenAncestor(el) &&
        bgClip !== "text" &&
        effOp >= 0.15 &&
        r.width >= 6 &&
        r.height >= 6 &&
        textSamples.length < 180
      ) {
        const fg = parseColor(cs.color);
        if (fg && fg.a * effOp >= 0.15) {
          let textRect = r;
          try {
            const range = document.createRange();
            for (const n of el.childNodes) {
              if (n.nodeType === 3 && n.nodeValue.trim()) {
                range.selectNodeContents(n);
                const rr = range.getBoundingClientRect();
                if (rr.width >= 4 && rr.height >= 6) {
                  textRect = rr;
                  break;
                }
              }
            }
          } catch {}
          if (!findOccluder(el, textRect)) {
            textSamples.push({
              selector: shortSel(el),
              text: directText.slice(0, 45),
              fontSizePx: round1(fSz),
              fontWeight: parseInt(cs.fontWeight, 10) || 400,
              fg: { r: fg.r, g: fg.g, b: fg.b, a: fg.a * effOp },
              elRect: {
                x: Math.max(0, Math.round(r.left)),
                y: Math.max(0, Math.round(r.top)),
                w: Math.max(1, Math.round(Math.min(vw, r.right) - Math.max(0, r.left))),
                h: Math.max(1, Math.round(Math.min(vh, r.bottom) - Math.max(0, r.top))),
              },
              textRect: {
                x: Math.max(0, Math.round(textRect.left)),
                y: Math.max(0, Math.round(textRect.top)),
                w: Math.max(1, Math.round(Math.min(vw, textRect.right) - Math.max(0, textRect.left))),
                h: Math.max(1, Math.round(Math.min(vh, textRect.bottom) - Math.max(0, textRect.top))),
              },
            });
          }
        }
      }
    }

    // Interactive element verification
    const isInteractive = el.matches(INTERACTIVE_SEL);
    if (isInteractive) interactiveCount++;

    if (isInteractive && inFold && !isDisabledOrHiddenAncestor(el)) {
      if (r.width >= 10 && r.height >= 10 && occlusionTickets.length < 15) {
        const occ = findOccluder(el, r);
        if (occ) {
          occlusionTickets.push({
            kind: "occluded-control",
            severity: "fail",
            selector: shortSel(el),
            rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
            detail: `Interactive control "${(el.textContent || el.getAttribute("aria-label") || shortSel(el)).trim().slice(0, 30)}" occluded at center by ${shortSel(occ)}`,
          });
        }
      }

      const accName = (
        el.getAttribute("aria-label") ||
        el.getAttribute("title") ||
        el.getAttribute("placeholder") ||
        el.textContent ||
        el.value ||
        ""
      ).trim();
      const labelledBy = el.getAttribute("aria-labelledby");
      const hasImgAlt = el.querySelector("img[alt]:not([alt='']), svg title");
      const hasForLabel = el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      const wrappedInLabel = el.closest("label");
      if (!accName && !labelledBy && !hasImgAlt && !hasForLabel && !wrappedInLabel && r.width >= 10 && r.height >= 10 && unnamedTickets.length < 15) {
        unnamedTickets.push({
          kind: "unnamed-control",
          severity: "fail",
          selector: shortSel(el),
          rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          detail: `Interactive <${tag.toLowerCase()}> has no accessible name`,
        });
      }

      // Track solid filled high-salience primary CTA buttons (for P1 competing-primary-ctas check)
      if ((tag === "BUTTON" || tag === "A" || el.getAttribute("role") === "button") && !el.closest('[role="tablist"], nav') && r.width >= 56 && r.height >= 26 && r.width <= 360) {
        const bgC = parseColor(cs.backgroundColor);
        const fgC = parseColor(cs.color);
        if (bgC && fgC && bgC.a >= 0.85) {
          const bgLum = (0.2126 * bgC.r + 0.7152 * bgC.g + 0.0722 * bgC.b) / 255;
          const fgLum = (0.2126 * fgC.r + 0.7152 * fgC.g + 0.0722 * fgC.b) / 255;
          const distFromPage = colorDist(bgC, pageBgC);
          // High-salience filled button: dark/saturated fill with light text, clearly distinct from page background
          const isLoudFill = distFromPage >= 110 && (rgbSat(bgC) >= 0.28 || bgLum <= 0.25) && fgLum >= 0.75;
          if (isLoudFill && accName) {
            solidPrimaryCtas.push({
              label: accName.slice(0, 28),
              selector: shortSel(el),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
            });
          }
        }
      }

      if (isMobile) {
        const isInlineTextLink = tag === "A" && !!el.closest("p, li, dd, blockquote, article");
        let effW = r.width;
        let effH = r.height;
        if (tag === "INPUT" && (el.type === "checkbox" || el.type === "radio")) {
          const lbl = wrappedInLabel || hasForLabel;
          if (lbl && isVisible(lbl)) {
            const lr = lbl.getBoundingClientRect();
            effW = Math.max(effW, lr.width);
            effH = Math.max(effH, lr.height);
          }
        }
        if (!isInlineTextLink) {
          if (!el.closest("nav, [role='tablist']")) {
            mobileInteractiveRects.push({ label: accName.slice(0, 24) || shortSel(el), selector: shortSel(el), r, effW, effH });
          }
          if ((effW < 23.5 || effH < 23.5) && touchTickets.length < 20) {
            touchTickets.push({
              kind: "small-touch-target",
              severity: "fail",
              selector: shortSel(el),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
              detail: `Mobile target ${Math.round(effW)}×${Math.round(effH)}px < 24×24px minimum ("${accName.slice(0, 24)}")`,
            });
          } else if (tag === "BUTTON" && effH < 36 && r.width >= 44) {
            pushP1({
              kind: "cramped-mobile-button",
              selector: shortSel(el),
              rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
              detail: `Cramped mobile button "${accName.slice(0, 24)}" (${Math.round(effH)}px tall < 36px thumb-comfort target)`,
            });
          }
        }
      }
    } else if (!isInteractive && inFold && cs.cursor === "pointer" && tag !== "LABEL" && !el.closest(INTERACTIVE_SEL + ", label, svg")) {
      // P1: non-semantic clickable row/card with cursor:pointer (dedupe CSS cursor inheritance from parent)
      const parentHasPointer = el.parentElement && getComputedStyle(el.parentElement).cursor === "pointer";
      if (!parentHasPointer && r.width >= 20 && r.height >= 16 && (directText || r.width * r.height >= 400)) {
        pushP1({
          kind: "keyboard-dead-clickable",
          selector: shortSel(el),
          rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          detail: `Clickable <${tag.toLowerCase()}> has cursor:pointer but no keyboard tabindex or ARIA role ("${(el.textContent || "").trim().slice(0, 28)}")`,
        });
      }
    }

    // SVG text overlap & bounds clipping
    if (tag === "svg" && inFold && r.width >= 40 && r.height >= 40) {
      const tNodes = Array.from(el.querySelectorAll("text")).filter((t) => {
        const tr = t.getBoundingClientRect();
        return tr.width > 1 && tr.height > 1 && (t.textContent || "").trim().length > 0;
      });
      const tRects = tNodes.map((t) => ({ t, r: t.getBoundingClientRect() }));
      for (let i = 0; i < tRects.length; i++) {
        const a = tRects[i].r;
        if (a.left < r.left - 3 || a.right > r.right + 3 || a.top < r.top - 3 || a.bottom > r.bottom + 3) {
          if (svgTickets.length < 10) {
            svgTickets.push({
              kind: "svg-text-clip",
              severity: "fail",
              selector: shortSel(el),
              rect: { x: Math.round(a.left), y: Math.round(a.top), w: Math.round(a.width), h: Math.round(a.height) },
              detail: `SVG text "${(tRects[i].t.textContent || "").trim().slice(0, 24)}" clips outside SVG bounds`,
            });
          }
        }
        for (let j = i + 1; j < tRects.length; j++) {
          const b = tRects[j].r;
          const ix = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
          const iy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
          if (ix * iy > 12 && svgTickets.length < 10) {
            svgTickets.push({
              kind: "svg-text-overlap",
              severity: "fail",
              selector: shortSel(el),
              rect: {
                x: Math.round(Math.min(a.left, b.left)),
                y: Math.round(Math.min(a.top, b.top)),
                w: Math.round(Math.max(a.right, b.right) - Math.min(a.left, b.left)),
                h: Math.round(Math.max(a.bottom, b.bottom) - Math.min(a.top, b.top)),
              },
              detail: `SVG labels overlap: "${(tRects[i].t.textContent || "").trim().slice(0, 16)}" & "${(tRects[j].t.textContent || "").trim().slice(0, 16)}"`,
            });
          }
        }
      }
    }
  }

  // Page-level P1 Visual Complexity Detectors (concrete, non-Goodhartable structural signals)
  // 1) Competing solid primary CTAs shouting for attention in one fold
  if (solidPrimaryCtas.length >= 3) {
    pushP1({
      kind: "competing-primary-ctas",
      selector: solidPrimaryCtas[0].selector,
      rect: solidPrimaryCtas[0].rect,
      detail: `${solidPrimaryCtas.length} solid filled primary CTA buttons compete in one viewport (${solidPrimaryCtas.slice(0, 5).map((b) => `"${b.label}"`).join(", ")}) — pick 1 primary CTA and demote the rest to secondary/ghost`,
    });
  }

  // 2) Deep box-in-box nesting (>= 3 bordered card layers)
  if (maxBoxNesting >= 3 && deepestBoxSample) {
    pushP1({
      kind: "deep-box-nesting",
      selector: deepestBoxSample.selector,
      rect: deepestBoxSample.rect,
      detail: `Boxes nested ${maxBoxNesting} borders deep — flatten inner borders and use spacing/typography to reduce visual noise`,
    });
  }

  // 3) Stacked horizontal control bars (tablists / segmented bars / filter rows) above main content
  const controlStrips = [];
  for (const strip of document.querySelectorAll('[role="tablist"], [role="toolbar"], .tabs, .seg, .segmented, .as-toolbar, .as-subbar')) {
    if (!isVisible(strip)) continue;
    const sr = strip.getBoundingClientRect();
    if (sr.top >= 0 && sr.bottom <= vh * 0.55 && sr.width >= 100 && sr.height >= 24 && sr.height <= 72) {
      // Dedupe strips on the same horizontal band (within 12px Y)
      if (!controlStrips.some((y) => Math.abs(y - sr.top) < 16)) {
        controlStrips.push(Math.round(sr.top));
      }
    }
  }
  if (controlStrips.length >= 3) {
    pushP1({
      kind: "stacked-chrome-layers",
      selector: "main",
      rect: { x: 16, y: Math.min(...controlStrips), w: Math.min(vw - 32, 600), h: Math.max(...controlStrips) - Math.min(...controlStrips) + 40 },
      detail: `${controlStrips.length} stacked control/tab bars above the fold — consolidate toolbars so content starts higher with less chrome`,
    });
  }

  // 4) Crowded adjacent mobile tap targets (< 6px gap between sibling buttons in same row)
  if (isMobile) {
    let crowdedPairs = 0;
    for (let i = 0; i < mobileInteractiveRects.length && crowdedPairs < 3; i++) {
      for (let j = i + 1; j < mobileInteractiveRects.length && crowdedPairs < 3; j++) {
        const a = mobileInteractiveRects[i].r;
        const b = mobileInteractiveRects[j].r;
        if (Math.abs(a.top - b.top) > 12) continue;
        const hGap = Math.max(b.left - a.right, a.left - b.right);
        if (hGap >= 0 && hGap < 6 && Math.min(a.width, b.width) >= 20) {
          crowdedPairs++;
          pushP1({
            kind: "crowded-mobile-pair",
            selector: mobileInteractiveRects[i].selector,
            rect: { x: Math.round(Math.min(a.left, b.left)), y: Math.round(Math.min(a.top, b.top)), w: Math.round(Math.max(a.right, b.right) - Math.min(a.left, b.left)), h: Math.round(Math.max(a.bottom, b.bottom) - Math.min(a.top, b.top)) },
            detail: `Tightly packed mobile buttons ("${mobileInteractiveRects[i].label}" & "${mobileInteractiveRects[j].label}", ${Math.round(hGap)}px gap < 6px)`,
          });
        }
      }
    }
  }

  let repeatedShapeEls = 0;
  for (const v of componentShapes.values()) if (v >= 3) repeatedShapeEls += v;
  const repeatedBadges = [...badgeTextCounts.entries()].filter(([, c]) => c >= 3).sort((a, b) => b[1] - a[1]).slice(0, 8);

  return {
    vw,
    vh,
    scrollHeightPx,
    viewportScreens: Number((scrollHeightPx / Math.max(1, vh)).toFixed(2)),
    horizontalOverflowPx,
    tablistOverflowPx,
    totalVisibleTextLen,
    interactiveCount,
    borderedBoxCount,
    maxBoxNesting,
    solidPrimaryCtaCount: solidPrimaryCtas.length,
    stackedChromeLayers: controlStrips.length,
    repeatedBadges,
    textSamples,
    tickets: {
      tablist: tablistTickets,
      truncation: truncationTickets,
      silentClip: silentClippedTickets,
      brokenImages,
      rawTokens: rawTokenTickets,
      occlusion: occlusionTickets,
      unnamed: unnamedTickets,
      touch: touchTickets,
      svg: svgTickets,
      p1: p1Tickets,
    },
    structural: {
      elementCount: structuralElementCount,
      uniqueStyleTuples: styleTuples.size,
      styleTupleRatio: structuralElementCount ? Number((styleTuples.size / structuralElementCount).toFixed(3)) : 0,
      componentReusePct: structuralElementCount ? Number(((repeatedShapeEls / structuralElementCount) * 100).toFixed(1)) : 0,
      layoutSig: layoutSigParts.join(";"),
    },
    cls: Number((window.__uiCraftCls?.value ?? 0).toFixed(4)),
  };
}

// ---------------------------------------------------------------------------
// 5. Pixel-Sampled APCA + Annotated Defect Overlay Renderer
// ---------------------------------------------------------------------------

async function runPixelApcaAndAnnotate(browser, pngBuffer, textSamples, ticketsToAnnotate = [], shouldAnnotate = true) {
  const scratch = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  try {
    const b64 = pngBuffer.toString("base64");
    const result = await scratch.evaluate(
      async ({ b64Png, samples, boxes, doAnnotate }) => {
        const img = new Image();
        img.src = "data:image/png;base64," + b64Png;
        await img.decode();
        const W = img.naturalWidth;
        const H = img.naturalHeight;
        const canvas = document.createElement("canvas");
        canvas.width = W;
        canvas.height = H;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(img, 0, 0);
        const imgData = ctx.getImageData(0, 0, W, H).data;

        const sRGBtoY = (r, g, b) => {
          const lin = (c) => Math.pow(Math.max(0, Math.min(255, c)) / 255, 2.4);
          return 0.2126729 * lin(r) + 0.7151522 * lin(g) + 0.0721750 * lin(b);
        };
        const softClamp = (Y) => (Y > 0.022 ? Y : Y + Math.pow(0.022 - Y, 1.414));
        const calcApca = (txt, bg) => {
          const Yt = softClamp(sRGBtoY(txt[0], txt[1], txt[2]));
          const Yb = softClamp(sRGBtoY(bg[0], bg[1], bg[2]));
          if (Math.abs(Yb - Yt) < 0.0005) return 0;
          if (Yb > Yt) {
            const s = (Math.pow(Yb, 0.56) - Math.pow(Yt, 0.57)) * 1.14;
            return s < 0.1 ? 0 : Number(((s - 0.027) * 100).toFixed(1));
          }
          const s = (Math.pow(Yb, 0.65) - Math.pow(Yt, 0.62)) * 1.14;
          return s > -0.1 ? 0 : Number(((s + 0.027) * 100).toFixed(1));
        };
        const getThreshold = (sz, wt) => {
          const eff = sz + (wt >= 700 ? 6 : wt >= 600 ? 3 : wt <= 300 ? -2 : 0);
          if (eff >= 36) return { hardFloor: 35, advisory: 45 };
          if (eff >= 24) return { hardFloor: 42, advisory: 52 };
          if (eff >= 18) return { hardFloor: 48, advisory: 60 };
          if (eff >= 15) return { hardFloor: 52, advisory: 65 };
          return { hardFloor: 55, advisory: 75 };
        };

        const pxAt = (x, y) => {
          const cx = Math.max(0, Math.min(W - 1, x));
          const cy = Math.max(0, Math.min(H - 1, y));
          const o = (cy * W + cx) * 4;
          return [imgData[o], imgData[o + 1], imgData[o + 2]];
        };
        const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

        let checked = 0;
        let failCount = 0;
        let advisoryCount = 0;
        let minAbsLc = 108;
        const apcaTickets = [];

        for (const s of samples) {
          const tr = s.textRect;
          const er = s.elRect;
          const fgArr = [s.fg.r, s.fg.g, s.fg.b];
          const bgCandidates = [];
          const x0 = Math.max(0, tr.x - 2);
          const y0 = Math.max(0, tr.y - 2);
          const x1 = Math.min(W - 1, tr.x + tr.w + 2);
          const y1 = Math.min(H - 1, tr.y + tr.h + 2);
          const stepX = Math.max(1, Math.floor((x1 - x0) / 16));
          const stepY = Math.max(1, Math.floor((y1 - y0) / 8));

          for (let x = x0; x <= x1; x += stepX) bgCandidates.push(pxAt(x, y0), pxAt(x, y1));
          for (let y = y0; y <= y1; y += stepY) bgCandidates.push(pxAt(x0, y), pxAt(x1, y));
          for (let y = tr.y; y < tr.y + tr.h; y += Math.max(2, stepY)) {
            for (let x = tr.x; x < tr.x + tr.w; x += Math.max(2, stepX)) {
              const p = pxAt(x, y);
              if (dist(p, fgArr) > 26) bgCandidates.push(p);
            }
          }

          const buckets = new Map();
          for (const p of bgCandidates) {
            if (dist(p, fgArr) < 18) continue;
            const k = `${p[0] >> 4},${p[1] >> 4},${p[2] >> 4}`;
            const b = buckets.get(k) || { cnt: 0, r: 0, g: 0, b: 0 };
            b.cnt++; b.r += p[0]; b.g += p[1]; b.b += p[2];
            buckets.set(k, b);
          }

          let bgRgb;
          if (buckets.size === 0) {
            bgRgb = bgCandidates[0] || pxAt(er.x, er.y);
          } else {
            let best = null;
            for (const b of buckets.values()) if (!best || b.cnt > best.cnt) best = b;
            bgRgb = [Math.round(best.r / best.cnt), Math.round(best.g / best.cnt), Math.round(best.b / best.cnt)];
          }

          const a = s.fg.a ?? 1;
          const effFg = [
            Math.round(fgArr[0] * a + bgRgb[0] * (1 - a)),
            Math.round(fgArr[1] * a + bgRgb[1] * (1 - a)),
            Math.round(fgArr[2] * a + bgRgb[2] * (1 - a)),
          ];

          let lc = calcApca(effFg, bgRgb);
          let absLc = Math.abs(lc);
          if (absLc < 55) {
            let bestStrokeLc = lc;
            for (let y = tr.y; y < tr.y + tr.h; y += Math.max(1, Math.floor(tr.h / 8))) {
              for (let x = tr.x; x < tr.x + tr.w; x += Math.max(1, Math.floor(tr.w / 18))) {
                const cand = calcApca(pxAt(x, y), bgRgb);
                if (Math.abs(cand) > Math.abs(bestStrokeLc)) bestStrokeLc = cand;
              }
            }
            if (Math.abs(bestStrokeLc) > absLc + 12) {
              lc = bestStrokeLc;
              absLc = Math.abs(lc);
            }
          }

          const { hardFloor, advisory } = getThreshold(s.fontSizePx, s.fontWeight);
          checked++;
          if (absLc < minAbsLc) minAbsLc = absLc;

          if (absLc < hardFloor) {
            failCount++;
            apcaTickets.push({
              kind: "apca-contrast",
              severity: "fail",
              selector: s.selector,
              rect: s.textRect,
              lc,
              hardFloor,
              fontSizePx: s.fontSizePx,
              fontWeight: s.fontWeight,
              detail: `Pixel APCA |Lc| ${absLc.toFixed(1)} < ${hardFloor} (${s.fontSizePx}px/${s.fontWeight}) on "${s.text}"${lc < 0 ? " — darken fill to rich ink w/ white text instead of bleaching to pale pastel" : ""}`,
            });
          } else if (absLc < advisory) {
            advisoryCount++;
          }
        }

        const jpgUrl = canvas.toDataURL("image/jpeg", 0.85);
        const jpgBytes = Math.round(((jpgUrl.length - "data:image/jpeg;base64,".length) * 3) / 4);
        const jpegBytesPerKpx = Number((jpgBytes / ((W * H) / 1000)).toFixed(2));

        // Visual Line Geometry (normalized to 720px width for scale-invariant border/divider bunching)
        const lw = Math.min(720, W);
        const lh = Math.max(1, Math.round((H * lw) / W));
        const lCanvas = document.createElement("canvas");
        lCanvas.width = lw; lCanvas.height = lh;
        const lCtx = lCanvas.getContext("2d", { willReadFrequently: true });
        lCtx.drawImage(img, 0, 0, lw, lh);
        const lRgba = lCtx.getImageData(0, 0, lw, lh).data;
        const lum = new Float32Array(lw * lh);
        for (let i = 0, p = 0; i < lum.length; i++, p += 4) {
          lum[i] = 0.2126 * lRgba[p] + 0.7152 * lRgba[p + 1] + 0.0722 * lRgba[p + 2];
        }
        const GRAD_TH = 7.5, SMOOTH_TH = 5.5;
        const rawH = [], rawV = [];
        for (let y = 1; y < lh - 1; y++) {
          let rs = -1;
          for (let x = 1; x < lw - 1; x++) {
            const idx = y * lw + x;
            const g = Math.abs(lum[idx] - lum[idx - lw]);
            const sm = Math.abs(lum[idx + 1] - lum[idx]) <= SMOOTH_TH && Math.abs(lum[idx - lw + 1] - lum[idx - lw]) <= SMOOTH_TH;
            if (g >= GRAD_TH && sm) { if (rs < 0) rs = x; }
            else if (rs >= 0) { if (x - rs >= 16) rawH.push({ pos: y, s: rs, e: x, len: x - rs }); rs = -1; }
          }
          if (rs >= 0 && lw - 1 - rs >= 16) rawH.push({ pos: y, s: rs, e: lw - 1, len: lw - 1 - rs });
        }
        for (let x = 1; x < lw - 1; x++) {
          let rs = -1;
          for (let y = 1; y < lh - 1; y++) {
            const idx = y * lw + x;
            const g = Math.abs(lum[idx] - lum[idx - 1]);
            const sm = Math.abs(lum[idx + lw] - lum[idx]) <= SMOOTH_TH && Math.abs(lum[idx + lw - 1] - lum[idx - 1]) <= SMOOTH_TH;
            if (g >= GRAD_TH && sm) { if (rs < 0) rs = y; }
            else if (rs >= 0) { if (y - rs >= 12) rawV.push({ pos: x, s: rs, e: y, len: y - rs }); rs = -1; }
          }
          if (rs >= 0 && lh - 1 - rs >= 12) rawV.push({ pos: x, s: rs, e: lh - 1, len: lh - 1 - rs });
        }
        const dedupeL = (raw) => {
          raw.sort((a, b) => a.pos - b.pos || a.s - b.s);
          const kept = [];
          for (const seg of raw) {
            let merged = false;
            for (let j = kept.length - 1; j >= 0; j--) {
              const k = kept[j];
              if (seg.pos - k.pos > 2) break;
              const ov = Math.min(seg.e, k.e) - Math.max(seg.s, k.s);
              if (ov >= Math.min(seg.len, k.len) * 0.55) {
                k.s = Math.min(k.s, seg.s); k.e = Math.max(k.e, seg.e); k.len = k.e - k.s; merged = true; break;
              }
            }
            if (!merged) kept.push({ ...seg, bunched: false });
          }
          const byP = new Map();
          for (const k of kept) { const a = byP.get(k.pos) || []; a.push(k); byP.set(k.pos, a); }
          const out = [];
          for (const a of byP.values()) {
            a.sort((x, y) => x.s - y.s);
            let cur = a[0];
            for (let i = 1; i < a.length; i++) {
              if (a[i].s - cur.e <= 4) { cur.e = Math.max(cur.e, a[i].e); cur.len = cur.e - cur.s; }
              else { out.push(cur); cur = a[i]; }
            }
            out.push(cur);
          }
          return out;
        };
        const HLines = dedupeL(rawH);
        const VLines = dedupeL(rawV);
        const intersections = [];
        for (const h of HLines) {
          for (const v of VLines) {
            if (v.pos >= h.s - 4 && v.pos <= h.e + 4 && h.pos >= v.s - 4 && h.pos <= v.e + 4) {
              intersections.push({ x: v.pos, y: h.pos });
            }
          }
        }
        const bunchAxis = (lines) => {
          let pairs = 0, ovPx = 0, maxStack = 0;
          lines.sort((a, b) => a.pos - b.pos);
          for (let i = 0; i < lines.length; i++) {
            let stack = 1;
            for (let j = i + 1; j < lines.length; j++) {
              const gap = lines[j].pos - lines[i].pos;
              if (gap > 32) break;
              const ov = Math.min(lines[i].e, lines[j].e) - Math.max(lines[i].s, lines[j].s);
              if (ov >= 14) {
                stack++;
                if (gap >= 3 && gap <= 18) { pairs++; ovPx += ov; lines[i].bunched = true; lines[j].bunched = true; }
              }
            }
            if (stack > maxStack) maxStack = stack;
          }
          return { pairs, ovPx, maxStack };
        };
        const hb = bunchAxis(HLines), vb = bunchAxis(VLines);
        const lineCount = HLines.length + VLines.length;
        const totalLinePx = HLines.reduce((s, l) => s + l.len, 0) + VLines.reduce((s, l) => s + l.len, 0);
        const bunchedCount = HLines.filter((l) => l.bunched).length + VLines.filter((l) => l.bunched).length;
        const lineMetrics = {
          lineCount,
          lineDensityPxPerKpx: Number((totalLinePx / ((lw * lh) / 1000)).toFixed(2)),
          intersectionCount: intersections.length,
          parallelBunchPairs: hb.pairs + vb.pairs,
          parallelBunchPxPerKpx: Number(((hb.ovPx + vb.ovPx) / ((lw * lh) / 1000)).toFixed(2)),
          maxParallelStack: Math.max(hb.maxStack, vb.maxStack),
          bunchedLinePct: lineCount ? Number(((bunchedCount / lineCount) * 100).toFixed(1)) : 0,
        };

        let linesOverlayB64 = null;
        if (doAnnotate && (lineMetrics.parallelBunchPairs >= 50 || lineMetrics.maxParallelStack >= 9)) {
          lCtx.fillStyle = "rgba(8, 10, 16, 0.58)";
          lCtx.fillRect(0, 0, lw, lh);
          lCtx.lineWidth = 1.4;
          lCtx.strokeStyle = "rgba(56, 189, 248, 0.85)";
          lCtx.beginPath();
          for (const h of HLines) if (!h.bunched) { lCtx.moveTo(h.s, h.pos + 0.5); lCtx.lineTo(h.e, h.pos + 0.5); }
          for (const v of VLines) if (!v.bunched) { lCtx.moveTo(v.pos + 0.5, v.s); lCtx.lineTo(v.pos + 0.5, v.e); }
          lCtx.stroke();
          lCtx.lineWidth = 1.8;
          lCtx.strokeStyle = "rgba(244, 63, 94, 0.96)";
          lCtx.beginPath();
          for (const h of HLines) if (h.bunched) { lCtx.moveTo(h.s, h.pos + 0.5); lCtx.lineTo(h.e, h.pos + 0.5); }
          for (const v of VLines) if (v.bunched) { lCtx.moveTo(v.pos + 0.5, v.s); lCtx.lineTo(v.pos + 0.5, v.e); }
          lCtx.stroke();
          lCtx.fillStyle = "rgba(251, 191, 36, 0.95)";
          for (const pt of intersections.slice(0, 600)) lCtx.fillRect(pt.x - 1.5, pt.y - 1.5, 3, 3);
          linesOverlayB64 = lCanvas.toDataURL("image/png").replace(/^data:image\/png;base64,/, "");
        }

        let annotatedB64 = null;
        const allBoxes = [...boxes, ...apcaTickets.slice(0, 12)];
        if (doAnnotate && allBoxes.length > 0) {
          ctx.lineWidth = 2.5;
          ctx.font = "bold 12px monospace";
          allBoxes.slice(0, 24).forEach((t, idx) => {
            const r = t.rect;
            if (!r) return;
            const color = t.severity === "fail" ? "#ef4444" : "#f59e0b";
            ctx.strokeStyle = color;
            ctx.fillStyle = t.severity === "fail" ? "rgba(239, 68, 68, 0.14)" : "rgba(245, 158, 11, 0.12)";
            ctx.fillRect(r.x - 2, r.y - 2, r.w + 4, r.h + 4);
            ctx.strokeRect(r.x - 2, r.y - 2, r.w + 4, r.h + 4);
            const tag = `#${idx + 1}`;
            const tw = ctx.measureText(tag).width + 8;
            const ty = Math.max(16, r.y - 4);
            ctx.fillStyle = color;
            ctx.fillRect(r.x - 2, ty - 14, tw, 16);
            ctx.fillStyle = "#ffffff";
            ctx.fillText(tag, r.x + 2, ty - 2);
          });
          annotatedB64 = canvas.toDataURL("image/png").replace(/^data:image\/png;base64,/, "");
        }

        apcaTickets.sort((a, b) => Math.abs(a.lc) - Math.abs(b.lc));
        return {
          apca: {
            checkedCount: checked,
            failCount,
            advisoryCount,
            minAbsLc: checked ? Number(minAbsLc.toFixed(1)) : null,
            tickets: apcaTickets.slice(0, 15),
          },
          jpegBytesPerKpx,
          lineMetrics,
          linesOverlayB64,
          annotatedB64,
        };
      },
      { b64Png: b64, samples: textSamples, boxes: ticketsToAnnotate, doAnnotate: shouldAnnotate },
    );

    return {
      ...result,
      annotatedPng: result.annotatedB64 ? Buffer.from(result.annotatedB64, "base64") : null,
      linesOverlayPng: result.linesOverlayB64 ? Buffer.from(result.linesOverlayB64, "base64") : null,
    };
  } finally {
    await scratch.close();
  }
}

// ---------------------------------------------------------------------------
// 6. Pixel-Diff Keyboard Focus Visibility Probe
// ---------------------------------------------------------------------------

async function probeKeyboardFocusVisibility(browser, page, maxSteps = 5) {
  const scratch = await browser.newPage({ viewport: { width: 400, height: 200 } });
  const tickets = [];
  let tested = 0;
  let visibleCount = 0;

  try {
    await page.evaluate(() => {
      if (document.activeElement && document.activeElement !== document.body) {
        try { document.activeElement.blur(); } catch {}
      }
      window.scrollTo(0, 0);
    });
    await page.waitForTimeout(80);
    const baseB64 = (await page.screenshot({ type: "png" })).toString("base64");
    const seen = new Set();

    for (let step = 0; step < maxSteps * 2 && tested < maxSteps; step++) {
      await page.keyboard.press("Tab");
      await page.waitForTimeout(50);

      const info = await page.evaluate(() => {
        const el = document.activeElement;
        if (!el || el === document.body || el === document.documentElement) return null;
        const r = el.getBoundingClientRect();
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        if (r.width < 4 || r.height < 4 || r.bottom <= 0 || r.top >= vh || r.right <= 0 || r.left >= vw) return null;
        let sel = el.tagName.toLowerCase();
        if (el.id) sel += "#" + el.id;
        else if (typeof el.className === "string" && el.className.trim()) {
          sel += "." + el.className.trim().split(/\s+/).slice(0, 2).join(".");
        }
        const cx = Math.min(vw - 2, Math.max(2, r.left + r.width / 2));
        const cy = Math.min(vh - 2, Math.max(2, r.top + r.height / 2));
        const stack = document.elementsFromPoint(cx, cy);
        const top = stack[0];
        const occluded = !!(top && top !== el && !el.contains(top) && !top.contains(el) && stack.includes(el));
        return {
          key: `${sel}@${Math.round(r.left)},${Math.round(r.top)}`,
          selector: sel,
          label: (el.textContent || el.getAttribute("aria-label") || el.getAttribute("placeholder") || "").trim().slice(0, 30),
          rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
          occluded,
          occluder: occluded ? top.tagName.toLowerCase() : null,
          scrollY: window.scrollY,
        };
      });

      if (!info || seen.has(info.key) || info.scrollY > 2) continue;
      seen.add(info.key);
      tested++;

      if (info.occluded) {
        tickets.push({
          kind: "focused-element-occluded",
          severity: "fail",
          selector: info.selector,
          rect: info.rect,
          detail: `Focused control "${info.label || info.selector}" is occluded by <${info.occluder}>`,
        });
        continue;
      }

      const focusedB64 = (await page.screenshot({ type: "png" })).toString("base64");
      const diffRes = await scratch.evaluate(
        async ({ aB64, bB64, rect }) => {
          const load = async (b64) => {
            const im = new Image();
            im.src = "data:image/png;base64," + b64;
            await im.decode();
            return im;
          };
          const [ia, ib] = await Promise.all([load(aB64), load(bB64)]);
          const pad = 8;
          const x = Math.max(0, rect.x - pad);
          const y = Math.max(0, rect.y - pad);
          const w = Math.min(ia.naturalWidth - x, rect.w + pad * 2);
          const h = Math.min(ia.naturalHeight - y, rect.h + pad * 2);
          if (w < 4 || h < 4) return { changedPixels: 0, maxDelta: 0 };

          const grab = (im) => {
            const c = document.createElement("canvas");
            c.width = w; c.height = h;
            const g = c.getContext("2d");
            g.drawImage(im, x, y, w, h, 0, 0, w, h);
            return g.getImageData(0, 0, w, h).data;
          };
          const d1 = grab(ia);
          const d2 = grab(ib);
          let changed = 0;
          let maxDelta = 0;
          for (let i = 0; i < d1.length; i += 4) {
            const dl = Math.max(Math.abs(d1[i] - d2[i]), Math.abs(d1[i + 1] - d2[i + 1]), Math.abs(d1[i + 2] - d2[i + 2]));
            if (dl > maxDelta) maxDelta = dl;
            if (dl >= 16) changed++;
          }
          return { changedPixels: changed, maxDelta };
        },
        { aB64: baseB64, bB64: focusedB64, rect: info.rect },
      );

      if (diffRes.changedPixels >= 12) visibleCount++;
      else {
        tickets.push({
          kind: "invisible-focus-ring",
          severity: "fail",
          selector: info.selector,
          rect: info.rect,
          detail: `Keyboard Tab focus on "${info.label || info.selector}" produced no visible indicator (${diffRes.changedPixels}px changed, max Δ=${diffRes.maxDelta})`,
        });
      }
    }

    await page.evaluate(() => {
      if (document.activeElement && document.activeElement !== document.body) {
        try { document.activeElement.blur(); } catch {}
      }
    });
  } finally {
    await scratch.close();
  }

  return { tested, visibleCount, failCount: tickets.length, tickets };
}

// ---------------------------------------------------------------------------
// 7. Executable Capability Contracts (Mechanical Anti-Goodhart)
// ---------------------------------------------------------------------------

async function runCapabilities(page, capabilities = []) {
  const results = [];
  const tickets = [];
  for (const cap of capabilities) {
    const label = cap.label || `${cap.type}:${cap.selector || cap.click || ""}`;
    try {
      if (cap.type === "minCount") {
        const cnt = await page.locator(cap.selector).count();
        const pass = cnt >= (cap.min ?? 1);
        results.push({ label, pass, detail: `count=${cnt} (min ${cap.min ?? 1})` });
        if (!pass) tickets.push({ kind: "capability-missing", severity: "fail", selector: cap.selector, detail: `Capability "${label}" failed: expected >=${cap.min ?? 1}, got ${cnt}` });
      } else if (cap.type === "textContains") {
        const txt = (await page.locator(cap.selector).first().textContent({ timeout: 3000 }) || "").trim();
        const pass = txt.length >= (cap.minLength ?? 1) && (!cap.regex || new RegExp(cap.regex, "i").test(txt));
        results.push({ label, pass, detail: `len=${txt.length}` });
        if (!pass) tickets.push({ kind: "capability-missing", severity: "fail", selector: cap.selector, detail: `Capability "${label}" failed: text length ${txt.length} did not satisfy contract` });
      } else if (cap.type === "clickChangesCount") {
        const before = await page.locator(cap.target).count();
        await page.locator(cap.click).first().click({ timeout: 3000 });
        await page.waitForTimeout(100);
        const after = await page.locator(cap.target).count();
        if (cap.resetClick) {
          await page.locator(cap.resetClick).first().click({ timeout: 3000 }).catch(() => {});
          await page.waitForTimeout(80);
        }
        const pass = cap.direction === "increase" ? after > before : cap.direction === "decrease" ? after < before && after > 0 : after !== before;
        results.push({ label, pass, detail: `${before} -> ${after}` });
        if (!pass) tickets.push({ kind: "capability-broken", severity: "fail", selector: cap.click, detail: `Capability "${label}" failed: target count ${before} -> ${after}` });
      } else if (cap.type === "clickChangesText") {
        const before = ((await page.locator(cap.target).first().textContent({ timeout: 3000 })) || "").trim();
        await page.locator(cap.click).first().click({ timeout: 3000 });
        await page.waitForTimeout(100);
        const after = ((await page.locator(cap.target).first().textContent({ timeout: 3000 })) || "").trim();
        const pass = after !== before && after.length > 0;
        results.push({ label, pass, detail: pass ? "text updated" : "text unchanged" });
        if (!pass) tickets.push({ kind: "capability-broken", severity: "fail", selector: cap.click, detail: `Capability "${label}" failed: target "${cap.target}" did not update` });
      } else if (cap.type === "focusSurvivesToggle") {
        const loc = page.locator(cap.selector).first();
        await loc.focus({ timeout: 3000 });
        await page.keyboard.press("Space");
        await page.waitForTimeout(80);
        const pass = await page.evaluate((sel) => {
          const ae = document.activeElement;
          return !!(ae && ae !== document.body && ae.matches(sel));
        }, cap.selector);
        // Toggle back cleanly
        await page.keyboard.press("Space").catch(() => {});
        results.push({ label, pass, detail: pass ? "focus preserved" : "focus lost on toggle" });
        if (!pass) tickets.push({ kind: "focus-lost-on-update", severity: "fail", selector: cap.selector, detail: `Capability "${label}" failed: toggling "${cap.selector}" dropped keyboard focus` });
      }
    } catch (err) {
      const msg = String(err.message || err).split("\n")[0].slice(0, 110);
      results.push({ label, pass: false, detail: msg });
      tickets.push({ kind: "capability-error", severity: "fail", selector: cap.selector || cap.click || "page", detail: `Capability "${label}" errored: ${msg}` });
    }
  }
  return { total: results.length, passedCount: results.filter((r) => r.pass).length, results, tickets };
}

async function runSetupActions(page, actions) {
  for (const act of actions) {
    if (act.click) await page.locator(act.click).first().click({ timeout: 5000 });
    else if (act.fill) await page.locator(act.fill.selector).first().fill(act.fill.value, { timeout: 5000 });
    else if (act.waitFor) await page.waitForSelector(act.waitFor, { timeout: 5000 });
    else if (act.waitMs) await delay(act.waitMs);
  }
}

// ---------------------------------------------------------------------------
// 8. Main Runner
// ---------------------------------------------------------------------------

async function run() {
  const spec = await loadRunSpec();
  await mkdir(spec.outDir, { recursive: true });

  const pw = await loadPlaywright(spec.playwrightPath);
  const axePkg = spec.enableAxe ? await loadAxe() : null;
  console.error(`[ui-craft-metrics v3] Playwright: ${pw.resolvedFrom}`);
  console.error(`[ui-craft-metrics v3] Accessibility: ${axePkg ? "axe-core (WCAG 2.x AA) + Visual-DOM Fusion" : "Visual-DOM Fusion"}`);

  const browser = await launchChromiumWithFallback(pw.chromium, spec.executablePath);
  const records = [];

  try {
    for (const screen of spec.screens) {
      for (const vp of screen.viewports) {
        const ctxOpts = {
          viewport: { width: vp.width, height: vp.height },
          isMobile: Boolean(vp.isMobile),
          hasTouch: Boolean(vp.isMobile),
          deviceScaleFactor: 1,
          colorScheme: spec.colorScheme,
          extraHTTPHeaders: spec.extraHTTPHeaders,
        };
        if (spec.storageState) ctxOpts.storageState = spec.storageState;

        const ctx = await browser.newContext(ctxOpts);
        if (spec.cookies.length && screen.url.startsWith("http")) {
          const origin = new URL(screen.url);
          await ctx.addCookies(spec.cookies.map((c) => ({ url: origin.origin, ...c })));
        }

        const page = await ctx.newPage();
        const consoleErrors = [];
        const pageErrors = [];
        page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text().slice(0, 140)); });
        page.on("pageerror", (e) => pageErrors.push(e.message.slice(0, 140)));

        try {
          await page.addInitScript(clsInitScript);
          const resp = await page.goto(screen.url, { waitUntil: "domcontentloaded", timeout: spec.timeoutMs });
          await page.waitForLoadState("networkidle", { timeout: Math.min(5000, spec.timeoutMs) }).catch(() => {});
          if (screen.waitFor) await page.waitForSelector(screen.waitFor, { timeout: spec.timeoutMs });
          if (screen.actions.length) await runSetupActions(page, screen.actions);
          await delay(spec.settleMs);

          const pageTitle = await page.title();
          const finalUrl = page.url();
          const httpStatus = resp ? resp.status() : 200;

          const dom = await page.evaluate(collectDomSnapshot, vp.width);
          const foldPng = await page.screenshot({ type: "png" });

          const slug = `${screen.name}--${vp.label}`;
          const foldPath = join(spec.outDir, `${slug}-fold.png`);
          const fullPath = join(spec.outDir, `${slug}-full.png`);
          const annotatedPath = join(spec.outDir, `${slug}-annotated.png`);
          if (spec.saveScreenshots) {
            await writeFile(foldPath, foldPng);
            await page.screenshot({ path: fullPath, fullPage: true });
          }

          // Strict WCAG 2.x AA axe (no pedantic best-practice rules; pixel APCA handles contrast)
          const axeTickets = [];
          let axeMode = "disabled";
          if (axePkg) {
            try {
              const res = await new axePkg.AxeBuilder({ page })
                .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
                .disableRules(["color-contrast"])
                .analyze();
              axeMode = "wcag-aa";
              for (const v of res.violations) {
                if (v.impact === "critical" || v.impact === "serious") {
                  axeTickets.push({
                    kind: `axe-${v.id}`,
                    severity: "fail",
                    selector: (v.nodes[0]?.target || []).join(" "),
                    detail: `WCAG AA [${v.id}] (${v.nodes.length} nodes): ${v.help}`,
                  });
                }
              }
            } catch (e) {
              axeMode = "axe-error";
            }
          }

          const geomTickets = [
            ...(dom.horizontalOverflowPx > 0 ? [{ kind: "horizontal-overflow", severity: "fail", selector: "document", detail: `Horizontal overflow +${dom.horizontalOverflowPx}px at ${vp.width}px` }] : []),
            ...dom.tickets.tablist,
            ...dom.tickets.truncation,
            ...dom.tickets.silentClip,
            ...dom.tickets.brokenImages,
            ...dom.tickets.rawTokens,
            ...dom.tickets.occlusion,
            ...dom.tickets.unnamed,
            ...dom.tickets.touch,
            ...dom.tickets.svg,
            ...(dom.cls > spec.clsThreshold ? [{ kind: "cls", severity: "fail", selector: "document", detail: `CLS ${dom.cls} exceeds ${spec.clsThreshold}` }] : []),
            ...consoleErrors.map((e) => ({ kind: "console-error", severity: "fail", selector: "runtime", detail: e })),
            ...pageErrors.map((e) => ({ kind: "page-error", severity: "fail", selector: "runtime", detail: e })),
            ...axeTickets,
          ];

          const sigBytes = Buffer.byteLength(dom.structural.layoutSig || "", "utf8");
          const compBytes = sigBytes > 0 ? deflateSync(Buffer.from(dom.structural.layoutSig, "utf8"), { level: 6 }).length : 0;
          const domCompressionRatio = sigBytes > 0 ? Number((compBytes / sigBytes).toFixed(3)) : 0;

          const p1Tickets = [...(dom.tickets.p1 || [])];
          // P1 Visual Complexity: High structural fragmentation (too many one-off widget patterns vs. reusable grammar)
          if (dom.structural.elementCount >= 40 && domCompressionRatio >= 0.21 && dom.structural.componentReusePct < 22) {
            p1Tickets.push({
              kind: "structural-fragmentation",
              severity: "p1",
              selector: "main",
              detail: `High visual fragmentation: only ${dom.structural.componentReusePct}% of elements reuse a repeated layout pattern (DOM compression ${domCompressionRatio}; organized dense apps score <=0.14 and >45% reuse) — unify sections onto fewer consistent component patterns`,
            });
          }

          const pixelRes = await runPixelApcaAndAnnotate(
            browser,
            foldPng,
            dom.textSamples,
            [...geomTickets, ...p1Tickets.slice(0, 14)],
            spec.saveAnnotated,
          );
          const focusRes = spec.enableFocusCheck && !vp.isMobile
            ? await probeKeyboardFocusVisibility(browser, page, 5)
            : { tested: 0, visibleCount: 0, failCount: 0, tickets: [] };
          const capRes = !vp.isMobile && screen.capabilities.length
            ? await runCapabilities(page, screen.capabilities)
            : { total: 0, passedCount: 0, results: [], tickets: [] };

          const linesOverlayPath = join(spec.outDir, `${slug}-lines.png`);
          if (spec.saveAnnotated && pixelRes.annotatedPng) {
            await writeFile(annotatedPath, pixelRes.annotatedPng);
          }
          if (spec.saveAnnotated && pixelRes.linesOverlayPng) {
            await writeFile(linesOverlayPath, pixelRes.linesOverlayPng);
          }

          // P1 Visual Complexity: Parallel Visual Line Bunching (double borders, nested boxes, stacked hairlines)
          const lm = pixelRes.lineMetrics || {};
          if (!vp.isMobile && ((lm.parallelBunchPairs >= 50 && lm.bunchedLinePct >= 70) || lm.maxParallelStack >= 9)) {
            p1Tickets.push({
              kind: "parallel-line-bunching",
              severity: "p1",
              selector: "viewport",
              detail: `Heavy parallel border bunching: ${lm.parallelBunchPairs} parallel line pairs (${lm.bunchedLinePct}% of all lines bunched, max stack ${lm.maxParallelStack}, ${lm.intersectionCount} intersections; clean apps median 15 pairs / 9 intersections) — replace box-in-box borders with shared single dividers and whitespace`,
            });
          }

          const tickets = [...geomTickets, ...pixelRes.apca.tickets, ...focusRes.tickets, ...capRes.tickets];
          const advisories = p1Tickets;

          // Sound tri-state verdict: PASS / FAIL / INCONCLUSIVE (P0 hard fails determine PASS/FAIL; P1 tracks visual complexity)
          let status = "PASS";
          const inconclusiveReasons = [];
          if (httpStatus >= 400) inconclusiveReasons.push(`HTTP ${httpStatus}`);
          if (dom.totalVisibleTextLen > 20 && pixelRes.apca.checkedCount === 0) {
            inconclusiveReasons.push("0 APCA text nodes checked on non-empty page");
          }
          if (inconclusiveReasons.length > 0) status = "INCONCLUSIVE";
          else if (tickets.length > 0) status = "FAIL";

          const record = {
            screenName: screen.name,
            viewportLabel: vp.label,
            viewport: { width: vp.width, height: vp.height, isMobile: Boolean(vp.isMobile) },
            url: screen.url,
            finalUrl,
            httpStatus,
            pageTitle,
            archetype: screen.archetype,
            measuredAt: new Date().toISOString(),
            status,
            inconclusiveReasons,
            invariants: {
              passed: status === "PASS",
              status,
              failures: tickets.map((t) => `[${t.kind}] ${t.selector}: ${t.detail}`),
            },
            tickets,
            p1Tickets,
            advisories,
            coverage: {
              apcaCheckedCount: pixelRes.apca.checkedCount,
              apcaMinAbsLc: pixelRes.apca.minAbsLc,
              apcaFailCount: pixelRes.apca.failCount,
              apcaAdvisoryCount: pixelRes.apca.advisoryCount,
              focusTested: focusRes.tested,
              focusVisible: focusRes.visibleCount,
              axeMode,
              capabilitiesTotal: capRes.total,
              capabilitiesPassed: capRes.passedCount,
            },
            capabilities: capRes.results,
            runtime: {
              cls: dom.cls,
              horizontalOverflowPx: dom.horizontalOverflowPx,
              tablistOverflowPx: dom.tablistOverflowPx,
              consoleErrorCount: consoleErrors.length,
              pageErrorCount: pageErrors.length,
              brokenImageCount: dom.tickets.brokenImages.length,
            },
            structuralContext: {
              viewportScreens: dom.viewportScreens,
              interactiveCount: dom.interactiveCount,
              borderedBoxCount: dom.borderedBoxCount,
              maxBoxNesting: dom.maxBoxNesting,
              solidPrimaryCtaCount: dom.solidPrimaryCtaCount,
              stackedChromeLayers: dom.stackedChromeLayers,
              repeatedBadges: dom.repeatedBadges,
              jpegBytesPerKpx: pixelRes.jpegBytesPerKpx,
              domCompressionRatio,
              componentReusePct: dom.structural.componentReusePct,
              styleTupleRatio: dom.structural.styleTupleRatio,
              lineCount: lm.lineCount ?? 0,
              intersectionCount: lm.intersectionCount ?? 0,
              parallelBunchPairs: lm.parallelBunchPairs ?? 0,
              parallelBunchPxPerKpx: lm.parallelBunchPxPerKpx ?? 0,
              maxParallelStack: lm.maxParallelStack ?? 0,
              bunchedLinePct: lm.bunchedLinePct ?? 0,
            },
            artifacts: {
              foldPng: spec.saveScreenshots ? foldPath : null,
              fullPng: spec.saveScreenshots ? fullPath : null,
              annotatedPng: spec.saveAnnotated && pixelRes.annotatedPng ? annotatedPath : null,
              linesOverlayPng: spec.saveAnnotated && pixelRes.linesOverlayPng ? linesOverlayPath : null,
            },
          };

          records.push(record);
          console.error(
            `[${status}] ${screen.name} (${vp.label} ${vp.width}x${vp.height}) | ` +
              `P0 Broken: ${tickets.length} | P1 Complexity/Craft: ${p1Tickets.length} | ` +
              `APCA min=${pixelRes.apca.minAbsLc ?? "—"} | focus=${focusRes.visibleCount}/${focusRes.tested} | ` +
              `reuse=${dom.structural.componentReusePct}% comp=${domCompressionRatio}`,
          );
          tickets.slice(0, 8).forEach((t, idx) => {
            const loc = t.rect ? ` @(${t.rect.x},${t.rect.y})` : "";
            console.error(`   [P0 #${idx + 1}] ${t.kind}${loc}: ${t.detail}`);
          });
          p1Tickets.slice(0, 8).forEach((t, idx) => {
            const loc = t.rect ? ` @(${t.rect.x},${t.rect.y})` : "";
            console.error(`   [P1 #${idx + 1}] ${t.kind}${loc}: ${t.detail}`);
          });
          if (inconclusiveReasons.length) {
            console.error(`   inconclusive: ${inconclusiveReasons.join("; ")}`);
          }
        } catch (err) {
          const msg = String(err.message || err).split("\n")[0].slice(0, 180);
          const errRec = {
            screenName: screen.name,
            viewportLabel: vp.label,
            viewport: { width: vp.width, height: vp.height, isMobile: Boolean(vp.isMobile) },
            url: screen.url,
            measuredAt: new Date().toISOString(),
            status: "INCONCLUSIVE",
            error: msg,
            inconclusiveReasons: [msg],
            invariants: { passed: false, status: "INCONCLUSIVE", failures: [`capture error: ${msg}`] },
            tickets: [{ kind: "capture-error", severity: "fail", selector: "page", detail: msg }],
            advisories: [],
          };
          records.push(errRec);
          console.error(`[INCONCLUSIVE] ${screen.name} (${vp.label} ${vp.width}x${vp.height}) | ${msg}`);
          if (!spec.continueOnError) throw err;
        } finally {
          await ctx.close();
        }
      }
    }
  } finally {
    await browser.close();
  }

  const outPath = join(spec.outDir, "metrics.json");
  await writeFile(outPath, JSON.stringify({ schemaVersion: 3, generatedAt: new Date().toISOString(), screens: records }, null, 2));
  console.log(outPath);
}

run().catch((err) => {
  console.error(`[ui-craft-metrics v3] Error: ${err.message || err}`);
  process.exit(1);
});
