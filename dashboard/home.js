/* Baco home: a command centre. One large "Right now" panel ranks what matters (urgent items first),
   a markets panel and a portfolio panel sit beside it, and smaller tiles cover the other sections.
   Every panel opens its tab. */
(() => {
  "use strict";
  const B = window.Baco, { $, esc, fmt, signed, setHTML } = B;
  const first = (sel) => (($(sel) || {}).textContent || "").trim();
  const cut = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t);
  const toneOf = (v) => (!B.num(v) || Math.abs(v) < 0.005 ? "" : v > 0 ? "up" : "down");

  const spark = (line, tone) => {
    const v = (line || []).filter((x) => B.num(x)).slice(-40);
    if (v.length < 2) return '<svg class="spark" viewBox="0 0 80 22" aria-hidden="true"></svg>';
    const lo = Math.min(...v), hi = Math.max(...v), r = hi - lo || 1;
    const pts = v.map((x, i) => `${((i / (v.length - 1)) * 80).toFixed(1)},${(20 - ((x - lo) / r) * 18).toFixed(1)}`).join(" ");
    return `<svg class="spark ${tone}" viewBox="0 0 80 22" aria-hidden="true" preserveAspectRatio="none"><polyline points="${pts}"/></svg>`;
  };
  const head = (label, right = "") => `<header><span class="lb">${esc(label)}</span><span class="rt">${right}<i class="go" aria-hidden="true">›</i></span></header>`;
  const small = (el, label, big, lines, tone = "") => setHTML(el, head(label) + `<b class="${tone}">${big}</b><span class="ls">${[].concat(lines).filter(Boolean).map((l) => `<em>${l}</em>`).join("")}</span>`);

  // ---------- Right now: rank everything by how much it matters at this moment ----------
  function priorities(T, K) {
    const items = [], now = Date.now();
    // alerts the app already computed
    [...document.querySelectorAll("#alerts .alert:not(.calm)")].slice(0, 3).forEach((a, i) => {
      const tone = /is-down/.test(a.className) ? "down" : /is-up/.test(a.className) ? "up" : "warn";
      items.push({ score: (tone === "up" ? 66 : 74) - i, cat: a.querySelector(".cat")?.textContent || "Alert", title: a.querySelector(".tt")?.textContent || "", detail: a.querySelector(".dd")?.textContent || "", when: tone === "down" ? "Falling" : tone === "up" ? "Rising" : "Watch", tone, go: "markets" });
    });
    // departures
    const dep = (x, kind) => { if (!x) return; const left = x.lb.left, s = left <= 30 ? 100 : left <= 120 ? 72 : 38;
      items.push({ score: kind === "Bus" ? s : s - 4, cat: "Travel", title: `${kind} ${kind === "Bus" ? x.line + " " : ""}${T.hm(new Date(x.dep ?? x.at))}`, detail: kind === "Bus" ? `There about ${T.hm(new Date(x.dep + x.ride_min * 60000))}` : `Towards ${x.to || "the city"}`, when: left <= 0 ? "Leave now" : `Leave in ${T.inMins(left)}`, tone: left <= 15 ? "down" : left <= 60 ? "warn" : "", go: "travel" }); };
    dep(T.busNext().find((x) => x.catchable), "Bus");
    dep(T.tubeNext().find((x) => x.catchable), "Tube");
    // next calendar item
    const n = T.nextUp()[0];
    if (n) { const h = (n.t - now) / 36e5; items.push({ score: (h < 24 ? 85 : h < 72 ? 60 : 42) + (n.mine ? 10 : 0), cat: "Calendar", title: n.title, detail: n.sub, when: n.when, tone: h < 24 ? "warn" : "", go: "calendar" }); }
    // fight night
    const e = T.ufcEvents()[0];
    if (e) {
      const fs = (e.fights || []).slice().sort((a, b) => b.confidence - a.confidence), top = fs[0], d = e.days_to_go;
      items.push({ score: d != null && d <= 3 ? 88 : d != null && d <= 10 ? 55 : 40, cat: "Fight night", title: `${e.name}${top ? `: ${top.pick} ${fmt(top.confidence * 100, 0)}%` : ""}`, detail: `${fs.filter((f) => f.confidence >= 0.7).length} strong picks${T.ufcIsSample() ? " (sample)" : ""}`, when: d == null ? "" : d === 0 ? "Today" : `${d} days`, tone: d != null && d <= 3 ? "warn" : "", go: "fight" });
    }
    // portfolio
    const pf = K.pf();
    if (pf.n && B.num(pf.dayPct)) items.push({ score: Math.abs(pf.dayPct) >= 1 ? 78 : 30, cat: "Portfolio", title: `Portfolio ${signed(pf.dayPct, 2)} today`, detail: `${K.gbp(pf.totalGBP)} in total`, when: K.gbp(pf.day), tone: toneOf(pf.day), go: "portfolio" });
    // world events touching companies
    const ev = (B.data.world_events || {}).items || [], hit = ev.find((x) => (x.tickers || []).length && x.kind !== "sanction" && !String(x.kind).startsWith("news"));
    if (hit) items.push({ score: 48, cat: "World", title: hit.title, detail: `Near ${hit.tickers.slice(0, 3).join(", ")}`, when: "Look", tone: "", go: "world" });
    return items.sort((a, b) => b.score - a.score).slice(0, 5);
  }
  const tag = (it, i) => `<span class="tg ${it.tone || ""}${i === 0 ? " lead" : ""}">${esc(it.when || "")}</span>`;
  function renderNow(T, K) {
    const its = priorities(T, K), lead = its[0], rest = its.slice(1);
    const note = first("#brief p"), clock = new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" });
    setHTML($("#h-now"), head("Right now", `<i class="dot live"></i><time>${clock}</time>`)
      + (lead ? `<button type="button" class="lead ${lead.tone || ""}" data-go="${lead.go}"><span class="cat">${esc(lead.cat)}</span><b>${esc(cut(lead.title, 90))}</b><span class="det">${esc(cut(lead.detail, 120))}</span>${tag(lead, 0)}</button>` : '<p class="empty">Nothing needs you right now.</p>')
      + `<ol class="queue">${rest.map((it) => `<li><button type="button" data-go="${it.go}" class="${it.tone || ""}"><span class="cat">${esc(it.cat)}</span><span class="tt">${esc(cut(it.title, 70))}<small>${esc(cut(it.detail, 80))}</small></span>${tag(it, 1)}</button></li>`).join("")}</ol>`
      + (note && !/^Loading/.test(note) ? `<p class="note"><span>Market note</span>${esc(cut(note.split(/(?<=[.!?])\s/)[0], 160))}</p>` : ""));
  }

  // ---------- Markets and portfolio ----------
  function renderMarkets() {
    const want = ["SPY", "QQQ", "^FTSE", "BTC", "ETH", "^VIX"], t = B.tiles(), rows = want.map((k) => t.find((x) => x.key === k)).filter(Boolean);
    const word = first("#mood-word") || "–";
    setHTML($("#h-mkt"), head("Markets", `<span class="mood">${esc(word)}</span>`)
      + `<ul class="mrows">${rows.map((r) => { const c = B.num(r.change) ? r.change : null, tn = c == null ? "" : (r.invert ? -c : c) >= 0 ? "up" : "down";
        return `<li><span class="nm">${esc(r.name)}</span>${spark(r.line, tn)}<span class="px">${B.num(r.price) ? (r.crypto ? "$" : "") + B.px(r.price) : "–"}</span><span class="ch ${tn}">${c == null ? "" : signed(c, 2)}</span></li>`; }).join("")}</ul>`);
  }
  function renderPf(K) {
    const pf = K.pf(), bs = K.bets();
    setHTML($("#h-pf"), head("Portfolio") + `<div class="pfrow"><b class="${pf.n ? toneOf(pf.day) : ""}">${pf.n ? K.gbp(pf.totalGBP) : "–"}</b>`
      + `<span>${pf.n ? (B.num(pf.dayPct) ? `<em class="${toneOf(pf.day)}">${signed(pf.dayPct, 2)}</em> today` : "Waiting for prices") : "Add holdings to track results"}<em>${bs.open.length} open bet${bs.open.length === 1 ? "" : "s"}</em></span></div>`);
  }

  function render() {
    const T = B.world, K = B.book; if (!T || !K || !B.tiles) return;
    const S = B.data.signals || {};
    renderNow(T, K); renderMarkets(); renderPf(K);

    const e = T.ufcEvents()[0];
    if (e) { const fs = (e.fights || []).slice().sort((a, b) => b.confidence - a.confidence), top = fs[0];
      small($("#h-ufc"), "Fight night", esc(e.name.replace(/^UFC\s*/i, "UFC ")), [top ? `Top pick ${esc(top.pick)} ${fmt(top.confidence * 100, 0)}%` : "No picks yet", e.days_to_go != null ? `${e.days_to_go} days to go` : ""]); }
    else small($("#h-ufc"), "Fight night", "No card yet", ["Load the model's picks"]);

    const bus = T.busNext().find((x) => x.catchable), tube = T.tubeNext().find((x) => x.catchable);
    const lead = (x) => x.lb.left <= 0 ? "leave now" : `leave in ${T.inMins(x.lb.left)}`;
    small($("#h-travel"), "Getting around", bus ? `Bus ${esc(bus.line)} ${T.hm(new Date(bus.dep))}` : "No bus soon", [bus ? lead(bus) : "", tube ? `Tube ${T.hm(new Date(tube.at))}, ${lead(tube)}` : ""]);

    const up = T.nextUp().slice(0, 2);
    small($("#h-soon"), "Coming up", up[0] ? esc(cut(up[0].title, 28)) : "Nothing soon", up.map((x, i) => i ? `${esc(cut(x.title, 24))}, ${esc(x.when)}` : esc(x.when)));

    const ev = (B.data.world_events || {}).items || [], hit = ev.filter((x) => (x.tickers || []).length && x.kind !== "sanction" && !String(x.kind).startsWith("news"));
    small($("#h-world"), "World", ev.length ? `${hit.length} near companies` : "No data yet", [ev.length ? `${ev.length} events this week` : ""]);

    const fresh = (S.watchlist || []).filter((r) => B.ageDays(r.signal_date) <= 7).length;
    small($("#h-sig"), "Signals", `${fresh} fresh`, [`${(S.avoid || []).length} to avoid`]);
    small($("#h-tools"), "Tools", "Calculators", ["Notes and backup"]);

    const nw = (B.data.news || [])[0], clock = new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" });
    setHTML($("#h-bar"), `<button type="button" data-go="markets"><span class="lb">Headline</span><span class="hl">${nw ? esc(cut(nw.title, 140)) : "No headlines"}</span></button><span class="lb sys"><i class="dot live"></i>Live ${clock}</span>`);
  }
  B.onRender.push(render); B.onData.push(render); render();
  setInterval(render, 30000);
  (() => { const fit = () => document.documentElement.style.setProperty("--hd", (document.querySelector("header.topbar")?.offsetHeight || 150) + "px"); fit(); addEventListener("resize", fit); setTimeout(fit, 400); })();
})();
