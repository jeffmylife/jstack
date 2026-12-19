/**
 * sensor-core.mjs — Uniform 1440x900@1x DOM+Pixel Sensor, Auto-Culprit Localizer,
 * Automatic Local Object-Closure Detector & Annotated Overlay Renderer (v4.1)
 *
 * Self-contained Playwright measurement engine calibrated against data/reference-61.json.
 * Zero ImageMagick or external binary dependencies; zero repo-specific hardcoded paths.
 */

import { existsSync, readdirSync } from "node:fs";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

export const VIEWPORT = { width: 1440, height: 900 };

/**
 * Dynamically resolve Playwright and launch headless Chromium, preferring any
 * Playwright installation whose browser executable is present on disk.
 */
export async function launchChromium() {
  const require = createRequire(import.meta.url);
  const candidates = [];

  if (process.env.PLAYWRIGHT_PATH) candidates.push(process.env.PLAYWRIGHT_PATH);

  // Walk up from process.cwd() looking for node_modules/playwright or nested workspace harnesses
  let cur = resolve(process.cwd());
  for (let depth = 0; depth < 8; depth++) {
    candidates.push(join(cur, "node_modules", "playwright"));
    candidates.push(join(cur, "node_modules", "playwright-core"));
    // Check common monorepo sub-packages (e.g. apps/*/harness/node_modules/playwright)
    for (const sub of ["harness", "e2e", "web", "tests"]) {
      candidates.push(join(cur, sub, "node_modules", "playwright"));
    }
    const appsDir = join(cur, "apps");
    if (existsSync(appsDir)) {
      try {
        for (const ent of readdirSync(appsDir)) {
          candidates.push(join(appsDir, ent, "harness", "node_modules", "playwright"));
          candidates.push(join(appsDir, ent, "node_modules", "playwright"));
        }
      } catch {}
    }
    const parent = dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }

  const skillRoot = resolve(dirname(new URL(import.meta.url).pathname), "..");
  candidates.push(join(skillRoot, "node_modules", "playwright"));
  candidates.push("playwright");

  const seen = new Set();
  const loaded = [];
  for (const cand of candidates) {
    if (seen.has(cand)) continue;
    seen.add(cand);
    try {
      if (cand !== "playwright" && !existsSync(cand)) continue;
      const mod = require(cand);
      if (mod?.chromium) loaded.push({ cand, mod });
    } catch {
      // try next candidate
    }
  }
  if (!loaded.length) {
    throw new Error(
      "Playwright not found. Install it (`npm i -D playwright && npx playwright install chromium`) or set PLAYWRIGHT_PATH."
    );
  }

  // Prefer candidates whose chromium executablePath already exists on disk
  loaded.sort((a, b) => {
    let aOk = 1, bOk = 1;
    try { aOk = existsSync(a.mod.chromium.executablePath()) ? 0 : 1; } catch {}
    try { bOk = existsSync(b.mod.chromium.executablePath()) ? 0 : 1; } catch {}
    return aOk - bOk;
  });

  let lastErr = null;
  for (const { mod } of loaded) {
    try {
      return await mod.chromium.launch({
        headless: true,
        args: ["--disable-blink-features=AutomationControlled", "--hide-scrollbars"],
      });
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr || new Error("Failed to launch Chromium via Playwright.");
}

/**
 * In-page DOM extractor (matches reference-61.json calibration identically,
 * plus selector attribution for bold culprits, box-in-box wrappers, solid primaries,
 * and auto-detected repeated sibling objects).
 */
export function extractDOM(offset) {
  const VW = window.innerWidth, VH = window.innerHeight;
  const ox = offset?.x || 0, oy = offset?.y || 0;
  const cv = document.createElement("canvas");
  cv.width = cv.height = 1;
  const cx = cv.getContext("2d", { willReadFrequently: true });
  const cache = new Map();
  const rgba = (s) => {
    if (!s || s === "transparent" || s === "rgba(0, 0, 0, 0)") return [0, 0, 0, 0];
    if (cache.has(s)) return cache.get(s);
    let out;
    const m = s.match(/^rgba?\(([^)]+)\)$/);
    if (m) {
      const p = m[1].split(/[ ,\/]+/).filter(Boolean).map((v) => (v.endsWith("%") ? parseFloat(v) / 100 : Number(v)));
      out = [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
    } else {
      cx.clearRect(0, 0, 1, 1);
      cx.fillStyle = "#000";
      cx.fillStyle = s;
      cx.fillRect(0, 0, 1, 1);
      const d = cx.getImageData(0, 0, 1, 1).data;
      out = [d[0], d[1], d[2], d[3] / 255];
    }
    cache.set(s, out);
    return out;
  };
  const over = (t, b) => {
    const a = t[3];
    return [t[0] * a + b[0] * (1 - a), t[1] * a + b[1] * (1 - a), t[2] * a + b[2] * (1 - a), 1];
  };
  const bgMemo = new Map(), opMemo = new Map(), csMemo = new Map();
  const cs = (el) => {
    let s = csMemo.get(el);
    if (!s) { s = getComputedStyle(el); csMemo.set(el, s); }
    return s;
  };
  const parentEl = (el) => el.parentElement || (el.parentNode && el.parentNode.host) || null;
  const effBg = (el) => {
    if (!el || el.nodeType !== 1) return [255, 255, 255, 1];
    if (bgMemo.has(el)) return bgMemo.get(el);
    const base = effBg(parentEl(el));
    const b = rgba(cs(el).backgroundColor);
    const r = b[3] > 0 ? over(b, base) : base;
    bgMemo.set(el, r);
    return r;
  };
  const opChain = (el) => {
    if (!el || el.nodeType !== 1) return 1;
    if (opMemo.has(el)) return opMemo.get(el);
    const r = parseFloat(cs(el).opacity || "1") * opChain(parentEl(el));
    opMemo.set(el, r);
    return r;
  };
  const shortSel = (el) => {
    if (!el || el.nodeType !== 1) return "";
    const tag = el.tagName.toLowerCase();
    const id = el.id && /^[A-Za-z][\w-]{0,28}$/.test(el.id) ? `#${el.id}` : "";
    const clsRaw = typeof el.className === "string" ? el.className.trim() : "";
    const cls = clsRaw
      ? clsRaw
          .split(/\s+/)
          .filter((x) => x && x.length <= 28 && !/[:[\]/!@#]/.test(x))
          .slice(0, 2)
          .map((x) => `.${x}`)
          .join("")
      : "";
    return `${tag}${id}${cls}` || tag;
  };
  const INTER = new Set(["A", "BUTTON", "INPUT", "SELECT", "TEXTAREA", "SUMMARY", "OPTION"]);
  const IROLE = /^(button|link|tab|menuitem|checkbox|switch|option|combobox|radio|slider|treeitem|gridcell)$/;
  const isInteractive = (el) =>
    INTER.has(el.tagName) ||
    IROLE.test(el.getAttribute("role") || "") ||
    (el.tabIndex >= 0 && el.hasAttribute("tabindex")) ||
    el.hasAttribute("onclick");
  const clip = (r) => {
    const x0 = Math.max(0, r.left), y0 = Math.max(0, r.top);
    const x1 = Math.min(VW, r.right), y1 = Math.min(VH, r.bottom);
    return x1 > x0 && y1 > y0 ? [x0, y0, x1, y1] : null;
  };
  const parseShadows = (s) => {
    if (!s || s === "none") return [];
    const parts = [];
    let depth = 0, cur = "";
    for (const ch of s) {
      if (ch === "(") depth++;
      if (ch === ")") depth--;
      if (ch === "," && depth === 0) { parts.push(cur); cur = ""; } else cur += ch;
    }
    parts.push(cur);
    return parts.map((p) => {
      const inset = /inset/.test(p);
      const col = (p.match(/(rgba?\([^)]+\)|oklch\([^)]+\)|lab\([^)]+\)|color\([^)]+\)|#[0-9a-f]+)/i) || [])[0] || "rgba(0,0,0,0)";
      const nums = p.replace(col, "").match(/-?[\d.]+px/g)?.map(parseFloat) || [];
      const [x = 0, y = 0, blur = 0, spread = 0] = nums;
      return { inset, color: rgba(col), x, y, blur, spread };
    }).filter((s) => s.color[3] > 0.02);
  };

  const roots = [];
  const deepAll = (root, acc) => {
    roots.push(root);
    for (const e of root.querySelectorAll("*")) {
      acc.push(e);
      if (e.shadowRoot) deepAll(e.shadowRoot, acc);
    }
    return acc;
  };
  const all = document.body ? deepAll(document.body, []) : [];
  const composedContains = (anc, node) => {
    let x = node, g = 0;
    while (x && g++ < 200) { if (x === anc) return true; x = parentEl(x); }
    return false;
  };
  const deepHit = (x, y) => {
    let h = document.elementFromPoint(x, y), g = 0;
    while (h && h.shadowRoot && g++ < 20) {
      const h2 = h.shadowRoot.elementFromPoint(x, y);
      if (!h2 || h2 === h) break;
      h = h2;
    }
    return h;
  };
  const boxes = [];
  const idx = new Map();
  const elByIdx = [];
  let visibleCount = 0;
  for (const el of all) {
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    const c = clip(r);
    if (!c) continue;
    const s = cs(el);
    if (s.visibility === "hidden" || s.display === "none") continue;
    const op = opChain(el);
    if (op < 0.05) continue;
    visibleCount++;
    const sides = [];
    for (const side of ["Top", "Right", "Bottom", "Left"]) {
      const w = parseFloat(s[`border${side}Width`]);
      const st = s[`border${side}Style`];
      if (w > 0 && st !== "none" && st !== "hidden") {
        const col = rgba(s[`border${side}Color`]);
        if (col[3] > 0.02) sides.push({ side: side[0], w, color: col, style: st });
      }
    }
    const shadows = parseShadows(s.boxShadow);
    const bg = rgba(s.backgroundColor);
    const tag = el.tagName;
    const inter = isInteractive(el);
    const media = tag === "CANVAS" || tag === "VIDEO" || tag === "IFRAME" ||
      (tag === "IMG" && r.width * r.height > 6000) ||
      (tag === "svg" && !(el.parentElement && el.parentElement.closest("svg")) && r.width * r.height > 6000);
    const dataBox = tag === "TABLE" || tag === "PRE" || /^(grid|table|treegrid)$/.test(el.getAttribute("role") || "") ||
      /\b(monaco-editor|CodeMirror|cm-editor|ag-root|blob-code|diff-table|react-grid|tv-lightweight)\b/.test(el.className && el.className.baseVal === undefined ? el.className : "");
    const hasVisual = sides.length || shadows.length || bg[3] > 0.02 || inter || media || dataBox || s.backgroundImage !== "none";
    if (!hasVisual) continue;
    const text = (el.innerText || "").replace(/\s+/g, " ").trim();
    const p = parentEl(el);
    const sel = shortSel(el);
    const rec = {
      i: boxes.length, tag, sel, inter, media, dataBox,
      rect: [r.left + ox, r.top + oy, r.right + ox, r.bottom + oy],
      clip: [c[0] + ox, c[1] + oy, c[2] + ox, c[3] + oy],
      sides, shadows, bg,
      bgImg: s.backgroundImage !== "none" ? s.backgroundImage.slice(0, 40) : null,
      effBg: effBg(el), parentBg: effBg(p), op,
      radius: parseFloat(s.borderTopLeftRadius) || 0,
      textLen: text.length, textShort: text.slice(0, 36),
      cls: (typeof el.className === "string" ? el.className : "").slice(0, 60),
    };
    idx.set(el, rec.i);
    elByIdx.push(el);
    boxes.push(rec);
  }

  const lumOf = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  for (const b of boxes) {
    const ring = b.shadows.some((s) => !s.inset && s.blur <= 1.5 && s.spread >= 0.5);
    const elev = b.shadows.some((s) => !s.inset && s.blur > 1.5);
    const fill = b.bg[3] > 0.02 && Math.abs(lumOf(b.effBg) - lumOf(b.parentBg)) + Math.abs(b.effBg[0] - b.parentBg[0]) + Math.abs(b.effBg[2] - b.parentBg[2]) > 6;
    b.ring = ring; b.elev = elev; b.fill = fill;
    b.bordered = b.sides.filter((s) => s.w >= 0.5).length >= 3 || ring;
    b.enclosure = b.bordered || elev || fill;
  }

  // ---- Auto-detect redundant box-in-box wrappers ----
  // Outer bordered/elevated structural container wrapping >=2 visibly bordered/enclosed non-trivial children
  // whose combined area covers >=35% of the wrapper's interior (e.g., card boxing a grid of cards/tiles).
  const wrappers = [];
  const vpArea = VW * VH;
  for (let i = 0; i < boxes.length; i++) {
    const b = boxes[i];
    if (b.inter || b.media || b.dataBox || !b.bordered) continue;
    const w = b.clip[2] - b.clip[0], h = b.clip[3] - b.clip[1];
    const area = w * h;
    if (area < 18000 || area > vpArea * 0.80 || w < 180 || h < 90) continue;
    const el = elByIdx[i];
    if (/^(BODY|HTML|MAIN|TABLE|THEAD|TBODY|TR|FORM)$/.test(b.tag)) continue;

    // Collect top-level enclosed descendant boxes inside `el`
    const innerBoxes = [];
    for (let j = 0; j < boxes.length; j++) {
      if (i === j) continue;
      const ch = boxes[j];
      if (!ch.bordered && !ch.elev) continue;
      const cw = ch.clip[2] - ch.clip[0], chh = ch.clip[3] - ch.clip[1];
      const ca = cw * chh;
      if (ca < 2400 || ca > area * 0.85 || cw < 60 || chh < 32) continue;
      const chEl = elByIdx[j];
      if (!composedContains(el, chEl)) continue;
      // Avoid counting both a child card and its own grandchildren
      if (innerBoxes.some((prev) => composedContains(elByIdx[prev.i], chEl))) continue;
      innerBoxes.push(ch);
    }
    if (innerBoxes.length >= 2) {
      const childArea = innerBoxes.reduce((acc, ch) => acc + (ch.clip[2] - ch.clip[0]) * (ch.clip[3] - ch.clip[1]), 0);
      const coverage = Math.min(1, childArea / area);
      if (coverage >= 0.35) {
        wrappers.push({
          selector: b.sel,
          label: b.textShort.slice(0, 32) || b.sel,
          childCount: innerBoxes.length,
          childSelector: innerBoxes[0].sel,
          childCoveragePct: +(coverage * 100).toFixed(0),
          perimeterPx: Math.round(2 * (w + h)),
          rect: b.clip.map(Math.round),
        });
      }
    }
  }
  // Deduplicate nested wrappers: keep largest outer wrapper per region, sort by perimeter
  wrappers.sort((a, b) => b.perimeterPx - a.perimeterPx);
  const dedupWrappers = [];
  for (const w of wrappers) {
    const insidePrev = dedupWrappers.some(
      (p) => w.rect[0] >= p.rect[0] - 4 && w.rect[1] >= p.rect[1] - 4 && w.rect[2] <= p.rect[2] + 4 && w.rect[3] <= p.rect[3] + 4
    );
    if (!insidePrev) dedupWrappers.push(w);
    if (dedupWrappers.length >= 6) break;
  }
  const wrapperRectKeys = new Set(dedupWrappers.map((w) => w.rect.join(",")));

  // ---- Auto-detect repeated sibling objects for automatic Local Object-Closure Veto ----
  // Finds visible sibling item groups (>=2 elements under same parent, skipping outer box-in-box wrappers
  // and large page-section containers so un-caging outer wrappers never triggers a false object-closure veto).
  const sibStem = (el) => {
    const tag = el.tagName.toLowerCase();
    const clsRaw = typeof el.className === "string" ? el.className.trim() : "";
    const firstCls = clsRaw
      ? clsRaw.split(/\s+/).find((x) => x && x.length <= 28 && !/[:[\]/!@#]/.test(x) && !/^(active|selected|on|open|current|s\d+)$/i.test(x))
      : "";
    return firstCls ? `${tag}.${firstCls}` : tag;
  };
  const sibGroups = new Map();
  for (let i = 0; i < boxes.length; i++) {
    const b = boxes[i];
    if (!b.enclosure || b.media || b.dataBox) continue;
    if (/^(TR|TD|TH|LI|OPTION|INPUT|BUTTON|A)$/.test(b.tag) && !b.bordered) continue;
    if (wrapperRectKeys.has(b.clip.map(Math.round).join(","))) continue;
    const w = b.clip[2] - b.clip[0], h = b.clip[3] - b.clip[1];
    if (w < 90 || h < 44 || w * h > vpArea * 0.35 || (w > 460 && h > 150)) continue;
    let p = parentEl(elByIdx[i]);
    let combinator = ">";
    // Unwrap single-child React/Vue pass-through wrappers (e.g., .list > span > .opblock)
    if (p && p.children && p.children.length === 1 && parentEl(p)) {
      p = parentEl(p);
      combinator = " ";
    }
    if (!p) continue;
    // Skip full-width page-level <section> wrappers directly under <main> (targets for S un-caging, not leaf items)
    if (b.tag === "SECTION" && p.tagName === "MAIN" && w > 600) continue;
    const key = `${shortSel(p)}${combinator}${sibStem(elByIdx[i])}`;
    if (!sibGroups.has(key)) sibGroups.set(key, { key, parent: p, items: [] });
    sibGroups.get(key).items.push({ box: b, el: elByIdx[i] });
  }
  const autoObjectGroups = [];
  for (const g of sibGroups.values()) {
    // Only keep actual direct siblings with consistent enclosure
    if (g.items.length < 2 || g.items.length > 16) continue;
    const widths = g.items.map((x) => x.box.clip[2] - x.box.clip[0]);
    const wRatio = Math.max(...widths) / Math.max(1, Math.min(...widths));
    if (wRatio > 2.2) continue;
    autoObjectGroups.push({
      selector: g.key,
      count: g.items.length,
      objects: g.items.slice(0, 12).map((x, k) => {
        const lbl = (
          x.el.querySelector("h1,h2,h3,h4,strong")?.textContent ||
          x.el.getAttribute("aria-label") ||
          (x.el.innerText || "").split(/\r?\n/).map((s) => s.trim()).find(Boolean) ||
          `${x.box.sel}#${k + 1}`
        ).replace(/\s+/g, " ").trim().slice(0, 32);
        return { label: lbl, rect: x.box.clip };
      }),
    });
  }
  autoObjectGroups.sort((a, b) => b.count - a.count);

  // ---- Text runs (exact reference-61 logic + selector attribution for bold culprits) ----
  const runs = [];
  const range = document.createRange();
  const textNodes = [];
  for (const root of roots) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let t;
    while ((t = w.nextNode())) textNodes.push(t);
  }
  let budget = 6000;
  for (const n of textNodes) {
    if (budget <= 0) break;
    const t = n.nodeValue;
    if (!t || !t.trim()) continue;
    const el = n.parentElement;
    if (!el || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|TITLE)$/.test(el.tagName)) continue;
    const s = cs(el);
    if (s.visibility === "hidden" || s.display === "none") continue;
    const op = opChain(el);
    if (op < 0.05) continue;
    range.selectNodeContents(n);
    const rects = [...range.getClientRects()].filter((r) => r.width > 1 && r.height > 1);
    if (!rects.length) continue;
    let vis = 0, tot = 0, first = null;
    for (const r of rects) {
      const a = r.width * r.height;
      tot += a;
      const c = clip(r);
      if (c) { vis += (c[2] - c[0]) * (c[3] - c[1]); if (!first) first = c; }
    }
    if (!vis) continue;
    let covered = false;
    if (first) {
      const hx = (first[0] + first[2]) / 2, hy = (first[1] + first[3]) / 2;
      const hit = deepHit(hx, hy);
      if (hit && hit !== el && !composedContains(el, hit) && !composedContains(hit, el)) {
        const hb = rgba(getComputedStyle(hit).backgroundColor);
        if (hb[3] > 0.5) covered = true;
      }
    }
    if (covered) continue;
    budget--;
    let depth = 0, a = el, guard = 0;
    while (a && a !== document.body && guard++ < 60) {
      const bi = idx.get(a);
      if (bi !== undefined && boxes[bi].enclosure) depth++;
      a = parentEl(a);
    }
    const inter = !!el.closest("a,button,input,select,textarea,summary,[role=button],[role=tab],[role=link],[role=menuitem]");
    const rr = rects.map((r) => clip(r)).filter(Boolean).map((c) => [c[0] + ox, c[1] + oy, c[2] + ox, c[3] + oy]);
    runs.push({
      text: t.replace(/\s+/g, " ").trim().slice(0, 400),
      visFrac: vis / tot,
      rects: rr.slice(0, 12),
      color: rgba(s.color), op, bg: effBg(el),
      fs: parseFloat(s.fontSize), fw: parseInt(s.fontWeight, 10) || 400,
      inter, depth, tag: el.tagName, sel: shortSel(el),
    });
  }

  return {
    url: location.href,
    title: document.title,
    visibleCount,
    totalEls: all.length,
    boxes,
    runs,
    wrappers: dedupWrappers,
    autoObjectGroups: autoObjectGroups.slice(0, 4),
  };
}

/**
 * In-page pixel + DOM fusion sensor (runs inside canvas host page).
 * Emits exact calibrated metrics + culprits + local object-closure support.
 */
export function measureInPage({ dom, W, H, objectRects = [], autoObjectGroups = [] }) {
  const cvs = document.getElementById("c");
  const ctx = cvs.getContext("2d", { willReadFrequently: true });
  const D = ctx.getImageData(0, 0, W, H).data;

  const lin = (c) => Math.pow(c / 255, 2.4);
  const Y = (r, g, b) => 0.2126729 * lin(r) + 0.7151522 * lin(g) + 0.0721750 * lin(b);
  function apca(txtY, bgY) {
    const bT = 0.022, bC = 1.414;
    txtY = txtY > bT ? txtY : txtY + Math.pow(bT - txtY, bC);
    bgY = bgY > bT ? bgY : bgY + Math.pow(bT - bgY, bC);
    if (Math.abs(bgY - txtY) < 0.0005) return 0;
    const out = bgY > txtY
      ? (Math.pow(bgY, 0.56) - Math.pow(txtY, 0.57)) * 1.14
      : (Math.pow(bgY, 0.65) - Math.pow(txtY, 0.62)) * 1.14;
    return out * 100;
  }
  const Lc = (a, b) => Math.abs(apca(Y(a[0], a[1], a[2]), Y(b[0], b[1], b[2])));
  const srgbLin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const Lstar = (c) => {
    const y = 0.2126 * srgbLin(c[0]) + 0.7152 * srgbLin(c[1]) + 0.0722 * srgbLin(c[2]);
    return y > 0.008856 ? 116 * Math.cbrt(y) - 16 : 903.3 * y;
  };
  const oklab = (r, g, b) => {
    const R = srgbLin(r), G = srgbLin(g), B = srgbLin(b);
    const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B);
    const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B);
    const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
    const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
    const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
    const Bb = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
    return [L, Math.hypot(A, Bb), Math.atan2(Bb, A)];
  };
  const px = (x, y) => {
    x = Math.max(0, Math.min(W - 1, Math.floor(x)));
    y = Math.max(0, Math.min(H - 1, Math.floor(y)));
    const p = (y * W + x) * 4;
    return [D[p], D[p + 1], D[p + 2]];
  };
  const med = (arr) => {
    if (!arr.length) return null;
    const s = [...arr].sort((a, b) => a - b);
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  };

  const Ls = new Float32Array(W * H);
  const gray = new Uint8Array(W * H);
  for (let i = 0, p = 0; i < W * H; i++, p += 4) {
    const r = D[p], g = D[p + 1], b = D[p + 2];
    gray[i] = Math.round(0.299 * r + 0.587 * g + 0.114 * b);
    const y = 0.2126 * srgbLin(r) + 0.7152 * srgbLin(g) + 0.0722 * srgbLin(b);
    Ls[i] = y > 0.008856 ? 116 * Math.cbrt(y) - 16 : 903.3 * y;
  }
  const L = (x, y) => Ls[y * W + x];

  // ---- Bold share + exact bold selector culprits ----
  let boldChars = 0, totalChars = 0;
  const boldBySel = new Map();
  for (const r of dom.runs) {
    const n = Math.round(r.text.length * Math.min(1, r.visFrac));
    if (n <= 0) continue;
    totalChars += n;
    if (r.fw >= 600) {
      boldChars += n;
      const key = r.sel || r.tag.toLowerCase();
      const entry = boldBySel.get(key) || { selector: key, nodes: 0, chars: 0, sample: r.text.slice(0, 32) };
      entry.nodes++;
      entry.chars += n;
      boldBySel.set(key, entry);
    }
  }
  const boldShare = totalChars ? (boldChars / totalChars) * 100 : 0;
  const boldCulprits = [...boldBySel.values()]
    .sort((a, b) => b.chars - a.chars)
    .slice(0, 6)
    .map((x) => ({ ...x, shareOfBoldPct: boldChars ? +((x.chars / boldChars) * 100).toFixed(0) : 0 }));

  // ---- Pixel-only line + step detectors ----
  const segs = [];
  const T = 2.0, MINRULE = 64, MINSTEP = 120;
  function scanRows(horizontal) {
    const A = horizontal ? H : W, B = horizontal ? W : H;
    const get = horizontal ? (a, b) => L(b, a) : (a, b) => L(a, b);
    for (let a = 3; a < A - 3; a++) {
      let runStart = -1, runType = 0, ref = 0, acc = 0;
      const flush = (end) => {
        const len = end - runStart;
        if (runType === 1 && len >= MINRULE) segs.push({ o: horizontal ? "h" : "v", type: "rule", pos: a, s: runStart, len, dL: acc / len });
        if (runType === 2 && len >= MINSTEP) segs.push({ o: horizontal ? "h" : "v", type: "step", pos: a, s: runStart, len, dL: acc / len });
      };
      for (let b = 0; b < B; b++) {
        const c = get(a, b), u = get(a - 2, b), d = get(a + 2, b), u3 = get(a - 3, b), d3 = get(a + 3, b);
        let t = 0, mag = 0;
        const du = c - u, dd = c - d;
        if (Math.abs(du) >= T && Math.abs(dd) >= T && Math.sign(du) === Math.sign(dd) && Math.abs(u - d) < Math.min(Math.abs(du), Math.abs(dd))) {
          t = 1; mag = Math.min(Math.abs(du), Math.abs(dd));
        } else {
          const s = get(a - 1, b) - get(a + 1, b);
          if (Math.abs(s) >= T && Math.abs(u - u3) < 0.8 && Math.abs(d - d3) < 0.8 && Math.abs(get(a - 1, b) - u) < 0.8 && Math.abs(get(a + 1, b) - d) < 0.8) {
            t = 2; mag = Math.abs(s);
          }
        }
        if (t && t === runType && Math.abs(c - ref) < 3) { acc += mag; continue; }
        if (runType) flush(b);
        runType = t; runStart = b; ref = c; acc = mag;
      }
      if (runType) flush(B);
    }
  }
  scanRows(true);
  scanRows(false);

  segs.sort((p, q) => p.o.localeCompare(q.o) || p.pos - q.pos || p.s - q.s);
  const segsD = [];
  for (const s of segs) {
    const prev = segsD.find((q) => q.o === s.o && Math.abs(q.pos - s.pos) <= 2 && q.s < s.s + s.len && s.s < q.s + q.len && q.type === s.type);
    if (!prev) segsD.push(s);
  }
  for (const s of segsD) {
    const lcs = [];
    for (let k = 1; k <= 5; k++) {
      const b = Math.round(s.s + (s.len * k) / 6);
      const P = (off) => (s.o === "h" ? px(b, s.pos + off) : px(s.pos + off, b));
      if (s.type === "rule") lcs.push((Lc(P(0), P(-2)) + Lc(P(0), P(2))) / 2);
      else lcs.push(Lc(P(-2), P(2)));
    }
    s.lc = med(lcs);
  }
  const pxRules = segsD.filter((s) => s.type === "rule");
  const pxRuleLen = Math.round(pxRules.reduce((a, s) => a + s.len, 0));
  const pxCageEnergy = +((segsD.reduce((a, s) => a + s.len * s.lc, 0) / (W * H)) * 100).toFixed(1);

  // ---- Salience concentration (60px cells) ----
  const CS = 60, GX = Math.floor(W / CS), GY = Math.floor(H / CS);
  const cells = [];
  for (let gy = 0; gy < GY; gy++) {
    for (let gx = 0; gx < GX; gx++) {
      let s = 0, n = 0;
      for (let y = gy * CS; y < gy * CS + CS - 2; y += 2) {
        for (let x = gx * CS; x < gx * CS + CS - 2; x += 2) {
          const p = (y * W + x) * 4;
          const c = Math.abs(L(x, y) - L(x + 2, y)) + Math.abs(L(x, y) - L(x, y + 2));
          const ok = oklab(D[p], D[p + 1], D[p + 2]);
          s += c + ok[1] * 60;
          n++;
        }
      }
      cells.push(s / n);
    }
  }
  const cs2 = [...cells].sort((a, b) => a - b);
  const tot = cs2.reduce((a, b) => a + b, 0) || 1;
  let gini = 0;
  cs2.forEach((v, i) => { gini += (2 * (i + 1) - cs2.length - 1) * v; });
  gini /= cs2.length * tot;
  const quietCells = +((cs2.filter((v) => v < 2).length / cs2.length) * 100).toFixed(1);

  // ---- Loud controls (exact calibrated chromatic metric + achromatic high-contrast solid primaries!) ----
  const inter = dom.boxes.filter((b) => b.inter);
  const loudControls = inter.filter((b) => b.bg[3] > 0.5 && oklab(...b.effBg)[1] > 0.07).length;
  const loudControlShare = inter.length ? +((loudControls / inter.length) * 100).toFixed(2) : 0;

  const solidPrimaries = [];
  for (const b of inter) {
    if (b.bg[3] <= 0.65) continue;
    const w = b.clip[2] - b.clip[0], h = b.clip[3] - b.clip[1];
    if (w < 44 || h < 24 || w > 420 || h > 72 || !b.textLen) continue;
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(b.tag)) continue;
    const chroma = oklab(...b.effBg)[1];
    const dLum = Math.abs(Lstar(b.effBg) - Lstar(b.parentBg));
    if (chroma > 0.07 && dLum >= 12) {
      solidPrimaries.push({ selector: b.sel, text: b.textShort.slice(0, 28), kind: "chromatic", rect: b.clip.map(Math.round) });
    } else if (dLum >= 48) {
      solidPrimaries.push({ selector: b.sel, text: b.textShort.slice(0, 28), kind: "achromatic-solid", rect: b.clip.map(Math.round) });
    }
  }

  // ---- Local Object-Closure pixel audit helper ----
  const auditClosureList = (rects) =>
    rects
      .filter((obj) => Math.min(H, obj.rect[3]) - Math.max(0, obj.rect[1]) >= 24)
      .map((obj) => {
      const l = Math.max(4, Math.min(W - 5, Math.round(obj.rect[0])));
      const t = Math.max(4, Math.min(H - 5, Math.round(obj.rect[1])));
      const r = Math.max(4, Math.min(W - 5, Math.round(obj.rect[2])));
      const b = Math.max(4, Math.min(H - 5, Math.round(obj.rect[3])));
      const threshold = 8;
      let sideOk = 0, sideTot = 0;
      for (let y = t + 6; y <= b - 6; y++) {
        sideTot++;
        let mnL = 255, mxL = 0, mnR = 255, mxR = 0;
        for (let dx = -4; dx <= 4; dx++) {
          const vL = gray[y * W + l + dx];
          const vR = gray[y * W + r + dx];
          if (vL < mnL) mnL = vL; if (vL > mxL) mxL = vL;
          if (vR < mnR) mnR = vR; if (vR > mxR) mxR = vR;
        }
        if (mxL - mnL >= threshold && mxR - mnR >= threshold) sideOk++;
      }
      let tbOk = 0, tbTot = 0;
      for (let x = l + 6; x <= r - 6; x++) {
        tbTot++;
        let mnT = 255, mxT = 0, mnB = 255, mxB = 0;
        for (let dy = -4; dy <= 4; dy++) {
          const vT = gray[(t + dy) * W + x];
          const vB = gray[(b + dy) * W + x];
          if (vT < mnT) mnT = vT; if (vT > mxT) mxT = vT;
          if (vB < mnB) mnB = vB; if (vB > mxB) mxB = vB;
        }
        if (mxT - mnT >= threshold && mxB - mnB >= threshold) tbOk++;
      }
      const sideSupport = sideTot > 0 ? +(sideOk / sideTot).toFixed(3) : 0;
      const tbSupport = tbTot > 0 ? +(tbOk / tbTot).toFixed(3) : 0;
      return { label: obj.label, rect: [l, t, r, b], sideSupport, tbSupport, closed: sideSupport >= 0.45 };
    });

  const explicitObjects = auditClosureList(objectRects);
  const autoGroupsMeasured = autoObjectGroups.map((g) => {
    const objs = auditClosureList(g.objects);
    return {
      selector: g.selector,
      count: objs.length,
      allClosed: objs.every((o) => o.closed),
      minSideSupport: objs.length ? Math.min(...objs.map((o) => o.sideSupport)) : null,
      objects: objs,
    };
  });

  // If user passed explicit --objects, use those; otherwise surface the strongest auto-detected enclosed sibling group!
  const chosenObjects = explicitObjects.length
    ? explicitObjects
    : (autoGroupsMeasured.find((g) => g.allClosed) || autoGroupsMeasured[0])?.objects || [];
  const closureSource = explicitObjects.length
    ? "explicit"
    : chosenObjects.length
    ? `auto:${(autoGroupsMeasured.find((g) => g.allClosed) || autoGroupsMeasured[0]).selector}`
    : "none";

  // ---- Border-length selector culprits (makes [S] actionable on dense tables & <hr> grids too!) ----
  const borderBySel = new Map();
  for (const b of dom.boxes) {
    if (!b.sides || !b.sides.length) continue;
    const w = b.clip[2] - b.clip[0], h = b.clip[3] - b.clip[1];
    let len = 0;
    for (const sd of b.sides) {
      if (sd.w < 0.5) continue;
      len += (sd.side === "T" || sd.side === "B") ? w : h;
    }
    if (len < 16) continue;
    const key = (b.sel || b.tag.toLowerCase()).replace(/#[^.]+/, "");
    const cur = borderBySel.get(key) || { selector: key, nodes: 0, borderPx: 0 };
    cur.nodes++;
    cur.borderPx += len;
    borderBySel.set(key, cur);
  }
  const borderCulprits = [...borderBySel.values()]
    .sort((a, b) => b.borderPx - a.borderPx)
    .slice(0, 5)
    .map((x) => ({ ...x, borderPx: Math.round(x.borderPx) }));

  // ---- Anti-Bleaching Contrast Telemetry: signalLc, topAnchorDeltaL, semantic badgePunch, satShare ----
  const wq = (pairs, q) => {
    if (!pairs.length) return null;
    const s = [...pairs].sort((a, b) => a[0] - b[0]);
    const totW = s.reduce((acc, p) => acc + p[1], 0);
    let acc = 0;
    for (const [v, w] of s) { acc += w; if (acc >= q * totW) return v; }
    return s[s.length - 1][0];
  };

  // 1. Character-weighted text signal APCA |Lc|
  const textLcPairs = [];
  for (const r of dom.runs) {
    const n = Math.round(r.text.length * Math.min(1, r.visFrac));
    if (n <= 0) continue;
    let bg = r.bg;
    const rc = r.rects[0];
    if (rc) {
      const m = new Map();
      let best = null, bn = 0;
      for (let yy = rc[1] + 1; yy < rc[3] - 1; yy += 2) {
        for (let xx = rc[0] + 1; xx < rc[2] - 1; xx += 3) {
          const c = px(xx, yy);
          const k = ((c[0] >> 3) << 10) | ((c[1] >> 3) << 5) | (c[2] >> 3);
          const v = (m.get(k) || 0) + 1;
          m.set(k, v);
          if (v > bn) { bn = v; best = c; }
        }
      }
      if (best && Math.hypot(best[0] - r.bg[0], best[1] - r.bg[1], best[2] - r.bg[2]) > 30) bg = best;
    }
    const a = r.color[3] * r.op;
    const fg = [r.color[0] * a + bg[0] * (1 - a), r.color[1] * a + bg[1] * (1 - a), r.color[2] * a + bg[2] * (1 - a)];
    textLcPairs.push([Lc(fg, bg), n * r.fs * r.fs]);
  }
  const signalLc = wq(textLcPairs, 0.5);
  const signalLcP25 = wq(textLcPairs, 0.25);

  // 2. Top landmark header band luminance contrast against body canvas
  let topSum = 0, topN = 0, bodySum = 0, bodyN = 0;
  for (let y = 4; y < 60; y += 4) for (let x = 8; x < W - 8; x += 8) { topSum += L(x, y); topN++; }
  for (let y = 140; y < H - 40; y += 8) for (let x = 8; x < W - 8; x += 12) { bodySum += L(x, y); bodyN++; }
  const topMeanL = topN ? topSum / topN : 100;
  const bodyMeanL = bodyN ? bodySum / bodyN : 100;
  const topAnchorDeltaL = +Math.abs(topMeanL - bodyMeanL).toFixed(1);

  // 3. Semantic badge / verb chip figure-ground punch (|L*(fill) - L*(parent)| & OKLab chroma)
  const badges = [];
  for (const b of dom.boxes) {
    if (b.inter || b.media || b.dataBox) continue;
    if (b.bg[3] < 0.15 || b.textLen < 1 || b.textLen > 28) continue;
    const w = b.clip[2] - b.clip[0], h = b.clip[3] - b.clip[1];
    if (w < 26 || w > 170 || h < 15 || h > 44) continue;
    const dL = Math.abs(Lstar(b.effBg) - Lstar(b.parentBg));
    const chroma = oklab(...b.effBg)[1];
    if (dL < 1.5 && chroma < 0.015) continue;
    badges.push({ selector: b.sel, text: b.textShort.slice(0, 20), deltaL: +dL.toFixed(1), chroma: +chroma.toFixed(3) });
  }
  const badgeMedianDeltaL = badges.length ? +med(badges.map((x) => x.deltaL)).toFixed(1) : null;
  const badgeMedianChroma = badges.length ? +med(badges.map((x) => x.chroma)).toFixed(3) : null;

  // 4. Overall viewport chromatic vibrancy share
  let satN = 0, satTot = 0;
  for (let y = 0; y < H; y += 4) {
    for (let x = 0; x < W; x += 4) {
      const p = (y * W + x) * 4;
      const [ol, oC] = oklab(D[p], D[p + 1], D[p + 2]);
      satTot++;
      if (oC > 0.07 && ol > 0.20 && ol < 0.96) satN++;
    }
  }
  const satSharePct = +((satN / Math.max(1, satTot)) * 100).toFixed(2);

  return {
    metrics: {
      boldShare: +boldShare.toFixed(1),
      loudControlShare,
      pxRuleLen,
      pxCageEnergy,
    },
    contrast: {
      signalLc: signalLc != null ? +signalLc.toFixed(1) : null,
      signalLcP25: signalLcP25 != null ? +signalLcP25.toFixed(1) : null,
      topAnchorDeltaL,
      badgeCount: badges.length,
      badgeMedianDeltaL,
      badgeMedianChroma,
      badgeSample: badges.slice(0, 5),
      satSharePct,
    },
    extra: {
      salienceGini: +gini.toFixed(3),
      quietCells,
      loudControls,
      solidPrimaryCount: solidPrimaries.length,
      totalChars,
    },
    density: {
      interactive: inter.length,
      boxes: dom.boxes.length,
      runs: dom.runs.length,
      visibleEls: dom.visibleCount,
    },
    culprits: {
      bold: boldCulprits,
      wrappers: dom.wrappers || [],
      borders: borderCulprits,
      primaries: solidPrimaries.slice(0, 8),
    },
    objectClosure: {
      source: closureSource,
      count: chosenObjects.length,
      allClosed: chosenObjects.every((o) => o.closed),
      minSideSupport: chosenObjects.length ? Math.min(...chosenObjects.map((o) => o.sideSupport)) : null,
      objects: chosenObjects,
      autoGroups: autoGroupsMeasured.map(({ selector, count, allClosed, minSideSupport }) => ({
        selector, count, allClosed, minSideSupport,
      })),
    },
  };
}

/**
 * Draw crisp annotated overlay PNG highlighting wrappers (amber), competing solid CTAs (magenta),
 * and broken local object contours (red) directly on the 1440x900 capture canvas.
 */
function drawAnnotatedInPage({ W, H, wrappers, primaries, brokenObjects }) {
  const cvs = document.getElementById("c");
  const ctx = cvs.getContext("2d");
  const drawBox = (rect, color, tag) => {
    const [x0, y0, x1, y1] = rect;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.strokeRect(x0 + 1, y0 + 1, Math.max(4, x1 - x0 - 2), Math.max(4, y1 - y0 - 2));
    ctx.fillStyle = color;
    ctx.font = "bold 11px ui-monospace, Menlo, monospace";
    const tw = ctx.measureText(tag).width + 10;
    const ty = Math.max(16, y0);
    ctx.fillRect(x0, ty - 16, tw, 16);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(tag, x0 + 5, ty - 4);
    ctx.restore();
  };

  wrappers.forEach((w, i) => drawBox(w.rect, "#d97706", `W${i + 1} wrapper (${w.childCount} kids)`));
  if (primaries.length >= 3) {
    primaries.forEach((p, i) => drawBox(p.rect, "#c026d3", `P${i + 1} ${p.kind === "chromatic" ? "CTA" : "solid"}`));
  }
  brokenObjects.forEach((o, i) => drawBox(o.rect, "#dc2626", `X${i + 1} open ${Math.round(o.sideSupport * 100)}%`));

  // Compact translucent footer legend bar
  ctx.save();
  ctx.fillStyle = "rgba(15, 23, 42, 0.86)";
  ctx.fillRect(0, H - 28, W, 28);
  ctx.font = "12px -apple-system, BlinkMacSystemFont, sans-serif";
  ctx.fillStyle = "#f8fafc";
  const parts = [
    `UI Craft Overlay (1440x900)`,
    `Wrappers: ${wrappers.length} (amber)`,
    `Solid CTAs: ${primaries.length}${primaries.length >= 3 ? " [competing, magenta]" : ""}`,
    `Broken contours: ${brokenObjects.length} (red)`,
  ];
  ctx.fillText(parts.join("   ·   "), 14, H - 10);
  ctx.restore();

  return cvs.toDataURL("image/png").split(",")[1];
}

/**
 * Lightweight bounded in-context depth-2 disclosure probe (read-only safe: skips destructive labels).
 */
async function probeInContextGraph(page, maxProbes = 14) {
  const harvest = async () =>
    page.evaluate(() => {
      const VW = window.innerWidth, VH = window.innerHeight;
      const sels = "button, a[href], [role='tab'], [role='button'], [role='menuitem'], summary, select, input[type='checkbox'], input[type='radio']";
      const sigs = [];
      for (const el of document.querySelectorAll(sels)) {
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.top > VH || r.right < 0 || r.left > VW) continue;
        const cs = getComputedStyle(el);
        if (cs.visibility === "hidden" || cs.display === "none" || parseFloat(cs.opacity) < 0.05) continue;
        const txt = (el.innerText || el.getAttribute("aria-label") || el.getAttribute("title") || "").replace(/\s+/g, " ").trim().slice(0, 48);
        const role = el.getAttribute("role") || el.tagName.toLowerCase();
        sigs.push(`${role}:${txt}`);
      }
      return Array.from(new Set(sigs));
    });

  const baseSigs = new Set(await harvest());
  const baseUrl = page.url();
  const candidates = await page.evaluate((limit) => {
    const VW = window.innerWidth, VH = window.innerHeight;
    const danger = /\b(delete|remove|revoke|discard|logout|sign out|destroy|reset|pause vault|approve|deny|submit|pay|send)\b/i;
    const out = [];
    const els = document.querySelectorAll("button, [role='tab'], [role='button'], summary");
    for (let i = 0; i < els.length && out.length < limit; i++) {
      const el = els[i];
      const r = el.getBoundingClientRect();
      if (r.width < 12 || r.height < 12 || r.top < 0 || r.bottom > VH || r.left < 0 || r.right > VW) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === "hidden" || cs.display === "none") continue;
      const txt = (el.innerText || el.getAttribute("aria-label") || "").replace(/\s+/g, " ").trim();
      if (!txt || danger.test(txt)) continue;
      out.push({ x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2), txt: txt.slice(0, 40) });
    }
    return out;
  }, maxProbes);

  const in2 = new Set();
  for (const c of candidates) {
    try {
      await page.mouse.click(c.x, c.y);
      await page.waitForTimeout(160);
      if (page.url() !== baseUrl) {
        await page.goto(baseUrl, { waitUntil: "domcontentloaded", timeout: 10000 }).catch(() => {});
        await page.waitForTimeout(180);
        continue;
      }
      for (const sig of await harvest()) {
        if (!baseSigs.has(sig)) in2.add(sig);
      }
      await page.keyboard.press("Escape").catch(() => {});
      await page.waitForTimeout(80);
    } catch {
      // continue remaining controls
    }
  }
  return { n1: baseSigs.size, n2In: in2.size, n3: 0, n2Jump: null };
}

