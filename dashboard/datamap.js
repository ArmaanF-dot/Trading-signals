/* Baco Data tab: your data as a vortex. Collections ride the wide rim at the top, models sit
   on the funnel wall (live ones deepest, retired studies high up), outputs circle near the tip and
   everything drains into the Baco core. Data spirals down the wall at a rate set by how much each
   collection took in over the last week, and every live price tick in this browser sends a bright
   particle all the way down to the home screen.
   three.js loads only when the tab is first opened. */
(() => {
  "use strict";
  const B = window.Baco;
  if (!B) return;
  const { $, esc, fmt, store } = B;
  const view = $("#v-data"), stage = $("#dm-stage"), panelEl = $("#dm-panel"), labelsEl = $("#dm-labels");
  const tipEl = $("#dm-tip"), msgEl = $("#dm-msg"), listEl = $("#dm-list");
  const THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js";
  const REPO = "https://github.com/ArmaanF-dot/trading-signals/blob/main/";
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const FAMILIES = {
    filings: { name: "Filings", hex: "#6f95c9" },
    markets: { name: "Markets", hex: null },        // theme accent
    alt: { name: "Alternative data", hex: "#58a891" },
    world: { name: "World", hex: "#c48a5c" },
    sport: { name: "Sport", hex: null },            // theme brand
    life: { name: "Daily life", hex: "#9488c2" },
  };
  const FAM_ORDER = Object.keys(FAMILIES);
  const STATUS = { live: "Live on Baco", tracking: "Logging forward", retired: "Tested, no edge" };

  let T = null;               // three.js module
  let DM = null, sig = "";    // current data map and its signature
  let ctx = null;             // scene state
  let filter = "all", selected = null, hovered = null, mode = store.get("dmMode", "3d");
  let spinning = !reduceMotion && store.get("dmSpin", true);
  let ticks = 0;

  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const famHex = (f) => FAMILIES[f]?.hex || (f === "sport" ? css("--brand") : css("--accent"));
  const bytes = (n) => n >= 1e6 ? `${fmt(n / 1e6, 1)} MB` : n >= 1e3 ? `${fmt(n / 1e3, 0)} KB` : `${n} B`;
  const count = (n) => n >= 1e6 ? `${fmt(n / 1e6, 1)}m` : n >= 1e4 ? `${fmt(n / 1e3, 0)}k` : fmt(n, 0);
  const sum = (a) => a.reduce((s, x) => s + x, 0);
  const recent = (c) => sum((c.daily || []).slice(-7));
  const freshDays = (c) => c.kind === "live" ? 0 : c.newest ? B.ageDays(c.newest) : Infinity;
  const when = (c) => c.kind === "live" ? "Streaming now" : c.newest ? `${B.shortDate(c.newest)} · ${B.daysAgo(c.newest)}` : c.stored ? "No data yet" : "Fetched at each build";

  // ---------- graph: nodes and links from data.json ----------
  function graph(dm) {
    const nodes = new Map();
    for (const c of dm.collections) nodes.set(c.id, { ...c, type: "collection" });
    for (const m of dm.models) nodes.set(m.id, { ...m, type: "model" });
    for (const o of dm.outputs) nodes.set(o.id, { ...o, type: "output" });
    nodes.set("core", { id: "core", type: "core", name: "Baco" });
    const links = dm.links.filter((l) => nodes.has(l.from) && nodes.has(l.to)).map((l) => ({ ...l }));
    for (const o of dm.outputs) links.push({ from: o.id, to: "core" });
    for (const n of nodes.values()) { n.in = []; n.out = []; }
    links.forEach((l, i) => { l.i = i; nodes.get(l.from).out.push(l); nodes.get(l.to).in.push(l); });
    return { nodes, links };
  }

  const circMean = (items) => {
    let x = 0, y = 0;
    for (const [a, w] of items) { x += Math.cos(a) * w; y += Math.sin(a) * w; }
    return Math.atan2(y, x);
  };
  // Spread angles on one ring so nothing overlaps, keeping the order.
  function spread(list, minGap) {
    if (list.length < 2) return;
    list.sort((a, b) => a.ang - b.ang);
    for (let it = 0; it < 60; it++) {
      let moved = false;
      for (let i = 0; i < list.length; i++) {
        const a = list[i], b = list[(i + 1) % list.length];
        let d = b.ang - a.ang; if (i === list.length - 1) d += Math.PI * 2;
        if (d < minGap) { const push = (minGap - d) / 2; a.ang -= push; b.ang += push; moved = true; }
      }
      if (!moved) break;
    }
  }

  // ---------- vortex geometry ----------
  // Everything sits on the wall of a funnel: wide at the top where the collections are, narrowing
  // to the Baco core at the tip. The funnel turns, faster towards the bottom, and twists back and
  // forth so the links stay readable. Data spirals down the wall from level to level.
  const Y_TOP = 14, Y_BOT = -11;
  const hNorm = (y) => Math.max(0, Math.min(1, (y - Y_BOT) / (Y_TOP - Y_BOT)));
  const funnel = (y) => 1.5 + 18.5 * Math.pow(hNorm(y), 1.65);
  const omega = (y) => 0.06 + 0.9 * Math.pow(1 - hNorm(y), 2.4);       // debris spin, rad/s
  const twist = (y, T) => 0.12 * T + 0.55 * Math.sin(T * 0.21) * Math.pow(1 - hNorm(y), 2); // node phase

  function layout(g) {
    const cols = [...g.nodes.values()].filter((n) => n.type === "collection")
      .sort((a, b) => FAM_ORDER.indexOf(a.family) - FAM_ORDER.indexOf(b.family));
    const gap = 0.9, slots = cols.length + FAM_ORDER.length * gap;
    cols.forEach((c, i) => {
      c.ang = (Math.PI * 2 * (i + FAM_ORDER.indexOf(c.family) * gap)) / slots;
      c.y = 12.2 + Math.sin(c.ang * 3) * 0.9;
    });
    // Live models sit deepest in the funnel, closest to Baco; retired studies high on the wall.
    const level = { live: 1.2, tracking: 4.4, retired: 7.4 };
    const models = [...g.nodes.values()].filter((n) => n.type === "model");
    for (const m of models) {
      m.ang = circMean(m.in.map((l) => { const s = g.nodes.get(l.from); return [s.ang, s.id === "prices" || s.id === "quotes" ? 0.25 : 1]; }));
      m.y = level[m.status] ?? level.retired;
    }
    for (const st of Object.keys(level)) {
      const list = models.filter((m) => m.status === st);
      spread(list, st === "live" ? 0.62 : st === "tracking" ? 0.7 : 0.4);
      // Retired studies alternate a little up and down so their labels don't collide.
      if (st === "retired") list.forEach((m, i) => { m.y += (i % 2 ? 0.9 : -0.3); });
    }
    const outs = [...g.nodes.values()].filter((n) => n.type === "output");
    for (const o of outs) { o.ang = circMean(o.in.map((l) => [g.nodes.get(l.from).ang, 1])); o.y = -3.4; }
    spread(outs, 0.7);
    const core = g.nodes.get("core"); core.ang = 0; core.y = -9.2;
    for (const n of g.nodes.values()) n.rk = n.type === "core" ? 0 : 1;   // share of the funnel radius
  }

  // Node position at vortex time T (cylindrical: angle, y, radius).
  function nodeCyl(n, T, out) {
    out.a = n.ang + twist(n.y, T); out.y = n.y; out.r = funnel(n.y) * n.rk;
    return out;
  }
  const cA = {}, cB = {};
  // Point t along a link: height and radius run straight down the wall, the angle winds round.
  function linkPoint(l, t, T, v) {
    const a = nodeCyl(ctx.g.nodes.get(l.from), T, cA), b = nodeCyl(ctx.g.nodes.get(l.to), T, cB);
    let d = b.a - a.a; d = Math.atan2(Math.sin(d), Math.cos(d));
    const e = t * t * (3 - 2 * t);
    const ang = a.a + (d + l.wind) * e;
    const y = a.y + (b.y - a.y) * e;
    const r = Math.min(a.r + (b.r - a.r) * t, funnel(y) * 1.02);
    return v.set(Math.cos(ang) * r, y, Math.sin(ang) * r);
  }

  // ---------- scene ----------
  function colour(n) {
    if (n.type === "collection") return famHex(n.family);
    if (n.type === "model") return n.status === "live" ? css("--accent") : n.status === "tracking" ? css("--warn") : css("--text-3");
    return css("--accent");
  }
  const darkTheme = () => {
    const c = new T.Color(css("--bg") || "#000"); return c.r * 0.3 + c.g * 0.59 + c.b * 0.11 < 0.5;
  };

  const POINT_VS = `attribute float size; attribute float alpha; attribute vec3 color; varying vec3 vC; varying float vA; uniform float uScale;
    void main() { vC = color; vA = alpha; vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_PointSize = size * uScale / -mv.z; gl_Position = projectionMatrix * mv; }`;
  const POINT_FS = `varying vec3 vC; varying float vA;
    void main() { float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard; gl_FragColor = vec4(vC, vA * pow(smoothstep(0.5, 0.0, d), 1.6)); }`;
  function pointLayer(max, blending) {
    const geo = new T.BufferGeometry();
    const pos = new Float32Array(max * 3), col = new Float32Array(max * 3), size = new Float32Array(max), alpha = new Float32Array(max);
    geo.setAttribute("position", new T.BufferAttribute(pos, 3));
    geo.setAttribute("color", new T.BufferAttribute(col, 3));
    geo.setAttribute("size", new T.BufferAttribute(size, 1));
    geo.setAttribute("alpha", new T.BufferAttribute(alpha, 1));
    const mat = new T.ShaderMaterial({ uniforms: { uScale: { value: 1 } }, vertexShader: POINT_VS, fragmentShader: POINT_FS,
      transparent: true, depthWrite: false, blending });
    const pts = new T.Points(geo, mat); pts.frustumCulled = false;
    return { pts, mat, pos, col, size, alpha, max, geo,
      put(i, v, c, s, a) { pos[i * 3] = v.x; pos[i * 3 + 1] = v.y; pos[i * 3 + 2] = v.z; col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b; size[i] = s; alpha[i] = a; },
      flush(n) { alpha.fill(0, n); for (const k of ["position", "color", "size", "alpha"]) geo.attributes[k].needsUpdate = true; } };
  }

  function build() {
    const g = graph(DM); layout(g);
    const dark = darkTheme(), blend = dark ? T.AdditiveBlending : T.NormalBlending;
    const scene = new T.Scene();
    const group = new T.Group(); scene.add(group);

    // Faint rings marking each level of the funnel.
    for (const y of [12.2, 7.4, 4.4, 1.2, -3.4]) {
      const r = funnel(y), pts = [];
      for (let i = 0; i <= 128; i++) { const a = (i / 128) * Math.PI * 2; pts.push(new T.Vector3(Math.cos(a) * r, y, Math.sin(a) * r)); }
      const line = new T.Line(new T.BufferGeometry().setFromPoints(pts), new T.LineBasicMaterial({ color: new T.Color(css("--text-3")), transparent: true, opacity: dark ? 0.1 : 0.16, depthWrite: false }));
      group.add(line);
    }

    for (const l of g.links) {
      const a = g.nodes.get(l.from), b = g.nodes.get(l.to);
      l.status = a.type === "model" ? a.status : b.type === "model" ? b.status : "live";
      l.hex = a.type === "collection" ? famHex(a.family) : css("--accent");
      l.col = new T.Color(l.hex);
      // Each link winds part of a turn round the funnel on its way down.
      l.wind = a.type === "collection" ? 1.4 : a.type === "model" ? 0.8 : 0.5;
      l.base = l.status === "live" ? (dark ? 0.3 : 0.4) : l.status === "tracking" ? 0.2 : 0.07;
      const geo = new T.BufferGeometry(); geo.setAttribute("position", new T.BufferAttribute(new Float32Array(41 * 3), 3));
      l.line = new T.Line(geo, new T.LineBasicMaterial({ color: l.col, transparent: true, opacity: l.base, depthWrite: false, blending: blend }));
      l.line.frustumCulled = false;
      group.add(l.line);
      const src = a.type === "collection" ? a : null;
      const act = src ? (src.kind === "live" ? 1.3 : 0.35 + Math.min(1, Math.log10(1 + recent(src)) / 2.5)) : 0;
      l.rate = src ? (l.status === "live" ? 1.6 : l.status === "tracking" ? 0.8 : 0.1) * act : 0;
      l.acc = Math.random();
    }
    for (const n of g.nodes.values()) {
      n.col = new T.Color(colour(n)); n.pulse = 0;
      n.size = n.type === "core" ? 7 : n.type === "collection" ? (n.kind === "live" || !n.rows ? 2.6 : Math.min(5, 1.8 + 0.7 * Math.log10(n.rows + 1)))
        : n.type === "output" ? 2.8 : n.status === "retired" ? 1.5 : 2.6;
      const d = freshDays(n);
      n.fresh = n.type !== "collection" ? 1 : d <= 1 ? 1 : d <= 3 ? 0.7 : d <= 10 ? 0.45 : isFinite(d) ? 0.25 : 0.5;
    }

    // Debris: the body of the vortex. Most of it swirls down the wall; some rises up the eye.
    const DEBRIS = innerWidth < 700 ? 2600 : 5200;
    const debris = [];
    for (let i = 0; i < DEBRIS; i++) {
      const up = Math.random() < 0.14;
      debris.push({ h: Math.random(), a: Math.random() * Math.PI * 2, j: Math.random(), up, s: 0.5 + Math.random() });
    }
    const dLayer = pointLayer(DEBRIS, blend), nLayer = pointLayer(g.nodes.size * 2, blend), pLayer = pointLayer(1600, blend);
    group.add(dLayer.pts, pLayer.pts, nLayer.pts);

    const camera = new T.PerspectiveCamera(38, 1, 0.1, 400);
    const renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1));
    renderer.outputColorSpace = T.SRGBColorSpace;
    stage.prepend(renderer.domElement);

    labelsEl.innerHTML = "";
    for (const n of g.nodes.values()) {
      const el = document.createElement("span");
      el.className = `dm-label t-${n.type}${n.status ? " s-" + n.status : ""}`;
      el.textContent = n.name;
      labelsEl.appendChild(el); n.label = el;
    }

    return { g, scene, group, camera, renderer, dark, debris, dLayer, nLayer, pLayer, parts: [], vt: 0,
      debrisCol: new T.Color(css("--text-3")), eyeCol: new T.Color(css("--accent")),
      orbit: { theta: 0.5, phi: 1.4, radius: 58, vt: 0, vp: 0, target: new T.Vector3(0, 0.5, 0) },
      w: 0, h: 0, raf: 0, t0: 0, idleSince: 0, screen: new Map() };
  }

  function dispose() {
    if (!ctx) return;
    cancelAnimationFrame(ctx.raf);
    ctx.scene.traverse((o) => { o.geometry?.dispose(); o.material?.dispose?.(); });
    ctx.renderer.dispose(); ctx.renderer.domElement.remove();
    ctx = null;
  }

  // ---------- particles ----------
  const tmp = { v: null, c: null };
  function emit(l, opts = {}) {
    if (!ctx || ctx.parts.length >= ctx.pLayer.max) return;
    ctx.parts.push({ l, t: 0, speed: (opts.speed || 0.22) * (0.75 + Math.random() * 0.5), size: opts.size || 1.1, col: opts.col || l.col, chain: opts.chain ?? 0.6, tick: !!opts.tick, off: (Math.random() - 0.5) * 0.5 });
  }
  function arrive(p) {
    const n = ctx.g.nodes.get(p.l.to);
    n.pulse = Math.min(1, n.pulse + (p.tick ? 0.7 : 0.3));
    // Data that reaches a live model carries on through to what it produces, then into Baco.
    if (n.out.length && (p.tick || Math.random() < p.chain) && (n.type !== "model" || n.status === "live")) {
      const next = n.out[Math.floor(Math.random() * n.out.length)];
      emit(next, { speed: p.speed * 1.15, size: p.size, col: p.tick ? p.col : null, chain: n.type === "output" ? 1 : 0.9, tick: p.tick });
    }
  }
  function stepParticles(dt) {
    ctx.vt += dt;
    for (const l of ctx.g.links) {
      if (!l.rate || !visibleLink(l)) continue;
      l.acc += l.rate * dt;
      while (l.acc >= 1) { l.acc -= 1; emit(l); }
    }
    let w = 0;
    for (const p of ctx.parts) {
      p.t += p.speed * dt * (p.l.status === "retired" ? 0.5 : 1);
      if (p.t >= 1) { arrive(p); continue; }
      ctx.parts[w++] = p;
    }
    ctx.parts.length = w;
    // Debris: swirl, sink and respawn at the rim; the updraft rises through the eye.
    for (const d of ctx.debris) {
      const y = Y_BOT + d.h * (Y_TOP - Y_BOT);
      d.a += omega(y) * dt * (0.7 + d.j * 0.8) * (d.up ? 0.6 : 1);
      d.h += (d.up ? 0.035 : -0.018 * (0.6 + d.j)) * dt;
      if (d.h < 0) { d.h = 1; d.a = Math.random() * Math.PI * 2; }
      if (d.h > 1) { d.h = 0; }
    }
  }
  function fillBuffers() {
    const f = focusSet(), T0 = ctx.vt, v = tmp.v;
    // Debris
    const { debris, dLayer, debrisCol, eyeCol } = ctx;
    const dimAll = f ? 0.35 : 1, base = ctx.dark ? 0.34 : 0.3;
    for (let i = 0; i < debris.length; i++) {
      const d = debris[i], y = Y_BOT + d.h * (Y_TOP - Y_BOT), R = funnel(y);
      const r = d.up ? R * 0.22 * d.j : R * (0.86 + 0.28 * d.j);
      v.set(Math.cos(d.a) * r, y + (d.j - 0.5) * 0.6, Math.sin(d.a) * r);
      const fade = Math.min(1, d.h * 6, (1 - d.h) * 6);
      dLayer.put(i, v, d.up ? eyeCol : debrisCol, d.s * (d.up ? 0.8 : 0.75), fade * base * dimAll * (d.up ? 0.9 : 1));
    }
    dLayer.flush(debris.length);
    // Data particles
    const { pLayer, parts } = ctx;
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      linkPoint(p.l, p.t, T0, v);
      v.y += p.off * Math.sin(p.t * Math.PI);
      const edge = Math.min(1, p.t * 8, (1 - p.t) * 8);
      pLayer.put(i, v, p.col, p.tick ? p.size * 1.8 : p.size, edge * (f && !f.links.has(p.l.i) ? 0.08 : p.tick ? 1 : 0.9));
    }
    pLayer.flush(parts.length);
    // Nodes: a bright point with a halo whose strength shows freshness.
    const { nLayer } = ctx; let k = 0;
    for (const n of ctx.g.nodes.values()) {
      const c = nodeCyl(n, T0, cA);
      v.set(Math.cos(c.a) * c.r, c.y, Math.sin(c.a) * c.r); n.at = n.at || new T.Vector3(); n.at.copy(v);
      const on = !n.dim, hot = n === hovered || n === selected;
      const a = on ? (n.type === "model" && n.status === "retired" ? 0.55 : 1) : 0.08;
      nLayer.put(k++, v, n.col, n.size * (1 + n.pulse * 0.6 + (hot ? 0.3 : 0)), a);
      nLayer.put(k++, v, n.col, n.size * (3.4 + n.pulse * 1.5), a * (0.06 + 0.16 * n.fresh) * (ctx.dark ? 1 : 0.7));
    }
    nLayer.flush(k);
    // Links follow the turning funnel.
    for (const l of ctx.g.links) {
      const arr = l.line.geometry.attributes.position;
      for (let i = 0; i <= 40; i++) { linkPoint(l, i / 40, T0, v); arr.setXYZ(i, v.x, v.y, v.z); }
      arr.needsUpdate = true;
    }
  }

  // Live price ticks from Baco's own streams: each changed price sends a particle.
  const seen = new Map();
  function pollTicks() {
    if (!ctx) return;
    const link = ctx.g.links.find((l) => l.from === "live");
    let n = 0;
    for (const [k, q] of [...Object.entries(B.us || {}), ...Object.entries(B.crypto || {})]) {
      const p = q && q.price;
      if (p == null) continue;
      if (seen.has(k) && seen.get(k) !== p) n++;
      seen.set(k, p);
    }
    if (n) {
      ticks += n;
      if (link) for (let i = 0; i < Math.min(n, 6); i++) emit(link, { tick: true, speed: 0.4, col: new T.Color(css("--up")), size: 1.3 });
      const el = $("#dm-ticks"); if (el) el.textContent = fmt(ticks, 0);
    }
  }

  // ---------- focus, filter and highlight ----------
  function visibleNode(n) {
    if (filter === "all" || n.type === "core" || n.type === "output") return true;
    if (n.type === "model") return n.status === filter;
    return n.out.some((l) => ctx.g.nodes.get(l.to).status === filter);
  }
  const visibleLink = (l) => visibleNode(ctx.g.nodes.get(l.from)) && visibleNode(ctx.g.nodes.get(l.to)) && (filter === "all" || l.status === filter || l.to === "core");
  let focusCache = null, focusKey = "";
  function focusSet() {
    const n = hovered || selected;
    if (!n || !ctx) return null;
    if (focusKey === n.id) return focusCache;
    const nodes = new Set([n.id]), links = new Set();
    const walk = (x, dir) => { for (const l of dir ? x.out : x.in) { if (links.has(l.i)) continue; links.add(l.i); const y = ctx.g.nodes.get(dir ? l.to : l.from); nodes.add(y.id); if (y.type !== "core") walk(y, dir); } };
    const start = ctx.g.nodes.get(n.id) || n;
    walk(start, true); walk(start, false);
    focusKey = n.id; focusCache = { nodes, links };
    return focusCache;
  }
  function applyStyles() {
    const f = focusSet();
    for (const n of ctx.g.nodes.values()) n.dim = !visibleNode(n) || (f && !f.nodes.has(n.id));
    for (const l of ctx.g.links) {
      const on = !f || f.links.has(l.i);
      l.line.material.opacity = !visibleLink(l) ? 0.015 : f ? (on ? Math.max(0.6, l.base) : 0.025) : l.base;
    }
  }

  // ---------- camera and input ----------
  function pickAt(x, y) {
    let best = null, bd = 18 * 18;
    for (const n of ctx.g.nodes.values()) {
      const s = ctx.screen.get(n.id); if (!s || n.dim && filter !== "all") continue;
      const d = (s[0] - x) ** 2 + (s[1] - y) ** 2;
      if (d < bd) { bd = d; best = n; }
    }
    return best;
  }
  function bindInput() {
    const el = ctx.renderer.domElement, o = ctx.orbit, ptrs = new Map();
    let drag = null, pinch = 0, moved = 0;
    el.addEventListener("pointerdown", (e) => { el.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, [e.clientX, e.clientY]); drag = [e.clientX, e.clientY]; moved = 0; ctx.idleSince = performance.now(); });
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect();
      ctx.mx = e.clientX - r.left; ctx.my = e.clientY - r.top;
      if (!ptrs.has(e.pointerId)) return;
      ptrs.set(e.pointerId, [e.clientX, e.clientY]);
      if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (pinch) { o.radius = Math.max(28, Math.min(o.fit * 1.35, o.radius * pinch / d)); o.zoomed = true; }
        pinch = d; return;
      }
      if (!drag) return;
      const dx = e.clientX - drag[0], dy = e.clientY - drag[1]; drag = [e.clientX, e.clientY]; moved += Math.abs(dx) + Math.abs(dy);
      o.vt = -dx * 0.0042; o.vp = -dy * 0.0042; ctx.idleSince = performance.now();
    });
    const up = (e) => {
      ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch = 0;
      if (drag && moved < 6 && e.type === "pointerup") select(pickAt(ctx.mx, ctx.my));
      if (!ptrs.size) drag = null;
    };
    el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
    el.addEventListener("pointerleave", () => { ctx.mx = null; });
    el.addEventListener("wheel", (e) => { e.preventDefault(); o.radius = Math.max(28, Math.min(o.fit * 1.35, o.radius * Math.exp(e.deltaY * 0.001))); o.zoomed = true; ctx.idleSince = performance.now(); }, { passive: false });
    el.addEventListener("dblclick", () => { o.radius = o.fit; o.zoomed = false; o.phi = 1.4; select(null); });
  }

  function resize() {
    if (!ctx) return;
    const r = stage.getBoundingClientRect();
    if (r.width === ctx.w && r.height === ctx.h) return;
    ctx.w = r.width; ctx.h = r.height;
    ctx.renderer.setSize(r.width, r.height, false);
    ctx.camera.aspect = r.width / Math.max(1, r.height); ctx.camera.updateProjectionMatrix();
    const s = r.height * ctx.renderer.getPixelRatio();
    ctx.dLayer.mat.uniforms.uScale.value = ctx.pLayer.mat.uniforms.uScale.value = ctx.nLayer.mat.uniforms.uScale.value = s * 0.5;
    const o = ctx.orbit; o.fit = 58 * Math.max(1, 1.5 / ctx.camera.aspect);
    if (!o.zoomed) o.radius = o.fit;
  }

  // ---------- frame ----------
  let lastPoll = 0;
  function frame(t) {
    ctx.raf = requestAnimationFrame(frame);
    if (view.hidden || document.hidden || mode !== "3d") return;
    const dt = Math.min(0.05, ctx.t0 ? (t - ctx.t0) / 1000 : 0.016); ctx.t0 = t;
    resize();
    const o = ctx.orbit;
    o.theta += o.vt; o.phi = Math.max(0.5, Math.min(1.55, o.phi + o.vp));
    o.vt *= 0.9; o.vp *= 0.88;
    const cam = ctx.camera;
    cam.position.set(o.target.x + o.radius * Math.sin(o.phi) * Math.cos(o.theta), o.target.y + o.radius * Math.cos(o.phi), o.target.z + o.radius * Math.sin(o.phi) * Math.sin(o.theta));
    cam.lookAt(o.target);

    if (t - lastPoll > 150) { lastPoll = t; pollTicks(); }
    // Pause freezes the vortex; live ticks still arrive.
    stepParticles(spinning ? (reduceMotion ? dt * 0.3 : dt) : 0);
    fillBuffers();

    ctx.screen.clear();
    for (const n of ctx.g.nodes.values()) {
      tmp.v.copy(n.at).project(cam);
      if (tmp.v.z < 1) ctx.screen.set(n.id, [(tmp.v.x * 0.5 + 0.5) * ctx.w, (-tmp.v.y * 0.5 + 0.5) * ctx.h]);
    }
    const h = ctx.mx != null ? pickAt(ctx.mx, ctx.my) : null;
    if (h !== hovered) { hovered = h; focusKey = ""; applyStyles(); stage.style.cursor = h ? "pointer" : "grab"; }

    for (const n of ctx.g.nodes.values()) { n.pulse *= Math.pow(0.05, dt); placeLabel(n, cam); }
    if (hovered && ctx.mx != null) {
      tipEl.hidden = false; tipEl.innerHTML = tip(hovered);
      const x = Math.min(ctx.w - tipEl.offsetWidth - 8, ctx.mx + 14), y = Math.min(ctx.h - tipEl.offsetHeight - 8, ctx.my + 14);
      tipEl.style.transform = `translate(${Math.max(8, x)}px, ${Math.max(8, y)}px)`;
    } else tipEl.hidden = true;
    ctx.renderer.render(ctx.scene, cam);
  }

  function placeLabel(n, cam) {
    const el = n.label, s = ctx.screen.get(n.id);
    const f = focusSet();
    const show = s && !n.dim && (n.type !== "model" || (f ? f.nodes.has(n.id) : filter === n.status) || n === hovered);
    const dist = cam.position.distanceTo(n.at);
    const op = show ? Math.max(0.4, Math.min(1, 1.7 - (dist - 40) / 40)) : 0;
    if (s) el.style.transform = `translate(${s[0].toFixed(1)}px, ${(s[1] + 10).toFixed(1)}px) translate(-50%, 0)`;
    el.style.opacity = op.toFixed(2);
    el.classList.toggle("on", n === selected || n === hovered);
  }

  // ---------- panel ----------
  function bars(daily, hex, h = 44) {
    const max = Math.max(1, ...daily), w = 100 / daily.length;
    return `<svg class="dm-bars" viewBox="0 0 100 ${h}" preserveAspectRatio="none" aria-hidden="true">${daily.map((v, i) =>
      `<rect x="${(i * w + w * 0.15).toFixed(2)}" y="${(h - (v / max) * h).toFixed(2)}" width="${(w * 0.7).toFixed(2)}" height="${((v / max) * h).toFixed(2)}" fill="${hex}"${v ? "" : ' opacity=".25"'}/>`).join("")}</svg>`;
  }
  // Rows taken in per day across every collection, stacked by family.
  function stacked(h = 64) {
    const days = DM.days || 30, fam = {};
    for (const c of DM.collections) { fam[c.family] = fam[c.family] || new Array(days).fill(0); (c.daily || []).forEach((v, i) => fam[c.family][i] += Math.log10(1 + v)); }
    const tot = new Array(days).fill(0); for (const a of Object.values(fam)) a.forEach((v, i) => tot[i] += v);
    const max = Math.max(1, ...tot), w = 100 / days;
    let out = "";
    for (let i = 0; i < days; i++) {
      let y = h;
      for (const f of FAM_ORDER) {
        const v = fam[f]?.[i] || 0; if (!v) continue;
        const hh = (v / max) * h; y -= hh;
        out += `<rect x="${(i * w + w * 0.15).toFixed(2)}" y="${y.toFixed(2)}" width="${(w * 0.7).toFixed(2)}" height="${hh.toFixed(2)}" fill="${famHex(f)}"/>`;
      }
    }
    return `<svg class="dm-bars" viewBox="0 0 100 ${h}" preserveAspectRatio="none" aria-hidden="true">${out}</svg>`;
  }
  const chip = (n) => `<button type="button" class="dm-chip" data-dm="${esc(n.id)}"><i style="background:${colour(n)}"></i>${esc(n.name)}</button>`;
  const kv = (rows) => `<dl class="dm-kv">${rows.filter(Boolean).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>`;
  function outputCount(id) {
    const d = B.data || {}, s = d.signals || {};
    const n = { o_watch: s.watchlist?.length, o_avoid: s.avoid?.length, o_combo: s.combo?.length, o_feed: d.feed?.rows?.length,
      o_world: d.world_events?.events?.length, o_fight: d.ufc?.fights?.length ?? d.ufc?.bouts?.length }[id];
    return n == null ? null : fmt(n, 0);
  }
  function tip(n) {
    if (n.type === "collection") return `<b>${esc(n.name)}</b><span>${n.rows ? count(n.rows) + " rows · " : ""}${esc(when(n))}</span>`;
    if (n.type === "model") return `<b>${esc(n.name)}</b><span>${esc(STATUS[n.status] || "")}</span>`;
    if (n.type === "output") { const c = outputCount(n.id); return `<b>${esc(n.name)}</b><span>${c != null ? c + " items · " : ""}Select to see what feeds it</span>`; }
    return `<b>Baco</b><span>Everything lands here</span>`;
  }

  function renderPanel() {
    if (!DM) { panelEl.innerHTML = ""; return; }
    const g = ctx?.g || graph(DM);
    const n = selected && g.nodes.get(selected.id);
    let html;
    if (!n || n.type === "core") {
      const cols = DM.collections, models = DM.models;
      const by = (s) => models.filter((m) => m.status === s).length;
      const added = sum(cols.map((c) => sum(c.daily || [])));
      html = `<p class="eyebrow">Overview · ${esc(B.shortDate(DM.as_of))}</p>
        <h2>Your data</h2>
        <div class="dm-stats">
          <div><b>${cols.length}</b><span>collections</span></div>
          <div><b>${count(sum(cols.map((c) => c.rows || 0)))}</b><span>rows stored</span></div>
          <div><b>${count(added)}</b><span>rows in ${DM.days} days</span></div>
          <div><b id="dm-ticks">${fmt(ticks, 0)}</b><span>live ticks seen</span></div>
        </div>
        <h3 class="dm-h">Intake, last ${DM.days} days</h3>${stacked()}
        <p class="dm-note">Rows added per day, by family (log scale, so small collectors still show).</p>
        <h3 class="dm-h">Models</h3>
        <div class="dm-legend">
          <span><i class="sh live"></i>${by("live")} live on Baco</span>
          <span><i class="sh tracking"></i>${by("tracking")} logging forward</span>
          <span><i class="sh retired"></i>${by("retired")} tested, no edge</span>
        </div>
        <h3 class="dm-h">Families</h3>
        <div class="dm-legend">${FAM_ORDER.filter((f) => cols.some((c) => c.family === f)).map((f) => `<span><i style="background:${famHex(f)}"></i>${esc(FAMILIES[f].name)}</span>`).join("")}</div>
        <p class="dm-note">The glow round a collection is brightest when it updated today and fades as the data goes stale. Bigger points hold more rows.</p>`;
    } else if (n.type === "collection") {
      const feeds = n.out.map((l) => g.nodes.get(l.to));
      html = `<p class="eyebrow"><i class="dm-fam" style="background:${famHex(n.family)}"></i>${esc(FAMILIES[n.family]?.name || n.family)}</p>
        <h2>${esc(n.name)}</h2><p class="dm-src">${esc(n.source)}</p>
        ${kv([n.rows ? ["Rows", fmt(n.rows, 0)] : null, n.files > 1 ? ["Files", fmt(n.files, 0)] : null, n.bytes ? ["Size", bytes(n.bytes)] : null,
          ["Newest", esc(when(n))], ["Updates", esc(n.cadence || "–")], n.workflow ? ["Job", `<code>${esc(n.workflow)}</code>`] : null])}
        ${sum(n.daily || []) ? `<h3 class="dm-h">Rows added, last ${DM.days} days</h3>${bars(n.daily, famHex(n.family))}` : ""}
        <h3 class="dm-h">Feeds</h3><div class="dm-chips">${feeds.map(chip).join("")}</div>`;
    } else if (n.type === "model") {
      const ins = n.in.map((l) => g.nodes.get(l.from)), outs = n.out.map((l) => g.nodes.get(l.to));
      html = `<p class="eyebrow">Model</p><h2>${esc(n.name)}</h2>
        <span class="badge ${n.status === "live" ? "up" : n.status === "tracking" ? "warn" : ""}">${esc(STATUS[n.status] || n.status)}</span>
        ${n.verdict ? `<p class="dm-verdict">${esc(n.verdict)}</p>` : ""}
        <h3 class="dm-h">Takes in</h3><div class="dm-chips">${ins.map(chip).join("")}</div>
        ${outs.length ? `<h3 class="dm-h">Puts on Baco</h3><div class="dm-chips">${outs.map(chip).join("")}</div>` : ""}
        ${n.report ? `<p class="dm-link"><a href="${REPO}${esc(n.report)}" target="_blank" rel="noopener">Read the report</a></p>` : ""}`;
    } else {
      const from = n.in.map((l) => g.nodes.get(l.from)), c = outputCount(n.id);
      const srcs = [...new Set(from.flatMap((m) => m.in.map((l) => l.from)))].map((id) => g.nodes.get(id));
      html = `<p class="eyebrow">On Baco</p><h2>${esc(n.name)}</h2>
        ${c != null ? kv([["Items now", c]]) : ""}
        <h3 class="dm-h">Made by</h3><div class="dm-chips">${from.map(chip).join("")}</div>
        <h3 class="dm-h">From</h3><div class="dm-chips">${srcs.map(chip).join("")}</div>
        <p class="dm-link"><button type="button" class="btn" data-go="${esc(n.view)}">Open ${esc(n.name.toLowerCase())}</button></p>`;
    }
    panelEl.innerHTML = (n ? `<button type="button" class="dm-back" data-dm="">← All data</button>` : "") + html;
  }

  function select(n) {
    selected = n && n.type !== "core" ? n : null;
    focusKey = ""; if (ctx) applyStyles();
    renderPanel(); if (mode === "list") renderList();
  }

  // ---------- list view (also the fallback without WebGL) ----------
  function renderList() {
    if (!DM) return;
    const g = ctx?.g || graph(DM);
    const cols = [...DM.collections].sort((a, b) => FAM_ORDER.indexOf(a.family) - FAM_ORDER.indexOf(b.family) || (b.rows || 0) - (a.rows || 0));
    listEl.innerHTML = `<div class="scroll"><table class="tbl"><thead><tr><th>Collection</th><th class="r">Rows</th><th>Newest</th><th>Last ${DM.days} days</th><th>Feeds</th></tr></thead><tbody>${cols.map((c) => {
      const n = g.nodes.get(c.id), feeds = n.out.map((l) => g.nodes.get(l.to)).filter((m) => filter === "all" || m.status === filter);
      if (filter !== "all" && !feeds.length) return "";
      return `<tr class="${selected?.id === c.id ? "on" : ""}"><td><button type="button" class="dm-chip" data-dm="${esc(c.id)}"><i style="background:${famHex(c.family)}"></i>${esc(c.name)}</button><small class="muted">${esc(c.source)}</small></td>
        <td class="r">${c.rows ? count(c.rows) : "–"}</td><td>${esc(when(c))}</td><td class="dm-spark">${sum(c.daily || []) ? bars(c.daily, famHex(c.family), 20) : '<span class="muted">–</span>'}</td>
        <td><div class="dm-chips">${feeds.map(chip).join("")}</div></td></tr>`;
    }).join("")}</tbody></table></div>`;
  }

  function setMode(m) {
    mode = m; store.set("dmMode", m);
    stage.hidden = m !== "3d"; listEl.hidden = m === "3d";
    $("#dm-mode").textContent = m === "3d" ? "List" : "3D view";
    $("#dm-spin").hidden = m !== "3d";
    if (m === "list") renderList(); else start();
  }

  // ---------- boot ----------
  async function start() {
    if (ctx || !DM || mode !== "3d" || view.hidden) return;
    msgEl.hidden = false; msgEl.textContent = "Loading the map…";
    try {
      T = T || await import(THREE_URL);
      if (ctx) return;
      ctx = build();
      tmp.v = new T.Vector3(); tmp.c = new T.Color();
      bindInput(); applyStyles();
      // A head start, so the links are already carrying data when the tab opens.
      for (let i = 0; i < 120; i++) stepParticles(0.1);
      msgEl.hidden = true;
      ctx.raf = requestAnimationFrame(frame);
    } catch (e) {
      console.error(e); dispose();
      msgEl.textContent = "The 3D view needs WebGL and couldn't start here, so here's the list instead.";
      setTimeout(() => setMode("list"), 1800);
    }
  }

  function load() {
    const dm = B.data && B.data.datamap;
    if (!dm || !dm.collections) { if (!DM) { msgEl.textContent = "The data map appears after the next page build."; panelEl.innerHTML = ""; } return; }
    const s = JSON.stringify(dm);
    if (s === sig) return;
    sig = s; DM = dm;
    const keep = selected?.id;
    if (ctx) { dispose(); }
    selected = keep ? { id: keep } : null;
    if (selected) { const n = graph(DM).nodes.get(keep); selected = n || null; }
    renderPanel();
    if (mode === "list") renderList(); else start();
    if (ctx && selected) selected = ctx.g.nodes.get(selected.id) || null;
  }

  // Selecting a chip in the panel or list jumps to that node.
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-dm]");
    if (!b || !view.contains(b)) return;
    const id = b.dataset.dm, g = ctx?.g || (DM && graph(DM));
    select(id && g ? g.nodes.get(id) : null);
  });
  $("#dm-filter").addEventListener("click", (e) => {
    const b = e.target.closest("[data-f]"); if (!b) return;
    filter = b.dataset.f;
    for (const x of $("#dm-filter").children) x.classList.toggle("on", x === b);
    focusKey = ""; if (ctx) applyStyles(); if (mode === "list") renderList();
  });
  $("#dm-mode").addEventListener("click", () => setMode(mode === "3d" ? "list" : "3d"));
  const spinBtn = $("#dm-spin");
  const paintSpin = () => { spinBtn.textContent = spinning ? "Pause" : "Play"; spinBtn.setAttribute("aria-pressed", spinning); };
  spinBtn.addEventListener("click", () => { spinning = !spinning; store.set("dmSpin", spinning); paintSpin(); if (ctx && !spinning) ctx.orbit.vt = 0; });
  paintSpin();

  // Theme change: rebuild so the colours follow the scheme.
  new MutationObserver(() => { if (ctx) { const keep = selected?.id; dispose(); start().then(() => { if (keep && ctx) select(ctx.g.nodes.get(keep)); }); } })
    .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  // Start when the tab is first shown.
  new MutationObserver(() => { if (!view.hidden) { load(); setMode(mode); } }).observe(view, { attributes: true, attributeFilter: ["hidden"] });
  B.onData.push(() => { load(); });
  if (!view.hidden) { load(); setMode(mode); }
})();
