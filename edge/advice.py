"""Advice for Baco's Live trading tab: every current signal, linked per stock, scored with weights
that follow what the studies found.

None of the signals showed an edge after costs on its own (see reports/), so the weights are small
and the confidence is capped. The honest core of the advice is the allocation: most money in a cheap
global index fund, single-stock ideas kept small and paper traded first. The stock ideas are a
research queue ranked by how much independent evidence lines up, not buy calls.

Build time gathers the evidence that needs history (a year of daily prices per stock, the job and
shop collectors, filings, shorts, jets, events, earnings dates). The browser adds the two live
columns (analyst ratings with your Finnhub key, and today's live move) and re-scores as prices tick.
"""
from __future__ import annotations

import csv
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

import config

HISTORY_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1y&interval=1d"

# id, column name, weight, what the research says. Weight 0 = shown, not scored.
SOURCES = [
    {"id": "insider", "name": "Insider buying", "weight": 0.5, "kind": "filings",
     "note": "Two or more bosses bought within 10 days. Small positive tilt before costs; no edge after costs in the Form 4 studies."},
    {"id": "shorts", "name": "Shorts rising", "weight": 0.7, "kind": "filings",
     "note": "Aggregate UK net short up 0.5pp or more. These lagged by about 1.4% over 60 days: a weak reason to avoid."},
    {"id": "crowded", "name": "Heavily shorted", "weight": 0.3, "kind": "filings",
     "note": "Net short above 5% of shares. Crowded: big moves either way, and short sellers are usually informed."},
    {"id": "directors", "name": "UK director buys", "weight": 0.3, "kind": "filings",
     "note": "Directors buying while shorts are high (the combo list). Context, not backtested as a trade."},
    {"id": "trend", "name": "Price trend", "weight": 0.3, "kind": "markets",
     "note": "Three-month return and the 200-day average. Momentum alone showed no edge, so this mostly says which way the tide runs."},
    {"id": "analysts", "name": "Analysts", "weight": 0.2, "kind": "markets",
     "note": "Finnhub buy/hold/sell counts (needs your free key). Consensus is usually priced in."},
    {"id": "hiring", "name": "Hiring", "weight": 0.2, "kind": "alt",
     "note": "Change in open job postings from the daily collector. No edge in two passes; context only."},
    {"id": "discounting", "name": "Discounting", "weight": 0.2, "kind": "alt",
     "note": "Share of a shop's products on sale. Rising discounts can mean weak demand. Collector is new; not yet tested."},
    {"id": "jets", "name": "Jet trips", "weight": 0.0, "kind": "alt",
     "note": "Company jet flew somewhere new or to Omaha. Tested: no edge. Shown for curiosity, not scored."},
    {"id": "events", "name": "World events", "weight": 0.0, "kind": "world", "risk": True,
     "note": "A quake, storm, sanction or outage mentions the company. Raises risk; no direction."},
    {"id": "earnings", "name": "Earnings soon", "weight": 0.0, "kind": "markets", "risk": True,
     "note": "Reports within 7 days. Prices can jump either way; wait or size down."},
    {"id": "live", "name": "Live move", "weight": 0.0, "kind": "markets", "risk": True,
     "note": "Today's move from the live stream. A big move flags news to read first."},
    {"id": "options", "name": "Options flow", "weight": 0.0, "kind": "markets", "soon": True,
     "note": "Coming later."},
    {"id": "orderflow", "name": "Order flow", "weight": 0.0, "kind": "markets", "soon": True,
     "note": "Coming later."},
]
WEIGHTS = {s["id"]: s["weight"] for s in SOURCES}

CORE = {
    "title": "Core: a global index fund",
    "text": ("None of the 20-odd strategies tested here beat simply holding the market after costs. "
             "So most of your money belongs in a low-cost global tracker (a FTSE All-World or MSCI World fund, "
             "fees under 0.25% a year) inside a Stocks and Shares ISA, added to monthly. "
             "Keep single-stock ideas below 10% in total, no more than 2% in any one, and paper trade them first."),
    "split": [{"name": "Global index fund", "pct": 90}, {"name": "Research ideas", "pct": 10}],
}


