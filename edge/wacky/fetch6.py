"""Data for batch 6 (non-weather, all free and public, no personal data): football results with bookmaker odds
(football-data.co.uk), international match results (martj42/international_results on GitHub), Hacker News story
counts (Algolia HN API), 8-K item codes (SEC submissions JSON), US Treasury daily statement withheld taxes and
Treasury auction results (fiscaldata.treasury.gov). Raw -> data/wacky_raw, processed -> data/wacky_cache."""
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from edge.wacky.fetch import OUT, RAW, get
from edge.wacky.fetch5 import SEC_UA, sec_get

# league code -> listed clubs (football-data team name -> Yahoo ticker, home index)
CLUBS = {"E0": {"Man United": ("MANU", "^GSPC")},  # MANU lists in New York
         "SC0": {"Celtic": ("CCP.L", "^FTMC")},
         "D1": {"Dortmund": ("BVB.DE", "^GDAXI")},
         "I1": {"Juventus": ("JUVE.MI", "FTSEMIB.MI"), "Lazio": ("SSL.MI", "FTSEMIB.MI"), "Roma": ("ASR.MI", "FTSEMIB.MI")},
         "N1": {"Ajax": ("AJAX.AS", "^AEX")},
         "P1": {"Benfica": ("SLBEN.LS", "PSI20.LS"), "Porto": ("FCP.LS", "PSI20.LS"), "Sp Lisbon": ("SCP.LS", "PSI20.LS")}}
NATIONS = {"England": "^FTSE", "Germany": "^GDAXI", "France": "^FCHI", "Italy": "FTSEMIB.MI", "Spain": "^IBEX",
           "Netherlands": "^AEX", "Brazil": "^BVSP", "Argentina": "^MERV", "Mexico": "^MXX", "Portugal": "PSI20.LS",
           "Belgium": "^BFX", "Switzerland": "^SSMI", "Sweden": "^OMX", "Denmark": "^OMXC25", "Japan": "^N225",
           "South Korea": "^KS11", "United States": "^GSPC", "Australia": "^AXJO", "Chile": "^IPSA", "Turkey": "XU100.IS",
           "Poland": "WIG20.WA", "Norway": "OBX.OL", "Austria": "^ATX", "Greece": "GD.AT", "Colombia": "^COLCAP"}
# Hacker News query -> ticker (large tech names with distinctive names)
HN = {"Nvidia": "NVDA", "AMD": "AMD", "Intel": "INTC", "Apple": "AAPL", "Microsoft": "MSFT", "Google": "GOOGL",
      "Amazon": "AMZN", "Facebook": "META", "Netflix": "NFLX", "Tesla": "TSLA", "Oracle": "ORCL", "Salesforce": "CRM",
      "Adobe": "ADBE", "IBM": "IBM", "Cisco": "CSCO", "Qualcomm": "QCOM", "Twitter": "TWTR", "Uber": "UBER",
      "Airbnb": "ABNB", "Shopify": "SHOP", "Spotify": "SPOT", "Dropbox": "DBX", "Cloudflare": "NET", "Snowflake": "SNOW",
      "Palantir": "PLTR", "GitLab": "GTLB", "MongoDB": "MDB", "Twilio": "TWLO", "Atlassian": "TEAM", "Zoom": "ZM",
      "Coinbase": "COIN", "Roblox": "RBLX", "Unity": "U", "DigitalOcean": "DOCN", "Datadog": "DDOG", "Okta": "OKTA",
      "Square": "SQ", "PayPal": "PYPL", "eBay": "EBAY", "Yahoo": "YHOO", "Snap": "SNAP", "Pinterest": "PINS",
      "Reddit": "RDDT", "Broadcom": "AVGO", "Micron": "MU", "Arm Holdings": "ARM", "Supermicro": "SMCI", "Akamai": "AKAM",
      "Fastly": "FSLY", "VMware": "VMW", "Red Hat": "RHT", "Box": "BOX", "Etsy": "ETSY", "Zillow": "Z", "Lyft": "LYFT",
      "DoorDash": "DASH", "Robinhood": "HOOD", "Rivian": "RIVN", "Peloton": "PTON", "Intuit": "INTU"}
