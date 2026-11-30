"""Data map for Baco's Data tab: every collection, the models it feeds and what they produce.

The catalogue below is written by hand (what flows where); the numbers are measured at build time
from the files in the repo: rows, files, size, newest date and rows added per day over the last
30 days. Verdicts come from the first "Verdict" line of each study's report, so the map stays in
step with the research without being edited.
"""
from __future__ import annotations

import csv
import gzip
import io
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import config

ROOT = config.ROOT
DAYS = 30
DATE_RE = re.compile(r"(20\d\d-\d\d-\d\d)")

# family: filings, markets, alt, world, sport, life.  kind "live" means it streams into the browser.
COLLECTIONS = [
    {"id": "form4", "name": "Insider buys", "source": "SEC EDGAR Form 4", "family": "filings",
     "paths": ["data/form4_buys.csv"], "date_col": "date", "cadence": "Every 2 hours, weekdays", "workflow": "form4"},
    {"id": "fca", "name": "UK short positions", "source": "FCA aggregate net shorts", "family": "filings",
     "paths": ["data/fca_shorts/*.csv"], "cadence": "Daily, weekdays", "workflow": "fca"},
    {"id": "rns", "name": "UK director buys", "source": "RNS announcements", "family": "filings",
     "paths": ["data/rns_director_buys.csv"], "date_col": "date", "cadence": "Daily, weekdays", "workflow": "fca"},
    {"id": "sec_text", "name": "Filings text and earnings", "source": "SEC 10-K, 10-Q, 8-K, XBRL", "family": "filings",
     "paths": ["reports/text_events.csv.gz", "reports/pead_events.csv.gz"], "date_col": "filed", "cadence": "Study pulls"},
    {"id": "calls", "name": "Earnings-call transcripts", "source": "Hugging Face S&P 500 calls", "family": "filings",
     "paths": ["reports/calls_events.csv.gz"], "date_col": "filed", "cadence": "Study pull"},
    {"id": "voice", "name": "Earnings-call audio", "source": "Podcast feeds of calls", "family": "alt",
     "paths": ["data/voice/feeds.csv"], "cadence": "Daily", "workflow": "voice"},
    {"id": "jobs", "name": "Job postings", "source": "Greenhouse, Lever, Ashby, Workday", "family": "alt",
     "paths": ["data/jobs/daily.csv"], "date_col": "date", "cadence": "Daily", "workflow": "jobs"},
    {"id": "products", "name": "Shop catalogues", "source": "Shopify products.json", "family": "alt",
     "paths": ["data/products/daily.csv"], "date_col": "date", "cadence": "Daily", "workflow": "products"},
    {"id": "jets", "name": "Corporate jet flights", "source": "adsb.lol ADS-B archive", "family": "alt",
     "paths": ["data/jets/history/*.csv"], "cadence": "Daily", "workflow": "jets"},
    {"id": "gfs", "name": "Weather forecasts", "source": "NOAA GFS", "family": "alt",
     "paths": ["data/energy/*.csv"], "date_col": "issue_date", "cadence": "Daily", "workflow": "energy"},
    {"id": "energy", "name": "Gas, storage and grid", "source": "EIA, CPC, futures closes", "family": "markets",
     "paths": ["data/energy_cache/*.csv"], "cadence": "Study pulls"},
    {"id": "sentinel", "name": "Satellite imagery", "source": "Sentinel-2, MODIS", "family": "alt",
     "paths": ["data/oil_tanks/*.csv", "data/satellite/*.csv"], "cadence": "Study pulls"},
    {"id": "colombia", "name": "Colombian insolvencies", "source": "Supersociedades", "family": "world",
     "paths": ["data/colombia/*.csv"], "cadence": "Study pull"},
    {"id": "events", "name": "World events", "source": "USGS, GDACS, OFAC, OFSI and more", "family": "world",
     "paths": ["data/events/events.csv"], "date_col": "ts", "cadence": "Every 6 hours", "workflow": "events"},
    {"id": "news", "name": "News and calendar", "source": "BBC, Yahoo, Nasdaq, Forex Factory", "family": "world",
     "paths": [], "cadence": "Every page build", "workflow": "dashboard"},
    {"id": "prices", "name": "Price history", "source": "Yahoo, Stooq, Binance", "family": "markets",
     "paths": ["reports/*_monthly.csv", "reports/*_daily.csv", "reports/*_panel.csv.gz"], "cadence": "Study pulls"},
    {"id": "live", "name": "Live prices", "source": "Alpaca IEX, Coinbase or Binance", "family": "markets", "kind": "live",
     "paths": [], "cadence": "Streaming"},
    {"id": "quotes", "name": "Delayed quotes and analysts", "source": "Yahoo charts, Finnhub", "family": "markets",
     "paths": [], "cadence": "Every 30 minutes", "workflow": "dashboard"},
    {"id": "ufc", "name": "UFC fight data", "source": "UFCStats, odds history", "family": "sport",
     "paths": ["data/ufc_predictions.json"], "cadence": "Before each card"},
    {"id": "travel", "name": "Bus and tube times", "source": "bustimes.org, TfL", "family": "life",
     "paths": [], "cadence": "Every page build", "workflow": "dashboard"},
]

