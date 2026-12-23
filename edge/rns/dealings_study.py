"""Do UK shares beat the market after directors buy? Uses data/dealings/deals.csv.gz (edge/rns/dealings.py).

An event is a company-day with open-market director buys. Entry is the close of the announcement day (next trading day
if the notice came out after 16:00), so the trade can really be made. Value of a buy = shares x the notice's price (or that close). Returns are
price returns from Yahoo (dividends left out for every share alike) and are compared with (a) the FTSE 250 tracker
VMID.L and (b) "placebo" notices: director notices that are not purchases (awards, share plans, tax sales) in the same
quarter and the same liquidity band. Placebo companies must also still be priced on Yahoo today, so the comparison
shares the survivor bias of the buys. Costs: spread by liquidity band plus 0.5% stamp duty on entry."""
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from edge.rns.dealings import OUT

RAW = Path("data/wacky_raw/dealings_px")
UA = {"User-Agent": "Mozilla/5.0"}
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=1451606400&period2=2000000000&interval=1d"
HORIZONS = [5, 20, 60, 120, 250]
BANDS = {"micro": 0.05, "small": 0.025, "liquid": 0.008}  # round-trip spread by median daily turnover band
STAMP = 0.005
EXEC = r"chief exec|\bceo\b|chief financ|\bcfo\b|finance director|managing director|executive chair"
NONEXEC = r"non[- ]?exec"


def ticker(epic: str) -> str:
    e = epic.strip().rstrip(".").replace(".", "-")
    return e + ".L"


def prices(sym: str) -> pd.DataFrame | None:
    """Daily close and volume, pounds; None if Yahoo has no such share (delisted or renamed)."""
    path = RAW / (sym + ".json")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        for i in range(4):
            try:
                r = requests.get(YAHOO.format(s=sym), headers=UA, timeout=40)
                if r.status_code in (200, 404):
                    path.write_text(r.text if r.status_code == 200 else "{}")
                    break
            except requests.RequestException:
                pass
            time.sleep(3 * (i + 1))
        else:
            return None
        time.sleep(0.25)
    try:
        res = json.loads(path.read_text())["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        d = pd.DataFrame({"close": q["close"], "volume": q["volume"]},
                         index=pd.to_datetime(res["timestamp"], unit="s").normalize()).dropna(subset=["close"])
    except (KeyError, TypeError, IndexError, json.JSONDecodeError):
        return None
    cur = res["meta"].get("currency", "")
    if cur == "GBp":
        d["close"] /= 100
    elif cur != "GBP":
        d.attrs["foreign"] = True
    d = d[~d.index.duplicated()]
    d = d[d["close"] > 0]
    # drop single-day bad ticks (a 100x pence/pound slip that reverses the next day)
    r = d["close"].pct_change()
    bad = (r.abs() > 0.6) & (r.shift(-1).abs() > 0.35) & (np.sign(r) != np.sign(r.shift(-1)))
    return d[~bad] if len(d) > 300 or len(d[~bad]) > 30 else None


def stated(prices: str) -> float:
    """First price in the notice's price field, in pounds; nan if it carries no clear pound or pence mark."""
    m = re.search(r"(?:£|GBP)\s*(\d[\d,]*\.?\d*)|(\d[\d,]*\.?\d*)\s*(?:pence|p\b|GBX)", str(prices), re.I)
    if not m:
        return float("nan")
    return float(m.group(1).replace(",", "")) if m.group(1) else float(m.group(2).replace(",", "")) / 100


def load() -> pd.DataFrame:
    d = pd.read_csv(OUT / "deals.csv.gz", dtype=str).drop_duplicates(["url", "person", "nature", "shares", "prices"])
    d["when"] = pd.to_datetime(d["when"])
    d["shares"] = pd.to_numeric(d["shares"], errors="coerce").fillna(0)
    d["stated"] = d["prices"].map(stated)
    day = d["when"].dt.normalize()
    late = d["when"].dt.hour >= 16
    d["day"] = np.where(late, day + pd.offsets.BDay(1), day)
    d["day"] = pd.to_datetime(d["day"])
    role = d["role"].fillna("")
    d["exec"] = role.str.contains(EXEC, case=False) & ~role.str.contains(NONEXEC, case=False)
    return d


