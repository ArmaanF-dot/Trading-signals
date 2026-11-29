/* Baco home: the painted backdrop (prototype). Two copies of one picture: an ink sketch that is always there,
   and a full-colour painting that you reveal with a paintbrush by moving the mouse. Strokes dry and fade after a
   few seconds. The picture is an original comic-style skyline drawn here in code, or a picture you choose with
   the Image button (kept in this browser only). The Reveal button turns it all off. */
(() => {
  "use strict";
  const B = window.Baco, $ = B.$;
  const box = $("#h-rv"), host = $("#v-overview"), btn = $("#h-reveal"), pick = $("#h-reveal-img"), file = $("#h-reveal-file");
  if (!box || !host || !btn) return;
  const ink = box.querySelector(".a"), cv = box.querySelector("canvas.b"), ctx = cv.getContext("2d");
  const mask = document.createElement("canvas"), mctx = mask.getContext("2d");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const W = 1600, H = 900;

  // ---------- the scene: a comic-book city at sunset with a rising chart ----------
  function scene(sketch) {
    let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const P = sketch
      ? { s1: "#0b0a09", s2: "#0e0c0b", s3: "#12100e", sun: "#0f0d0c", ol: "rgba(244,239,232,.20)", rays: "rgba(244,239,232,.035)", b: ["#0f0d0c", "#110f0d", "#0d0b0a"], win: "rgba(244,239,232,.07)", chart: "rgba(244,239,232,.22)", dots: "rgba(244,239,232,.035)", cloud: "#100e0d", ground: "#090807" }
      : { s1: "#2a0f5c", s2: "#d6246e", s3: "#ffa630", sun: "#ffd23f", ol: "#170a1c", rays: "rgba(255,255,255,.18)", b: ["#00b3a4", "#ff3864", "#7b2ff7", "#1f7aff", "#ff7b00", "#2ec4b6"], win: "#ffe66d", chart: "#ffffff", dots: "rgba(255,255,255,.22)", cloud: "#fff3e6", ground: "#1b0b26" };
    const sx = 1150, sy = 360;
    let rays = ""; for (let i = 0; i < 56; i++) { const t = (i / 56) * Math.PI * 2, t2 = t + 0.035; rays += `<path d="M${sx} ${sy}L${sx + Math.cos(t) * 1900} ${sy + Math.sin(t) * 1900}L${sx + Math.cos(t2) * 1900} ${sy + Math.sin(t2) * 1900}Z"/>`; }
    const cloud = (x, y, k) => `<g transform="translate(${x} ${y}) scale(${k})"><path d="M0 40c0-30 40-44 62-24 10-30 70-34 84 0 34-10 60 18 44 44H6C-6 60 0 46 0 40Z" fill="${P.cloud}" stroke="${P.ol}" stroke-width="${6 / k}" stroke-linejoin="round"/></g>`;
    let city = "", x = -20;
    while (x < W + 40) {
      const w = 70 + rnd() * 90, h = 170 + rnd() * 330, y = H - 90 - h, fill = P.b[Math.floor(rnd() * P.b.length)];
      city += `<rect x="${x.toFixed(0)}" y="${y.toFixed(0)}" width="${w.toFixed(0)}" height="${(h + 90).toFixed(0)}" fill="${fill}" stroke="${P.ol}" stroke-width="6"/>`;
      if (rnd() > .5) city += `<path d="M${(x + w / 2).toFixed(0)} ${y.toFixed(0)}v-${(30 + rnd() * 50).toFixed(0)}" stroke="${P.ol}" stroke-width="6"/>`;
      for (let wy = y + 18; wy < H - 110; wy += 28) for (let wx = x + 12; wx < x + w - 18; wx += 22) if (rnd() > .35) city += `<rect x="${wx.toFixed(0)}" y="${wy.toFixed(0)}" width="10" height="14" fill="${P.win}"/>`;
      x += w + 6;
    }
    const pts = []; let cy = 720; for (let px = 60; px <= 1520; px += 80) { cy = Math.max(170, cy - 25 - rnd() * 40 + (rnd() > .7 ? 70 : 0)); pts.push(`${px},${cy.toFixed(0)}`); }
    const last = pts[pts.length - 1].split(",").map(Number);
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice">`
      + `<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${P.s1}"/><stop offset=".55" stop-color="${P.s2}"/><stop offset="1" stop-color="${P.s3}"/></linearGradient>`
      + `<pattern id="d" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="7" cy="7" r="2.4" fill="${P.dots}"/></pattern></defs>`
      + `<rect width="${W}" height="${H}" fill="url(#g)"/><g fill="${P.rays}">${rays}</g>`
      + `<circle cx="${sx}" cy="${sy}" r="170" fill="${P.sun}" stroke="${P.ol}" stroke-width="8"/><circle cx="${sx}" cy="${sy}" r="170" fill="url(#d)"/>`
      + cloud(180, 150, 1.6) + cloud(620, 90, 1.1) + cloud(1350, 560, 1.3)
      + `<rect y="380" width="${W}" height="520" fill="url(#d)"/>`
      + `<polyline points="${pts.join(" ")}" fill="none" stroke="${P.ol}" stroke-width="22" stroke-linejoin="round" stroke-linecap="round"/>`
      + `<polyline points="${pts.join(" ")}" fill="none" stroke="${P.chart}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/>`
      + `<path d="M${last[0] + 46} ${last[1] - 30}l-70 -4 26 58Z" fill="${P.chart}" stroke="${P.ol}" stroke-width="6" stroke-linejoin="round"/>`
      + city + `<rect y="${H - 92}" width="${W}" height="92" fill="${P.ground}" stroke="${P.ol}" stroke-width="6"/></svg>`;
  }
  const svgURI = (svg) => "data:image/svg+xml," + encodeURIComponent(svg);

  // ---------- layers ----------
  let img = B.store.get("revealImg", null), colour = new Image(), ready = false;
  function setLayers() {
    box.classList.toggle("img", !!img);
    ink.style.backgroundImage = `url("${img || svgURI(scene(true))}")`;
    ready = false; colour = new Image(); colour.onload = () => { ready = true; frame(); }; colour.src = img || svgURI(scene(false));
    if (pick) { pick.textContent = img ? "Remove image" : "Image"; pick.title = img ? "Go back to the painted city" : "Choose your own picture for the backdrop. It stays on this device."; }
  }
  // cover-fit, the same as background-size: cover; background-position: center
  function cover(iw, ih, w, h) { const k = Math.max(w / iw, h / ih); return [(w - iw * k) / 2, (h - ih * k) / 2, iw * k, ih * k]; }
  let dpr = 1;
  function size() {
    dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = box.clientWidth, h = box.clientHeight;
    for (const c of [cv, mask]) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    cv.style.width = w + "px"; cv.style.height = h + "px";
    mctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  // ---------- the brush ----------
  let last = null, raf = 0, wet = 0;
  function stroke(x0, y0, x1, y1) {
    const dx = x1 - x0, dy = y1 - y0, len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
    const width = 90 + Math.min(60, len * 0.6);
    mctx.globalCompositeOperation = "source-over"; mctx.lineCap = "round";
    for (let i = 0; i < 14; i++) {
      const o = (Math.random() - 0.5) * width, j = () => (Math.random() - 0.5) * 6;
      mctx.strokeStyle = `rgba(0,0,0,${0.35 + Math.random() * 0.55})`;
      mctx.lineWidth = 6 + Math.random() * 16;
      mctx.beginPath(); mctx.moveTo(x0 + nx * o + j(), y0 + ny * o + j()); mctx.lineTo(x1 + nx * o + j(), y1 + ny * o + j()); mctx.stroke();
    }
    if (Math.random() > .7) { mctx.fillStyle = "rgba(0,0,0,.8)"; mctx.beginPath(); mctx.arc(x1 + nx * (Math.random() - .5) * width, y1 + ny * (Math.random() - .5) * width, 4 + Math.random() * 8, 0, 7); mctx.fill(); }
    wet = performance.now();
  }
  function frame() {
    raf = 0;
    if (!ready) return;
    if (!mask.width || !mask.height || mask.width !== Math.round(box.clientWidth * dpr)) { size(); if (!mask.width || !mask.height) return; }
    const w = cv.width, h = cv.height;
    if (!reduce) { mctx.save(); mctx.setTransform(1, 0, 0, 1, 0, 0); mctx.globalCompositeOperation = "destination-out"; mctx.fillStyle = "rgba(0,0,0,.016)"; mctx.fillRect(0, 0, w, h); mctx.restore(); }
    ctx.globalCompositeOperation = "copy"; ctx.drawImage(mask, 0, 0);
    ctx.globalCompositeOperation = "source-in"; const [x, y, cw, ch] = cover(colour.naturalWidth || W, colour.naturalHeight || H, w, h); ctx.drawImage(colour, x, y, cw, ch);
    ctx.globalCompositeOperation = "source-over";
    if (performance.now() - wet < 6000) raf = requestAnimationFrame(frame);
  }
  const kick = () => { if (!raf) raf = requestAnimationFrame(frame); };

  // ---------- controls ----------
  let on = B.store.get("reveal", true);
  const apply = () => { host.classList.toggle("rv-on", on); btn.setAttribute("aria-pressed", String(on)); btn.textContent = on ? "Paint: on" : "Paint: off"; };
  btn.addEventListener("click", () => { on = !on; B.store.set("reveal", on); apply(); });
  host.addEventListener("pointermove", (e) => {
    if (!on || e.pointerType === "touch") return;
    if (!mask.width || !mask.height) { size(); if (!mask.width || !mask.height) return; }
    const r = box.getBoundingClientRect(), p = [e.clientX - r.left, e.clientY - r.top];
    if (last && Math.hypot(p[0] - last[0], p[1] - last[1]) < 200) stroke(last[0], last[1], p[0], p[1]); else stroke(p[0] - 1, p[1], p[0], p[1]);
    last = p; kick();
  });
  host.addEventListener("pointerleave", () => { last = null; });
  if (pick && file) {
    pick.addEventListener("click", () => { if (img) { img = null; B.store.set("revealImg", null); setLayers(); } else file.click(); });
    file.addEventListener("change", () => {
      const f = file.files && file.files[0]; if (!f) return;
      const url = URL.createObjectURL(f), im = new Image();
      im.onload = () => {
        const k = Math.min(1, 1600 / im.width), c = document.createElement("canvas"); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k);
        c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
        img = c.toDataURL("image/jpeg", 0.85); B.store.set("revealImg", img); setLayers(); file.value = "";
      };
      im.src = url;
    });
  }
  addEventListener("resize", () => { size(); kick(); });
  size(); setLayers(); apply();
  B.paintAt = (pts) => { for (let i = 1; i < pts.length; i++) stroke(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]); kick(); }; // used by screenshots and tests
})();
