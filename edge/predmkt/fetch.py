"""Polymarket and Betfair prices for the same European football matches (free public data, no keys).

Polymarket: match events per league from the public market API, and half-hour price history for the home/draw/away
"Yes" tokens over the five days before kick-off. Fine history is only kept for about 90 days, so this covers the last
three months. Betfair: football-data.co.uk result files, which carry Betfair Exchange odds at two points, a pre-match
snapshot (BFE*, taken on Friday afternoon for weekend games and Tuesday afternoon for midweek games) and the closing
odds at kick-off (BFEC*). Writes data/predmkt/matches.csv and data/predmkt/poly_prices.csv.gz."""
import difflib
import io
import json
import re
import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path("data/predmkt")
UA = {"User-Agent": "Mozilla/5.0 (research script)"}
GAMMA = "https://gamma-api.polymarket.com"
HIST = "https://data-api.polymarket.com/v2/prices-history"
FD = "https://www.football-data.co.uk/mmz4281/{season}/{div}.csv"
# football-data division -> Polymarket sport code
LEAGUES = {"E0": "epl", "E1": "elc", "E2": "el1", "E3": "el2", "SC0": "spl", "D1": "bun", "D2": "bl2", "I1": "sea",
           "I2": "itsb", "SP1": "lal", "SP2": "es2", "F1": "fl1", "F2": "fr2", "N1": "ere", "B1": "bel1", "P1": "por",
           "T1": "tur", "G1": "gre1"}
DAYS = 92
MATCH_SLUG = re.compile(r"^[a-z0-9]+-[a-z0-9]+-[a-z0-9]+-\d{4}-\d{2}-\d{2}$")
S = requests.Session()
S.headers.update(UA)


def get(url: str, params: dict | None = None):
    for i in range(4):
        try:
            r = S.get(url, params=params, timeout=40)
            if r.status_code == 200:
                return r
            if r.status_code in (400, 404):
                return None
        except requests.RequestException:
            pass
        time.sleep(3 * (i + 1))
    return None


def poly_matches(sport: str, series: str, since: pd.Timestamp) -> list[dict]:
    """Finished match-result events (three markets: home, draw, away) of one league since a date."""
    out, off = [], 0
    while off <= 2000:
        r = get(GAMMA + "/events", {"series_id": series, "closed": "true", "limit": 50, "offset": off,
                                    "end_date_min": since.strftime("%Y-%m-%dT00:00:00Z"), "order": "endDate", "ascending": "true"})
        page = r.json() if r is not None else []
        if not isinstance(page, list) or not page:
            break
        for e in page:
            ms = e.get("markets", [])
            if not MATCH_SLUG.match(e.get("slug", "")) or len(ms) != 3 or " vs" not in e.get("title", ""):
                continue
            home, away = [x.strip() for x in re.split(r"\s+vs\.?\s+", e["title"], maxsplit=1)]
            side = {}
            for m in ms:
                q = m["question"]
                key = "D" if "draw" in q.lower() else "H" if home in q else "A" if away in q else None
                if key:
                    side[key] = m
            if len(side) != 3 or not side["H"].get("gameStartTime"):
                continue
            row = {"sport": sport, "slug": e["slug"], "home": home, "away": away,
                   "kickoff": pd.Timestamp(side["H"]["gameStartTime"]).tz_convert(None), "volume": float(e.get("volume") or 0)}
            for k, m in side.items():
                row["tok" + k] = json.loads(m["clobTokenIds"])[0]
                row["win" + k] = json.loads(m["outcomePrices"])[0]
            out.append(row)
        off += 50
        time.sleep(0.2)
    return out


def history(token: str, kickoff: pd.Timestamp) -> pd.DataFrame:
    ko = int(kickoff.timestamp())
    r = get(HIST, {"token_id": token, "start": ko - 5 * 86400, "end": ko + 1, "bucket_seconds": 1800})
    d = r.json().get("data", []) if r is not None else []
    return pd.DataFrame([{"ts": x["timestamp"], "price": x["price"]} for x in d if x.get("resolution_seconds", 1800) <= 1800])


