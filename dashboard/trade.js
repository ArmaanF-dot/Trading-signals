/* Baco Live trading tab: every current signal linked per stock and turned into advice.
   The evidence matrix is a canvas: rows are stocks, columns are sources of evidence. Each piece of
   evidence sends particles along its row into the advice node on the right, at a rate set by how
   strong it is and how much weight the research gives it. The browser adds the two live columns
   (today's move from the live stream, analyst ratings with your Finnhub key) and re-scores. */
(() => {
  "use strict";
  const B = window.Baco;
  if (!B) return;
  const { $, esc, fmt, store } = B;
  const view = $("#v-trade"), wrap = $("#tr-mx"), cv = $("#tr-canvas"), tipEl = $("#tr-tip"), side = $("#tr-side");
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const STANCE = { consider: "Consider", watch: "Watch", avoid: "Avoid" };
  const MAX_ROWS = 14;

  let A = null, sig = "", rows = [], filter = "all", selected = store.get("trSel", null), hover = null;
  let parts = [], raf = 0, t0 = 0, W = 0, H = 0, dpr = 1, geom = null, pal = null;
  const ctx2 = cv.getContext("2d");

  // ---------- scoring (same rules as edge/advice.py, plus the live columns) ----------
  const weight = (id) => A.sources.find((s) => s.id === id)?.weight || 0;
  function liveEvidence(i) {
    const ev = { ...i.ev };
    if (i.market === "US") {
      const q = B.us?.[i.symbol];
      if (q && B.num(q.price) && B.num(q.prev) && q.prev) {
        const m = (q.price / q.prev - 1) * 100;
        ev.live = { s: 0, text: `${m >= 0 ? "+" : "−"}${fmt(Math.abs(m), 1)}% today at ${B.px(q.price)}`, big: Math.abs(m) >= 3, move: m };
      }
      const an = B.data?.analyst?.[i.symbol]?.[0];
      if (an) {
        const pos = (an.strongBuy || 0) + (an.buy || 0), neg = (an.strongSell || 0) + (an.sell || 0), tot = pos + neg + (an.hold || 0);
        if (tot) ev.analysts = { s: +((pos - neg) / tot).toFixed(2), text: `${pos} buy, ${an.hold || 0} hold, ${neg} sell (${an.period || "latest"})` };
      }
    }
    return ev;
  }
  function rescore(i) {
    i.live = liveEvidence(i);
    let total = 0, views = 0;
    for (const [k, v] of Object.entries(i.live)) { const w = weight(k); total += w * (v.s || 0); if (w && Math.abs(v.s || 0) >= 0.15) views++; }
    const risks = ["earnings", "events"].filter((k) => i.live[k]).length + (i.live.live?.big ? 1 : 0);
    i.total = +total.toFixed(3); i.nviews = views; i.risks = risks;
    i.st = total >= 0.35 && views >= 1 ? "consider" : total <= -0.3 ? "avoid" : "watch";
    i.conf = Math.abs(total) >= 0.55 && views >= 2 && !risks ? "medium" : "low";
  }
  // A mix: the best positive ideas first, then the strongest avoids, so the matrix isn't all red.
  function pickRows() {
    const all = A.ideas.map((i) => { rescore(i); return i; });
    const pos = all.filter((i) => i.st !== "avoid").sort((a, b) => b.total - a.total);
    const neg = all.filter((i) => i.st === "avoid").sort((a, b) => a.total - b.total);
    let list = filter === "all" ? [...pos.slice(0, 7), ...neg.slice(0, MAX_ROWS - Math.min(7, pos.length))] : all.filter((i) => i.st === filter).sort((a, b) => Math.abs(b.total) - Math.abs(a.total));
    return list.slice(0, MAX_ROWS);
  }

  // ---------- geometry ----------
  function palette() {
    pal = { text: css("--text"), text2: css("--text-2"), text3: css("--text-3"), up: css("--up"), down: css("--down"), warn: css("--warn"),
      accent: css("--accent"), border: css("--border-2"), surface: css("--surface"), surface2: css("--surface-2"), font: getComputedStyle(document.body).fontFamily };
  }
  function layout() {
    const r = wrap.getBoundingClientRect();
    dpr = Math.min(2, devicePixelRatio || 1);
    W = r.width; H = Math.max(360, 92 + rows.length * 34);
    wrap.style.height = H + "px";
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cv.style.width = W + "px"; cv.style.height = H + "px";
    const narrow = W < 720;
    const left = narrow ? 62 : 190, right = narrow ? 76 : 150, top = narrow ? 96 : 78;
    const cols = A.sources.filter((s) => !narrow || s.weight > 0);
    const cw = (W - left - right) / cols.length, rh = (H - top - 14) / Math.max(1, rows.length);
    geom = { left, right, top, cw, rh, cols, narrow, ax: W - right + (narrow ? 14 : 34), k: narrow ? 0.6 : 1 };
  }
  const cx = (c) => geom.left + geom.cw * (c + 0.5);
  const cy = (r) => geom.top + geom.rh * (r + 0.5);
  function cellColour(src, v) {
    if (src.risk) return v.big === false ? pal.text3 : pal.warn;
    if (!src.weight) return pal.text3;
    return v.s > 0.05 ? pal.up : v.s < -0.05 ? pal.down : pal.text3;
  }
  const stanceColour = (st) => st === "consider" ? pal.up : st === "avoid" ? pal.down : pal.warn;

  // ---------- particles ----------
  function spawn(dt) {
    rows.forEach((i, r) => {
      geom.cols.forEach((src, c) => {
        const v = i.live[src.id]; if (!v) return;
        const rate = src.soon ? 0 : 0.25 + Math.abs(v.s || 0) * (src.weight * 4 + 0.3) + (src.risk ? 0.3 : 0);
        v._acc = (v._acc || Math.random()) + rate * dt;
        while (v._acc >= 1) { v._acc -= 1; parts.push({ r, c, x: cx(c), t: 0, col: cellColour(src, v), sp: 0.35 + Math.random() * 0.25, ph: Math.random() * 6.28, big: Math.abs(v.s || 0) * src.weight }); }
      });
    });
  }
  // A live tick on a US row sends one bright particle from its live cell.
  const lastPx = new Map();
  function ticks() {
    const c = geom.cols.findIndex((s) => s.id === "live");
    rows.forEach((i, r) => {
      if (i.market !== "US") return;
      const p = B.us?.[i.symbol]?.price; if (p == null) return;
      if (lastPx.has(i.symbol) && lastPx.get(i.symbol) !== p) {
        rescore(i);
        if (c >= 0) parts.push({ r, c, x: cx(c), t: 0, col: p > lastPx.get(i.symbol) ? pal.up : pal.down, sp: 0.6, ph: 0, big: 0.6, tick: true });
      }
      lastPx.set(i.symbol, p);
    });
  }

  // ---------- drawing ----------
  function draw(time) {
    const g = ctx2, { left, top, cw, rh, cols, ax } = geom;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    g.font = `500 11px ${pal.font}`; g.textBaseline = "middle";
    // Column headers, angled so they fit.
    cols.forEach((s, c) => {
      g.save(); g.translate(cx(c), top - 12); g.rotate(geom.narrow ? -Math.PI / 2.4 : -Math.PI / 5);
      g.fillStyle = hover?.col === c ? pal.text : s.soon ? pal.text3 : pal.text2; g.textAlign = "left";
      g.fillText(s.name + (s.soon ? " (soon)" : ""), 0, 0); g.restore();
    });
    g.textAlign = "left"; g.fillStyle = pal.text3; g.fillText("Advice", ax - 18, top - 26);
    rows.forEach((i, r) => {
      const y = cy(r), on = !hover || hover.row === r || selected === i.symbol;
      if (selected === i.symbol || hover?.row === r) { g.fillStyle = pal.surface2; g.fillRect(0, y - rh / 2, W, rh); }
      // Row label
      g.globalAlpha = on ? 1 : 0.45;
      g.fillStyle = pal.text; g.font = `600 12.5px ${pal.font}`; g.fillText(i.symbol.replace(/\.L$/, ""), 12, y - (geom.narrow ? 0 : 6));
      if (!geom.narrow) { g.fillStyle = pal.text3; g.font = `400 11px ${pal.font}`; g.fillText(clip(g, i.name, left - 24), 12, y + 8); }
      g.font = `500 11px ${pal.font}`;
      // Thread from first evidence to the advice node.
      g.strokeStyle = pal.border; g.lineWidth = 1; g.beginPath(); g.moveTo(left, y); g.lineTo(ax, y); g.stroke();
      // Cells
      cols.forEach((s, c) => {
        const v = i.live[s.id], x = cx(c);
        if (!v) { g.fillStyle = pal.border; g.beginPath(); g.arc(x, y, 1.5, 0, 6.29); g.fill(); return; }
        const rad = (4 + 6 * Math.min(1, Math.abs(v.s || 0)) * (s.weight ? 1 : 0.4) + (s.risk ? 1.5 : 0)) * geom.k;
        const col = cellColour(s, v);
        g.globalAlpha = (on ? 1 : 0.45) * 0.18; g.fillStyle = col; g.beginPath(); g.arc(x, y, rad + 5, 0, 6.29); g.fill();
        g.globalAlpha = on ? 1 : 0.45;
        if (s.weight) { g.fillStyle = col; g.beginPath(); g.arc(x, y, rad, 0, 6.29); g.fill(); }
        else { g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, rad, 0, 6.29); g.stroke(); }
      });
      // Advice node
      const col = stanceColour(i.st), mag = Math.min(1, Math.abs(i.total));
      const pulse = i._pulse || 0;
      g.globalAlpha = (on ? 1 : 0.5) * 0.2; g.fillStyle = col; g.beginPath(); g.arc(ax, y, (9 + 6 * mag + pulse * 5) * geom.k, 0, 6.29); g.fill();
      g.globalAlpha = on ? 1 : 0.5; g.beginPath(); g.arc(ax, y, (5 + 4 * mag) * geom.k, 0, 6.29); g.fill();
      g.fillStyle = pal.text; g.font = `600 12px ${pal.font}`; g.fillText(STANCE[i.st], ax + (geom.narrow ? 12 : 18), y - (geom.narrow ? 0 : 6));
      if (!geom.narrow) { g.fillStyle = pal.text3; g.font = `400 11px ${pal.font}`; g.fillText(`${i.conf} · ${i.total >= 0 ? "+" : "−"}${fmt(Math.abs(i.total), 2)}`, ax + 18, y + 8); }
      g.font = `500 11px ${pal.font}`; g.globalAlpha = 1;
      i._pulse = pulse * 0.92;
    });
    // Particles
    for (const p of parts) {
      const y0 = cy(p.r), x = p.x + (ax - p.x) * p.t;
      const y = y0 + Math.sin(p.ph + p.t * 9) * 3 * (1 - p.t);
      const on = !hover || hover.row === p.r;
      g.globalAlpha = Math.min(1, p.t * 6, (1 - p.t) * 5) * (on ? (p.tick ? 1 : 0.8) : 0.15);
      g.fillStyle = p.col; g.beginPath(); g.arc(x, y, p.tick ? 2.8 : 1.4 + p.big * 1.6, 0, 6.29); g.fill();
    }
    g.globalAlpha = 1;
  }
  function clip(g, s, w) { if (g.measureText(s).width <= w) return s; while (s.length > 3 && g.measureText(s + "…").width > w) s = s.slice(0, -1); return s + "…"; }

  function frame(t) {
    raf = requestAnimationFrame(frame);
    if (view.hidden || document.hidden || !A) return;
    const dt = Math.min(0.05, t0 ? (t - t0) / 1000 : 0.016); t0 = t;
    const step = reduceMotion ? dt * 0.3 : dt;
    spawn(step);
    let w = 0;
    for (const p of parts) {
      p.t += p.sp * step * (p.tick ? 1.6 : 1) * (0.7 + 0.3 * (1 - p.c / geom.cols.length));
      if (p.t >= 1) { const i = rows[p.r]; if (i) i._pulse = Math.min(1, (i._pulse || 0) + (p.tick ? 0.8 : 0.15)); continue; }
      parts[w++] = p;
    }
    parts.length = Math.min(w, 2500);
    if ((frame.k = (frame.k || 0) + 1) % 8 === 0) ticks();
    draw(t);
  }

  // ---------- side panel, tables ----------
  function spark(vals, col, h = 36) {
    if (!vals?.length) return "";
    const lo = Math.min(...vals), hi = Math.max(...vals), w = 100 / (vals.length - 1 || 1);
    const pts = vals.map((v, i) => `${(i * w).toFixed(2)},${(h - ((v - lo) / ((hi - lo) || 1)) * (h - 4) - 2).toFixed(2)}`).join(" ");
    return `<svg class="tr-spark" viewBox="0 0 100 ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${col}" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>`;
  }
  function renderSide() {
    const i = A.ideas.find((x) => x.symbol === selected);
    if (i) {
      rescore(i);
      const lines = A.sources.filter((s) => i.live[s.id]).map((s) => {
        const v = i.live[s.id], contrib = s.weight * (v.s || 0);
        return `<li><span class="tr-dot" style="background:${cellColour(s, v)}"></span><div><b>${esc(s.name)}</b><span>${esc(v.text)}</span></div><em>${s.weight ? `${contrib >= 0 ? "+" : "−"}${fmt(Math.abs(contrib), 2)}` : s.risk ? "risk" : "info"}</em></li>`;
      }).join("");
      const st = i.stats || {};
      side.innerHTML = `<button type="button" class="dm-back" data-tr="">← Advice</button>
        <p class="eyebrow">${esc(i.market)} · ${esc(i.symbol)}</p><h2>${esc(i.name)}</h2>
        <div class="tr-verdict ${i.st}"><b>${STANCE[i.st]}</b><span>${i.conf} confidence · score ${i.total >= 0 ? "+" : "−"}${fmt(Math.abs(i.total), 2)}</span></div>
        ${spark(i.spark, stanceColour(i.st))}
        ${st.r3m != null ? `<dl class="dm-kv"><dt>3 months</dt><dd>${B.signed(st.r3m * 100, 1)}</dd><dt>From 1y high</dt><dd>${B.signed(st.off_high * 100, 1)}</dd><dt>Volatility</dt><dd>${st.vol != null ? fmt(st.vol * 100, 0) + "% a year" : "–"}</dd></dl>` : ""}
        <h3 class="dm-h">How it was linked</h3><ul class="tr-ev">${lines}</ul>
        <p class="dm-note">${esc(adviceLine(i))}</p>`;
      return;
    }
    const top = A.ideas.map((x) => { rescore(x); return x; });
    const cons = top.filter((x) => x.st === "consider").sort((a, b) => b.total - a.total).slice(0, 3);
    const near = top.filter((x) => x.st === "watch" && x.total > 0).sort((a, b) => b.total - a.total).slice(0, 2);
    const avoid = top.filter((x) => x.st === "avoid").sort((a, b) => a.total - b.total).slice(0, 3);
    const item = (x) => `<li><button type="button" data-tr="${esc(x.symbol)}"><span class="tr-dot" style="background:${stanceColour(x.st)}"></span><b>${esc(x.symbol.replace(/\.L$/, ""))}</b><span>${esc(reason(x))}</span></button></li>`;
    side.innerHTML = `<p class="eyebrow">Advice · ${esc(B.shortDate(A.as_of))}</p><h2>${esc(A.core.title)}</h2>
      <div class="tr-split">${A.core.split.map((s, k) => `<i style="width:${s.pct}%;background:${k ? pal.warn : pal.accent}"></i>`).join("")}</div>
      <div class="tr-split-l">${A.core.split.map((s) => `<span>${s.pct}% ${esc(s.name.toLowerCase())}</span>`).join("")}</div>
      <p class="tr-core">${esc(A.core.text)}</p>
      <h3 class="dm-h">Research to buy</h3>
      ${cons.length ? `<ul class="tr-list">${cons.map(item).join("")}</ul>` : `<p class="dm-note">Nothing has enough agreeing evidence today. That is a fine answer: stick to the core.</p>${near.length ? `<h3 class="dm-h">Closest to a buy</h3><ul class="tr-list">${near.map(item).join("")}</ul>` : ""}`}
      <h3 class="dm-h">Avoid for now</h3><ul class="tr-list">${avoid.map(item).join("")}</ul>
      <p class="dm-note">${esc(A.disclaimer)}</p>`;
  }
  const reason = (x) => {
    const best = Object.entries(x.live).filter(([k]) => weight(k)).sort((a, b) => Math.abs(b[1].s * weight(b[0])) - Math.abs(a[1].s * weight(a[0])))[0];
    return best ? best[1].text : "Flagged for information";
  };
  function adviceLine(i) {
    const risk = i.risks ? " There's an event risk (earnings, news or a big move), so wait for it to pass or keep the size small." : "";
    if (i.st === "consider") return `Worth researching as a small position (no more than 2% of your money), paper traded first.${risk}`;
    if (i.st === "avoid") return `Don't buy for now: the evidence leans against it. Not a reason to short it.${risk}`;
    return `No clear lean. Keep an eye on it; nothing to do yet.${risk}`;
  }
  function renderRegime() {
    const r = A.regime || {}, tone = r.tone || "neutral";
    $("#tr-regime").innerHTML = `<span class="badge ${tone === "risk-on" ? "up" : tone === "risk-off" ? "down" : "warn"}">${esc(tone === "risk-on" ? "Risk-on" : tone === "risk-off" ? "Risk-off" : "Mixed")}</span>
      ${spark(r.spark, tone === "risk-on" ? pal.up : tone === "risk-off" ? pal.down : pal.warn, 30)}<p>${esc(r.text || "")}</p>`;
  }
  function renderBlocks() {
    $("#tr-blocks tbody").innerHTML = (A.blocks || []).map((b) => `<tr><td><b>${esc(b.symbol.replace(/\.L$/, ""))}</b> <span class="muted">${esc(b.name)}</span></td>
      <td class="r">${fmt(b.fee, 2)}%</td><td class="r">${b.r3m == null ? "–" : B.pctTxt(b.r3m * 100)}</td>
      <td class="tr-bspark">${spark(b.spark, b.above ? pal.up : pal.down, 20)}</td><td class="r">${b.vol == null ? "–" : fmt(b.vol * 100, 0) + "%"}</td><td class="tr-use">${esc(b.what)}</td></tr>`).join("");
    $("#tr-weights").innerHTML = `<ul class="tr-wt">${A.sources.map((s) => `<li class="${s.soon ? "soon" : ""}"><b>${esc(s.name)}</b><em>${s.soon ? "soon" : s.weight ? "× " + fmt(s.weight, 1) : s.risk ? "risk flag" : "info"}</em><span>${esc(s.note)}</span></li>`).join("")}</ul>`;
    const n = A.ideas.length;
    $("#tr-foot").textContent = `${n} stocks flagged by your signals; showing ${rows.length}. Filled dots are scored evidence (green for, red against), rings are information or risk only. Select a row to see how it was linked.`;
  }

  function render() {
    if (!A) return;
    palette();
    rows = pickRows();
    parts = [];
    layout();
    renderRegime(); renderBlocks(); renderSide();
    if (!raf) raf = requestAnimationFrame(frame);
  }

  function load() {
    const a = B.data && B.data.advice;
    if (!a || !a.ideas) { side.innerHTML = '<p class="hint">Advice appears after the next page build.</p>'; return; }
    const s = JSON.stringify(a);
    if (s === sig) return;
    sig = s; A = a; render();
  }

  // ---------- input ----------
  function hitTest(e) {
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const row = Math.floor((y - geom.top) / geom.rh), col = Math.floor((x - geom.left) / geom.cw);
    return { x, y, row: row >= 0 && row < rows.length ? row : null, col: y < geom.top && col >= 0 && col < geom.cols.length ? col : (col >= 0 && col < geom.cols.length ? col : null) };
  }
  cv.addEventListener("pointermove", (e) => {
    if (!geom) return;
    const h = hitTest(e); hover = h.row != null || h.y < geom.top ? h : null;
    let html = "";
    if (h.y < geom.top && h.col != null) { const s = geom.cols[h.col]; html = `<b>${esc(s.name)}</b><span>${esc(s.note)}</span>`; }
    else if (h.row != null) {
      const i = rows[h.row], s = h.col != null ? geom.cols[h.col] : null, v = s && i.live[s.id];
      html = v ? `<b>${esc(i.symbol)} · ${esc(s.name)}</b><span>${esc(v.text)}</span>` : `<b>${esc(i.name)}</b><span>${STANCE[i.st]} · select for how it was linked</span>`;
    }
    tipEl.hidden = !html; tipEl.innerHTML = html;
    if (html) tipEl.style.transform = `translate(${Math.max(8, Math.min(W - tipEl.offsetWidth - 8, h.x + 14))}px, ${Math.max(8, Math.min(H - tipEl.offsetHeight - 8, h.y + 14))}px)`;
    cv.style.cursor = h.row != null ? "pointer" : "default";
  });
  cv.addEventListener("pointerleave", () => { hover = null; tipEl.hidden = true; });
  cv.addEventListener("click", (e) => { const h = hitTest(e); if (h.row != null) { selected = rows[h.row].symbol; store.set("trSel", selected); renderSide(); } });
  side.addEventListener("click", (e) => { const b = e.target.closest("[data-tr]"); if (!b) return; selected = b.dataset.tr || null; store.set("trSel", selected); renderSide(); });
  $("#tr-filter").addEventListener("click", (e) => {
    const b = e.target.closest("[data-f]"); if (!b) return;
    filter = b.dataset.f; for (const x of $("#tr-filter").children) x.classList.toggle("on", x === b);
    render();
  });
  new ResizeObserver(() => { if (A && !view.hidden) { const w = wrap.getBoundingClientRect().width; if (Math.abs(w - W) > 1) layout(); } }).observe(wrap);
  new MutationObserver(() => { if (A) render(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  new MutationObserver(() => { if (!view.hidden) { load(); if (A) { layout(); renderSide(); } } }).observe(view, { attributes: true, attributeFilter: ["hidden"] });
  B.onData.push(load);
  // Analyst ratings and live quotes arrive after load; refresh the side panel now and then.
  setInterval(() => { if (A && !view.hidden) renderSide(); }, 15000);
  if (!view.hidden) load();
})();
