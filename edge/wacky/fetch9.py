"""Data for batch 9 (internet, culture and behaviour; all free, public, no personal data): Wikipedia article pageviews,
npm download counts, Box Office Mojo weekends, Billboard Hot 100 titles, football-data.co.uk (EPL odds), nflverse games
with spreads and Super Bowls, blockchain.com charts, alternative.me Fear & Greed, DefiLlama stablecoin supply, and
calendar dates (Ramadan, Lunar New Year, Diwali). Raw -> data/wacky_raw, processed -> data/wacky_cache.

Unlike fetch5.prices5 this never rewrites an existing price file (it only adds missing ones)."""
import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from edge.wacky.fetch import OUT, RAW, UA, get

WIKI = {"NVDA": "Nvidia", "AMD": "AMD", "INTC": "Intel", "AAPL": "Apple_Inc.", "MSFT": "Microsoft", "GOOGL": "Google",
        "AMZN": "Amazon_(company)", "META": "Meta_Platforms", "NFLX": "Netflix", "TSLA": "Tesla,_Inc.",
        "ORCL": "Oracle_Corporation", "CRM": "Salesforce", "ADBE": "Adobe_Inc.", "IBM": "IBM", "CSCO": "Cisco",
        "QCOM": "Qualcomm", "UBER": "Uber", "ABNB": "Airbnb", "SHOP": "Shopify", "SPOT": "Spotify", "DBX": "Dropbox",
        "NET": "Cloudflare", "SNOW": "Snowflake_Inc.", "PLTR": "Palantir_Technologies", "GTLB": "GitLab",
        "MDB": "MongoDB_Inc.", "TWLO": "Twilio", "TEAM": "Atlassian", "ZM": "Zoom_Video_Communications",
        "COIN": "Coinbase", "RBLX": "Roblox_Corporation", "DDOG": "Datadog", "OKTA": "Okta,_Inc.", "PYPL": "PayPal",
        "EBAY": "EBay", "SNAP": "Snap_Inc.", "PINS": "Pinterest", "AVGO": "Broadcom_Inc.", "MU": "Micron_Technology",
        "ETSY": "Etsy", "LYFT": "Lyft", "DASH": "DoorDash", "HOOD": "Robinhood_Markets", "PTON": "Peloton_Interactive",
        "INTU": "Intuit", "GME": "GameStop", "DIS": "The_Walt_Disney_Company", "SBUX": "Starbucks", "NKE": "Nike,_Inc.",
        "KO": "The_Coca-Cola_Company", "MCD": "McDonald's", "F": "Ford_Motor_Company", "GM": "General_Motors",
        "BA": "Boeing", "PFE": "Pfizer", "MRNA": "Moderna", "XOM": "ExxonMobil", "WMT": "Walmart", "COST": "Costco",
        "TGT": "Target_Corporation", "JPM": "JPMorgan_Chase", "GS": "Goldman_Sachs", "BAC": "Bank_of_America"}
NPM = {"mongodb": "MDB", "twilio": "TWLO", "@elastic/elasticsearch": "ESTC", "dd-trace": "DDOG", "@okta/okta-auth-js": "OKTA",
       "snowflake-sdk": "SNOW", "firebase": "GOOGL", "aws-sdk": "AMZN", "@azure/storage-blob": "MSFT",
       "@slack/web-api": "CRM", "@shopify/polaris": "SHOP", "@atlaskit/button": "TEAM", "@cloudflare/workers-types": "NET",
       "@sendgrid/mail": "TWLO", "@paypal/checkout-server-sdk": "PYPL", "redis": "RDDT", "mysql": "ORCL", "pg": "MSFT",
       "react-native": "META", "@angular/core": "GOOGL", "@datadog/browser-rum": "DDOG", "algoliasearch": "FSLY"}
EXTRA_PX = ["GME", "DIS", "SBUX", "NKE", "KO", "MCD", "PFE", "MRNA", "XOM", "WMT", "COST", "TGT", "JPM", "GS", "BAC", "ESTC", "SNOW",
            "FLTR.L", "ENT.L", "EVOK.L", "WMH.L", "LAD.L", "DKNG", "PENN", "MGM", "CZR", "^FTMC", "^GSPC", "^FTSE", "^HSI",
            "^SSEC", "^KS11", "^TWII", "^STI", "^JKSE", "^KLSE", "^TASI.SR", "^KSE", "^CASE30", "^BSESN", "^NSEI", "^N225",
            "^NDX", "ARKK", "BITO", "CNK", "AMC", "IMAX", "WBD", "SPY", "QQQ", "IWM", "BTC-USD", "ETH-USD", "MSTR", "COIN",
            "MARA", "HOOD", "WMG", "UMG.AS", "LYV", "SIRI", "RDDT", "FSLY", "DIS", "^VIX", "ARKK"]
