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
    return items.sort((a, b) => b.score - a.score).slice(0, 4);
  }
  function renderNow(T, K) {
    const its = priorities(T, K), lead = its[0], rest = its.slice(1);
    setHTML($("#h-now"), head("Right now", `<i class="dot live"></i><time>${clock()}</time>`)
      + (lead ? `<button type="button" class="lead${lead.urgent ? " urgent" : ""}" data-go="${lead.go}"><span class="fig${lead.fig.length > 6 ? " long" : ""}">${esc(lead.fig)}</span><span class="txt"><span class="cap">${esc(lead.unit)}</span><b>${esc(cut(lead.title, 70))}</b><span>${esc(cut(lead.detail, 110))}</span></span></button>` : '<p class="empty">Nothing needs you right now.</p>')
      + `<ol class="queue">${rest.map((it) => `<li><button type="button" data-go="${it.go}"><span class="cat">${esc(it.cat)}</span><span class="tt"><b>${esc(cut(it.title, 60))}</b><small>${esc(cut(it.detail, 80))}</small></span><span class="when ${it.tone || ""}">${esc(it.when || "")}</span></button></li>`).join("")}</ol>`);
  }

  // ---------- Level 2 ----------
  function renderMarkets() {
    const want = ["SPY", "QQQ", "^FTSE", "IWM", "BTC", "ETH", "GC=F", "^VIX"], t = B.tiles(), rows = want.map((k) => t.find((x) => x.key === k)).filter(Boolean);
    setHTML($("#h-mkt"), head("Markets", `<span class="mood">${esc(first("#mood-word") || "–")}</span><i class="go" aria-hidden="true">›</i>`)
      + `<ul class="mrows">${rows.map((r) => { const c = B.num(r.change) ? r.change : null, tn = c == null ? "" : (r.invert ? -c : c) >= 0 ? "up" : "down";
        return `<li><span class="nm">${esc(r.name)}</span>${spark(r.line, tn)}<span class="px">${B.num(r.price) ? (r.crypto ? "$" : "") + B.px(r.price) : "–"}</span><span class="ch ${tn}">${c == null ? "" : signed(c, 2)}</span></li>`; }).join("")}</ul>`);
  }
  function renderTiles(T, K) {
    const pf = K.pf(), bs = K.bets();
    stat($("#h-pf"), "Portfolio", pf.n ? K.gbp(pf.totalGBP) : "–", pf.n ? (B.num(pf.dayPct) ? `<span class="${toneOf(pf.day)}">${signed(pf.dayPct, 2)}</span> today · ${bs.open.length} open bets` : "Waiting for prices") : "Add holdings to track results");
    const e = T.ufcEvents()[0];
    if (e) { const top = (e.fights || []).slice().sort((a, b) => b.confidence - a.confidence)[0];
      stat($("#h-ufc"), "Fight night", e.days_to_go != null ? `${e.days_to_go} days` : esc(e.name), `${esc(e.name)}${top ? ` · ${esc(top.pick)} ${fmt(top.confidence * 100, 0)}%` : ""}`); }
    else stat($("#h-ufc"), "Fight night", "No card", "Load the model's picks");
    const bus = T.busNext().find((x) => x.catchable);
    stat($("#h-travel"), "Next bus", bus ? T.hm(new Date(bus.dep)) : "–", bus ? `${esc(bus.line)} · leave ${bus.lb.left <= 0 ? "now" : T.hm(bus.lb.at)}` : "No bus soon");
    const n = T.nextUp().find((x) => x.ico !== "fight");
    stat($("#h-soon"), "Coming up", n ? esc(cut(n.when.replace(/ \d\d:\d\d$/, ""), 14)) : "–", n ? esc(cut(n.title, 36)) : "Nothing soon");
  }
  function renderStrip() {
    const S = B.data.signals || {}, fresh = (S.watchlist || []).filter((r) => B.ageDays(r.signal_date) <= 7).length;
    const ev = (B.data.world_events || {}).items || [], hit = ev.filter((x) => (x.tickers || []).length && x.kind !== "sanction" && !String(x.kind).startsWith("news")).length;
    const nw = (B.data.news || [])[0];
    const link = (el, l, v) => setHTML(el, `<span class="lb">${esc(l)}</span><span class="vv">${v}</span>`);
    link($("#h-world"), "World", ev.length ? `${hit} near companies, ${ev.length} events` : "No data");
    link($("#h-sig"), "Signals", `${fresh} fresh, ${(S.avoid || []).length} to avoid`);
    link($("#h-news"), "Headline", nw ? esc(cut(nw.title, 70)) : "None");
    link($("#h-tools"), "Tools", "Calculators and notes");
  }
  function render() {
    const T = B.world, K = B.book; if (!T || !K || !B.tiles) return;
    renderNow(T, K); renderMarkets(); renderTiles(T, K); renderStrip();
  }
  B.onRender.push(render); B.onData.push(render); render();
  setInterval(render, 30000);
  (() => { const fit = () => document.documentElement.style.setProperty("--hd", (document.querySelector("header.topbar")?.offsetHeight || 150) + "px"); fit(); addEventListener("resize", fit); setTimeout(fit, 400); })();
})();