# status: live (feeds Baco today), tracking (logging forward, verdict pending), retired (tested, no edge).
MODELS = [
    {"id": "m_form4", "name": "Insider cluster buys", "status": "live", "report": "reports/form4_opportunistic.md",
     "inputs": ["form4", "prices"], "outputs": ["o_watch", "o_feed"]},
    {"id": "m_fca", "name": "Rising shorts filter", "status": "live", "report": "reports/fca_shorts_study.md",
     "inputs": ["fca", "prices"], "outputs": ["o_avoid", "o_feed"]},
    {"id": "m_combo", "name": "Shorts plus director buys", "status": "live", "report": None,
     "inputs": ["fca", "rns"], "outputs": ["o_combo"]},
    {"id": "m_risk", "name": "Risk record", "status": "live", "report": "reports/risk_summary.md",
     "inputs": ["prices"], "outputs": ["o_feed"]},
    {"id": "m_brief", "name": "Morning brief (Claude)", "status": "live", "report": None,
     "inputs": ["quotes", "news"], "outputs": ["o_brief"]},
    {"id": "m_ufc", "name": "UFC model", "status": "live", "report": None,
     "inputs": ["ufc"], "outputs": ["o_fight"]},
    {"id": "m_exposure", "name": "Event exposure", "status": "live", "report": None,
     "inputs": ["events"], "outputs": ["o_world"]},
    {"id": "m_ticks", "name": "Market pulse", "status": "live", "report": None,
     "inputs": ["live", "quotes"], "outputs": ["o_home"]},
    {"id": "m_commute", "name": "Departures", "status": "live", "report": None,
     "inputs": ["travel"], "outputs": ["o_home"]},
    {"id": "m_energy", "name": "Forecast-revision lead", "status": "tracking", "report": "reports/energy_revision_followup.md",
     "inputs": ["gfs", "energy"], "outputs": []},
    {"id": "m_jobs", "name": "Postings vs earnings", "status": "tracking", "report": "reports/jobs_deep_study.md",
     "inputs": ["jobs", "prices"], "outputs": []},
    {"id": "m_products", "name": "Discounting vs earnings", "status": "tracking", "report": None,
     "inputs": ["products", "prices"], "outputs": []},
    {"id": "m_voice", "name": "Vocal stress on calls", "status": "tracking", "report": "reports/voice_feasibility.md",
     "inputs": ["voice", "prices"], "outputs": []},
    {"id": "m_jets", "name": "Jet trips", "status": "retired", "report": "reports/jets_study.md", "inputs": ["jets", "prices"]},
    {"id": "m_sat", "name": "Crops and mines", "status": "retired", "report": "reports/satellite_study.md", "inputs": ["sentinel", "prices"]},
    {"id": "m_tanks", "name": "Oil tank shadows", "status": "retired", "report": "reports/oil_tank_satellite.md", "inputs": ["sentinel", "energy"]},
    {"id": "m_text", "name": "Filing text changes", "status": "retired", "report": "reports/text_study.md", "inputs": ["sec_text", "prices"]},
    {"id": "m_pead", "name": "Earnings drift", "status": "retired", "report": "reports/pead_study.md", "inputs": ["sec_text", "prices"]},
    {"id": "m_calls", "name": "Call language", "status": "retired", "report": "reports/calls_study.md", "inputs": ["calls", "prices"]},
    {"id": "m_combined", "name": "Postings plus text", "status": "retired", "report": "reports/combined_signals.md", "inputs": ["jobs", "sec_text"]},
    {"id": "m_colombia", "name": "Insolvency cycle", "status": "retired", "report": None, "inputs": ["colombia", "prices"]},
    {"id": "m_factors", "name": "Factor portfolios", "status": "retired", "report": "reports/multifactor_study.md", "inputs": ["prices", "sec_text"]},
    {"id": "m_ml", "name": "ML ranking", "status": "retired", "report": "reports/ml_rank_backtest.md", "inputs": ["prices"]},
    {"id": "m_trend", "name": "Trend following", "status": "retired", "report": "reports/trend_following.md", "inputs": ["prices"]},
    {"id": "m_carry", "name": "Crypto carry", "status": "retired", "report": "reports/carry_study.md", "inputs": ["prices"]},
    {"id": "m_letf", "name": "3x ETF decay", "status": "retired", "report": "reports/letf_study.md", "inputs": ["prices"]},
    {"id": "m_frontier", "name": "Commodity country ETFs", "status": "retired", "report": "reports/frontier_etf_backtest.md", "inputs": ["prices", "colombia"]},
]

OUTPUTS = [
    {"id": "o_watch", "name": "Watchlist", "view": "signals"},
    {"id": "o_avoid", "name": "Avoid list", "view": "signals"},
    {"id": "o_combo", "name": "Combo hits", "view": "signals"},
    {"id": "o_feed", "name": "Signal feed", "view": "signals"},
    {"id": "o_brief", "name": "Morning brief", "view": "markets"},
    {"id": "o_fight", "name": "Fight picks", "view": "fight"},
    {"id": "o_world", "name": "World map", "view": "world"},
    {"id": "o_home", "name": "Home screen", "view": "overview"},
]