CHARTS = ["n-unique-addresses", "n-transactions", "transaction-fees-usd", "estimated-transaction-volume-usd", "market-cap"]
DIWALI = {2000: "10-26", 2001: "11-14", 2002: "11-04", 2003: "10-25", 2004: "11-12", 2005: "11-01", 2006: "10-21",
          2007: "11-09", 2008: "10-28", 2009: "10-17", 2010: "11-05", 2011: "10-26", 2012: "11-13", 2013: "11-03",
          2014: "10-23", 2015: "11-11", 2016: "10-30", 2017: "10-19", 2018: "11-07", 2019: "10-27", 2020: "11-14",
          2021: "11-04", 2022: "10-24", 2023: "11-12", 2024: "11-01", 2025: "10-21"}


def wiki() -> None:
    """Daily pageviews (users, all-access) per article since 2015-07, summed to weeks ending Friday."""
    end = pd.Timestamp.today().strftime("%Y%m%d")

    def one(item):
        tic, art = item
        p = RAW / "wiki" / f"{tic}.json"
        u = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
             f"{urllib.parse.quote(art, safe='')}/daily/20150701/{end}")
        for i in range(6):
            if p.exists() and p.stat().st_size > 0:
                break
            r = requests.get(u, headers={"User-Agent": "research-script"}, timeout=60)
            if r.status_code == 200:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(r.content)
                break
            time.sleep(4 * (i + 1))
        else:
            return tic, None
        time.sleep(0.4)
        try:
            j = json.loads(p.read_text())["items"]
        except (ValueError, KeyError):
            return tic, None
        s = pd.Series({pd.Timestamp(x["timestamp"][:8]): x["views"] for x in j}, dtype=float)
        return tic, s

    rows = {}
    for item in WIKI.items():
        t, s = one(item)
        if s is not None and len(s) > 500:
            rows[t] = s
        else:
            print("wiki missing", item)
    pd.DataFrame(rows).sort_index().to_csv(OUT / "wiki_daily.csv.gz", float_format="%.0f")


def npm() -> None:
    out = {}
    for pkg, tic in NPM.items():
        parts = []
        for y in range(2015, pd.Timestamp.today().year + 1):
            for a, b in ((f"{y}-01-01", f"{y}-06-30"), (f"{y}-07-01", f"{y}-12-31")):
                p = RAW / "npm" / f"{pkg.replace('/', '_')}_{a}.json"
                try:
                    get(f"https://api.npmjs.org/downloads/range/{a}:{b}/{urllib.parse.quote(pkg, safe='@/')}", p, tries=2)
                    j = json.loads(p.read_text())
                except (RuntimeError, ValueError):
                    continue
                parts += [(d["day"], d["downloads"]) for d in j.get("downloads", [])]
        if parts:
            s = pd.Series({pd.Timestamp(d): v for d, v in parts}, dtype=float)
            s = s[s > 0]
            if len(s) > 500:
                out[f"{pkg}|{tic}"] = s
        else:
            print("npm missing", pkg)
    pd.DataFrame(out).sort_index().to_csv(OUT / "npm_daily.csv.gz", float_format="%.0f")


def boxoffice() -> None:
    rows = []
    for y in range(2000, pd.Timestamp.today().year + 1):
        p = get(f"https://www.boxofficemojo.com/weekend/by-year/{y}/", RAW / "bom" / f"{y}.html")
        t = pd.read_html(p)[0]
        for r in t.itertuples(index=False):
            m = re.match(r"([A-Za-z]{3}) (\d+)(?:-([A-Za-z]{3})? ?(\d+))?", str(r[0]))
            if not m:
                continue
            m1, d1, m2, d2 = m.groups()
            if d2 is None:
                d2, m2 = d1, m1
            m2 = m2 or m1
            end = pd.to_datetime(f"{m2} {d2} {y}", errors="coerce")
            g = pd.to_numeric(str(r[3]).replace("$", "").replace(",", ""), errors="coerce")
            rows.append({"end": end, "gross": g, "releases": r[5], "top": r[6]})
    d = pd.DataFrame(rows).dropna().sort_values("end")
    d.to_csv(OUT / "boxoffice_weekends.csv", index=False)


def billboard() -> None:
    p = get("https://raw.githubusercontent.com/utdata/rwd-billboard-data/main/data-out/hot-100-current.csv", RAW / "billboard.csv")
    d = pd.read_csv(p, usecols=["chart_week", "current_week", "title", "wks_on_chart", "last_week"])
    d["title"] = d["title"].fillna("").str.lower()
    d.to_csv(OUT / "billboard_titles.csv.gz", index=False)


