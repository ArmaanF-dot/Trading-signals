/* Baco home: a command centre with three levels. Level 1, "Right now": one hero figure for the most
   urgent thing, then a short ranked queue. Level 2: markets, then four stat tiles. Level 3: a quiet
   strip of links. Each panel opens its tab. Type scale is 56 / 20 / 14 / 12 and spacing is a 8px grid. */
(() => {
  "use strict";
  const B = window.Baco, { $, esc, fmt, signed, setHTML } = B;
  const first = (sel) => (($(sel) || {}).textContent || "").trim();
  const cut = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t);
  const toneOf = (v) => (!B.num(v) || Math.abs(v) < 0.005 ? "" : v > 0 ? "up" : "down");
  const clock = () => new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" });

  const spark = (line, tone) => {
    const v = (line || []).filter((x) => B.num(x)).slice(-40);
    if (v.length < 2) return '<svg class="spark" viewBox="0 0 64 20" aria-hidden="true"></svg>';
    const lo = Math.min(...v), hi = Math.max(...v), r = hi - lo || 1;
    return `<svg class="spark ${tone}" viewBox="0 0 64 20" aria-hidden="true" preserveAspectRatio="none"><polyline points="${v.map((x, i) => `${((i / (v.length - 1)) * 64).toFixed(1)},${(18 - ((x - lo) / r) * 16).toFixed(1)}`).join(" ")}"/></svg>`;
  };
  const head = (label, right = "") => `<header><span class="lb">${esc(label)}</span><span class="rt">${right}</span></header>`;
  const stat = (el, label, value, caption, tone = "") => setHTML(el, head(label, '<i class="go" aria-hidden="true">›</i>') + `<b class="v ${tone}">${value}</b><span class="cap">${caption}</span>`);

  // Show as many rows as fit: hide the last ones until the panel stops overflowing.
  function trim(root, sel) {
    if (!root || !root.clientHeight) return;
    const items = [...root.querySelectorAll(sel)]; items.forEach((i) => (i.style.display = ""));
    for (let i = items.length - 1; i >= 1 && root.scrollHeight > root.clientHeight + 1; i--) items[i].style.display = "none";
    // a heading with nothing left under it goes too
    for (const h of root.querySelectorAll("h3")) { h.style.display = ""; const ul = h.nextElementSibling; if (ul && ![...ul.children].some((li) => li.style.display !== "none")) h.style.display = "none"; }
  }

  // ---------- Right now ----------
  function priorities(T, K) {
    const items = [], now = Date.now(), nAlerts = +first("#alert-count") || 0;
    [...document.querySelectorAll("#alerts .alert:not(.calm)")].slice(0, 2).forEach((a, i) => {
      const tone = /is-down/.test(a.className) ? "down" : /is-up/.test(a.className) ? "up" : "warn";
      items.push({ score: (tone === "up" ? 66 : 74) - i, cat: a.querySelector(".cat")?.textContent || "Alert", title: a.querySelector(".tt")?.textContent || "", detail: a.querySelector(".dd")?.textContent || "", when: tone === "down" ? "Falling" : tone === "up" ? "Rising" : "Watch", tone, go: "markets", fig: String(nAlerts), unit: nAlerts === 1 ? "thing needs a look" : "things need a look" });
    });
    const dep = (x, kind) => { if (!x) return; const left = x.lb.left, s = left <= 30 ? 100 : left <= 120 ? 72 : 38, at = T.hm(new Date(x.dep ?? x.at));
      items.push({ score: kind === "Bus" ? s : s - 4, cat: "Travel", title: `${kind} ${kind === "Bus" ? x.line + " " : ""}at ${at}`, detail: kind === "Bus" ? `Arrives about ${T.hm(new Date(x.dep + x.ride_min * 60000))}` : `Towards ${x.to || "the city"}`, when: left <= 0 ? "Leave now" : `Leave ${T.hm(x.lb.at)}`, tone: left <= 15 ? "down" : "", urgent: left <= 15, go: "travel", fig: left <= 0 ? "Now" : T.inMins(left), unit: left <= 0 ? "leave for the " + kind.toLowerCase() : `until you leave for the ${kind.toLowerCase()}` }); };
    dep(T.busNext().find((x) => x.catchable), "Bus");
    dep(T.tubeNext().find((x) => x.catchable), "Tube");
    const n = T.nextUp().find((x) => x.ico !== "fight");
    if (n) { const h = (n.t - now) / 36e5; items.push({ score: (h < 24 ? 85 : h < 72 ? 60 : 42) + (n.mine ? 10 : 0), cat: "Calendar", title: n.title, detail: n.sub, when: n.when, tone: "", go: "calendar", fig: n.when.replace(/ \d\d:\d\d$/, ""), unit: n.title }); }
    const e = T.ufcEvents()[0];
    if (e) { const fs = (e.fights || []).slice().sort((a, b) => b.confidence - a.confidence), top = fs[0], d = e.days_to_go;
      items.push({ score: d != null && d <= 3 ? 88 : d != null && d <= 10 ? 55 : 40, cat: "Fight night", title: e.name, detail: top ? `Top pick ${top.pick}, ${fmt(top.confidence * 100, 0)}%` : "No picks yet", when: d == null ? "" : d === 0 ? "Today" : `${d} days`, tone: "", go: "fight", fig: d == null ? "–" : d === 0 ? "Today" : String(d), unit: d == null ? e.name : `${d === 1 ? "day" : "days"} to ${e.name}` }); }
    const pf = K.pf();
    if (pf.n && B.num(pf.dayPct)) items.push({ score: Math.abs(pf.dayPct) >= 1 ? 78 : 30, cat: "Portfolio", title: `Portfolio ${signed(pf.dayPct, 2)} today`, detail: `${K.gbp(pf.totalGBP)} in total`, when: signed(pf.dayPct, 2), tone: toneOf(pf.day), go: "portfolio", fig: signed(pf.dayPct, 2), unit: "portfolio today" });
    return items.sort((a, b) => b.score - a.score).slice(0, 6);
  }
  function renderNow(T, K) {
    const its = priorities(T, K), lead = its[0], rest = its.slice(1), note = first("#brief p");
    setHTML($("#h-now"), head("Right now", `<i class="dot live"></i><time>${clock()}</time>`)
      + (lead ? `<button type="button" class="lead${lead.urgent ? " urgent" : ""}" data-go="${lead.go}"><span class="fig${lead.fig.length > 6 ? " long" : ""}">${esc(lead.fig)}</span><span class="txt"><span class="cap">${esc(lead.unit)}</span><b>${esc(cut(lead.title, 70))}</b><span>${esc(cut(lead.detail, 110))}</span></span></button>` : '<p class="empty">Nothing needs you right now.</p>')
      + `<ol class="queue">${rest.slice(0, 5).map((it) => `<li><button type="button" data-go="${it.go}"><span class="cat">${esc(it.cat)}</span><span class="tt"><b>${esc(cut(it.title, 60))}</b><small>${esc(cut(it.detail, 80))}</small></span><span class="when ${it.tone || ""}">${esc(it.when || "")}</span></button></li>`).join("")}</ol>`
      + (note && !/^Loading/.test(note) ? `<p class="note"><span>Market note</span>${esc(cut(note.split(/(?<=[.!?])\s/)[0], 170))}</p>` : ""));
  }

  // ---------- Level 2 ----------
  function renderMarkets() {
    const want = ["SPY", "QQQ", "^FTSE", "^FTMC", "IWM", "BTC", "ETH", "GC=F", "GBPUSD=X", "^VIX"], t = B.tiles(), rows = want.map((k) => t.find((x) => x.key === k)).filter(Boolean);
    setHTML($("#h-mkt"), head("Markets", `<span class="mood">${esc(first("#mood-word") || "–")}</span><i class="go" aria-hidden="true">›</i>`)
      + `<ul class="mrows">${rows.map((r) => { const c = B.num(r.change) ? r.change : null, tn = c == null ? "" : (r.invert ? -c : c) >= 0 ? "up" : "down";
        return `<li><span class="nm">${esc(r.name)}</span>${spark(r.line, tn)}<span class="px">${B.num(r.price) ? (r.crypto ? "$" : "") + B.px(r.price) : "–"}</span><span class="ch ${tn}">${c == null ? "" : signed(c, 2)}</span></li>`; }).join("")}</ul>`);
  }
  function renderAgenda(T) {
    const S = B.data.signals || {}, sig = (S.watchlist || []).slice(0, 4);
    const dep = [...T.busNext().filter((x) => x.catchable).slice(0, 3).map((x) => ({ t: x.dep, k: `Bus ${x.line}`, lb: x.lb })), ...T.tubeNext().filter((x) => x.catchable).slice(0, 2).map((x) => ({ t: x.at, k: "Tube", lb: x.lb }))].sort((a, b) => a.t - b.t).slice(0, 4);
    const up = T.nextUp().slice(0, 9);
    const row = (a, b, c) => `<li><span class="t">${esc(a)}</span><span class="n">${esc(b)}</span><span class="r">${esc(c)}</span></li>`;
    setHTML($("#h-agenda"), head("Agenda", '<i class="go" aria-hidden="true">›</i>')
      + `<h3>Departures</h3><ul>${dep.length ? dep.map((d) => row(T.hm(new Date(d.t)), d.k, d.lb.left <= 0 ? "leave now" : `leave in ${T.inMins(d.lb.left)}`)).join("") : '<li class="empty"><span class="n">None soon</span></li>'}</ul>`
      + `<h3>Coming up</h3><ul>${up.length ? up.map((n) => row(cut(n.when, 14), cut(n.title, 30), "")).join("") : '<li class="empty"><span class="n">Nothing on the calendar</span></li>'}</ul>`
      + (sig.length ? `<h3>Insiders buying</h3><ul>${sig.map((r) => row(r.ticker, cut(r.issuer || "", 26), `${fmt(r.n_insiders, 0)} buyers`)).join("")}</ul>` : ""));
  }
  function renderTiles(T, K) {
    const pf = K.pf(), bs = K.bets();
    stat($("#h-pf"), "Portfolio", pf.n ? K.gbp(pf.totalGBP) : "–", pf.n ? (B.num(pf.dayPct) ? `<span class="${toneOf(pf.day)}">${signed(pf.dayPct, 2)}</span> today · ${bs.open.length} open bets` : "Waiting for prices") : "Add holdings to track results");
    const e = T.ufcEvents()[0];
    if (e) { const top = (e.fights || []).slice().sort((a, b) => b.confidence - a.confidence)[0];
      stat($("#h-ufc"), "Fight night", e.days_to_go != null ? `${e.days_to_go} days` : esc(e.name), `${esc(e.name)}${top ? ` · ${esc(top.pick)} ${fmt(top.confidence * 100, 0)}%` : ""}` + (top ? `<i class="bar"><u style="width:${(top.confidence * 100).toFixed(0)}%"></u></i>` : "")); }
    else stat($("#h-ufc"), "Fight night", "No card", "Load the model's picks");
    const bus = T.busNext().find((x) => x.catchable), tube = T.tubeNext().find((x) => x.catchable);
    stat($("#h-travel"), "Next bus", bus ? T.hm(new Date(bus.dep)) : "–", bus ? `${esc(bus.line)} · leave ${bus.lb.left <= 0 ? "now" : T.hm(bus.lb.at)}` : "No bus soon");
    stat($("#h-tube"), "Next tube", tube ? T.hm(new Date(tube.at)) : "–", tube ? `Northwood · leave ${tube.lb.left <= 0 ? "now" : T.hm(tube.lb.at)}` : "No train soon");
    const n = T.nextUp().find((x) => x.ico !== "fight");
    stat($("#h-soon"), "Coming up", n ? esc(cut(n.when.replace(/ \d\d:\d\d$/, ""), 14)) : "–", n ? esc(cut(n.title, 36)) : "Nothing soon");
    const ev = (B.data.world_events || {}).items || [], hit = ev.filter((x) => (x.tickers || []).length && x.kind !== "sanction" && !String(x.kind).startsWith("news"));
    stat($("#h-wld"), "World", String(hit.length), ev.length ? `events near companies, ${ev.length} this week` : "No data yet");
  }
  function renderStrip() {
    const S = B.data.signals || {}, fresh = (S.watchlist || []).filter((r) => B.ageDays(r.signal_date) <= 7), nw = (B.data.news || []).slice(0, 2);
    const ev = (B.data.world_events || {}).items || [], top = ev.find((x) => (x.tickers || []).length && x.kind !== "sanction" && !String(x.kind).startsWith("news")) || ev[0];
    const blk = (el, l, a, b) => setHTML(el, `<span class="lb">${esc(l)}</span><span class="l1">${a}</span><span class="l2">${b}</span>`);
    blk($("#h-world"), "World", top ? esc(cut(top.title, 60)) : "No data", `${ev.length} events this week`);
    blk($("#h-sig"), "Signals", `${fresh.length} fresh, ${(S.avoid || []).length} to avoid`, fresh.length ? esc(fresh.slice(0, 4).map((r) => r.ticker).filter(Boolean).join(", ")) : "Nothing new this week");
    blk($("#h-news"), "Headlines", nw[0] ? esc(cut(nw[0].title, 80)) : "None", nw[1] ? esc(cut(nw[1].title, 80)) : "");
    blk($("#h-tools"), "Tools", "Calculators and notes", "Backup, bet sizing and a notebook");
  }
  function renderSay(T) {
    const bits = [], word = first("#mood-word");
    if (word && word !== "Waiting") bits.push(`Markets: ${word.toLowerCase()}`);
    const tube = T.tubeNext().find((x) => x.catchable), bus = T.busNext().find((x) => x.catchable), x = tube && bus ? (tube.lb.left < bus.lb.left ? tube : bus) : tube || bus;
    if (x) bits.push(`${tube === x ? "tube" : "bus"} ${x.lb.left <= 0 ? "now" : "in " + T.inMins(x.lb.left)}`);
    const e = T.ufcEvents()[0]; if (e && e.days_to_go != null) bits.push(`${e.name} in ${e.days_to_go} days`);
    $("#h-say").textContent = bits.join("  ·  ");
  }

  function render() {
    const T = B.world, K = B.book; if (!T || !K || !B.tiles) return;
    renderNow(T, K); renderMarkets(); renderAgenda(T); renderTiles(T, K); renderStrip(); renderSay(T);
    trim($("#h-now"), ".queue li, .note"); trim($("#h-agenda"), "li"); trim($("#h-mkt"), ".mrows li");
  }
  // ---------- Dual-layer reveal (prototype): the same map drawn twice; the mouse lights up the coloured copy ----------
  (() => {
    const box = $("#h-rv"), host = $("#v-overview"), btn = $("#h-reveal"); if (!box || !host || !btn) return;
    const W = 1600, H = 900, wave = (k, x) => 80 + k * 34 + 22 * Math.sin(x / 190 + k * .7) + 14 * Math.sin(x / 83 - k * 1.3) + 9 * Math.cos(x / 41 + k);
    const lines = (col, op) => { let d = ""; for (let k = 0; k < 28; k++) { let p = `M0 ${wave(k, 0).toFixed(1)}`; for (let x = 20; x <= W; x += 20) p += ` L${x} ${wave(k, x).toFixed(1)}`; d += `<path d="${p}" stroke="${col}" stroke-opacity="${op * (0.45 + 0.55 * ((k % 5) === 0))}" fill="none"/>`; }
      let rings = ""; for (let r = 60; r <= 420; r += 60) rings += `<circle cx="1180" cy="330" r="${r}" stroke="${col}" stroke-opacity="${op * .8}" fill="none"/>`;
      let ticks = ""; for (let x = 40; x < W; x += 80) for (let y = 40; y < H; y += 80) ticks += `<path d="M${x - 3} ${y}h6M${x} ${y - 3}v6" stroke="${col}" stroke-opacity="${op}"/>`;
      return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice"><g stroke-width="1.2">${d}${rings}${ticks}</g></svg>`; };
    const uri = (svg) => `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
    const cs = getComputedStyle(document.documentElement), col = (v, d) => (cs.getPropertyValue(v).trim() || d);
    let img = B.store.get("revealImg", null);
    const paint = () => {
      box.classList.toggle("img", !!img);
      if (img) { box.style.setProperty("--ia", `url("${img}")`); box.style.setProperty("--ib", `url("${img}")`); }
      else { box.style.setProperty("--ia", uri(lines(col("--text", "#f4efe8"), .07))); box.style.setProperty("--ib", uri(lines(col("--accent", "#e3b341"), .9))); }
      const ib = $("#h-reveal-img"); if (ib) { ib.textContent = img ? "Remove image" : "Image"; ib.title = img ? "Remove your picture and go back to the map" : "Choose a picture for the reveal layer. It stays on this device."; }
    };
    paint(); new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const file = $("#h-reveal-file"), pick = $("#h-reveal-img");
    pick.addEventListener("click", () => { if (img) { img = null; B.store.set("revealImg", null); paint(); } else file.click(); });
    file.addEventListener("change", () => {
      const f = file.files && file.files[0]; if (!f) return;
      const url = URL.createObjectURL(f), im = new Image();
      im.onload = () => {
        const k = Math.min(1, 1600 / im.width), c = document.createElement("canvas"); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k);
        c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
        img = c.toDataURL("image/jpeg", 0.82);
        try { B.store.set("revealImg", img); } catch { /* too big to remember: it still works until reload */ }
        paint(); file.value = "";
      };
      im.src = url;
    });
    let on = B.store.get("reveal", true), raf = 0, mx = -999, my = -999;
    const apply = () => { host.classList.toggle("rv-on", on); btn.setAttribute("aria-pressed", String(on)); btn.textContent = on ? "Reveal: on" : "Reveal: off"; };
    btn.addEventListener("click", () => { on = !on; B.store.set("reveal", on); apply(); });
    host.addEventListener("pointermove", (e) => { if (!on || e.pointerType === "touch") return; const r = host.getBoundingClientRect(); mx = e.clientX - r.left; my = e.clientY - r.top; if (!raf) raf = requestAnimationFrame(() => { raf = 0; box.style.setProperty("--mx", mx + "px"); box.style.setProperty("--my", my + "px"); box.classList.add("lit"); }); });
    host.addEventListener("pointerleave", () => box.classList.remove("lit"));
    apply();
  })();
  B.onRender.push(render); B.onData.push(render); render();
  setInterval(render, 30000);
  (() => { const fit = () => document.documentElement.style.setProperty("--hd", (document.querySelector("header.topbar")?.offsetHeight || 150) + "px"); fit(); addEventListener("resize", () => { fit(); render(); }); setTimeout(fit, 400); })();
})();