# Studies that lack a "Verdict" line in their report still have a settled result.
KNOWN = {
    "m_combo": "UK shorts above 0.5% where directors are buying: shown for context, not backtested as a trade.",
    "m_brief": "Written once a day from markets, signals and news; falls back to a rule-based summary.",
    "m_ufc": "Picks published before each card from the MMA-betting model; prices never leave your device.",
    "m_exposure": "Maps quakes, storms, sanctions and outages to the companies and regions they touch.",
    "m_ticks": "Live quotes from the browser's own streams; delayed quotes as a fallback.",
    "m_commute": "Next buses from your private stop and live tube trains from your chosen station.",
    "m_products": "Collector running since 26 Nov 2026; needs a few quarters of history before a test.",
    "m_colombia": "No edge: Colombian insolvency counts did not lead the ADRs out of sample.",
    "m_form4": "No edge after costs, including opportunistic and ranked versions; kept as a forward-tracked feed.",
    "m_fca": "Weak: rising shorts are a mild avoid filter, not a trade.",
    "m_jobs": "No edge in two passes (687 reports); the daily collector keeps building history, recheck around 2029.",
    "m_energy": "One lead (GFS 6-day revision vs UNG), but it does not survive UK retail costs; forward log running.",
}


def _open(path: Path):
    return io.TextIOWrapper(gzip.open(path), encoding="utf-8", errors="replace") if path.suffix == ".gz" \
        else path.open(encoding="utf-8", errors="replace", newline="")


def _iso(s) -> str | None:
    m = DATE_RE.search(str(s or ""))
    return m.group(1) if m else None


def file_stats(path: Path, date_col: str | None, since: date) -> tuple[int, str | None, Counter]:
    """Rows, newest date and rows per day since `since` for one file."""
    per_day: Counter = Counter()
    if path.suffix == ".json":
        return 1, _iso(path.read_text()[:4000]), per_day
    named = _iso(path.name)
    rows, newest = 0, named
    try:
        with _open(path) as fh:
            reader = csv.reader(fh)
            header = next(reader, [])
            col = header.index(date_col) if date_col in header else (0 if not named else None)
            for row in reader:
                rows += 1
                d = _iso(row[col]) if col is not None and col < len(row) else named
                if d:
                    newest = max(newest or d, d)
                    if d >= since.isoformat():
                        per_day[d] += 1
    except (OSError, EOFError, csv.Error, UnicodeError):
        return rows, newest, per_day
    return rows, newest, per_day


def measure(entry: dict, root: Path, today: date) -> dict:
    since = today - timedelta(days=DAYS - 1)
    files = sorted({p for pat in entry["paths"] for p in root.glob(pat) if p.is_file()})
    rows, newest, per_day, size = 0, None, Counter(), 0
    for p in files:
        r, n, c = file_stats(p, entry.get("date_col"), since)
        rows += r
        size += p.stat().st_size
        per_day.update(c)
        if n and n <= today.isoformat():
            newest = max(newest or n, n)
    days = [(since + timedelta(days=i)).isoformat() for i in range(DAYS)]
    return {"rows": rows, "files": len(files), "bytes": size, "newest": newest,
            "daily": [per_day.get(d, 0) for d in days]}


def verdict(report: str | None, root: Path) -> str | None:
    if not report or not (root / report).exists():
        return None
    lines = (root / report).read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        if not line.lstrip("*# ").lower().startswith("verdict"):
            continue
        text = re.sub(r"[*_`]", "", line).split(":", 1)[-1].strip() if ":" in line else ""
        if not text:  # a "## Verdict" heading: take the paragraph under it
            text = next((re.sub(r"[*_`]", "", x).strip() for x in lines[i + 1:] if x.strip()), "")
        text = text[:1].upper() + text[1:]
        return text[:240] + ("…" if len(text) > 240 else "")
    return None


def build(root: Path = ROOT, today: date | None = None) -> dict:
    today = today or date.today()
    cols = [{k: v for k, v in c.items() if k not in ("paths", "date_col")} | {"stored": bool(c["paths"])} | measure(c, root, today)
            for c in COLLECTIONS]
    models = []
    for m in MODELS:
        models.append({"id": m["id"], "name": m["name"], "status": m["status"], "inputs": m["inputs"],
                       "outputs": m.get("outputs", []), "report": m.get("report"),
                       "verdict": KNOWN.get(m["id"]) or verdict(m.get("report"), root)})
    links = [{"from": i, "to": m["id"]} for m in models for i in m["inputs"]] + \
            [{"from": m["id"], "to": o} for m in models for o in m["outputs"]]
    return {"as_of": today.isoformat(), "days": DAYS, "collections": cols, "models": models,
            "outputs": OUTPUTS, "links": links}