def events(d: pd.DataFrame, px: dict) -> pd.DataFrame:
    """One row per company-day and kind with entry price, value, liquidity band and forward returns."""
    bench = px["VMID.L"]["close"]
    rows = []
    for (epic, day, kind), g in d.groupby(["epic", "day", "kind"]):
        p = px.get(ticker(epic))
        if p is None:
            rows.append({"epic": epic, "day": day, "kind": kind, "priced": False})
            continue
        i = p.index.searchsorted(day)
        if i >= len(p) or (p.index[i] - day).days > 5 or i < 20:
            rows.append({"epic": epic, "day": day, "kind": kind, "priced": False})
            continue
        entry, c = p.index[i], p["close"].iloc[i]
        turn = (p["close"] * p["volume"]).iloc[max(0, i - 60):i].median()
        r = {"epic": epic, "day": entry, "kind": kind, "priced": True, "close": c,
             # the notice's own price if it is within a factor of three of the close (Yahoo closes are split-adjusted)
             "value": float((g["shares"] * g["stated"].where((g["stated"] / c).between(1 / 3, 3), c)).sum()), "people": g["person"].replace("", np.nan).nunique() or 1,
             "exec": bool(g["exec"].any()), "turnover": turn, "foreign": bool(p.attrs.get("foreign")),
             "band": "micro" if turn < 50_000 else "small" if turn < 1_000_000 else "liquid",
             "run_up": c / p["close"].iloc[i - 20] - 1}
        b0 = bench.index.searchsorted(entry)
        for h in HORIZONS:
            if i + h < len(p) and b0 + h < len(bench):
                r[f"r{h}"] = float(np.clip(p["close"].iloc[i + h] / c - 1, -1, 4))
                r[f"b{h}"] = bench.iloc[b0 + h] / bench.iloc[b0] - 1
        rows.append(r)
    return pd.DataFrame(rows)


def first_in(e: pd.DataFrame, gap: int = 30) -> pd.DataFrame:
    """Keep a company's first event in any `gap`-day stretch, so one buying spree counts once."""
    e = e.sort_values(["epic", "day"])
    keep, last = [], {}
    for idx, (epic, day) in zip(e.index, zip(e["epic"], e["day"])):
        if epic not in last or (day - last[epic]).days > gap:
            keep.append(idx)
            last[epic] = day
    return e.loc[keep]