def football_epl() -> None:
    rows = []
    for y in range(2000, pd.Timestamp.today().year + 1):
        s = f"{y % 100:02d}{(y + 1) % 100:02d}"
        try:
            p = get(f"https://www.football-data.co.uk/mmz4281/{s}/E0.csv", RAW / "football" / f"E0_{s}.csv", tries=2)
            d = pd.read_csv(p, encoding="latin-1", on_bad_lines="skip")
        except Exception:  # noqa: BLE001
            continue
        if "HomeTeam" not in d or "FTR" not in d:
            continue
        for r in d.to_dict("records"):
            odds = [(r.get(f"{b}H"), r.get(f"{b}D"), r.get(f"{b}A")) for b in ("B365", "PS", "BW", "IW", "WH", "VC", "Avg", "BbAv")]
            odds = [o for o in odds if all(pd.notna(v) and float(v) > 1 for v in o)]
            if not odds or pd.isna(r.get("FTR")):
                continue
            inv = [1 / float(v) for v in odds[0]]
            ph, pd_, pa = (v / sum(inv) for v in inv)
            rows.append({"date": pd.to_datetime(r["Date"], dayfirst=True, errors="coerce"), "res": r["FTR"], "ph": ph, "pd": pd_, "pa": pa})
    pd.DataFrame(rows).dropna().sort_values("date").to_csv(OUT / "epl_odds.csv", index=False, float_format="%.4f")


def nfl() -> None:
    p = get("https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv", RAW / "nfl_games.csv")
    d = pd.read_csv(p, usecols=["season", "game_type", "gameday", "away_team", "away_score", "home_team", "home_score", "spread_line"])
    d.to_csv(OUT / "nfl_games.csv.gz", index=False)


def lottery() -> None:
    """Powerball draws since 2010 (data.ny.gov): used only as a calibration placebo (numbers are random)."""
    p = get("https://data.ny.gov/resource/d6yy-54nr.json?$limit=5000&$order=draw_date", RAW / "powerball.json")
    d = pd.DataFrame(json.loads(p.read_text()))
    n = d["winning_numbers"].str.split().apply(lambda v: [int(x) for x in v[:5]])
    pd.DataFrame({"date": pd.to_datetime(d["draw_date"]).dt.normalize(), "sum": n.apply(sum),
                  "high": n.apply(lambda v: sum(x > 34 for x in v))}).to_csv(OUT / "powerball.csv", index=False)


def crypto() -> None:
    out = {}
    for c in CHARTS:
        p = get(f"https://api.blockchain.info/charts/{c}?timespan=all&sampled=false&format=json", RAW / "chain" / f"{c}.json")
        j = json.loads(p.read_text())["values"]
        out[c] = pd.Series({pd.to_datetime(v["x"], unit="s").normalize(): v["y"] for v in j}, dtype=float)
    pd.DataFrame(out).sort_index().to_csv(OUT / "chain_daily.csv", float_format="%.4f")
    p = get("https://api.alternative.me/fng/?limit=0&format=json", RAW / "fng.json")
    j = json.loads(p.read_text())["data"]
    pd.Series({pd.to_datetime(int(v["timestamp"]), unit="s").normalize(): float(v["value"]) for v in j}).sort_index() \
        .rename("fng").to_csv(OUT / "fng.csv")
    p = get("https://stablecoins.llama.fi/stablecoincharts/all", RAW / "stable.json")
    j = json.loads(p.read_text())
    pd.Series({pd.to_datetime(int(v["date"]), unit="s").normalize(): (v.get("totalCirculatingUSD") or {}).get("peggedUSD")
               for v in j}, dtype=float).sort_index().rename("stable").to_csv(OUT / "stablecoins.csv")


def calendar() -> None:
    from hijri_converter import Hijri
    from lunardate import LunarDate
    rows = []
    for y in range(1990, 2027):
        for hy in range(1410, 1450):
            g = Hijri(hy, 9, 1).to_gregorian()
            if g.year == y:
                rows.append({"event": "ramadan_start", "date": pd.Timestamp(g.year, g.month, g.day)})
                e = Hijri(hy, 10, 1).to_gregorian()
                rows.append({"event": "eid_fitr", "date": pd.Timestamp(e.year, e.month, e.day)})
        s = LunarDate(y, 1, 1).to_solar_date()
        rows.append({"event": "lunar_new_year", "date": pd.Timestamp(s.year, s.month, s.day)})
        if y in DIWALI:
            rows.append({"event": "diwali", "date": pd.Timestamp(f"{y}-{DIWALI[y]}")})
    pd.DataFrame(rows).sort_values("date").to_csv(OUT / "festival_dates.csv", index=False)


def prices9() -> None:
    syms = sorted(set(EXTRA_PX) | set(WIKI) | {v for v in NPM.values()})

    def one(s):
        f = OUT / f"px_{s.replace('^', '_').replace('=', '_')}.csv"
        if f.exists():
            return
        p = RAW / "px" / f"{s}.json"
        try:
            get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=0&period2=2000000000&interval=1d", p, tries=3)
            r = json.loads(p.read_text())["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
            df = pd.DataFrame({"adj": adj}, index=pd.to_datetime(r["timestamp"], unit="s").normalize()).dropna()
            df[~df.index.duplicated(keep="last")].round(6).to_csv(f)
        except (RuntimeError, KeyError, TypeError, IndexError, ValueError):
            print("no prices", s)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, syms))


def main() -> None:
    for f in (prices9, calendar, football_epl, nfl, billboard, boxoffice, lottery, crypto, npm, wiki):
        print("fetch9", f.__name__, flush=True)
        f()


if __name__ == "__main__":
    main()
