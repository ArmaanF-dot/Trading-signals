"""UK investment trusts: daily snapshot of price, net asset value and discount for every trust on the AIC's public
comparison page (theaic.co.uk), with its wind-up note. Yahoo drops trusts once they delist, so there is no free
history for trusts that were wound up; this builds one going forward. `backfill` tries to rebuild the past from
Internet Archive copies of the same page (run it on GitHub Actions: the archive is not reachable from everywhere).
Writes data/trusts/daily.csv.gz (and wayback.csv.gz for the backfill)."""
import html
import json
import re
import time
from pathlib import Path

import pandas as pd
import requests

URL = "https://www.theaic.co.uk/aic/find-compare-investment-companies"
UA = {"User-Agent": "Mozilla/5.0 (research script)"}
OUT = Path("data/trusts")
FIELDS = {"EPICCode": "epic", "Name": "name", "ISIN": "isin", "SectorName": "sector", "ClosingPrice": "price",
          "NAVFAIRCUM": "nav", "DiscFairCum": "discount", "Bid": "bid", "Ask": "ask", "MarketCap": "mcap",
          "AvgValTrd1M": "traded_1m", "TradedCCY": "ccy", "WindupProv": "windup"}
EXIT_WORDS = re.compile(r"wind-?down|winding[- ]up|wound up|liquidat|realisation of (?:its|the) (?:assets|portfolio)|administration", re.I)


def _companies(o) -> list[dict]:
    if isinstance(o, dict):
        if "EPICCode" in o and "ClosingPrice" in o:
            return [o]
        return [c for v in o.values() for c in _companies(v)]
    if isinstance(o, list):
        return [c for v in o for c in _companies(v)]
    return []


def parse(page: str) -> pd.DataFrame:
    """Rows for every trust in the page's embedded data (empty if the page has none)."""
    out = {}
    for m in re.finditer(r'<script type="application/json"[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        for c in _companies(data):
            row = {v: c.get(k) for k, v in FIELDS.items()}
            row["windup"] = html.unescape(str(row["windup"] or "")).replace("\n", " ").strip()
            row["exiting"] = bool(EXIT_WORDS.search(row["windup"])) and "continuation" not in row["windup"].lower()
            out[(row["epic"], row["isin"])] = row
    d = pd.DataFrame(out.values())
    for k in ("price", "nav", "discount", "bid", "ask", "mcap", "traded_1m"):
        if k in d:
            d[k] = pd.to_numeric(d[k], errors="coerce")
    return d


def _append(path: Path, new: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    old = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame()
    d = pd.concat([old, new.astype(str)], ignore_index=True).drop_duplicates(keys, keep="last")
    path.parent.mkdir(parents=True, exist_ok=True)
    d.sort_values(keys).to_csv(path, index=False)
    return d


def main() -> None:
    r = requests.get(URL, headers=UA, timeout=120)
    r.raise_for_status()
    d = parse(r.text)
    if len(d) < 100:
        raise RuntimeError(f"only {len(d)} trusts parsed: the page layout has probably changed")
    d.insert(0, "date", str(pd.Timestamp.today().date()))
    all_ = _append(OUT / "daily.csv.gz", d, ["date", "epic", "isin"])
    print(f"{len(d)} trusts today, {int(d['exiting'].sum())} flagged as exiting; {all_['date'].nunique()} days stored")
    print(d[d["exiting"]][["epic", "name", "price", "nav", "discount", "windup"]].to_string(index=False))


def backfill() -> None:
    """One Internet Archive copy per week, parsed with the same reader. Old page layouts simply give no rows."""
    cdx = requests.get("https://web.archive.org/cdx/search/cdx", timeout=180, headers=UA, params={
        "url": "theaic.co.uk/aic/find-compare-investment-companies*", "output": "json", "filter": "statuscode:200",
        "fl": "timestamp,original", "from": "2015", "limit": "20000"}).json()[1:]
    weeks = {}
    for ts, orig in cdx:
        weeks.setdefault(pd.Timestamp(ts[:8]).strftime("%G-%V"), (ts, orig))
    print(f"{len(cdx)} archive copies, {len(weeks)} weeks")
    parts, empty = [], 0
    for ts, orig in weeks.values():
        for i in range(3):
            try:
                page = requests.get(f"https://web.archive.org/web/{ts}id_/{orig}", headers=UA, timeout=120)
                break
            except requests.RequestException:
                time.sleep(10 * (i + 1))
        else:
            continue
        d = parse(page.text) if page.status_code == 200 else pd.DataFrame()
        if len(d) < 50:
            empty += 1
        else:
            d.insert(0, "date", str(pd.Timestamp(ts[:8]).date()))
            parts.append(d)
        time.sleep(1.5)
    print(f"weeks with data: {len(parts)}, without: {empty}")
    if parts:
        d = _append(OUT / "wayback.csv.gz", pd.concat(parts), ["date", "epic", "isin"])
        print(f"dates {d['date'].min()} to {d['date'].max()}, trusts {d['epic'].nunique()}, ever exiting {d[d['exiting'] == 'True']['epic'].nunique()}")


if __name__ == "__main__":
    main()
