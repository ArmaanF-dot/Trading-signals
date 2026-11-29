/* Baco brain: the Live trading tab's picture of what the model is thinking about.
   Every collection, model, evidence source, stock, piece of evidence, decision, fund and market
   state is a node in one 3D graph shaped like a brain. The left hemisphere holds the data (where it
   comes from and how it's processed), the right holds the decisions (stocks, verdicts, funds).
   The model "contemplates" one stock at a time: the chain from raw data to verdict lights up,
   impulses run along it, and the thought stream beside the graph says what it is weighing.
   Background synapses fire at random so you can see the whole network is live. */
(() => {
  "use strict";
  const B = window.Baco;
  if (!B) return;
  const { $, esc, fmt } = B;
  const view = $("#v-trade"), stage = $("#br-stage"), labelsEl = $("#br-labels"), streamEl = $("#br-stream"), tipEl = $("#br-tip");
  if (!stage) return;
  const THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js";
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

  // Which collection each evidence source reads.
  const SOURCE_FROM = { insider: ["form4"], shorts: ["fca"], crowded: ["fca"], directors: ["rns", "fca"], trend: ["prices", "quotes"],
    analysts: ["quotes"], hiring: ["jobs"], discounting: ["products"], jets: ["jets"], events: ["events"], earnings: ["news"], live: ["live"],
    options: [], orderflow: [] };
  const SOURCE_MODEL = { insider: "m_form4", shorts: "m_fca", crowded: "m_fca", directors: "m_combo", trend: "m_ticks", hiring: "m_jobs",
    discounting: "m_products", jets: "m_jets", events: "m_exposure" };
  // Group -> hemisphere side (-1 data, +1 decisions), height band and colour token.
  const GROUPS = {
    collection: { side: -1, y: 0.35, col: "--text-2", size: 2.2 },
    model: { side: -1, y: -0.1, col: "--accent", size: 1.8 },
    source: { side: -0.15, y: 0.15, col: "--accent-text", size: 2.4 },
    evidence: { side: 0.45, y: 0, col: "--text-3", size: 1.1 },
    idea: { side: 0.75, y: 0.05, col: "--text", size: 2.2 },
    stance: { side: 1, y: -0.35, col: "--accent", size: 3.4 },
    fund: { side: 0.6, y: 0.65, col: "--up", size: 1.8 },
    market: { side: 0.2, y: 0.75, col: "--warn", size: 2.6 },
    output: { side: -0.5, y: -0.6, col: "--accent", size: 1.6 },
  };

  let T = null, ctx = null, sig = "", started = false, paused = false;
  const tmp = {};

  // ---------- graph ----------
  function graph() {
    const D = B.data || {}, A = D.advice, M = D.datamap;
    if (!A || !A.ideas) return null;
    const nodes = new Map(), edges = [];
    const add = (id, name, group, extra = {}) => { if (!nodes.has(id)) nodes.set(id, { id, name, group, deg: 0, ...extra }); return nodes.get(id); };
    const link = (a, b, kind = "") => { if (nodes.has(a) && nodes.has(b) && a !== b) { edges.push({ a, b, kind }); nodes.get(a).deg++; nodes.get(b).deg++; } };

    if (M) {
      for (const c of M.collections) add("c:" + c.id, c.name, "collection", { info: `${c.source} · ${c.rows ? fmt(c.rows, 0) + " rows" : c.cadence}` });
      for (const m of M.models) add("m:" + m.id, m.name, "model", { info: m.verdict || m.status, status: m.status });
      for (const o of M.outputs) add("o:" + o.id, o.name, "output", { info: "On Baco" });
      for (const l of M.links) link((l.from.startsWith("m_") ? "m:" : "c:") + l.from, (l.to.startsWith("o_") ? "o:" : "m:") + l.to, "pipe");
    }
    for (const s of A.sources) {
      add("s:" + s.id, s.name, "source", { info: s.note, weight: s.weight });
      for (const c of SOURCE_FROM[s.id] || []) link("c:" + c, "s:" + s.id, "feed");
      if (SOURCE_MODEL[s.id]) link("m:" + SOURCE_MODEL[s.id], "s:" + s.id, "feed");
    }
    for (const st of ["consider", "watch", "avoid"]) add("v:" + st, { consider: "Consider", watch: "Watch", avoid: "Avoid" }[st], "stance", { info: "Verdict" });
    add("mk:regime", `Market: ${A.regime?.tone || "?"}`, "market", { info: A.regime?.text || "" });
    add("mk:core", "Core: global index fund", "market", { info: A.core?.text || "" });
    link("c:quotes", "mk:regime", "feed"); link("c:prices", "mk:regime", "feed"); link("mk:regime", "mk:core", "logic");
    for (const f of A.blocks || []) { add("f:" + f.symbol, f.symbol.replace(/\.L$/, ""), "fund", { info: `${f.name}. ${f.what}` }); link("mk:core", "f:" + f.symbol, "logic"); link("c:prices", "f:" + f.symbol, "feed"); }
    for (const i of A.ideas) {
      const id = "i:" + i.symbol;
      add(id, i.symbol.replace(/\.L$/, ""), "idea", { info: i.name, idea: i });
      add("mk:" + i.market, i.market === "UK" ? "UK market" : "US market", "market", { info: `${i.market}-listed stocks` });
      link("mk:" + i.market, id, "ctx");
      for (const [k, v] of Object.entries(i.ev || {})) {
        const eid = `e:${i.symbol}:${k}`;
        add(eid, v.text, "evidence", { info: v.text, s: v.s, src: k, sym: i.symbol });
        link("s:" + k, eid, "evidence"); link(eid, id, "evidence");
      }
      link(id, "v:" + i.stance, "verdict");
    }
    link("v:consider", "o:o_watch", "pipe"); link("v:avoid", "o:o_avoid", "pipe");
    return { nodes, edges };
  }

  // Force layout inside a brain-shaped volume: two lobes, data on the left, decisions on the right.
  function layout(g) {
    const list = [...g.nodes.values()], idx = new Map(list.map((n, k) => [n.id, k]));
    const R = 20;
    for (const n of list) {
      const G = GROUPS[n.group];
      n.p = [G.side * R * 0.75 + (Math.random() - 0.5) * 10, G.y * R * 0.7 + (Math.random() - 0.5) * 8, (Math.random() - 0.5) * R * 1.2];
      n.v = [0, 0, 0];
    }
    const E = g.edges.map((e) => [idx.get(e.a), idx.get(e.b)]);
    const steps = 260;
    for (let it = 0; it < steps; it++) {
      const cool = 1 - it / steps;
      // Repulsion (n^2 is fine for a few hundred nodes)
      for (let a = 0; a < list.length; a++) {
        const pa = list[a].p, va = list[a].v;
        for (let b = a + 1; b < list.length; b++) {
          const pb = list[b].p;
          let dx = pa[0] - pb[0], dy = pa[1] - pb[1], dz = pa[2] - pb[2];
          const d2 = dx * dx + dy * dy + dz * dz + 0.5, f = 9 / d2;
          dx *= f; dy *= f; dz *= f;
          va[0] += dx; va[1] += dy; va[2] += dz; list[b].v[0] -= dx; list[b].v[1] -= dy; list[b].v[2] -= dz;
        }
      }
      // Springs
      for (const [a, b] of E) {
        const pa = list[a].p, pb = list[b].p;
        const dx = pb[0] - pa[0], dy = pb[1] - pa[1], dz = pb[2] - pa[2], d = Math.hypot(dx, dy, dz) + 1e-6;
        const f = (d - 4.5) * 0.025;
        list[a].v[0] += dx / d * f; list[a].v[1] += dy / d * f; list[a].v[2] += dz / d * f;
        list[b].v[0] -= dx / d * f; list[b].v[1] -= dy / d * f; list[b].v[2] -= dz / d * f;
      }
      for (const n of list) {
        const G = GROUPS[n.group], p = n.p, v = n.v;
        // Pull towards its hemisphere and band, and keep inside the brain shell.
        v[0] += (G.side * R * 0.7 - p[0]) * 0.006; v[1] += (G.y * R * 0.6 - p[1]) * 0.004;
        const sx = 1.35, sy = 0.95, sz = 1.05;
        const lobe = p[0] >= 0 ? 1 : -1, cxp = p[0] - lobe * 4;
        const r = Math.hypot(cxp / sx, p[1] / sy, p[2] / sz);
        if (r > R) { const k = (r - R) * 0.08; v[0] -= cxp / r * k; v[1] -= p[1] / r * k; v[2] -= p[2] / r * k; }
        // The fissure between the lobes.
        if (Math.abs(p[0]) < 1.6 && p[1] > -6) v[0] += Math.sign(p[0] || G.side) * 0.12;
        for (let k = 0; k < 3; k++) { v[k] = Math.max(-2, Math.min(2, v[k])) * 0.82; p[k] += v[k] * cool; }
      }
    }
    // Fit into the brain shell: centre, then scale so 95% of nodes sit inside radius R.
    const c = [0, 1, 2].map((k) => list.reduce((s, n) => s + n.p[k], 0) / list.length);
    for (const n of list) for (let k = 0; k < 3; k++) n.p[k] -= c[k];
    const rs = list.map((n) => Math.hypot(n.p[0] / 1.35, n.p[1] / 0.95, n.p[2] / 1.05)).sort((x, y) => x - y);
    const sc = R / (rs[Math.floor(rs.length * 0.95)] || R);
    for (const n of list) {
      for (let k = 0; k < 3; k++) n.p[k] *= sc;
      const r = Math.hypot(n.p[0] / 1.35, n.p[1] / 0.95, n.p[2] / 1.05);
      if (r > R * 1.08) for (let k = 0; k < 3; k++) n.p[k] *= (R * 1.08) / r;
    }
  }

  // ---------- scene ----------
  const VS = `attribute float size; attribute float alpha; attribute vec3 color; varying vec3 vC; varying float vA; uniform float uScale;
    void main() { vC = color; vA = alpha; vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_PointSize = size * uScale / -mv.z; gl_Position = projectionMatrix * mv; }`;
  const FS = `varying vec3 vC; varying float vA;
    void main() { float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard; float core = smoothstep(0.22, 0.12, d); float halo = pow(smoothstep(0.5, 0.0, d), 2.2);
      gl_FragColor = vec4(vC, vA * max(core, halo * 0.55)); }`;

  function build(g) {
    layout(g);
    const dark = (() => { const c = new T.Color(css("--bg") || "#000"); return c.r * 0.3 + c.g * 0.59 + c.b * 0.11 < 0.5; })();
    const blend = dark ? T.AdditiveBlending : T.NormalBlending;
    const scene = new T.Scene(), group = new T.Group(); scene.add(group);
    const list = [...g.nodes.values()];
    list.forEach((n, k) => {
      n.k = k; n.heat = 0;
      const G = GROUPS[n.group];
      let hex = css(G.col);
      if (n.group === "evidence") hex = n.s > 0.05 ? css("--up") : n.s < -0.05 ? css("--down") : css("--text-3");
      if (n.group === "stance") hex = n.id === "v:consider" ? css("--up") : n.id === "v:avoid" ? css("--down") : css("--warn");
      if (n.group === "idea") hex = n.idea.stance === "consider" ? css("--up") : n.idea.stance === "avoid" ? css("--down") : css("--text");
      if (n.group === "model" && n.status === "retired") hex = css("--text-3");
      n.col = new T.Color(hex);
      n.size = G.size * (1 + Math.min(1.2, Math.log2(1 + n.deg) * 0.18));
    });
    // Nodes
    const N = list.length, pos = new Float32Array(N * 3), col = new Float32Array(N * 3), size = new Float32Array(N), alpha = new Float32Array(N);
    const ngeo = new T.BufferGeometry();
    ngeo.setAttribute("position", new T.BufferAttribute(pos, 3)); ngeo.setAttribute("color", new T.BufferAttribute(col, 3));
    ngeo.setAttribute("size", new T.BufferAttribute(size, 1)); ngeo.setAttribute("alpha", new T.BufferAttribute(alpha, 1));
    list.forEach((n, k) => { pos.set(n.p, k * 3); col.set([n.col.r, n.col.g, n.col.b], k * 3); size[k] = n.size; alpha[k] = 0.9; });
    const nmat = new T.ShaderMaterial({ uniforms: { uScale: { value: 1 } }, vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false, blending: blend });
    const nodes = new T.Points(ngeo, nmat); group.add(nodes);
    // Edges, one buffer; colours carry brightness so active chains can glow.
    const M2 = g.edges.length, epos = new Float32Array(M2 * 6), ecol = new Float32Array(M2 * 6);
    const base = new T.Color(css("--text-3")), dim = dark ? 0.22 : 0.5;
    g.edges.forEach((e, k) => {
      const a = g.nodes.get(e.a), b = g.nodes.get(e.b); e.k = k; e.na = a; e.nb = b; e.heat = 0;
      epos.set(a.p, k * 6); epos.set(b.p, k * 6 + 3);
    });
    const egeo = new T.BufferGeometry();
    egeo.setAttribute("position", new T.BufferAttribute(epos, 3)); egeo.setAttribute("color", new T.BufferAttribute(ecol, 3));
    const emat = new T.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: dark ? 0.9 : 0.75, depthWrite: false, blending: blend });
    group.add(new T.LineSegments(egeo, emat));
    // Impulses travelling along edges.
    const P = 900, ppos = new Float32Array(P * 3), pcol = new Float32Array(P * 3), psize = new Float32Array(P), palpha = new Float32Array(P);
    const pgeo = new T.BufferGeometry();
    pgeo.setAttribute("position", new T.BufferAttribute(ppos, 3)); pgeo.setAttribute("color", new T.BufferAttribute(pcol, 3));
    pgeo.setAttribute("size", new T.BufferAttribute(psize, 1)); pgeo.setAttribute("alpha", new T.BufferAttribute(palpha, 1));
    const pmat = new T.ShaderMaterial({ uniforms: { uScale: { value: 1 } }, vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false, blending: blend });
    const pulses = new T.Points(pgeo, pmat); pulses.frustumCulled = false; group.add(pulses);
    nodes.frustumCulled = false;

    const camera = new T.PerspectiveCamera(42, 1, 0.1, 500);
    const renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1)); renderer.outputColorSpace = T.SRGBColorSpace;
    stage.prepend(renderer.domElement);
    labelsEl.innerHTML = "";
    const adj = new Map(list.map((n) => [n.id, []]));
    for (const e of g.edges) { adj.get(e.a).push(e); adj.get(e.b).push(e); }
    return { g, list, adj, scene, group, camera, renderer, dark, blend, base, dim, pos, col, size, alpha, ngeo, ecol, egeo, nmat, pmat,
      P, ppos, pcol, psize, palpha, pgeo, imp: [], labels: new Map(), focus: null, chain: null, queue: [], qi: 0, nextAt: 0,
      orbit: { theta: -0.35, phi: 1.32, radius: 62, vt: 0, vp: 0 }, w: 0, h: 0, raf: 0, t0: 0, screen: new Map(), idle: 0 };
  }

  // ---------- thinking ----------
  const WHY = { feed: "reads", evidence: "weighs", verdict: "decides", pipe: "sends to", logic: "implies", ctx: "context" };
  function say(html, tone = "") {
    const li = document.createElement("li"); li.className = tone; li.innerHTML = html;
    streamEl.append(li);
    while (streamEl.children.length > 9) streamEl.firstChild.remove();
  }
  function fire(e, from, opts = {}) {
    if (!ctx || ctx.imp.length >= ctx.P) return;
    const fwd = from ? e.a === from : true;
    ctx.imp.push({ e, t: 0, fwd, sp: opts.sp || 1.2, col: opts.col || (fwd ? e.nb : e.na).col, big: opts.big || 1, think: !!opts.think });
    e.heat = Math.max(e.heat, opts.think ? 1 : 0.35);
  }
  // Build the chain for one stock: collections -> sources -> evidence -> stock -> verdict.
  function contemplate(n) {
    const i = n.idea, steps = [];
    for (const [k, v] of Object.entries(i.ev || {})) {
      const ev = ctx.g.nodes.get(`e:${i.symbol}:${k}`), src = ctx.g.nodes.get("s:" + k);
      const cols = (SOURCE_FROM[k] || []).map((c) => ctx.g.nodes.get("c:" + c)).filter(Boolean);
      steps.push({ cols, src, ev, v, k });
    }
    const w = (k) => (B.data.advice.sources.find((s) => s.id === k) || {}).weight || 0;
    ctx.chain = { n, steps, verdict: ctx.g.nodes.get("v:" + i.stance), t: 0, stage: 0 };
    ctx.focus = new Set([n.id, "v:" + i.stance, "mk:" + i.market]);
    for (const s of steps) { ctx.focus.add(s.src?.id); ctx.focus.add(s.ev?.id); s.cols.forEach((c) => ctx.focus.add(c.id)); }
    say(`<b>Considering ${esc(i.symbol)}</b> · ${esc(i.name)}`, "head");
    ctx.script = steps.map((s) => () => {
      for (const c of s.cols) { const e = ctx.adj.get(c.id).find((x) => x.b === s.src?.id); if (e) fire(e, c.id, { think: true, sp: 1.4 }); }
      setTimeout(() => { const e = s.src && ctx.adj.get(s.src.id).find((x) => x.b === s.ev?.id); if (e) fire(e, s.src.id, { think: true, sp: 1.6 }); }, 450);
      setTimeout(() => { const e = s.ev && ctx.adj.get(s.ev.id).find((x) => x.b === n.id); if (e) fire(e, s.ev.id, { think: true, sp: 1.6 }); }, 900);
      const wt = w(s.k), c = wt * (s.v.s || 0);
      say(`${esc(s.src?.name || s.k)}: ${esc(s.v.text)}${wt ? ` <em class="${c > 0 ? "up" : c < 0 ? "down" : ""}">${c >= 0 ? "+" : "−"}${fmt(Math.abs(c), 2)}</em>` : ' <em>info</em>'}`);
    });
    ctx.script.push(() => {
      const e = ctx.adj.get(n.id).find((x) => x.b === "v:" + i.stance); if (e) fire(e, n.id, { think: true, sp: 1.2, big: 1.8 });
      say(`<b>${esc({ consider: "Consider", watch: "Watch", avoid: "Avoid" }[i.stance])}</b> · ${esc(i.confidence)} confidence, score ${i.score >= 0 ? "+" : "−"}${fmt(Math.abs(i.score), 2)}`, i.stance);
    });
    ctx.si = 0; ctx.nextStep = 0;
  }
  function queue() {
    // Strongest views first, then the rest, so every stock gets thought about in turn.
    ctx.queue = ctx.list.filter((n) => n.group === "idea").sort((a, b) => Math.abs(b.idea.score) - Math.abs(a.idea.score)).map((n) => n.id);
    ctx.qi = 0;
  }
  function think(t) {
    if (ctx.pinned) return;
    if (ctx.script && ctx.si < ctx.script.length) {
      if (t >= ctx.nextStep) { ctx.script[ctx.si++](); ctx.nextStep = t + 1150; }
      return;
    }
    if (t < ctx.nextAt) return;
    if (ctx.qi === 0 && !ctx.saidRegime) {
      ctx.saidRegime = true;
      const r = B.data.advice.regime || {};
      ctx.focus = new Set(["mk:regime", "mk:core", "c:prices", "c:quotes", ...((B.data.advice.blocks || []).map((f) => "f:" + f.symbol))]);
      for (const e of ctx.adj.get("mk:regime")) fire(e, e.a === "mk:regime" ? "mk:regime" : e.a, { think: true });
      for (const e of ctx.adj.get("mk:core")) fire(e, "mk:core", { think: true });
      say(`<b>Market check</b> · ${esc(r.text || "")}`, "head");
      ctx.script = null; ctx.nextAt = t + 4200; return;
    }
    const id = ctx.queue[ctx.qi % ctx.queue.length]; ctx.qi++;
    if (ctx.qi >= ctx.queue.length) { ctx.qi = 0; ctx.saidRegime = false; }
    contemplate(ctx.g.nodes.get(id));
    ctx.nextAt = t + 1150 * (ctx.script.length + 1) + 1400;
  }
  // Background synapses: random edges fire at a gentle rate.
  function synapses(dt) {
    ctx.acc = (ctx.acc || 0) + dt * (reduceMotion ? 3 : 14);
    while (ctx.acc >= 1) {
      ctx.acc -= 1;
      const e = ctx.g.edges[Math.floor(Math.random() * ctx.g.edges.length)];
      fire(e, Math.random() < 0.75 ? e.a : e.b, { sp: 0.7 + Math.random() * 0.6, big: 0.7 });
    }
  }

  // ---------- frame ----------
  function resize() {
    const r = stage.getBoundingClientRect();
    if (r.width === ctx.w && r.height === ctx.h) return;
    ctx.w = r.width; ctx.h = r.height;
    ctx.renderer.setSize(r.width, r.height, false);
    ctx.camera.aspect = r.width / Math.max(1, r.height); ctx.camera.updateProjectionMatrix();
    ctx.nmat.uniforms.uScale.value = ctx.pmat.uniforms.uScale.value = r.height * ctx.renderer.getPixelRatio() * 0.55;
    ctx.orbit.fit = 47 * Math.max(1, 1.6 / ctx.camera.aspect); if (!ctx.orbit.zoomed) ctx.orbit.radius = ctx.orbit.fit;
  }
  function frame(t) {
    ctx.raf = requestAnimationFrame(frame);
    if (view.hidden || document.hidden) return;
    const dt = Math.min(0.05, ctx.t0 ? (t - ctx.t0) / 1000 : 0.016); ctx.t0 = t;
    resize();
    const o = ctx.orbit;
    if (!paused && t - ctx.idle > 4000) o.vt += ((reduceMotion ? 0 : 0.0012) - o.vt) * 0.05;
    o.theta += o.vt; o.phi = Math.max(0.5, Math.min(2.6, o.phi + o.vp)); o.vt *= 0.92; o.vp *= 0.88;
    const cam = ctx.camera;
    cam.position.set(o.radius * Math.sin(o.phi) * Math.cos(o.theta), o.radius * Math.cos(o.phi), o.radius * Math.sin(o.phi) * Math.sin(o.theta));
    cam.lookAt(0, 0, 0);
    if (!paused) { think(t); synapses(dt); }
    // Impulses
    const { imp, ppos, pcol, psize, palpha } = ctx; let w = 0;
    for (const p of imp) {
      p.t += p.sp * dt * (paused ? 0 : 1);
      if (p.t >= 1) { const n = p.fwd ? p.e.nb : p.e.na; n.heat = Math.min(1, n.heat + (p.think ? 0.9 : 0.25)); continue; }
      imp[w++] = p;
    }
    imp.length = w;
    for (let k = 0; k < ctx.P; k++) {
      const p = imp[k]; if (!p) { palpha[k] = 0; continue; }
      const a = p.fwd ? p.e.na.p : p.e.nb.p, b = p.fwd ? p.e.nb.p : p.e.na.p;
      ppos[k * 3] = a[0] + (b[0] - a[0]) * p.t; ppos[k * 3 + 1] = a[1] + (b[1] - a[1]) * p.t; ppos[k * 3 + 2] = a[2] + (b[2] - a[2]) * p.t;
      pcol[k * 3] = p.col.r; pcol[k * 3 + 1] = p.col.g; pcol[k * 3 + 2] = p.col.b;
      psize[k] = (p.think ? 2.6 : 1.1) * p.big; palpha[k] = Math.min(1, p.t * 6, (1 - p.t) * 6) * (p.think ? 1 : 0.55);
    }
    for (const k of ["position", "color", "size", "alpha"]) ctx.pgeo.attributes[k].needsUpdate = true;
    // Nodes: heat decays; focus set glows, everything else dims while thinking.
    const F = ctx.hoverSet || ctx.focus;
    for (const n of ctx.list) {
      n.heat *= Math.pow(0.12, dt);
      const on = !F || F.has(n.id);
      ctx.size[n.k] = n.size * (1 + n.heat * 0.9 + (on && F ? 0.35 : 0));
      ctx.alpha[n.k] = on ? 0.75 + n.heat * 0.25 : 0.22;
    }
    ctx.ngeo.attributes.size.needsUpdate = true; ctx.ngeo.attributes.alpha.needsUpdate = true;
    // Edges: base level, plus heat, plus focus.
    const ec = ctx.ecol, bc = ctx.base;
    for (const e of ctx.g.edges) {
      e.heat *= Math.pow(0.3, dt);
      const on = !F || (F.has(e.a) && F.has(e.b));
      const lvl = (on ? (F ? 0.75 : ctx.dim) : ctx.dim * 0.3) + e.heat * 0.9;
      const c = e.heat > 0.2 || (F && on) ? e.nb.col : bc;
      for (let s = 0; s < 2; s++) { ec[e.k * 6 + s * 3] = c.r * lvl; ec[e.k * 6 + s * 3 + 1] = c.g * lvl; ec[e.k * 6 + s * 3 + 2] = c.b * lvl; }
    }
    ctx.egeo.attributes.color.needsUpdate = true;
    // Labels: big hubs always, plus whatever the model is thinking about.
    ctx.screen.clear();
    const v = tmp.v;
    for (const n of ctx.list) {
      v.set(n.p[0], n.p[1], n.p[2]).project(cam);
      if (v.z < 1) ctx.screen.set(n.id, [(v.x * 0.5 + 0.5) * ctx.w, (-v.y * 0.5 + 0.5) * ctx.h]);
      const show = (F && F.has(n.id) && n.group !== "evidence") || (!F && (n.group === "stance" || n.group === "source" || n.group === "market")) || n === ctx.hover || (F && F.has(n.id) && n.group === "evidence" && ctx.hoverSet);
      let el = ctx.labels.get(n.id);
      if (show && !el) { el = document.createElement("span"); el.className = `br-label g-${n.group}`; el.textContent = n.group === "evidence" ? n.name.slice(0, 48) : n.name; labelsEl.appendChild(el); ctx.labels.set(n.id, el); }
      if (el) {
        const s = ctx.screen.get(n.id);
        if (!show || !s) { el.remove(); ctx.labels.delete(n.id); continue; }
        el.style.transform = `translate(${s[0].toFixed(1)}px, ${(s[1] + 8).toFixed(1)}px) translate(-50%, 0)`;
      }
    }
    if (ctx.hover && ctx.mx != null) {
      tipEl.hidden = false; tipEl.innerHTML = `<b>${esc(ctx.hover.group === "evidence" ? ctx.hover.sym + " evidence" : ctx.hover.name)}</b><span>${esc(String(ctx.hover.info || "").slice(0, 220))}</span>`;
      tipEl.style.transform = `translate(${Math.max(8, Math.min(ctx.w - tipEl.offsetWidth - 8, ctx.mx + 14))}px, ${Math.max(8, Math.min(ctx.h - tipEl.offsetHeight - 8, ctx.my + 14))}px)`;
    } else tipEl.hidden = true;
    ctx.renderer.render(ctx.scene, cam);
  }

  // ---------- input ----------
  function pick(x, y) {
    let best = null, bd = 14 * 14;
    for (const n of ctx.list) { const s = ctx.screen.get(n.id); if (!s) continue; const d = (s[0] - x) ** 2 + (s[1] - y) ** 2; if (d < bd) { bd = d; best = n; } }
    return best;
  }
  function neighbourhood(n) {
    const set = new Set([n.id]);
    for (const e of ctx.adj.get(n.id)) { set.add(e.a); set.add(e.b); }
    return set;
  }
  function bind() {
    const el = ctx.renderer.domElement, o = ctx.orbit; let drag = null, moved = 0;
    el.addEventListener("pointerdown", (e) => { el.setPointerCapture(e.pointerId); drag = [e.clientX, e.clientY]; moved = 0; ctx.idle = performance.now(); });
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect(); ctx.mx = e.clientX - r.left; ctx.my = e.clientY - r.top;
      if (drag) { const dx = e.clientX - drag[0], dy = e.clientY - drag[1]; drag = [e.clientX, e.clientY]; moved += Math.abs(dx) + Math.abs(dy); o.vt = -dx * 0.004; o.vp = -dy * 0.004; ctx.idle = performance.now(); return; }
      const h = pick(ctx.mx, ctx.my);
      if (h !== ctx.hover) { ctx.hover = h; ctx.hoverSet = h ? neighbourhood(h) : null; stage.style.cursor = h ? "pointer" : "grab"; }
    });
    el.addEventListener("pointerup", () => {
      if (drag && moved < 6) {
        const h = pick(ctx.mx, ctx.my);
        if (h && h.group === "idea") { ctx.pinned = false; contemplate(h); ctx.nextAt = performance.now() + 1150 * (ctx.script.length + 1) + 3000; }
        else if (h) { for (const e of ctx.adj.get(h.id)) fire(e, h.id, { think: true }); say(`<b>${esc(h.name)}</b> · ${esc(String(h.info || "").slice(0, 160))}`, "head"); }
      }
      drag = null;
    });
    el.addEventListener("pointerleave", () => { ctx.mx = null; ctx.hover = null; ctx.hoverSet = null; drag = null; });
    el.addEventListener("wheel", (e) => { e.preventDefault(); o.radius = Math.max(22, Math.min(o.fit * 1.4, o.radius * Math.exp(e.deltaY * 0.001))); o.zoomed = true; }, { passive: false });
  }

  // ---------- boot ----------
  async function start() {
    const g = graph();
    if (!g) return;
    const s = JSON.stringify([B.data.advice?.as_of, B.data.advice?.ideas?.length, B.data.datamap?.as_of, document.documentElement.dataset.theme]);
    if (ctx && s === sig) return;
    sig = s;
    try {
      T = T || await import(THREE_URL);
      if (ctx) { cancelAnimationFrame(ctx.raf); ctx.scene.traverse((o) => { o.geometry?.dispose(); o.material?.dispose?.(); }); ctx.renderer.dispose(); ctx.renderer.domElement.remove(); }
      tmp.v = new T.Vector3();
      ctx = build(g); bind(); queue();
      const counts = {}; for (const n of ctx.list) counts[n.group] = (counts[n.group] || 0) + 1;
      $("#br-count").textContent = `${ctx.list.length} nodes · ${ctx.g.edges.length} links · ${counts.idea || 0} stocks · ${counts.evidence || 0} pieces of evidence`;
      streamEl.innerHTML = "";
      say("<b>Waking up</b> · loading collections, models, signals and funds", "head");
      ctx.nextAt = performance.now() + 1200;
      ctx.raf = requestAnimationFrame(frame);
    } catch (e) {
      console.error(e);
      $("#br-msg").hidden = false; $("#br-msg").textContent = "The brain needs WebGL and couldn't start here.";
    }
  }
  $("#br-pause").addEventListener("click", (e) => { paused = !paused; e.currentTarget.textContent = paused ? "Resume" : "Pause"; });
  new MutationObserver(() => { if (!view.hidden) start(); }).observe(view, { attributes: true, attributeFilter: ["hidden"] });
  new MutationObserver(() => { if (ctx) { sig = ""; start(); } }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  B.onData.push(() => { if (!view.hidden) start(); });
  if (!view.hidden) start();
})();
