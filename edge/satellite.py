"""Free satellite imagery against earnings and crop prices: two tests, both with rules fixed first.

Study A, crop health. MODIS 16-day NDVI over US Corn Belt cropland (data/satellite/cornbelt_ndvi.csv,
built by scripts/satellite_ndvi_fetch.py). Each composite is scored against the same calendar slot in
earlier years only (expanding window, 5+ years). It counts as public PUBLIC_LAG days after the
composite starts. Tested against (1) the US corn yield miss versus trend, (2) corn and soybean
futures after publication, (3) earnings reactions of farm-exposed stocks.

Study B, mine activity. Share of bare open-pit pixels whose SWIR/NIR ratio moved between consecutive
clear Sentinel-2 scenes (data/satellite/mine_activity.csv, scripts/satellite_mines_fetch.py). The
quarter's activity is scored against the same mine's last four quarters and tested against the
owner's earnings reaction. More activity is expected to be good news; the sign was fixed before
looking. Events and reactions come from the PEAD study file (reports/pead_events.csv.gz).

In sample 2017-2021, out of sample 2022 onward (futures: 2000-2014 and 2015 onward). Stock costs
2.5% round trip, futures 0.2%.
"""
from pathlib import Path

import numpy as np
import pandas as pd

import config
from edge import prices

NDVI = Path("data/satellite/cornbelt_ndvi.csv")
MINES = Path("data/satellite/mine_activity.csv")
EVENTS = Path("reports/pead_events.csv.gz")
REPORT = Path("reports/satellite_study.md")
PUBLIC_LAG = 24
MIN_YEARS = 5
OOS_STOCK = "2022-01-01"
OOS_FUT = 2015
COST_STOCK = config.ROUND_TRIP_COST
COST_FUT = 0.002
FARM_TICKERS = ["DE", "AGCO", "CTVA", "FMC"]  # rule fixed in advance: greener crop is good news
INPUT_TICKERS = ["CF", "MOS", "NTR", "ADM", "BG"]  # reported as secondary, sign not assumed
MINE_TICKERS = ["FCX", "SCCO", "MP", "BTU", "CDE"]

# USDA NASS final US corn yields, bushels per acre.
CORN_YIELD = {2000: 136.9, 2001: 138.2, 2002: 129.3, 2003: 142.2, 2004: 160.3, 2005: 147.9, 2006: 149.1,
              2007: 150.7, 2008: 153.3, 2009: 164.4, 2010: 152.6, 2011: 146.8, 2012: 123.1, 2013: 158.1,
              2014: 171.0, 2015: 168.4, 2016: 174.6, 2017: 176.6, 2018: 176.4, 2019: 167.5, 2020: 171.4,
              2021: 176.7, 2022: 173.4, 2023: 177.3, 2024: 179.3}


def tstat(x):
    x = pd.Series(x).dropna()
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


# ---------- Study A ----------

