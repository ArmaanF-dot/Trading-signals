/* Baco: the World tab. Earthquakes, storms, fires, sanctions and news from the build-time event feeds
   (signals/events.json, written by `python run.py events`). Uses window.Baco from app.js. */
(() => {
  "use strict";
  const B = window.Baco, { $, store, esc, setHTML, setText } = B;
  const E = () => B.data.world_events || { items: [], counts: {} };
  const items = () => E().items || [];
  const rel = (iso) => { const m = Math.round((Date.now() - new Date(iso)) / 60000); return isNaN(m) ? "" : m < 60 ? `${Math.max(1, m)}m ago` : m < 1440 ? `${Math.round(m / 60)}h ago` : `${Math.round(m / 1440)}d ago`; };
  const mine = () => new Set([...B.watch, ...B.extraSyms()].map((s) => String(s).toUpperCase()));
  const KIND = { quake: "Quake", storm: "Storm", fire: "Fire", sanction: "Sanction" };
  const kindLabel = (e) => KIND[e.kind] || ((e.kind || "").startsWith("news") ? "News" : "Event");
  const severe = (e) => (e.kind === "quake" && e.magnitude >= 6.5) || e.magnitude === "Extreme";

  const chips = (e, m) => (e.tickers || []).length ? `<span class="chips">${e.tickers.map((t) => `<span class="chip${m.has(t.toUpperCase()) ? " mine" : ""}">${esc(t)}</span>`).join("")}</span>` : "";
  const mag = (e) => e.kind === "quake" && typeof e.magnitude === "number" ? ` · M${e.magnitude.toFixed(1)}` : e.kind === "fire" && e.magnitude ? ` · ${esc(e.magnitude)}` : "";
  const row = (e, m, why) => `<div class="ev-row${severe(e) ? " sev" : ""}${(e.tickers || []).some((t) => m.has(t.toUpperCase())) ? " mine" : ""}">`
    + `<span class="k">${esc(kindLabel(e))}</span>`
    + `<span class="t"><a href="${esc(e.url || "#")}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a>`
    + `<small>${esc(why && (e.zones || []).length ? e.zones.join(", ") : e.region || "")}${mag(e)}</small>${why ? chips(e, m) : ""}</span>`
    + `<span class="w">${esc(rel(e.ts))}</span></div>`;
  const list = (rows, m, why, empty) => rows.length ? `<div class="ev-rows">${rows.map((e) => row(e, m, why)).join("")}</div>` : `<p class="empty">${empty}</p>`;

  function render() {
    if (!$("#ev-exposed")) return;
    const all = items(), m = mine(), only = $("#ev-mine").checked;
    const exposed = all.filter((e) => (e.tickers || []).length && !String(e.kind).startsWith("news") && e.kind !== "sanction")
      .filter((e) => !only || e.tickers.some((t) => m.has(t.toUpperCase())));
    setText($("#ev-note"), E().generated_at ? `Last 7 days. Feeds refreshed ${rel(E().generated_at)}. Gold chips are names on your lists.` : "");
    setHTML($("#ev-exposed"), list(exposed.slice(0, 15), m, true, only ? "Nothing in the last week touches your names." : "No recent events near the chip fabs, refiners, copper mines or insurers on the map."));
    const nature = all.filter((e) => ["quake", "storm", "fire"].includes(e.kind));
    setHTML($("#ev-nature"), list(nature.slice(0, 12), m, false, "No events in this build."));
    setText($("#ev-nat-n"), nature.length ? `${nature.length} this week` : "");
    const san = all.filter((e) => e.kind === "sanction");
    setHTML($("#ev-sanctions"), list(san.slice(0, 12), m, false, "No new designations in this build."));
    setText($("#ev-san-n"), san.length ? `${san.length} this week` : "");
    const news = all.filter((e) => String(e.kind).startsWith("news")), groups = {};
    news.forEach((e) => (groups[e.kind] ||= []).push(e));
    const T = { "news-sanctions": "Sanctions", "news-supply": "Supply disruption", "news-cyber": "Cyber attacks", "news-trade": "Trade and tariffs" };
    setHTML($("#ev-news"), Object.keys(groups).length ? Object.entries(groups).map(([k, rs]) => `<h3 class="day">${esc(T[k] || k)}</h3>${list(rs.slice(0, 6), m, true, "")}`).join("") : '<p class="empty">No headlines in this build.</p>');
  }
  $("#ev-mine").checked = store.get("evMine", false);
  $("#ev-mine").addEventListener("change", (e) => { store.set("evMine", e.target.checked); render(); });

  B.alertHooks.push(() => {
    const m = mine(), out = [];
    for (const e of items().filter((x) => x.kind !== "sanction" && !String(x.kind).startsWith("news") && (x.tickers || []).some((t) => m.has(t.toUpperCase())) && B.ageDays(String(x.ts).slice(0, 10)) <= 2).slice(0, 2))
      out.push({ tone: "warn", ico: "warn", cat: "World", title: e.title, detail: `Near assets of ${e.tickers.filter((t) => m.has(t.toUpperCase())).join(", ")}. Worth a look, not a signal.` });
    return out;
  });
  B.answerHooks.push((q) => {
    if (!/\b(?:earthquakes?|quakes?|sanctions?|hurricane|storms?|wildfires?|world events?|what.?s happening)\b/.test(q)) return null;
    const all = items(), m = mine(), ex = all.filter((e) => (e.tickers || []).length && e.kind !== "sanction" && !String(e.kind).startsWith("news"));
    if (!all.length) return "I have no world-event data in this build yet.";
    const mineHit = ex.filter((e) => e.tickers.some((t) => m.has(t.toUpperCase())));
    const pick = (mineHit.length ? mineHit : ex).slice(0, 3);
    const san = all.filter((e) => e.kind === "sanction").length;
    return (pick.length ? `${mineHit.length ? "Touching your names" : "Near listed companies"}: ` + pick.map((e) => `${e.title} (${e.tickers.join(", ")})`).join("; ") + ". " : "Nothing recent sits near the companies on my map. ")
      + `${san} new sanctions designation${san === 1 ? "" : "s"} this week. These are things to look at, not signals.`;
  });
  B.onRender.push(() => { if (!$("#v-world").hidden) render(); });
  B.onData.push(render);
  render();
})();