export function normalizeTargetUrl(target) {
  if (/^(https?|file):\/\//i.test(target)) return target;
  return pathToFileURL(resolve(target)).href;
}

/**
 * Capture and measure one screen at uniform 1440x900@1x.
 */
export async function measureUrl(target, options = {}) {
  const {
    outDir = null,
    objectSelector = null,
    withGraph = false,
    waitMs = 450,
    stripSelectors = [],
    storageState = null,
    dismissCookies = true,
  } = options;

  const url = normalizeTargetUrl(target);
  const browser = await launchChromium();

  try {
    const ctxOpts = {
      viewport: VIEWPORT,
      deviceScaleFactor: 1,
      locale: "en-US",
      colorScheme: "light",
      userAgent:
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
    };
    if (storageState) ctxOpts.storageState = resolve(storageState);

    const ctx = await browser.newContext(ctxOpts);
    const page = await ctx.newPage();
    const resp = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 35000 });
    const httpStatus = resp ? resp.status() : null;
    await page.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => {});
    if (waitMs > 0) await page.waitForTimeout(waitMs);

    if (dismissCookies && /^https?:/i.test(url)) {
      await page.evaluate(() => {
        const rx = /^(accept( all)?( cookies)?|allow all( cookies)?|agree|i agree|got it|reject all|decline|dismiss|close)$/i;
        for (const el of document.querySelectorAll("button,[role=button]")) {
          const txt = (el.innerText || el.getAttribute("aria-label") || "").trim();
          const r = el.getBoundingClientRect();
          if (r.width > 0 && r.height > 0 && rx.test(txt)) { el.click(); break; }
        }
      }).catch(() => {});
      await page.waitForTimeout(250);
    }

    if (stripSelectors.length) {
      await page.addStyleTag({ content: `${stripSelectors.join(",")} { display: none !important; }` }).catch(() => {});
      await page.waitForTimeout(60);
    }

    await page.addStyleTag({
      content: "*{caret-color:transparent!important;transition:none!important;animation-play-state:paused!important}",
    }).catch(() => {});

    const pngBuf = await page.screenshot({ type: "png" });
    let capturePath = null;
    let annotatedPath = null;
    if (outDir) {
      await mkdir(outDir, { recursive: true });
      capturePath = join(outDir, "capture.png");
      await writeFile(capturePath, pngBuf);
    }

    const dom = await page.evaluate(extractDOM, { x: 0, y: 0 });

    let objectRects = [];
    if (objectSelector) {
      objectRects = await page.evaluate((sel) => {
        const VW = window.innerWidth, VH = window.innerHeight;
        const out = [];
        document.querySelectorAll(sel).forEach((el, i) => {
          const r = el.getBoundingClientRect();
          if (r.width < 20 || r.height < 20 || r.bottom <= 0 || r.top >= VH || r.right <= 0 || r.left >= VW) return;
          const lbl = (
            el.querySelector("h1,h2,h3,h4,strong")?.textContent ||
            el.getAttribute("aria-label") ||
            (el.innerText || "").split(/\r?\n/).map((s) => s.trim()).find(Boolean) ||
            `${el.tagName.toLowerCase()}#${i + 1}`
          ).replace(/\s+/g, " ").trim().slice(0, 32);
          out.push({ label: lbl, rect: [r.left, r.top, r.right, r.bottom] });
        });
        return out;
      }, objectSelector);
    }

    const graph = withGraph ? await probeInContextGraph(page) : null;

    // Run pixel + DOM fusion + annotated overlay in isolated canvas page
    const canvasPage = await browser.newPage({ viewport: { width: 1500, height: 950 } });
    await canvasPage.setContent(`<canvas id="c" width="${VIEWPORT.width}" height="${VIEWPORT.height}"></canvas>`);
    await canvasPage.evaluate(async (dataUrl) => {
      const img = new Image();
      img.src = dataUrl;
      await img.decode();
      document.getElementById("c").getContext("2d").drawImage(img, 0, 0);
    }, `data:image/png;base64,${pngBuf.toString("base64")}`);

    const measured = await canvasPage.evaluate(measureInPage, {
      dom: { boxes: dom.boxes, runs: dom.runs, visibleCount: dom.visibleCount, wrappers: dom.wrappers },
      W: VIEWPORT.width,
      H: VIEWPORT.height,
      objectRects,
      autoObjectGroups: dom.autoObjectGroups,
    });

    if (outDir) {
      const brokenObjects = measured.objectClosure.objects.filter((o) => !o.closed);
      const b64Overlay = await canvasPage.evaluate(drawAnnotatedInPage, {
        W: VIEWPORT.width,
        H: VIEWPORT.height,
        wrappers: measured.culprits.wrappers,
        primaries: measured.culprits.primaries,
        brokenObjects,
      });
      annotatedPath = join(outDir, "annotated.png");
      await writeFile(annotatedPath, Buffer.from(b64Overlay, "base64"));
    }

    await canvasPage.close();
    await ctx.close();

    return {
      schemaVersion: "ui-craft/v4.1",
      measuredAt: new Date().toISOString(),
      url,
      httpStatus,
      title: dom.title,
      viewport: VIEWPORT,
      capturePath,
      annotatedPath,
      ...measured,
      graph,
    };
  } finally {
    await browser.close();
  }
}