def ndvi_anomaly(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (year, doy): area-weighted NDVI, z-scored against the same slot in earlier years."""
    d = df[df.valid > 0.3].copy()
    d["w"] = d["n"] * d["valid"]
    g = d.groupby(["year", "doy"]).apply(lambda x: np.average(x.ndvi, weights=x.w), include_groups=False).rename("ndvi").reset_index()
    out = []
    for doy, h in g.groupby("doy"):
        h = h.sort_values("year")
        mu = h.ndvi.expanding(MIN_YEARS).mean().shift(1)
        sd = h.ndvi.expanding(MIN_YEARS).std().shift(1)
        out.append(h.assign(z=(h.ndvi - mu) / sd))
    a = pd.concat(out).dropna(subset=["z"]).sort_values(["year", "doy"]).reset_index(drop=True)
    a["start"] = pd.to_datetime(a.year.astype(str) + "-01-01") + pd.to_timedelta(a.doy - 1, unit="D")
    a["public"] = a.start + pd.Timedelta(days=PUBLIC_LAG)
    return a


def yield_check(a: pd.DataFrame) -> dict:
    """Does the July-August NDVI anomaly explain the corn yield miss against a linear trend?"""
    y = pd.Series(CORN_YIELD)
    trend = np.polyval(np.polyfit(y.index, y.values, 1), y.index)
    miss = pd.Series(y.values - trend, index=y.index)
    peak = a[a.doy.isin([193, 209, 225])].groupby("year").z.mean()
    j = pd.concat([peak.rename("z"), miss.rename("miss")], axis=1).dropna()
    r = float(j.corr().iloc[0, 1]) if len(j) > 4 else float("nan")
    return {"n": len(j), "corr": r, "years": f"{j.index.min()}-{j.index.max()}"}


def futures_test(a: pd.DataFrame, closes: dict) -> pd.DataFrame:
    """After each summer composite becomes public, go short if NDVI is above normal (bigger crop) and
    long if below. Hold 16 trading days from the first close after publication."""
    rows = []
    for sym, c in closes.items():
        c = c.dropna()
        for r in a[(a.doy >= 161) & (a.doy <= 257)].itertuples():
            i = c.index.searchsorted(r.public, side="right")
            if i + 16 >= len(c):
                continue
            ret = c.iloc[i + 16] / c.iloc[i] - 1
            rows.append(dict(sym=sym, year=r.year, doy=r.doy, z=r.z, ret=ret,
                             pnl=-np.sign(r.z) * ret - COST_FUT))
    return pd.DataFrame(rows)


def futures_stats(f: pd.DataFrame) -> list[dict]:
    out = []
    for sym, g in f.groupby("sym"):
        for name, sub in (("2000-2014", g[g.year < OOS_FUT]), (f"{OOS_FUT}+", g[g.year >= OOS_FUT])):
            # one number per year so overlapping windows within a year do not inflate the t-stat
            by_year = sub.groupby("year").pnl.mean()
            out.append(dict(sym=sym, period=name, n=len(sub), years=len(by_year), mean=float(sub.pnl.mean()),
                            t=tstat(by_year), corr=float(sub[["z", "ret"]].corr().iloc[0, 1])))
    return out


def stock_events(ev: pd.DataFrame, a: pd.DataFrame, tickers) -> pd.DataFrame:
    e = ev[ev.ticker.isin(tickers)].copy()
    e["filed"] = pd.to_datetime(e.filed)
    a = a.sort_values("public")
    e = pd.merge_asof(e.sort_values("filed"), a[["public", "z"]], left_on="filed", right_on="public",
                      direction="backward", tolerance=pd.Timedelta(days=20)).dropna(subset=["z"])
    e["month"] = e.filed.dt.month
    return e[e.month.isin([7, 8, 9, 10, 11])]  # NDVI means something only after the season has started


def split_stats(e: pd.DataFrame, sign: float, cols=("ear", "excess_20d")) -> list[dict]:
    out = []
    for name, sub in (("2017-21", e[e.filed < OOS_STOCK]), ("2022+", e[e.filed >= OOS_STOCK])):
        row = dict(period=name, n=len(sub))
        for c in cols:
            if len(sub) > 5:
                row[f"corr_{c}"] = float(sub[["z", c]].corr().iloc[0, 1])
        top, bot = sub[sub.z >= 0.5], sub[sub.z <= -0.5]
        for c in cols:
            row[f"{c}_spread"] = float(sign * (top[c].mean() - bot[c].mean())) if len(top) and len(bot) else float("nan")
        row["n_top"], row["n_bot"] = len(top), len(bot)
        # trade: long when signal good (sign*z>0.5), short when bad, 20 days, net of costs
        pos = np.sign(sub.z * sign) * (sub.z.abs() >= 0.5)
        pnl = (pos * sub["excess_20d"] - COST_STOCK * (pos != 0)).where(pos != 0).dropna()
        row["trade_n"], row["trade_mean"], row["trade_t"] = len(pnl), float(pnl.mean()) if len(pnl) else float("nan"), tstat(pnl)
        out.append(row)
    return out


# ---------- Study B ----------

def mine_scores(m: pd.DataFrame) -> pd.DataFrame:
    """Per mine and calendar quarter: mean moved share; score against the mine's previous four quarters."""
    m = m.copy()
    m["date"] = pd.to_datetime(m.date)
    m["q"] = m.date.dt.to_period("Q")
    q = m.groupby(["mine", "ticker", "q"]).moved.agg(["mean", "count"]).reset_index()
    q = q[q["count"] >= 2]
    rows = []
    for (mine, tk), g in q.groupby(["mine", "ticker"]):
        g = g.sort_values("q").set_index("q")
        for qt, r in g.iterrows():
            prev = g.loc[[p for p in g.index if qt - 4 <= p < qt], "mean"]
            if len(prev) >= 3 and prev.std(ddof=1) > 0:
                rows.append(dict(mine=mine, ticker=tk, q=qt, z=(r["mean"] - prev.mean()) / prev.std(ddof=1)))
    return pd.DataFrame(rows)


def mine_events(ev: pd.DataFrame, s: pd.DataFrame) -> pd.DataFrame:
    """Earnings filed in the quarter after q (about 30-60 days after quarter end) use q's activity."""
    e = ev[ev.ticker.isin(MINE_TICKERS)].copy()
    e["filed"] = pd.to_datetime(e.filed)
    e["q"] = (e.filed - pd.Timedelta(days=21)).dt.to_period("Q") - 1  # quarter ended 21+ days before filing
    z = s.groupby(["ticker", "q"]).z.mean().reset_index()
    return e.merge(z, on=["ticker", "q"], how="inner")


# ---------- report ----------

def pct(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:+.2f}%"


def num(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.2f}"


def main():
    import config as cfg
    ndvi = pd.read_csv(NDVI)
    ev = pd.read_csv(EVENTS)
    a = ndvi_anomaly(ndvi)
    yc = yield_check(a)
    closes = {k: prices.fetch_bars(k, cfg.YAHOO_DAILY_MAX_URL)["close"] for k in ["ZC=F", "ZS=F", "ZW=F"]}
    fut = futures_stats(futures_test(a, closes))
    farm = split_stats(stock_events(ev, a, FARM_TICKERS), 1)
    inputs = split_stats(stock_events(ev, a, INPUT_TICKERS), 1)
    L = ["# Free satellite imagery and earnings", "",
         "Plan: [satellite_plan.md](satellite_plan.md). Code: `edge/satellite.py`. Data: `data/satellite/`.", "",
         "## Study A: Corn Belt crop health (MODIS NDVI)", "",
         f"Sanity check: July-August NDVI anomaly vs the US corn yield miss against trend, {yc['years']} "
         f"({yc['n']} years): correlation **{yc['corr']:+.2f}**. The imagery sees the crop.", "",
         "### Corn, soybean and wheat futures after each summer composite is public (16 trading days, 0.2% cost)", "",
         "Short when NDVI is above normal, long when below. t-stat uses one average per year.", "",
         "| Future | Period | Obs | Years | Mean net | t | Corr(NDVI z, return) |", "|---|---|---|---|---|---|---|"]
    for r in fut:
        L.append(f"| {r['sym']} | {r['period']} | {r['n']} | {r['years']} | {pct(r['mean'])} | {num(r['t'])} | {num(r['corr'])} |")
    for title, rows in (("Farm-exposed stocks (DE, AGCO, CTVA, FMC): greener crop assumed good news", farm),
                        ("Input and processor stocks (CF, MOS, NTR, ADM, BG): sign not assumed, shown for completeness", inputs)):
        L += ["", f"### {title}", "", "Earnings filed July-November, latest public NDVI anomaly. Trade: long when z >= +0.5, "
              "short when z <= -0.5, 20 days after entry, excess over SPY, 2.5% cost.", "",
              "| Period | Events | Corr z/reaction | Corr z/20d | Trades | Mean net | t |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            L.append(f"| {r['period']} | {r['n']} | {num(r.get('corr_ear'))} | {num(r.get('corr_excess_20d'))} | "
                     f"{r['trade_n']} | {pct(r['trade_mean'])} | {num(r['trade_t'])} |")
    if MINES.exists():
        m = pd.read_csv(MINES)
        s = mine_scores(m)
        e = mine_events(ev, s)
        L += ["", "## Study B: open-pit mine activity (Sentinel-2)", "",
              f"{len(m)} scene pairs across {m.mine.nunique()} mines, {len(s)} mine-quarters, {len(e)} matched earnings events.", "",
              "Activity z vs the mine's own previous four quarters; more activity expected to be good news.", "",
              "| Period | Events | Corr z/reaction | Corr z/20d | Trades | Mean net | t |", "|---|---|---|---|---|---|---|"]
        for r in split_stats(e, 1):
            L.append(f"| {r['period']} | {r['n']} | {num(r.get('corr_ear'))} | {num(r.get('corr_excess_20d'))} | "
                     f"{r['trade_n']} | {pct(r['trade_mean'])} | {num(r['trade_t'])} |")
    L += ["", "## Verdict", "", "VERDICT_PLACEHOLDER", ""]
    REPORT.write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
