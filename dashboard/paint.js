/* Baco home: the painted backdrop. Two copies of one picture: a dim, desaturated wash that is always there, and
   the full-colour painting that you paint in with a watercolour brush by moving the mouse. The brush trails the
   pointer on a spring, so strokes flow in curves; pigment is laid down as soft, ragged blooms that bleed while
   wet, collect at the edges (the dark rim of real watercolour) and show the paper grain. Paint dries and fades a
   few seconds after you stop. The picture is an original river city at dusk painted here in code, or a picture
   you choose with the Image button (kept in this browser only). The Paint button turns it all off. */
(() => {
  "use strict";
  const B = window.Baco, $ = B.$;
  const box = $("#h-rv"), host = $("#v-overview"), btn = $("#h-reveal"), pick = $("#h-reveal-img"), file = $("#h-reveal-file");
  if (!box || !host || !btn) return;
  const ink = box.querySelector(".a"), cv = box.querySelector("canvas.b"), ctx = cv.getContext("2d");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const W = 1600, H = 900, MS = 0.5; // scene size; the mask runs at half resolution (watercolour is soft anyway)
  const mk = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d")]; };
  const [mask, mctx] = mk(1, 1), [edge, ectx] = mk(1, 1), [tmp, tctx] = mk(1, 1);

  // ---------- the scene: a river city at dusk, painted in layers ----------
  function paintScene() {
    const [c, g] = mk(W, H);
    let seed = 11; const r = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const HZ = 590, SX = 1000, SY = 440; // horizon (river edge), sun
    // sky
    let gr = g.createLinearGradient(0, 0, 0, HZ);
    gr.addColorStop(0, "#1a1440"); gr.addColorStop(.35, "#4a2a6e"); gr.addColorStop(.62, "#b84a6a"); gr.addColorStop(.85, "#f08a4b"); gr.addColorStop(1, "#ffc36b");
    g.fillStyle = gr; g.fillRect(0, 0, W, HZ);
    // sun glow
    gr = g.createRadialGradient(SX, SY, 0, SX, SY, 620);
    gr.addColorStop(0, "rgba(255,236,180,.95)"); gr.addColorStop(.08, "rgba(255,210,130,.75)"); gr.addColorStop(.3, "rgba(255,150,90,.28)"); gr.addColorStop(1, "rgba(255,120,80,0)");
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
    gr = g.createRadialGradient(SX, SY, 0, SX, SY, 70); gr.addColorStop(0, "#fff6dc"); gr.addColorStop(.75, "#ffe2a0"); gr.addColorStop(1, "rgba(255,200,120,0)");
    g.fillStyle = gr; g.beginPath(); g.arc(SX, SY, 70, 0, 7); g.fill();
    // clouds: long soft bands, lit from below near the sun
    g.save(); g.filter = "blur(14px)";
    for (let i = 0; i < 70; i++) {
      const y = 60 + r() * 380, x = r() * W, w = 160 + r() * 520, h = 14 + r() * 34, near = 1 - Math.min(1, Math.abs(x - SX) / 900);
      const lit = y > 260 ? .55 + near * .4 : .25 + near * .25;
      g.fillStyle = `rgba(${Math.round(120 + 135 * lit)},${Math.round(70 + 110 * lit * lit)},${Math.round(110 + 40 * (1 - lit))},${.18 + r() * .3})`;
      g.beginPath(); g.ellipse(x, y, w, h, (r() - .5) * .06, 0, 7); g.fill();
    }
    g.restore();
    // thinner streaks catching the light
    g.save(); g.filter = "blur(3px)";
    for (let i = 0; i < 60; i++) {
      const y = 180 + r() * 300, x = SX + (r() - .5) * 1500, w = 60 + r() * 240, near = 1 - Math.min(1, Math.abs(x - SX) / 800);
      g.fillStyle = `rgba(255,${Math.round(150 + near * 80)},${Math.round(120 + near * 60)},${(.08 + r() * .25) * (.4 + near)})`;
      g.beginPath(); g.ellipse(x, y, w, 2 + r() * 5, 0, 0, 7); g.fill();
    }
    g.restore();
    // skyline in three layers of atmosphere
    const layer = (base, hmin, hmax, wmin, wmax, col, haze, lights, shade) => {
      const [lc, l] = mk(W, H);
      l.fillStyle = col; let x = -30;
      while (x < W + 30) {
        const w = wmin + r() * (wmax - wmin); let h = hmin + Math.pow(r(), 1.6) * (hmax - hmin); if (shade && Math.abs(x + w / 2 - SX) < 220) h = Math.min(h, base - SY - 90); const top = base - h;
        l.beginPath(); l.moveTo(x, base + 2);
        const kind = r();
        if (kind < .16 && h > hmin + 60) { l.lineTo(x, top + 30); l.lineTo(x + w / 2, top - 40 - r() * 60); l.lineTo(x + w, top + 30); }
        else if (kind < .3) { l.lineTo(x, top + 24); l.lineTo(x + w * .2, top + 24); l.lineTo(x + w * .2, top); l.lineTo(x + w * .8, top); l.lineTo(x + w * .8, top + 24); l.lineTo(x + w, top + 24); }
        else if (kind < .38 && w > 50) { l.lineTo(x, top + w / 2); l.arc(x + w / 2, top + w / 2, w / 2, Math.PI, 0); }
        else { l.lineTo(x, top); if (r() > .6) { l.lineTo(x + w * .45, top); l.lineTo(x + w * .48, top - 30 - r() * 50); l.lineTo(x + w * .52, top); } l.lineTo(x + w, top); }
        l.lineTo(x + w, base + 2); l.closePath(); l.fill();
        if (shade) {
          // light from the sun on the facing side, a sky-lit top, and faint floor lines
          l.save(); l.clip(); const toward = x + w / 2 < SX, k = Math.max(0, 1 - Math.abs(x + w / 2 - SX) / 1100);
          let sg = l.createLinearGradient(toward ? x + w : x, 0, toward ? x + w * .55 : x + w * .45, 0);
          sg.addColorStop(0, `rgba(255,150,100,${.12 + k * shade})`); sg.addColorStop(1, "rgba(255,150,100,0)"); l.fillStyle = sg; l.fillRect(x, top - 120, w, h + 130);
          sg = l.createLinearGradient(0, top - 60, 0, base); sg.addColorStop(0, "rgba(190,120,170,.22)"); sg.addColorStop(.5, "rgba(0,0,0,0)"); l.fillStyle = sg; l.fillRect(x, top - 120, w, h + 130);
          l.fillStyle = "rgba(0,0,0,.18)"; for (let fy = top + 6; fy < base; fy += 9) l.fillRect(x, fy, w, 1);
          l.restore(); l.fillStyle = col;
        }
        if (lights) for (let wy = top + 10; wy < base - 6; wy += 9) for (let wx = x + 4; wx < x + w - 4; wx += 7) if (r() < lights) { l.fillStyle = `rgba(255,${190 + Math.round(r() * 50)},120,${.35 + r() * .55})`; l.fillRect(wx, wy, 3, 4); l.fillStyle = col; }
        x += w + (r() < .3 ? r() * 14 : 0);
      }
      if (haze) { l.globalCompositeOperation = "source-atop"; const hg = l.createLinearGradient(0, base - hmax, 0, base); hg.addColorStop(0, `rgba(255,170,120,${haze * .6})`); hg.addColorStop(1, `rgba(255,190,140,${haze})`); l.fillStyle = hg; l.fillRect(0, 0, W, H); }
      return lc;
    };
    g.save(); g.filter = "blur(2.5px)"; g.drawImage(layer(HZ - 6, 60, 210, 30, 90, "#7a4a7e", .45, 0), 0, 0); g.restore();
    g.save(); g.filter = "blur(.8px)"; g.drawImage(layer(HZ - 2, 80, 300, 40, 110, "#3b2350", .18, .05, .1), 0, 0); g.restore();
    const near = layer(HZ + 4, 50, 380, 60, 150, "#1a0f26", 0, .12, .28);
    g.drawImage(near, 0, 0);
    // river: the city reflected, rippled and darkened, with the sun's glitter path
    const RH = H - HZ, [rc, rg] = mk(W, RH);
    rg.filter = "blur(2px)"; rg.translate(0, RH); rg.scale(1, -1); rg.drawImage(c, 0, HZ - RH, W, RH, 0, 0, W, RH);
    g.fillStyle = "#1a1030"; g.fillRect(0, HZ, W, H - HZ);
    for (let y = 0; y < H - HZ; y += 2) { const k = y / (H - HZ), dx = Math.sin(y * .23) * (1 + k * 7) + Math.sin(y * .07 + 1) * k * 5; g.globalAlpha = .6 - k * .3; g.drawImage(rc, 0, y, W, 2, dx, HZ + y, W, 2); }
    g.globalAlpha = 1;
    gr = g.createLinearGradient(0, HZ, 0, H); gr.addColorStop(0, "rgba(20,10,40,.05)"); gr.addColorStop(1, "rgba(10,6,24,.7)"); g.fillStyle = gr; g.fillRect(0, HZ, W, H - HZ);
    for (let i = 0; i < 520; i++) { const y = HZ + 6 + Math.pow(r(), 1.4) * (H - HZ - 6), k = (y - HZ) / (H - HZ), spread = 30 + k * 260, x = SX + (r() - .5) * 2 * spread * (.4 + r()); g.fillStyle = `rgba(255,${200 + Math.round(r() * 50)},${140 + Math.round(r() * 60)},${(.25 + r() * .6) * (1 - k * .5)})`; g.fillRect(x, y, 6 + r() * (18 + k * 50), 1.5 + k * 2); }
    g.fillStyle = "rgba(255,220,170,.25)"; g.fillRect(0, HZ, W, 1.5);
    // painterly finish: soft wash blotches, paper grain, vignette
    g.save(); g.globalCompositeOperation = "soft-light"; g.filter = "blur(30px)";
    for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(${r() > .5 ? "255,200,160" : "40,20,80"},${.15 + r() * .2})`; g.beginPath(); g.arc(r() * W, r() * H, 60 + r() * 200, 0, 7); g.fill(); }
    g.restore();
    const id = g.getImageData(0, 0, W, H), d = id.data;
    for (let i = 0; i < d.length; i += 4) { const n = (Math.random() - .5) * 14; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    g.putImageData(id, 0, 0);
    gr = g.createRadialGradient(W / 2, H * .55, H * .35, W / 2, H * .55, W * .75); gr.addColorStop(0, "rgba(0,0,0,0)"); gr.addColorStop(1, "rgba(5,2,12,.55)"); g.fillStyle = gr; g.fillRect(0, 0, W, H);
    return c;
  }

  // paper grain used to break up the paint
  const grain = (() => { const [c, g] = mk(256, 256), id = g.createImageData(256, 256); for (let i = 0; i < id.data.length; i += 4) { id.data[i + 3] = Math.random() < .5 ? Math.random() * 120 : 0; } g.putImageData(id, 0, 0); return c; })();
  let grainPat = null;

  // ---------- layers ----------
  let img = B.store.get("revealImg", null), art = null, ready = false;
  function setLayers() {
    box.classList.toggle("img", !!img);
    ready = false;
    const done = (source) => {
      art = source; ready = true;
      const [c, g] = mk(W, Math.round(W * (source.height / source.width)) || H);
      g.filter = "grayscale(.75) brightness(.55) contrast(1.05)"; g.drawImage(source, 0, 0, c.width, c.height);
      ink.style.backgroundImage = `url("${c.toDataURL("image/jpeg", .82)}")`;
      frame(true);
    };
    if (img) { const im = new Image(); im.onload = () => done(im); im.src = img; }
    else setTimeout(() => done(paintScene()), 0);
    if (pick) { pick.textContent = img ? "Remove image" : "Image"; pick.title = img ? "Go back to the painted city" : "Choose your own picture for the backdrop. It stays on this device."; }
  }
  // cover-fit, the same as background-size: cover; background-position: center
  function cover(iw, ih, w, h) { const k = Math.max(w / iw, h / ih); return [(w - iw * k) / 2, (h - ih * k) / 2, iw * k, ih * k]; }
  let dpr = 1, bw = 0, bh = 0;
  function size() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    bw = box.clientWidth; bh = box.clientHeight;
    if (!bw || !bh) return false;
    cv.width = Math.round(bw * dpr); cv.height = Math.round(bh * dpr);
    for (const c of [mask, edge, tmp]) { c.width = Math.max(1, Math.round(bw * MS)); c.height = Math.max(1, Math.round(bh * MS)); }
    mctx.setTransform(MS, 0, 0, MS, 0, 0);
    return true;
  }
  const sized = () => (mask.width > 1 && bw === box.clientWidth && bh === box.clientHeight) || size();

  // ---------- the brush ----------
  // The brush tip follows the pointer on a damped spring, so fast flicks overshoot a little and curve.
  const tip = { x: 0, y: 0, vx: 0, vy: 0, on: false }, aim = { x: 0, y: 0 };
  let raf = 0, wet = 0, moving = 0;
  function blob(x, y, rad, a) {
    // one soft, ragged bloom of pigment
    const n = 14, g = mctx;
    g.beginPath();
    for (let i = 0; i <= n; i++) { const t = (i / n) * Math.PI * 2, rr = rad * (.78 + Math.random() * .34); const px = x + Math.cos(t) * rr, py = y + Math.sin(t) * rr; i ? g.lineTo(px, py) : g.moveTo(px, py); }
    const gr = g.createRadialGradient(x, y, 0, x, y, rad);
    gr.addColorStop(0, `rgba(0,0,0,${a})`); gr.addColorStop(.7, `rgba(0,0,0,${a * .8})`); gr.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = gr; g.fill();
  }
  function lay(x0, y0, x1, y1, speed) {
    const len = Math.hypot(x1 - x0, y1 - y0), steps = Math.max(1, Math.ceil(len / 6));
    // a loaded brush is wide; a fast one thins out and drags
    const rad = Math.max(34, 86 - speed * 1.4);
    mctx.globalCompositeOperation = "source-over";
    for (let s = 1; s <= steps; s++) {
      const t = s / steps, x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t;
      blob(x + (Math.random() - .5) * 8, y + (Math.random() - .5) * 8, rad * (.85 + Math.random() * .3), .1 + Math.random() * .07);
      if (Math.random() < .04) blob(x + (Math.random() - .5) * rad * 2.2, y + (Math.random() - .5) * rad * 2.2, 6 + Math.random() * 14, .35); // a drip of water
    }
    wet = performance.now();
  }
  function step() {
    if (!tip.on) return;
    const px = tip.x, py = tip.y;
    if (reduce) { tip.x = aim.x; tip.y = aim.y; }
    else { tip.vx = (tip.vx + (aim.x - tip.x) * .16) * .72; tip.vy = (tip.vy + (aim.y - tip.y) * .16) * .72; tip.x += tip.vx; tip.y += tip.vy; }
    const sp = Math.hypot(tip.x - px, tip.y - py);
    if (sp > .4) lay(px, py, tip.x, tip.y, sp);
  }
  function frame(force) {
    raf = 0;
    if (!ready || !sized()) return;
    const now = performance.now();
    if (now - moving < 120 || Math.hypot(aim.x - tip.x, aim.y - tip.y) > 1) step();
    const age = now - wet;
    // wet paint bleeds outward for a moment
    if (age < 900) { tctx.globalCompositeOperation = "copy"; tctx.filter = "blur(1.2px)"; tctx.drawImage(mask, 0, 0); tctx.filter = "none"; mctx.save(); mctx.setTransform(1, 0, 0, 1, 0, 0); mctx.globalAlpha = .35; mctx.drawImage(tmp, 0, 0); mctx.restore(); }
    // dry paint fades away after a while
    if (!reduce && age > 4000) { mctx.save(); mctx.setTransform(1, 0, 0, 1, 0, 0); mctx.globalCompositeOperation = "destination-out"; mctx.fillStyle = `rgba(0,0,0,${age > 7000 ? .035 : .012})`; mctx.fillRect(0, 0, mask.width, mask.height); mctx.restore(); }
    // the dark rim where pigment collects as a wash dries
    ectx.globalCompositeOperation = "copy"; ectx.drawImage(mask, 0, 0);
    ectx.globalCompositeOperation = "destination-out"; ectx.filter = "blur(4px)"; ectx.drawImage(mask, 0, 0); ectx.filter = "none";
    ectx.globalCompositeOperation = "source-in"; ectx.fillStyle = "#2a0f2e"; ectx.fillRect(0, 0, edge.width, edge.height);
    // compose: mask, the colour painting inside it, the rim, then the paper grain
    const w = cv.width, h = cv.height;
    ctx.imageSmoothingEnabled = true;
    ctx.globalCompositeOperation = "copy"; ctx.globalAlpha = 1; ctx.drawImage(mask, 0, 0, w, h);
    // boost the mask so a single pass reads clearly, without hard edges
    ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = .6; ctx.drawImage(mask, 0, 0, w, h); ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-in"; const [x, y, cw, ch] = cover(art.width || W, art.height || H, w, h); ctx.drawImage(art, x, y, cw, ch);
    ctx.globalCompositeOperation = "source-atop"; ctx.globalAlpha = .55; ctx.drawImage(edge, 0, 0, w, h); ctx.globalAlpha = 1;
    if (!grainPat) grainPat = ctx.createPattern(grain, "repeat");
    ctx.globalCompositeOperation = "destination-out"; ctx.globalAlpha = .35; ctx.fillStyle = grainPat; ctx.fillRect(0, 0, w, h); ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
    if (age < 16000 && !force) raf = requestAnimationFrame(() => frame());
    else if (age < 16000) kick();
  }
  const kick = () => { if (!raf) raf = requestAnimationFrame(() => frame()); };

  // ---------- controls ----------
  let on = B.store.get("reveal", true);
  const apply = () => { host.classList.toggle("rv-on", on); btn.setAttribute("aria-pressed", String(on)); btn.textContent = on ? "Paint: on" : "Paint: off"; if (on) requestAnimationFrame(() => { size(); kick(); }); };
  btn.addEventListener("click", () => { on = !on; B.store.set("reveal", on); apply(); });
  host.addEventListener("pointermove", (e) => {
    if (!on || e.pointerType === "touch" || !sized()) return;
    const r = box.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    aim.x = x; aim.y = y;
    if (!tip.on) { tip.x = x; tip.y = y; tip.vx = tip.vy = 0; tip.on = true; lay(x - 1, y, x, y, 0); }
    moving = performance.now(); wet = moving; kick();
  });
  host.addEventListener("pointerleave", () => { tip.on = false; });
  if (pick && file) {
    pick.addEventListener("click", () => { if (img) { img = null; B.store.set("revealImg", null); setLayers(); } else file.click(); });
    file.addEventListener("change", () => {
      const f = file.files && file.files[0]; if (!f) return;
      const url = URL.createObjectURL(f), im = new Image();
      im.onload = () => {
        const k = Math.min(1, 1600 / im.width), [c, g] = mk(Math.round(im.width * k), Math.round(im.height * k));
        g.drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
        img = c.toDataURL("image/jpeg", 0.85); B.store.set("revealImg", img); setLayers(); file.value = "";
      };
      im.src = url;
    });
  }
  addEventListener("resize", () => { size(); kick(); });
  setLayers(); apply();
  // used by screenshots and tests: paints along a list of [x, y] points, without the spring
  B.paintAt = (pts) => { if (!sized()) return; for (let i = 1; i < pts.length; i++) lay(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1], 4); kick(); };
})();