def norm(name: str) -> str:
    n = re.sub(r"\b(fc|afc|cf|sc|ac|as|ss|us|ssc|bsc|vfl|vfb|tsg|rb|sv|fsv|1|04|05|1846|calcio|club|de|cd|ud|rcd|ca|og|rc|aj|stade|olympique)\b",
               " ", name.lower().replace(".", " "))
    return re.sub(r"[^a-z ]", "", n).strip()


def score(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 0.95
    return difflib.SequenceMatcher(None, a, b).ratio()


def betfair(div: str, seasons: tuple[str, ...]) -> pd.DataFrame:
    parts = []
    for s in seasons:
        r = get(FD.format(season=s, div=div))
        if r is None or not r.content.strip():
            continue
        d = pd.read_csv(io.BytesIO(r.content), encoding="utf-8-sig", on_bad_lines="skip")
        need = ["Date", "HomeTeam", "AwayTeam", "FTR", "BFEH", "BFED", "BFEA", "BFECH", "BFECD", "BFECA"]
        if not set(need) <= set(d.columns):
            continue
        d = d.dropna(subset=["Date", "HomeTeam"]).copy()
        d["date"] = pd.to_datetime(d["Date"], dayfirst=True)
        d["Time"] = d.get("Time", "")
        parts.append(d[need + ["date", "Time"] + [c for c in ("AvgH", "AvgD", "AvgA", "AvgCH", "AvgCD", "AvgCA") if c in d.columns]])
        time.sleep(0.5)
    return pd.concat(parts) if parts else pd.DataFrame()


def pair(poly: pd.DataFrame, bf: pd.DataFrame) -> pd.DataFrame:
    """Match Polymarket events to result rows by date and team names (both sides must look alike)."""
    rows = []
    for _, p in poly.iterrows():
        day = p["kickoff"].normalize()
        c = bf[(bf["date"] - day).abs() <= pd.Timedelta(days=1)]
        best, bs = None, 0.0
        for _, b in c.iterrows():
            s = min(score(p["home"], b["HomeTeam"]), score(p["away"], b["AwayTeam"]))
            if s > bs:
                best, bs = b, s
        if best is not None and bs >= 0.6:
            rows.append({**p.to_dict(), **{k: best[k] for k in best.index if k not in ("date",)}, "name_score": round(bs, 2)})
    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    since = pd.Timestamp.today().normalize() - pd.Timedelta(days=DAYS)
    sports = {s["sport"]: str(s["series"]) for s in get(GAMMA + "/sports").json()}
    y = since.year % 100 if since.month >= 7 else since.year % 100 - 1
    seasons = tuple(sorted({f"{y}{y + 1}", f"{pd.Timestamp.today().year % 100 - (pd.Timestamp.today().month < 7)}"
                            f"{pd.Timestamp.today().year % 100 + (pd.Timestamp.today().month >= 7)}"}))
    matched = []
    for div, sport in LEAGUES.items():
        if sport not in sports:
            print(f"{div}: Polymarket has no '{sport}'", flush=True)
            continue
        poly = pd.DataFrame(poly_matches(sport, sports[sport], since))
        bf = betfair(div, seasons)
        m = pair(poly, bf) if len(poly) and len(bf) else pd.DataFrame()
        print(f"{div}/{sport}: {len(poly)} Polymarket matches, {len(bf)} result rows, {len(m)} paired", flush=True)
        if len(m):
            m.insert(0, "div", div)
            matched.append(m)
    m = pd.concat(matched).drop_duplicates("slug")
    m.to_csv(OUT / "matches.csv", index=False)
    path = OUT / "poly_prices.csv.gz"
    old = pd.read_csv(path, dtype={"slug": str}) if path.exists() else pd.DataFrame(columns=["slug", "side", "ts", "price"])
    done, new = set(old["slug"]), []
    for n, r in enumerate(m[~m["slug"].isin(done)].itertuples()):
        for side in "HDA":
            h = history(getattr(r, "tok" + side), r.kickoff)
            if len(h):
                new.append(h.assign(slug=r.slug, side=side))
            time.sleep(0.15)
        if n % 100 == 0:
            print(f"prices {n}", flush=True)
    pd.concat([old] + new)[["slug", "side", "ts", "price"]].to_csv(path, index=False)


if __name__ == "__main__":
    main()
