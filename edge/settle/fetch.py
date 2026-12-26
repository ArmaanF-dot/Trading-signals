"""Tennis match markets on Polymarket and Kalshi: how each settled, and what the players cost before the match.

Both venues are barred to UK retail; their public data shows whether a cancelled match paying 50/50 was ever a good bet.
Polymarket: every closed tour, Challenger and ITF match since June 2025, with half-hour prices for the last 90 days.
Kalshi: every settled ITF match (the series that pays a flat 50c on a walkover), with hourly bid and ask for every
cancelled match and a random sample of the rest. Writes data/settle/poly_tennis.csv.gz and kalshi_itf.csv.gz.
Kalshi allows only a few requests a second, so a full run takes about half an hour."""
import datetime as dt
import json
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

OUT = Path("data/settle")
GAMMA = "https://gamma-api.polymarket.com/events"
HIST = "https://data-api.polymarket.com/v2/prices-history"
KALSHI = "https://external-api.kalshi.com/trade-api/v2"
SERIES = {"wta": 10366, "atp": 10365, "itf": 11634}
START = dt.date(2025, 6, 1)
DAYS = 89
LEADS = (12, 2, 0.5)
SAMPLE = 720
local = threading.local()


def get(url: str, params: dict, tries: int = 10):
    s = getattr(local, "s", None) or requests.Session()
    local.s = s
    for i in range(tries):
        try:
            r = s.get(url, params=params, timeout=40)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(min(20, 1.5 * (i + 1)))
    return None


def rule_of(text: str) -> str:
    """How a cancelled match settles: 'half' (50/50), 'fair' (last fair price) or 'other'."""
    if re.search(r"fair( market)? price", text or ""):
        return "fair"
    return "half" if re.search(r"50[-/ ]50|\$?0\.50?\b", text or "") else "other"


def price_at(hist: list, start: int, lead: float, bucket: int = 1800, stale: int = 12 * 3600) -> float | None:
    """Last price whose bucket had closed `lead` hours before the start, if it is not stale."""
    cut = start - lead * 3600
    q = [(t, p) for t, p in hist if t + bucket <= cut and t >= cut - stale]
    return max(q)[1] if q else None


def poly_matches() -> pd.DataFrame:
    rows, seen = [], set()
    for sport, sid in SERIES.items():
        d = START
        while d <= dt.date.today():
            e = d + dt.timedelta(days=5)
            for off in range(0, 2001, 50):
                page = get(GAMMA, {"series_id": sid, "closed": "true", "limit": 50, "offset": off, "order": "endDate", "ascending": "true",
                                   "end_date_min": f"{d}T00:00:00Z", "end_date_max": f"{e}T00:00:00Z"}) or []
                for ev in page:
                    if ev["slug"] in seen:
                        continue
                    seen.add(ev["slug"])
                    for m in ev["markets"]:
                        if m.get("sportsMarketType") != "moneyline" or not m.get("outcomePrices"):
                            continue
                        rows.append({"slug": ev["slug"], "sport": sport, "title": ev["title"], "start": m.get("gameStartTime"),
                                     "score": ev.get("score"), "settled": float(json.loads(m["outcomePrices"])[0]),
                                     "rule": rule_of(m["description"]), "volume": round(float(m.get("volume") or 0)),
                                     "token": json.loads(m["clobTokenIds"])[0]})
                if len(page) < 50:
                    break
            d = e
    return pd.DataFrame(rows).drop_duplicates("slug")