def tstat(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


def line(name: str, s: pd.DataFrame, base: pd.DataFrame, h: int) -> dict:
    """Mean return of the events against the tracker and against placebo notices; t from quarterly averages."""
    s = s.dropna(subset=[f"r{h}"])
    if len(s) < 20:
        return {"signal": name, "days": h, "events": len(s)}
    q = s["day"].dt.to_period("Q")
    key = base.dropna(subset=[f"r{h}"]).assign(q=lambda x: x["day"].dt.to_period("Q")).groupby(["q", "band"])[f"r{h}"].mean()
    match = pd.Series([key.get((a, b), np.nan) for a, b in zip(q, s["band"])], index=s.index)
    cost = s["band"].map(BANDS) + STAMP
    ab, ap = s[f"r{h}"] - s[f"b{h}"], s[f"r{h}"] - match
    return {"signal": name, "days": h, "events": len(s), "mean": s[f"r{h}"].mean(), "median": s[f"r{h}"].median(),
            "vs_tracker": ab.mean(), "vs_placebo": ap.mean(), "t_placebo": tstat(ap.groupby(q).mean()),
            "beat_placebo": (ap.dropna() > 0).mean(), "net_vs_tracker": (ab - cost).mean(),
            "net_vs_placebo": (ap - cost).mean(), "t_net": tstat((ap - cost).groupby(q).mean())}


def signals(buys: pd.DataFrame) -> dict:
    b = buys[buys["value"] >= 2_000]
    recent = b.sort_values("day")
    # cluster: a second, different day of buying at the same company within 30 days
    prev = recent.groupby("epic")["day"].shift(1)
    cluster = recent[((recent["day"] - prev).dt.days <= 30) | (recent["people"] >= 2)]
    return {"any buy over £2k": first_in(b), "buy over £25k": first_in(b[b["value"] >= 25_000]),
            "buy over £100k": first_in(b[b["value"] >= 100_000]),
            "chief executive or finance chief, over £10k": first_in(b[b["exec"] & (b["value"] >= 10_000)]),
            "two or more buyers or repeat buying": first_in(cluster),
            "buy over £25k after a 15% fall in a month": first_in(b[(b["value"] >= 25_000) & (b["run_up"] <= -0.15)]),
            "buy over £25k, micro band": first_in(b[(b["value"] >= 25_000) & (b["band"] == "micro")]),
            "buy over £25k, small band": first_in(b[(b["value"] >= 25_000) & (b["band"] == "small")]),
            "buy over £25k, liquid band": first_in(b[(b["value"] >= 25_000) & (b["band"] == "liquid")])}


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    d = load()
    d = d[(d["kind"] != "sell")]
    syms = sorted({ticker(e) for e in d["epic"].unique()} | {"VMID.L"})
    px = {}
    for n, s in enumerate(syms):
        p = prices(s)
        if p is not None:
            px[s] = p
        if n % 200 == 0:
            print(f"prices {n}/{len(syms)}", flush=True)
    e = events(d, px)
    e.to_csv(OUT / "events.csv.gz", index=False)
    return d, e


def main() -> None:
    d, e = build()
    ok = e[e["priced"] & ~e["foreign"].fillna(False).astype(bool)]
    buys, base = ok[ok["kind"] == "buy"], first_in(ok[ok["kind"] == "other"])
    out = []
    for name, s in signals(buys).items():
        for h in HORIZONS:
            out.append(line(name, s, base, h))
            for label, part in (("2016-21", s[s["day"] < "2022-01-01"]), ("2022-26", s[s["day"] >= "2022-01-01"])):
                if h in (60, 250):
                    out.append(line(f"{name} [{label}]", part, base, h))
    res = pd.DataFrame(out)
    res.to_csv(OUT / "results.csv", index=False)
    pd.set_option("display.width", 250, "display.max_rows", 300, "display.float_format", "{:.3f}".format)
    print(res.to_string(index=False))
    miss = e.groupby("kind")["priced"].agg(["size", "mean"])
    print(miss)


if __name__ == "__main__":
    main()


TAKEOVER = r"scheme (?:of arrangement )?(?:becomes |is |now )?effective|scheme effective|court sanction|wholly unconditional|" \
           r"unconditional in all respects|compulsory acquisition|recommended (?:cash |final )?(?:offer|acquisition)|form 8"
FAILED = r"administrat|liquidat|winding[- ]up|insolven|receiver"
GONE = r"cancellation|delisting|de-listing"


def fate(headlines: pd.DataFrame) -> str:
    """What became of a company Yahoo no longer prices, from its last 50 announcement headlines."""
    if headlines.empty:
        return "unknown"
    if headlines["when"].max() >= pd.Timestamp.today() - pd.Timedelta(days=120):
        return "still reporting"
    h = " | ".join(headlines["headline"].head(30)).lower()
    if re.search(FAILED, h):
        return "failed"
    if re.search(TAKEOVER, h):
        return "taken over"
    return "left the market" if re.search(GONE, h) else "unknown"


def fates(epics: list[str]) -> pd.DataFrame:
    """Reads one public company page per unpriced company (cached in data/dealings/fates.csv)."""
    from edge.trusts.rns import parse
    path = OUT / "fates.csv"
    old = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame(columns=["epic", "fate", "last"])
    rows = old.to_dict("records")
    for e in sorted(set(epics) - set(old["epic"])):
        try:
            r = requests.get(f"https://www.investegate.co.uk/company/{e}", headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=40)
            h = parse(r.text) if r.status_code == 200 and "/company/" in r.url else parse("")
        except requests.RequestException:
            continue
        rows.append({"epic": e, "fate": fate(h), "last": str(h["when"].max().date()) if len(h) else ""})
        time.sleep(0.6)
    out = pd.DataFrame(rows)
    out.to_csv(path, index=False)
    return out