def _clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _num(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


# ---------- prices ----------

def history(symbol: str, get=requests.get) -> list[float]:
    try:
        r = get(HISTORY_URL.format(symbol=requests.utils.quote(symbol)),
                headers={"User-Agent": config.YAHOO_USER_AGENT}, timeout=15)
        if r.status_code != 200:
            return []
        res = r.json()["chart"]["result"][0]
        return [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return []


def price_stats(closes: list[float]) -> dict | None:
    if len(closes) < 30:
        return None
    last = closes[-1]
    n = min(200, len(closes))
    sma = sum(closes[-n:]) / n
    r3m = last / closes[-min(63, len(closes))] - 1
    rets = [closes[i] / closes[i - 1] - 1 for i in range(max(1, len(closes) - 63), len(closes))]
    vol = (sum(r * r for r in rets) / len(rets)) ** 0.5 * math.sqrt(252) if rets else None
    peak = max(closes[-min(252, len(closes)):])
    return {"last": round(last, 4), "r3m": round(r3m, 4), "sma": round(sma, 4), "sma_days": n,
            "above": last > sma, "vol": round(vol, 4) if vol else None, "off_high": round(last / peak - 1, 4),
            "spark": [round(c, 4) for c in closes[-60:]]}


def trend_signal(st: dict) -> dict:
    s = _clip(st["r3m"] / 0.2) * 0.6 + (0.4 if st["above"] else -0.4)
    side = "above" if st["above"] else "below"
    return {"s": round(_clip(s), 2), "text": f"{st['r3m'] * 100:+.0f}% over 3 months, {side} its {st['sma_days']}-day average"}


# ---------- collectors ----------

def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def collector_change(rows: list[dict], field: str, today: date, min_days: int = 14) -> dict[str, tuple[float, float, int]]:
    """Per ticker: first and last value of `field` over the last 30 days, and days covered."""
    since = (today - timedelta(days=30)).isoformat()
    by: dict[str, list[tuple[str, float]]] = {}
    for r in rows:
        v = _num(r.get(field))
        if v is None or (r.get("status") not in (None, "", "ok")) or r.get("date", "") < since:
            continue
        by.setdefault(r["ticker"], []).append((r["date"], v))
    out = {}
    for t, pts in by.items():
        pts.sort()
        days = (date.fromisoformat(pts[-1][0]) - date.fromisoformat(pts[0][0])).days
        if days >= min_days:
            out[t] = (pts[0][1], pts[-1][1], days)
    return out


# ---------- assembling ----------

def _ticker(t: str | None) -> str:
    return (t or "").strip().upper()


def gather(data: dict, today: date, root: Path = config.ROOT) -> dict[str, dict]:
    """Evidence per ticker from what data.json already holds plus the collectors."""
    ideas: dict[str, dict] = {}

    def idea(t: str, name: str | None, market: str) -> dict:
        t = _ticker(t)
        if t not in ideas:
            ideas[t] = {"symbol": t, "name": name or t, "market": market, "ev": {}}
        elif name and ideas[t]["name"] == t:
            ideas[t]["name"] = name
        return ideas[t]

    sig = data.get("signals") or {}
    for r in sig.get("watchlist") or []:
        if not r.get("ticker"):
            continue
        n = int(r.get("n_insiders") or 0)
        v = _num(r.get("total_value")) or 0
        s = _clip(0.5 + 0.15 * (n - 2) + 0.25 * min(1, v / 2e6), 0, 1)
        idea(r["ticker"], r.get("issuer"), "US")["ev"]["insider"] = {
            "s": round(s, 2), "text": f"{n} insiders bought ${v / 1e6:.1f}m (signal {r.get('signal_date')})"}
    for r in sig.get("avoid") or []:
        if not r.get("ticker"):
            continue
        d = _num(r.get("delta_pp")) or 0
        idea(r["ticker"], r.get("issuer"), "UK")["ev"]["shorts"] = {
            "s": round(-_clip(0.5 + d / 2, 0, 1), 2), "text": f"Net short up {d:.2f}pp to {_num(r.get('new_pct')) or 0:.1f}% since {r.get('since')}"}
    for r in (sig.get("most_shorted") or [])[:10]:
        p = _num(r.get("net_short_pct")) or 0
        if r.get("ticker") and p >= 5:
            idea(r["ticker"], r.get("issuer"), "UK")["ev"]["crowded"] = {
                "s": round(-_clip((p - 3) / 12, 0, 1), 2), "text": f"{p:.1f}% of shares sold short"}
    for r in sig.get("combo") or []:
        t = r.get("ticker")
        if t:
            idea(t, r.get("issuer") or r.get("company"), "UK")["ev"]["directors"] = {
                "s": 0.5, "text": "Directors bought while short interest is high"}

    jets = _load_json(root / "signals" / "jets.json") or {}
    for f in (jets.get("flags") or [])[:8]:
        if f.get("ticker"):
            where = "Omaha" if f.get("kind") == "omaha" else f"new destination {f.get('airport')}"
            idea(f["ticker"], (f.get("company") or "").title(), "US")["ev"]["jets"] = {"s": 0, "text": f"Jet {f.get('jet')} flew to {where} on {f.get('date')}"}

    jobs = collector_change(_rows(root / "data" / "jobs" / "daily.csv"), "open", today)
    for t, (a, b, days) in jobs.items():
        if a and t in ideas:
            ch = b / a - 1
            ideas[t]["ev"]["hiring"] = {"s": round(_clip(ch / 0.25), 2), "text": f"Open roles {ch * 100:+.0f}% over {days} days ({int(b)} now)"}
    shop = _rows(root / "data" / "products" / "daily.csv")
    for r in shop:
        p, s = _num(r.get("products")), _num(r.get("on_sale"))
        r["sale_share"] = s / p if p and s is not None else None
    for t, (a, b, days) in collector_change(shop, "sale_share", today).items():
        if t in ideas:
            ch = b - a
            ideas[t]["ev"]["discounting"] = {"s": round(-_clip(ch / 0.15), 2), "text": f"On sale {a * 100:.0f}% to {b * 100:.0f}% of products over {days} days"}

    soon = {e.get("symbol"): e for e in (data.get("calendar") or {}).get("earnings") or []
            if e.get("date") and e["date"] <= (today + timedelta(days=7)).isoformat()}
    world = data.get("world_events") or {}
    for t, i in ideas.items():
        e = soon.get(t)
        if e:
            i["ev"]["earnings"] = {"s": 0, "text": f"Reports {e['date']} ({e.get('time') or 'time not given'})"}
        hits = [w for w in world.get("items") or [] if t in (w.get("tickers") or []) or t.split(".")[0] in (w.get("tickers") or [])]
        if hits:
            i["ev"]["events"] = {"s": 0, "text": hits[0].get("title", "")[:140]}
    return ideas


def _load_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def score(ev: dict) -> tuple[float, int]:
    """Weighted sum over scored sources, and how many independent sources had a view."""
    total = sum(WEIGHTS.get(k, 0) * v.get("s", 0) for k, v in ev.items())
    views = sum(1 for k, v in ev.items() if WEIGHTS.get(k, 0) and abs(v.get("s", 0)) >= 0.15)
    return round(total, 3), views


def stance(total: float, views: int, risks: int) -> tuple[str, str]:
    if total >= 0.35 and views >= 1:
        st = "consider"
    elif total <= -0.3:
        st = "avoid"
    else:
        st = "watch"
    # No signal here showed an edge alone, so confidence tops out at "medium", and only when
    # at least two independent sources agree.
    conf = "medium" if abs(total) >= 0.55 and views >= 2 and not risks else "low"
    return st, conf


def regime(get=requests.get, vix: float | None = None) -> dict:
    st = price_stats(history("SPY", get))
    if not st:
        return {"text": "Market trend unavailable right now.", "tone": "neutral"}
    up = st["above"]
    calm = vix is None or vix < 20
    tone = "risk-on" if up and calm else "risk-off" if not up and not calm else "mixed"
    words = {"risk-on": "Calm and trending up: a normal time to keep investing monthly.",
             "risk-off": "Falling and nervous: keep investing monthly but don't add single-stock risk.",
             "mixed": "Mixed signals: stick to the plan, keep ideas small."}[tone]
    vtxt = f", fear gauge {vix:.0f}" if vix is not None else ""
    return {"tone": tone, "text": f"S&P 500 {st['r3m'] * 100:+.0f}% over 3 months, {'above' if up else 'below'} its 200-day average{vtxt}. {words}",
            "spark": st["spark"]}


# Funds a UK investor can buy in an ISA: the building blocks for the core.
BLOCKS = [
    ("VWRP.L", "Vanguard FTSE All-World (acc)", "Global shares, about 4,000 companies. The simplest core.", 0.22),
    ("SWDA.L", "iShares Core MSCI World (acc)", "Developed-market shares. Cheaper, no emerging markets.", 0.20),
    ("VUAG.L", "Vanguard S&P 500 (acc)", "Biggest US companies. Concentrated in US tech.", 0.07),
    ("VUKG.L", "Vanguard FTSE 100 (acc)", "Biggest UK companies. Value-heavy, pays dividends.", 0.09),
    ("IGLT.L", "iShares Core UK Gilts", "UK government bonds. Steadier, for money needed sooner.", 0.07),
    ("SGLN.L", "iShares Physical Gold", "Gold. Diversifier, no income.", 0.12),
]


def blocks(get=requests.get) -> list[dict]:
    out = []
    for sym, name, what, fee in BLOCKS:
        st = price_stats(history(sym, get))
        out.append({"symbol": sym, "name": name, "what": what, "fee": fee,
                    "r3m": st["r3m"] if st else None, "above": st["above"] if st else None,
                    "vol": st["vol"] if st else None, "off_high": st["off_high"] if st else None,
                    "spark": st["spark"][-40:] if st else []})
    return out


def build(data: dict, today: date | None = None, get=requests.get, root: Path = config.ROOT, limit: int = 28) -> dict:
    today = today or datetime.now(timezone.utc).date()
    ideas = gather(data, today, root)
    # Most evidence first, so the price lookups go to the names that matter.
    order = sorted(ideas.values(), key=lambda i: -sum(abs(v.get("s", 0)) * (WEIGHTS.get(k, 0) or 0.05) for k, v in i["ev"].items()))[:limit]
    for i in order:
        sym = i["symbol"] if i["market"] == "US" or i["symbol"].endswith(".L") else f"{i['symbol']}.L"
        st = price_stats(history(sym, get))
        if st:
            i["stats"] = {k: v for k, v in st.items() if k != "spark"}
            i["spark"] = st["spark"]
            i["ev"]["trend"] = trend_signal(st)
        total, views = score(i["ev"])
        risks = sum(1 for k in i["ev"] if k in ("earnings", "events"))
        i["score"], i["views"] = total, views
        i["stance"], i["confidence"] = stance(total, views, risks)
    order.sort(key=lambda i: -abs(i["score"]))
    vix = next((_num(q.get("price")) for q in (data.get("markets") or {}).get("us_reference") or [] if q.get("symbol") == "^VIX"), None)
    return {"as_of": today.isoformat(), "sources": SOURCES, "core": CORE, "regime": regime(get, vix), "ideas": order,
            "blocks": blocks(get),
            "disclaimer": "Research, not financial advice. No signal here beat the market after costs on its own; paper trade first."}
