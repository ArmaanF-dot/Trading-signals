/* Baco Data tab: a 3D map of every data collection, the models it feeds and what they put on
   Baco. Collections sit on the top ring, models in the middle (live nearest the centre, retired
   studies furthest out), outputs on the bottom ring around the Baco core. Particles carry data
   along the links at a rate set by how much each collection took in over the last week, and every
   live price tick in this browser sends a bright particle through to the home screen.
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

  function layout(g) {
    const cols = [...g.nodes.values()].filter((n) => n.type === "collection")
      .sort((a, b) => FAM_ORDER.indexOf(a.family) - FAM_ORDER.indexOf(b.family));
    const gap = 0.9, slots = cols.length + FAM_ORDER.length * gap;
    cols.forEach((c, i) => {
      c.ang = (Math.PI * 2 * (i + FAM_ORDER.indexOf(c.family) * gap)) / slots;
      c.r = 24; c.y = 11 + Math.sin(c.ang * 3) * 1.2;
    });
    const ring = { live: [12, 1.5], tracking: [16, 0.5], retired: [20, -1.5] };
    const models = [...g.nodes.values()].filter((n) => n.type === "model");
    for (const m of models) {
      // "Price history" feeds nearly every study, so it pulls on the angle only lightly.
      m.ang = circMean(m.in.map((l) => { const s = g.nodes.get(l.from); return [s.ang, s.id === "prices" || s.id === "quotes" ? 0.25 : 1]; }));
      [m.r, m.y] = ring[m.status] || ring.retired;
    }
    for (const st of Object.keys(ring)) spread(models.filter((m) => m.status === st), st === "retired" ? 0.3 : 0.36);
    const outs = [...g.nodes.values()].filter((n) => n.type === "output");
    for (const o of outs) { o.ang = circMean(o.in.map((l) => [g.nodes.get(l.from).ang, 1])); o.r = 7; o.y = -8; }
    spread(outs, 0.62);
    const core = g.nodes.get("core"); core.ang = 0; core.r = 0; core.y = -8.6;
    for (const n of g.nodes.values()) n.pos = [Math.cos(n.ang) * n.r, n.y, Math.sin(n.ang) * n.r];
  }

  // ---------- scene ----------
  function colour(n) {
    if (n.type === "collection") return famHex(n.family);
    if (n.type === "model") return n.status === "live" ? css("--accent") : n.status === "tracking" ? css("--warn") : css("--text-3");
    return css("--accent");
  }

  function build() {
    const g = graph(DM); layout(g);
    const scene = new T.Scene();
    const group = new T.Group(); scene.add(group);
    scene.add(new T.HemisphereLight(0xffffff, 0x404040, 1.4));
    const key = new T.DirectionalLight(0xffffff, 1.6); key.position.set(18, 30, 14); scene.add(key);
    const rim = new T.DirectionalLight(0xffffff, 0.5); rim.position.set(-20, -10, -16); scene.add(rim);

    const floor = new T.PolarGridHelper(26, 12, 6, 96);
    floor.position.y = -11; floor.material.transparent = true; floor.material.opacity = 0.16; floor.material.depthWrite = false;
    group.add(floor);

    const pick = [];
    for (const n of g.nodes.values()) {
      let geo, mat, size;
      const col = new T.Color(colour(n));
      if (n.type === "collection") {
        size = n.kind === "live" || !n.rows ? 0.85 : Math.min(2, 0.55 + 0.26 * Math.log10(n.rows + 1));
        geo = new T.SphereGeometry(size, 40, 24);
        mat = new T.MeshStandardMaterial({ color: col, roughness: 0.42, metalness: 0.08, emissive: col, emissiveIntensity: 0.12 });
      } else if (n.type === "model") {
        size = n.status === "retired" ? 0.48 : 0.78;
        geo = new T.OctahedronGeometry(size, 0);
        mat = new T.MeshStandardMaterial({ color: col, roughness: 0.35, metalness: 0.15, flatShading: true,
          transparent: n.status === "retired", opacity: n.status === "retired" ? 0.6 : 1, emissive: col, emissiveIntensity: n.status === "live" ? 0.18 : 0.05 });
      } else if (n.type === "output") {
        size = 0.75; geo = new T.CylinderGeometry(size, size, 0.32, 40);
        mat = new T.MeshStandardMaterial({ color: col, roughness: 0.3, metalness: 0.25, emissive: col, emissiveIntensity: 0.1 });
      } else {
        size = 1.9; geo = new T.IcosahedronGeometry(size, 1);
        mat = new T.MeshStandardMaterial({ color: col, roughness: 0.25, metalness: 0.35, flatShading: true, emissive: col, emissiveIntensity: 0.15 });
      }
      const mesh = new T.Mesh(geo, mat);
      mesh.position.set(...n.pos); mesh.userData.node = n; n.mesh = mesh; n.size = size; n.pulse = 0;
      group.add(mesh); pick.push(mesh);
      if (n.type === "collection" || n.type === "core") {
        // Freshness ring: solid when the collection updated today, fading as it goes stale.
        const ring = new T.Mesh(new T.TorusGeometry(size + 0.38, n.type === "core" ? 0.05 : 0.035, 8, 72),
          new T.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.6, depthWrite: false }));
        ring.position.copy(mesh.position); group.add(ring); n.ring = ring;
        const d = freshDays(n);
        n.fresh = n.type === "core" ? 1 : d <= 1 ? 1 : d <= 3 ? 0.65 : d <= 10 ? 0.35 : isFinite(d) ? 0.15 : 0.3;
      }
      if (n.type === "model" && n.status === "tracking") {
        const wire = new T.Mesh(new T.OctahedronGeometry(size * 1.35, 0), new T.MeshBasicMaterial({ color: col, wireframe: true, transparent: true, opacity: 0.35 }));
        mesh.add(wire); n.wire = wire;
      }
      if (n.type === "core") {
        const shell = new T.Mesh(new T.IcosahedronGeometry(size * 1.55, 1), new T.MeshBasicMaterial({ color: col, wireframe: true, transparent: true, opacity: 0.14 }));
        mesh.add(shell); n.shell = shell;
      }
    }

    // Links: S-curves that fall from each level to the next.
    for (const l of g.links) {
      const a = g.nodes.get(l.from), b = g.nodes.get(l.to);
      const p0 = new T.Vector3(...a.pos), p3 = new T.Vector3(...b.pos), dy = p0.y - p3.y;
      const p1 = p0.clone().lerp(p3, 0.12); p1.y = p0.y - dy * 0.65;
      const p2 = p3.clone().lerp(p0, 0.12); p2.y = p3.y + dy * 0.65;
      l.curve = new T.CubicBezierCurve3(p0, p1, p2, p3);
      l.status = a.type === "model" ? a.status : b.type === "model" ? b.status : "live";
      l.hex = a.type === "collection" ? famHex(a.family) : css("--accent");
      const geo = new T.BufferGeometry().setFromPoints(l.curve.getPoints(48));
      l.base = l.status === "live" ? 0.36 : l.status === "tracking" ? 0.24 : 0.1;
      l.line = new T.Line(geo, new T.LineBasicMaterial({ color: new T.Color(l.hex), transparent: true, opacity: l.base, depthWrite: false }));
      group.add(l.line);
      // Particles per second on intake links: more for collections that took in more this week.
      const src = a.type === "collection" ? a : null;
      const act = src ? (src.kind === "live" ? 1.2 : 0.35 + Math.min(1, Math.log10(1 + recent(src)) / 2.5)) : 0;
      l.rate = src ? (l.status === "live" ? 1.1 : l.status === "tracking" ? 0.55 : 0.06) * act : 0;
      l.acc = Math.random();
    }

    // Particles: one buffer, round soft points sized by distance.
    const MAX = 1400;
    const pPos = new Float32Array(MAX * 3), pCol = new Float32Array(MAX * 3), pSize = new Float32Array(MAX), pAlpha = new Float32Array(MAX);
    const pgeo = new T.BufferGeometry();
    pgeo.setAttribute("position", new T.BufferAttribute(pPos, 3));
    pgeo.setAttribute("color", new T.BufferAttribute(pCol, 3));
    pgeo.setAttribute("size", new T.BufferAttribute(pSize, 1));
    pgeo.setAttribute("alpha", new T.BufferAttribute(pAlpha, 1));
    const pmat = new T.ShaderMaterial({
      uniforms: { uScale: { value: 1 } }, transparent: true, depthWrite: false,
      vertexShader: `attribute float size; attribute float alpha; attribute vec3 color; varying vec3 vC; varying float vA; uniform float uScale;
        void main() { vC = color; vA = alpha; vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_PointSize = size * uScale / -mv.z; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `varying vec3 vC; varying float vA;
        void main() { float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard; gl_FragColor = vec4(vC, vA * smoothstep(0.5, 0.15, d)); }`,
    });
    const points = new T.Points(pgeo, pmat); points.frustumCulled = false; group.add(points);

    const camera = new T.PerspectiveCamera(40, 1, 0.1, 400);
    const renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1));
    renderer.outputColorSpace = T.SRGBColorSpace;
    stage.prepend(renderer.domElement);

    // HTML labels, positioned from the 3D points each frame.
    labelsEl.innerHTML = "";
    for (const n of g.nodes.values()) {
      const el = document.createElement("span");
      el.className = `dm-label t-${n.type}${n.status ? " s-" + n.status : ""}`;
      el.textContent = n.name;
      labelsEl.appendChild(el); n.label = el;
    }

    return { g, scene, group, camera, renderer, pick, points, pmat, pPos, pCol, pSize, pAlpha, MAX, parts: [],
      orbit: { theta: 0.6, phi: 0.98, radius: 72, vt: 0, vp: 0, target: new T.Vector3(0, 0.5, 0) },
      ray: new T.Raycaster(), mouse: new T.Vector2(-9, -9), lastMove: 0, w: 0, h: 0, raf: 0, t0: 0, idleSince: 0 };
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
    if (!ctx || ctx.parts.length >= ctx.MAX) return;
    ctx.parts.push({ l, t: 0, speed: (opts.speed || 0.32) * (0.8 + Math.random() * 0.4), size: opts.size || 26, hex: opts.hex || l.hex, chain: opts.chain ?? 0.55, tick: !!opts.tick });
  }
  function arrive(p) {
    const n = ctx.g.nodes.get(p.l.to);
    n.pulse = Math.min(1, n.pulse + (p.tick ? 0.8 : 0.35));
    // Data that reaches a live model carries on through to what it produces.
    if (n.out.length && (p.tick || Math.random() < p.chain) && (n.type !== "model" || n.status === "live")) {
      const next = n.out[Math.floor(Math.random() * n.out.length)];
      emit(next, { speed: p.speed / 0.9, size: p.size, hex: p.tick ? p.hex : css("--accent"), chain: n.type === "output" ? 1 : 0.9, tick: p.tick });
    }
  }
  function stepParticles(dt) {
    const { pPos, pCol, pSize, pAlpha, parts } = ctx;
    for (const l of ctx.g.links) {
      if (!l.rate || !visibleLink(l)) continue;
      l.acc += l.rate * dt;
      while (l.acc >= 1) { l.acc -= 1; emit(l); }
    }
    let w = 0;
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      p.t += p.speed * dt * (p.l.status === "retired" ? 0.5 : 1);
      if (p.t >= 1) { arrive(p); continue; }
      parts[w++] = p;
    }
    parts.length = w;
    const dimOthers = focusSet();
    for (let i = 0; i < ctx.MAX; i++) {
      const p = parts[i];
      if (!p) { pAlpha[i] = 0; continue; }
      p.l.curve.getPoint(p.t, tmp.v);
      pPos[i * 3] = tmp.v.x; pPos[i * 3 + 1] = tmp.v.y; pPos[i * 3 + 2] = tmp.v.z;
      tmp.c.set(p.hex); pCol[i * 3] = tmp.c.r; pCol[i * 3 + 1] = tmp.c.g; pCol[i * 3 + 2] = tmp.c.b;
      pSize[i] = p.tick ? p.size * 1.5 : p.size;
      const edge = Math.min(1, p.t * 8, (1 - p.t) * 8);
      pAlpha[i] = edge * (dimOthers && !dimOthers.links.has(p.l.i) ? 0.12 : p.tick ? 1 : 0.85);
    }
    const geo = ctx.points.geometry;
    for (const k of ["position", "color", "size", "alpha"]) geo.attributes[k].needsUpdate = true;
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
      for (let i = 0; i < Math.min(n, 6); i++) emit(link, { tick: true, speed: 0.55, hex: css("--up"), size: 30 });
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
    if (!n) return null;
    if (focusKey === n.id) return focusCache;
    // Everything upstream and downstream of the node.
    const nodes = new Set([n.id]), links = new Set();
    const walk = (x, dir) => { for (const l of dir ? x.out : x.in) { if (links.has(l.i)) continue; links.add(l.i); const y = ctx.g.nodes.get(dir ? l.to : l.from); nodes.add(y.id); if (y.type !== "core") walk(y, dir); } };
    walk(n, true); walk(n, false);
    focusKey = n.id; focusCache = { nodes, links };
    return focusCache;
  }
  function applyStyles() {
    const f = focusSet();
    for (const n of ctx.g.nodes.values()) {
      const vis = visibleNode(n), on = !f || f.nodes.has(n.id);
      const base = n.type === "model" && n.status === "retired" ? 0.6 : 1;
      n.mesh.material.transparent = true;
      n.mesh.material.opacity = !vis ? 0.06 : on ? base : 0.14;
      if (n.ring) n.ring.material.opacity = (!vis || !on ? 0.05 : 0.15 + 0.55 * n.fresh);
      n.dim = !vis || !on;
    }
    for (const l of ctx.g.links) {
      const on = !f || f.links.has(l.i);
      l.line.material.opacity = !visibleLink(l) ? 0.02 : f ? (on ? Math.max(0.55, l.base) : 0.03) : l.base;
    }
  }

  // ---------- camera and input ----------
  function bindInput() {
    const el = ctx.renderer.domElement, o = ctx.orbit, ptrs = new Map();
    let drag = null, pinch = 0, moved = 0;
    el.addEventListener("pointerdown", (e) => { el.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, [e.clientX, e.clientY]); drag = [e.clientX, e.clientY]; moved = 0; ctx.idleSince = performance.now(); });
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect();
      ctx.mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ctx.mx = e.clientX - r.left; ctx.my = e.clientY - r.top;
      if (!ptrs.has(e.pointerId)) return;
      ptrs.set(e.pointerId, [e.clientX, e.clientY]);
      if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (pinch) o.radius = Math.max(28, Math.min(o.fit * 1.35, o.radius * pinch / d)); o.zoomed = true;
        pinch = d; return;
      }
      if (!drag) return;
      const dx = e.clientX - drag[0], dy = e.clientY - drag[1]; drag = [e.clientX, e.clientY]; moved += Math.abs(dx) + Math.abs(dy);
      o.vt = -dx * 0.0042; o.vp = -dy * 0.0042; ctx.idleSince = performance.now();
    });
    const up = (e) => {
      ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch = 0;
      if (drag && moved < 6 && e.type === "pointerup") select(hovered);
      if (!ptrs.size) drag = null;
    };
    el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
    el.addEventListener("pointerleave", () => { ctx.mouse.set(-9, -9); });
    el.addEventListener("wheel", (e) => { e.preventDefault(); o.radius = Math.max(28, Math.min(o.fit * 1.35, o.radius * Math.exp(e.deltaY * 0.001))); o.zoomed = true; ctx.idleSince = performance.now(); }, { passive: false });
    el.addEventListener("dblclick", () => { o.radius = o.fit; o.zoomed = false; o.phi = 0.98; select(null); });
  }

  function resize() {
    if (!ctx) return;
    const r = stage.getBoundingClientRect();
    if (r.width === ctx.w && r.height === ctx.h) return;
    ctx.w = r.width; ctx.h = r.height;
    ctx.renderer.setSize(r.width, r.height, false);
    ctx.camera.aspect = r.width / Math.max(1, r.height); ctx.camera.updateProjectionMatrix();
    // Pull back on tall, narrow screens so the whole ring fits.
    const o = ctx.orbit; o.fit = 72 * Math.max(1, 1.5 / ctx.camera.aspect);
    if (!o.zoomed) o.radius = o.fit;
    ctx.pmat.uniforms.uScale.value = r.height * ctx.renderer.getPixelRatio() * 0.02;
  }

  // ---------- frame ----------
  let lastPoll = 0;
  function frame(t) {
    ctx.raf = requestAnimationFrame(frame);
    if (view.hidden || document.hidden || mode !== "3d") return;
    const dt = Math.min(0.05, ctx.t0 ? (t - ctx.t0) / 1000 : 0.016); ctx.t0 = t;
    resize();
    const o = ctx.orbit, idle = t - ctx.idleSince > 5000;
    if (spinning && idle) o.vt += (0.0016 - o.vt) * 0.05;
    o.theta += o.vt; o.phi = Math.max(0.35, Math.min(1.5, o.phi + o.vp));
    o.vt *= spinning && idle ? 1 : 0.9; o.vp *= 0.88;
    const cam = ctx.camera;
    cam.position.set(o.target.x + o.radius * Math.sin(o.phi) * Math.cos(o.theta), o.target.y + o.radius * Math.cos(o.phi), o.target.z + o.radius * Math.sin(o.phi) * Math.sin(o.theta));
    cam.lookAt(o.target);

    if (t - lastPoll > 150) { lastPoll = t; pollTicks(); }
    stepParticles(reduceMotion ? dt * 0.4 : dt);

    // Hover picking.
    ctx.ray.setFromCamera(ctx.mouse, cam);
    const hit = ctx.ray.intersectObjects(ctx.pick, false).find((h) => visibleNode(h.object.userData.node));
    const h = hit ? hit.object.userData.node : null;
    if (h !== hovered) { hovered = h; focusKey = ""; applyStyles(); stage.style.cursor = h ? "pointer" : "grab"; }

    const time = t / 1000;
    for (const n of ctx.g.nodes.values()) {
      n.pulse *= Math.pow(0.04, dt);
      const breathe = n.type === "collection" && n.kind === "live" ? 0.06 * Math.sin(time * 3) : 0;
      const s = 1 + n.pulse * 0.28 + breathe + (n === hovered || n === selected ? 0.12 : 0);
      n.mesh.scale.setScalar(s);
      n.mesh.material.emissiveIntensity = (n.type === "model" && n.status !== "live" ? 0.05 : 0.12) + n.pulse * 0.5;
      if (n.ring) { n.ring.lookAt(cam.position); n.ring.scale.setScalar(1 + n.pulse * 0.15); }
      if (n.type === "model") n.mesh.rotation.y += dt * (n.status === "live" ? 0.6 : 0.15);
      if (n.wire) n.wire.rotation.x += dt * 0.4;
      if (n.shell) { n.shell.rotation.y -= dt * 0.12; n.mesh.rotation.y += dt * 0.08; }
      placeLabel(n, cam);
    }
    if (hovered && ctx.mx != null) {
      tipEl.hidden = false; tipEl.innerHTML = tip(hovered);
      const x = Math.min(ctx.w - tipEl.offsetWidth - 8, ctx.mx + 14), y = Math.min(ctx.h - tipEl.offsetHeight - 8, ctx.my + 14);
      tipEl.style.transform = `translate(${Math.max(8, x)}px, ${Math.max(8, y)}px)`;
    } else tipEl.hidden = true;
    ctx.renderer.render(ctx.scene, cam);
  }

  function placeLabel(n, cam) {
    const el = n.label;
    tmp.v.set(n.pos[0], n.pos[1] - n.size - 0.7, n.pos[2]).project(cam);
    const behind = tmp.v.z > 1;
    const dist = cam.position.distanceTo(n.mesh.position);
    const f = focusSet();
    const show = !behind && !n.dim && (n.type !== "model" || (f ? f.nodes.has(n.id) : filter === n.status) || n === hovered);
    const op = show ? Math.max(0.35, Math.min(1, 1.6 - (dist - 40) / 40)) : 0;
    const x = (tmp.v.x * 0.5 + 0.5) * ctx.w, y = (-tmp.v.y * 0.5 + 0.5) * ctx.h;
    el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, 0)`;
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
        <p class="dm-note">Ring around a collection: solid when it updated today, fading as it goes stale. Larger spheres hold more rows.</p>`;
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
      for (let i = 0; i < 90; i++) stepParticles(0.1);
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
  const paintSpin = () => { spinBtn.textContent = spinning ? "Pause" : "Rotate"; spinBtn.setAttribute("aria-pressed", spinning); };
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