FD = "https://www.football-data.co.uk/mmz4281/{s}/{lg}.csv"
FISCAL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting"


def football() -> None:
    rows = []
    for y in range(2000, pd.Timestamp.today().year + 1):
        s = f"{y % 100:02d}{(y + 1) % 100:02d}"
        for lg, clubs in CLUBS.items():
            p = RAW / "football" / f"{lg}_{s}.csv"
            try:
                get(FD.format(s=s, lg=lg), p, tries=2)
                d = pd.read_csv(p, encoding="latin-1", on_bad_lines="skip")
            except Exception:  # noqa: BLE001 - missing seasons are fine
                continue
            if "HomeTeam" not in d:
                continue
            for team in clubs:
                for side, opp in (("H", "A"), ("A", "H")):
                    col = "HomeTeam" if side == "H" else "AwayTeam"
                    g = d[d[col] == team]
                    for r in g.itertuples(index=False):
                        r = r._asdict()
                        odds = [(r.get(f"{b}H"), r.get(f"{b}D"), r.get(f"{b}A")) for b in ("B365", "PS", "BW", "IW", "WH", "VC", "Avg", "BbAv")]
                        odds = [o for o in odds if all(pd.notna(v) and float(v) > 1 for v in o)]
                        if not odds or pd.isna(r.get("FTR")):
                            continue
                        inv = [1 / float(v) for v in odds[0]]
                        ph, pd_, pa = (v / sum(inv) for v in inv)
                        pw, pl = (ph, pa) if side == "H" else (pa, ph)
                        res = r["FTR"]
                        pts = 3 if res == side else (1 if res == "D" else 0)
                        rows.append({"date": pd.to_datetime(r["Date"], dayfirst=True, errors="coerce"), "league": lg, "team": team,
                                     "ticker": clubs[team][0], "index": clubs[team][1], "pts": pts, "exp_pts": 3 * pw + pd_})
    f = pd.DataFrame(rows).dropna(subset=["date"])
    f["surprise"] = f["pts"] - f["exp_pts"]
    f.sort_values("date").to_csv(OUT / "football_clubs.csv", index=False, float_format="%.4f")


def nations() -> None:
    p = get("https://raw.githubusercontent.com/martj42/international_results/master/results.csv", RAW / "football" / "intl.csv")
    d = pd.read_csv(p)
    d = d[d["tournament"].isin(["FIFA World Cup", "UEFA Euro", "Copa América"]) & (d["date"] >= "1990-01-01")]
    d.to_csv(OUT / "intl_tournament_matches.csv", index=False)


def hn() -> None:
    def one(q):
        out = []
        for y in range(2007, pd.Timestamp.today().year + 1):
            a, b = int(pd.Timestamp(y, 1, 1).timestamp()), int(pd.Timestamp(y + 1, 1, 1).timestamp())
            for page in range(5):
                p = RAW / "hn" / f"{q.replace(' ', '_')}_{y}_{page}.json"
                u = ("https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(
                    {"query": f'"{q}"', "tags": "story", "hitsPerPage": 1000, "page": page,
                     "numericFilters": f"created_at_i>={a},created_at_i<{b},points>=50",
                     "restrictSearchableAttributes": "title", "attributesToRetrieve": "created_at_i,points"}))
                try:
                    get(u, p, tries=3)
                    j = json.loads(p.read_text())
                except (RuntimeError, ValueError):
                    break
                out += [(q, h["created_at_i"], h.get("points", 0)) for h in j.get("hits", [])]
                if page + 1 >= j.get("nbPages", 0):
                    break
        return out
    with ThreadPoolExecutor(4) as ex:
        rows = [r for part in ex.map(one, HN) for r in part]
    h = pd.DataFrame(rows, columns=["query", "ts", "points"])
    h["date"] = pd.to_datetime(h["ts"], unit="s").dt.normalize()
    h["ticker"] = h["query"].map(HN)
    h.drop(columns="ts").to_csv(OUT / "hn_stories.csv", index=False)


