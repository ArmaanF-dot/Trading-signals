/* Baco home: one widget per section. Each shows the one or two things that matter and opens its tab. */
(() => {
  "use strict";
  const B = window.Baco, { $, esc, fmt, signed, setHTML } = B;
  const W = (el, label, big, lines, tone = "") => setHTML(el, `<small>${esc(label)}<i class="go" aria-hidden="true">›</i></small><b class="${tone}">${big}</b>`
    + `<span class="ls">${[].concat(lines).filter(Boolean).map((l) => `<em>${l}</em>`).join("")}</span>`);
  const first = (sel) => (($(sel) || {}).textContent || "").trim();

  function render() {
    const T = B.world, K = B.book; if (!T || !K) return;
    const S = B.data.signals || {};

    // Markets: mood from the gauge so it never disagrees with the Markets tab
    W($("#h-mkt"), "Markets", esc(first("#mood-word") || "–"), [esc(first("#mood-line"))]);

    // Brief: first paragraph
    const brief = first("#brief p");
    W($("#h-brief"), "Today's brief", brief && !/^Loading/.test(brief) ? esc(brief.split(/(?<=[.!?])\s/)[0]).slice(0, 120) : "Loading…", [esc(first("#brief-src"))]);
    $("#h-brief").classList.add("serif");

    // Needs attention
    const n = +first("#alert-count") || 0, t = first("#alerts .alert .tt"), d = first("#alerts .alert .dd");
    W($("#h-alert"), "Needs attention", n ? `${n} item${n === 1 ? "" : "s"}` : "All quiet", [esc(n ? t : "Nothing stands out"), n ? esc(d) : ""]);

    // Portfolio
    const pf = K.pf(), bs = K.bets();
    W($("#h-pf"), "Portfolio", pf.n ? K.gbp(pf.totalGBP) : "–",
      [pf.n ? (pf.dayPct == null ? "Waiting for prices" : `<span class="${K.tone(pf.day)}">${signed(pf.dayPct, 2)}</span> today`) : "Add holdings to track results", `${bs.open.length} open bet${bs.open.length === 1 ? "" : "s"}`], pf.n ? K.tone(pf.day) : "");

    // Fight night
    const e = T.ufcEvents()[0];
    if (e) {
      const fs = (e.fights || []).slice().sort((a, b) => b.confidence - a.confidence), top = fs[0], strong = fs.filter((f) => f.confidence >= 0.7).length;
      W($("#h-ufc"), "Fight night", esc(e.name.replace(/^UFC\s*/i, "UFC ")), [top ? `Top pick ${esc(top.pick)} ${fmt(top.confidence * 100, 0)}%` : "No picks yet", `${strong} strong pick${strong === 1 ? "" : "s"}` + (T.ufcIsSample() ? " · sample" : "")]);
    } else W($("#h-ufc"), "Fight night", "No card yet", ["Load the model's picks"]);

    // Travel
    const bus = T.busNext().find((x) => x.catchable), tube = T.tubeNext().find((x) => x.catchable);
    const lead = (x) => x.lb.left <= 0 ? "leave now" : `leave in ${T.inMins(x.lb.left)}`;
    W($("#h-travel"), "Getting around", bus ? `Bus ${esc(bus.line)} ${T.hm(new Date(bus.dep))}` : "No bus soon", [bus ? lead(bus) : "", tube ? `Tube ${T.hm(new Date(tube.at))}, ${lead(tube)}` : ""]);

    // Coming up
    const up = T.nextUp().slice(0, 2);
    W($("#h-soon"), "Coming up", up[0] ? esc(up[0].title) : "Nothing soon", up.map((x, i) => i ? `${esc(x.title)}, ${esc(x.when)}` : esc(x.when)));

    // World
    const ev = (B.data.world_events || {}).items || [], hit = ev.filter((x) => (x.tickers || []).length && x.kind !== "sanction" && !String(x.kind).startsWith("news"));
    W($("#h-world"), "World", ev.length ? `${hit.length} near companies` : "No data yet", [hit[0] ? esc(hit[0].title) : (ev[0] ? esc(ev[0].title) : ""), ev.length ? `${ev.length} events this week` : ""]);

    // Signals
    const fresh = (S.watchlist || []).filter((r) => B.ageDays(r.signal_date) <= 7).length;
    W($("#h-sig"), "Signals", `${fresh} fresh`, [`${(S.avoid || []).length} to avoid`, `${(S.combo || []).length} combined`]);

    // Headlines
    const nw = (B.data.news || []);
    W($("#h-news"), "Headlines", nw[0] ? esc(nw[0].title).slice(0, 90) : "No headlines", [nw[1] ? esc(nw[1].title).slice(0, 80) : ""]);
    $("#h-news").classList.add("serif");

    // Crypto
    const cr = ["BTC", "ETH"].map((s) => { const q = B.priceOf(s); return q && B.num(q.price) ? { s, p: q.price, c: B.num(q.prev) && q.prev ? (q.price / q.prev - 1) * 100 : null } : null; }).filter(Boolean);
    W($("#h-crypto"), "Crypto", cr[0] ? `${cr[0].s} ${B.px(cr[0].p)}` : "Connecting", cr.map((x) => `${x.s} <span class="${x.c == null ? "" : x.c >= 0 ? "up" : "down"}">${x.c == null ? "" : signed(x.c, 2)}</span>`));

    // Tools
    W($("#h-tools"), "Tools", "Calculators", ["Notes, backup and bet sizing"]);
  }
  B.onRender.push(render); B.onData.push(render); render();
})();
(() => { const fit = () => document.documentElement.style.setProperty("--hd", (document.querySelector("header.topbar")?.offsetHeight || 150) + "px"); fit(); addEventListener("resize", fit); setTimeout(fit, 400); })();