def poly_prices(d: pd.DataFrame) -> pd.DataFrame:
    def one(r):
        t = int(pd.Timestamp(r.start).timestamp())
        j = get(HIST, {"token_id": r.token, "start": t - 3 * 86400, "end": t + 1, "bucket_seconds": 1800}) or {}
        h = [(x["timestamp"], x["price"]) for x in j.get("data", []) if x.get("resolution_seconds", 1800) <= 1800]
        return [price_at(h, t, lead) for lead in LEADS]

    since = str(dt.date.today() - dt.timedelta(days=DAYS))
    live = d[d.start.notna() & (d.start >= since) & (d.volume > 0)]
    with ThreadPoolExecutor(12) as ex:
        got = list(ex.map(one, live.itertuples()))
    px = pd.DataFrame(got, index=live.index, columns=[f"p{x:g}" for x in LEADS])
    return d.join(px).drop(columns="token")


def kalshi_markets(series: str) -> list[dict]:
    rows = []
    for path, extra in (("/markets", {"status": "settled"}), ("/historical/markets", {})):
        cur = ""
        while True:
            j = get(KALSHI + path, {"series_ticker": series, "limit": 1000, **extra, **({"cursor": cur} if cur else {})}) or {}
            rows += [m | {"series": series} for m in j.get("markets", [])]
            cur = j.get("cursor")
            if not cur or not j.get("markets"):
                break
            time.sleep(0.5)
    return rows


def kalshi_quotes(m: dict, cutoff: str) -> list:
    """Hourly (end time, bid, ask) for one market over its last four days."""
    s, e = (int(pd.Timestamp(m[k]).timestamp()) for k in ("open_time", "close_time"))
    old = m["settlement_ts"] < cutoff
    path = f"/historical/markets/{m['ticker']}/candlesticks" if old else f"/series/{m['series']}/markets/{m['ticker']}/candlesticks"
    j = get(KALSHI + path, {"start_ts": max(s, e - 4 * 86400), "end_ts": e, "period_interval": 60}) or {}
    return quotes(j.get("candlesticks") or [])


def quotes(candles: list) -> list:
    out = []
    for c in candles:
        b, a = (c.get(k) or {} for k in ("yes_bid", "yes_ask"))
        b, a = b.get("close_dollars", b.get("close")), a.get("close_dollars", a.get("close"))
        if b is not None and a is not None:
            out.append((c["end_period_ts"], float(b), float(a)))
    return out


def kalshi() -> pd.DataFrame:
    ev = {}
    for s in ("KXITFMATCH", "KXITFWMATCH"):
        for m in kalshi_markets(s):
            ev.setdefault(m["event_ticker"], m)
    cutoff = (get(KALSHI + "/historical/cutoff", {}) or {})["market_settled_ts"]
    played = [m for m in ev.values() if float(m["settlement_value_dollars"]) in (0.0, 1.0)]
    off = [m for m in ev.values() if float(m["settlement_value_dollars"]) not in (0.0, 1.0)]
    random.seed(1)
    random.shuffle(played)
    rows = []
    for m in off + played[:SAMPLE]:
        weight = 1.0 if float(m["settlement_value_dollars"]) not in (0.0, 1.0) else len(played) / min(SAMPLE, len(played))
        rows.append(kalshi_row(m, kalshi_quotes(m, cutoff), weight))
        time.sleep(0.12)
    return pd.DataFrame(rows)


def kalshi_row(m: dict, q: list, weight: float) -> dict:
    """Quote six hours before Kalshi's expected finish, which is about three hours before the match."""
    due = int(pd.Timestamp(m["occurrence_datetime"] or m["close_time"]).timestamp())
    before = [x for x in q if x[0] <= due - 6 * 3600]
    last = max(before) if before else (None, None, None)
    return {"ticker": m["ticker"], "series": m["series"], "due": m["occurrence_datetime"], "closed": m["close_time"],
            "rule": rule_of(m["rules_secondary"]), "settled": float(m["settlement_value_dollars"]), "bid": last[1], "ask": last[2],
            "volume": round(float(m.get("volume_fp") or 0)), "weight": round(weight, 4)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    poly_prices(poly_matches()).to_csv(OUT / "poly_tennis.csv.gz", index=False)
    kalshi().to_csv(OUT / "kalshi_itf.csv.gz", index=False)