def eightk() -> None:
    """8-K item codes from SEC submissions JSON for every ticker in the batch 5 event table."""
    e = pd.read_csv(OUT / "edgar_event_returns.csv.gz", usecols=["ticker", "cik"]).drop_duplicates("cik")
    def one(r):
        cik, tic = int(r[0]), r[1]
        p = RAW / "subs" / f"{cik}.json"
        try:
            sec_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", p)
            j = json.loads(p.read_text())
        except (RuntimeError, ValueError, requests.RequestException):
            return []
        rec = [j["filings"]["recent"]]
        for f in j["filings"].get("files", []):
            q = RAW / "subs" / f["name"]
            try:
                sec_get(f"https://data.sec.gov/submissions/{f['name']}", q)
                rec.append(json.loads(q.read_text()))
            except (RuntimeError, ValueError, requests.RequestException):
                pass
        out = []
        for x in rec:
            for form, date, items in zip(x["form"], x["filingDate"], x.get("items", [""] * len(x["form"]))):
                if form == "8-K" and items:
                    out.append((tic, cik, date, items))
        return out
    with ThreadPoolExecutor(6) as ex:
        rows = [r for part in ex.map(one, e[["cik", "ticker"]].itertuples(index=False)) for r in part]
    pd.DataFrame(rows, columns=["ticker", "cik", "date", "items"]).to_csv(OUT / "eightk_items.csv.gz", index=False, compression="gzip")


def withheld() -> None:
    rows = []
    for y in range(2005, pd.Timestamp.today().year + 1):
        p = RAW / "fiscal" / f"dts_{y}.json"
        u = (f"{FISCAL}/dts/deposits_withdrawals_operating_cash?page%5Bsize%5D=10000&fields=record_date,transaction_catg,"
             f"transaction_today_amt&filter=record_date:gte:{y}-01-01,record_date:lte:{y}-12-31,transaction_type:eq:Deposits")
        try:
            get(u, p, tries=3)
            rows += [x for x in json.loads(p.read_text())["data"] if "ithheld" in x["transaction_catg"]]
        except (RuntimeError, ValueError, KeyError):
            continue
    d = pd.DataFrame(rows)
    d["amt"] = pd.to_numeric(d["transaction_today_amt"], errors="coerce")
    d = d.groupby("record_date")["amt"].sum().rename("withheld").reset_index().rename(columns={"record_date": "date"})
    d.to_csv(OUT / "dts_withheld.csv", index=False)


def auctions() -> None:
    p = RAW / "fiscal" / "auctions.json"
    get(f"{FISCAL}/od/auctions_query?page%5Bsize%5D=10000&filter=auction_date:gte:2005-01-01&sort=auction_date"
        "&fields=auction_date,security_type,original_security_term,bid_to_cover_ratio,primary_dealer_accepted,"
        "total_accepted,inflation_index_security", p)
    d = pd.DataFrame(json.loads(p.read_text())["data"]).replace("null", None)
    d = d[d["security_type"].isin(["Note", "Bond"])]
    d.to_csv(OUT / "treasury_auctions.csv", index=False)


def prices6() -> None:
    from edge.wacky.fetch5 import prices5
    syms = {t for c in CLUBS.values() for t, _ in c.values()} | {i for c in CLUBS.values() for _, i in c.values()}
    syms |= set(NATIONS.values()) | set(HN.values()) | {"QQQ", "TLT", "IEF", "IWM", "SPY"}
    prices5(sorted(syms))


def main() -> None:
    for f in (football, nations, hn, withheld, auctions, prices6, eightk):
        t = time.time()
        f()
        print(f.__name__, f"{time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
