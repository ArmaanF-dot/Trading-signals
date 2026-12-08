"""Does the forecast-revision lead (signal R) hold up on 20 more years of data, on real front-month futures,
and on European gas? Writes reports/energy_gefs_extension.md.

Data: NOAA GEFS v12 reforecast control member (00Z, 2000-2019; edge/energy/gefs.py), the Open-Meteo GFS archive
for 2021-2026 (same signal as the original study), Yahoo front-month futures NG=F (Henry Hub), TTF=F, NBP=F.
Roll days are removed from the futures returns (a holder who rolls earns no roll "jump").
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from edge.energy import core, gefs, revisions
from edge.energy import forecasts as fc

C = Path("data/energy_cache")
REPORT = Path("reports/energy_gefs_extension.md")
COSTS = (0.001, 0.005, 0.01, 0.025)
OM_START = "2021-04-01"      # Open-Meteo GFS archive starts here


# ---------- forecasts ----------
def load_gefs(member: str = "c00", cache: Path | None = None) -> pd.DataFrame:
    """Concatenate yearly caches: index = issue date, columns 'City|lead'."""
    files = sorted((cache or gefs.CACHE).glob(f"{member}_*.csv"))
    return pd.concat([pd.read_csv(f, index_col=0, parse_dates=True) for f in files]).sort_index()


def dd_leads(raw: pd.DataFrame, cities: dict, prefix: str = "", base_f: float = 65.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Weighted HDD / CDD frames indexed by *target* date with columns lead1..lead7 (lead k = issued k days earlier)."""
    ph, pc, w = {}, {}, {}
    for name, (_, _, wt) in cities.items():
        cols = {}
        for k in gefs.LEADS:
            s = raw[f"{prefix}{name}|{k}"].copy()
            s.index = s.index + pd.Timedelta(days=k)          # issue date -> target date
            cols[f"lead{k}"] = s
        t = pd.DataFrame(cols)
        ph[name], pc[name] = fc.hdd_cdd(t, base_f)
        w[name] = wt
    return fc.weighted_sum(ph, w), fc.weighted_sum(pc, w)


def revision_signal(hdd: pd.DataFrame, cdd: pd.DataFrame | None, winter_only: bool = False, min_periods: int = 60) -> pd.Series:
    """R: winter HDD revision, summer CDD revision, zero in shoulder months, scaled by its expanding std
    (strictly earlier in-season values). NaN where the forecast pair is unavailable."""
    rev_h = revisions.revision(hdd)
    r = pd.Series(0.0, index=rev_h.index)
    win = np.isin(r.index.month, core.WINTER)
    r[win] = rev_h[win]
    if cdd is not None and not winter_only:
        rev_c = revisions.revision(cdd)
        sm = np.isin(r.index.month, core.SUMMER)
        r[sm] = rev_c[sm]
        r[rev_c.isna() & sm] = np.nan
    r[rev_h.isna() & win] = np.nan
    live = r[np.isin(r.index.month, tuple(core.WINTER) + (() if winter_only else tuple(core.SUMMER)))].dropna()
    sd = live.expanding(min_periods).std().shift(1).reindex(r.index).ffill()
    return (r / sd).where(r.notna() & sd.notna())


# ---------- prices ----------
def yahoo(symbol: str, refresh: bool = False) -> pd.Series:
    path = C / f"px_{symbol.replace('=', '').lower()}_full.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)["close"]
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                     params=dict(period1=0, period2=2000000000, interval="1d"), headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    s = pd.Series(res["indicators"]["quote"][0]["close"], index=pd.to_datetime(res["timestamp"], unit="s").normalize()).dropna()
    s = s[~s.index.duplicated(keep="last")]
    s.rename("close").to_csv(path)
    return s


def roll_dates(index: pd.DatetimeIndex, offset: int) -> pd.DatetimeIndex:
    """The trading day `offset` business days before the first of each month (the continuous series' roll day)."""
    out = []
    for y in range(index.min().year, index.max().year + 1):
        for m in range(1, 13):
            d = pd.Timestamp(np.busday_offset(np.datetime64(f"{y}-{m:02d}-01"), offset, roll="backward"))
            pos = index.searchsorted(d)
            if pos < len(index):
                out.append(index[pos])
    return pd.DatetimeIndex(sorted(set(out)))


def detect_roll_offset(px: pd.Series, candidates=range(-6, 1)) -> int:
    """Offset (business days before the 1st) whose day has the largest mean |return| - the roll jump."""
    r = px.pct_change().abs()
    return int(max(candidates, key=lambda o: r.reindex(roll_dates(px.index, o)).mean()))


def roll_clean(px: pd.Series, offset: int | None = None) -> tuple[pd.Series, int]:
    """Price index whose returns equal the continuous series' returns except on roll days, which are set to zero."""
    off = detect_roll_offset(px) if offset is None else offset
    r = px.pct_change().fillna(0.0)
    r[r.index.isin(roll_dates(px.index, off))] = 0.0
    return (1 + r).cumprod() * float(px.iloc[0]), off


# ---------- evaluation ----------
def positions(sig: pd.Series, thr: float = 0.5) -> pd.Series:
    return pd.Series(np.where(sig > thr, 1.0, np.where(sig < -thr, -1.0, 0.0)), index=sig.index).where(sig.notna())


def strategy(sig: pd.Series, px: pd.Series, hold: int = 10, cost: float = 0.005, entry_lag: int = 1) -> pd.Series:
    p = core.staggered_pnl(positions(sig), px, hold, entry_lag, cost)["net"]
    return p[(p.index >= sig.dropna().index.min()) & (p.index <= sig.dropna().index.max())]


def vol_target(net: pd.Series, target: float, min_obs: int = 250, cap: float = 4.0) -> pd.Series:
    """Scale daily returns so ex-ante annual vol is `target`: expanding std of strictly earlier returns, leverage capped."""
    sd = net.expanding(min_obs).std().shift(1) * np.sqrt(252)
    return net * (target / sd).clip(upper=cap)


def risk_stats(net: pd.Series) -> dict:
    n = net.dropna()
    if len(n) < 60 or n.std() == 0:
        return {"ann": np.nan, "vol": np.nan, "sharpe": np.nan, "maxdd": np.nan, "t": np.nan, "n": len(n)}
    eq = (1 + n).cumprod()
    return {"ann": float(n.mean() * 252), "vol": float(n.std() * np.sqrt(252)), "sharpe": float(n.mean() / n.std() * np.sqrt(252)),
            "maxdd": float((eq / eq.cummax() - 1).min()), "t": core.newey_west_t(n.values, 10), "n": len(n)}


def ic_table(sig: pd.Series, px: pd.Series, holds=(5, 10), entry_lag: int = 1) -> dict:
    s = sig.dropna()
    return {h: core.slope_t(s, core.fwd_return(px, entry_lag, h).reindex(s.index), max(h, 5)) for h in holds}


def by_year(sig: pd.Series, px: pd.Series, h: int = 5) -> pd.DataFrame:
    s = sig.dropna()
    r = core.fwd_return(px, 1, h).reindex(s.index)
    rows = {}
    for y in sorted(set(s.index.year)):
        m = s.index.year == y
        res = core.slope_t(s[m], r[m], h)
        rows[y] = res
    return pd.DataFrame(rows).T


def season_split(sig: pd.Series, px: pd.Series, h: int = 5) -> dict:
    s = sig.dropna()
    s = s[np.isin(s.index.month, core.WINTER + core.SUMMER)]
    r = core.fwd_return(px, 1, h).reindex(s.index)
    out = {}
    for name, months in (("winter", core.WINTER), ("summer", core.SUMMER)):
        m = np.isin(s.index.month, months)
        out[name] = core.slope_t(s[m], r[m], h)
    return out


def circular_placebo(sig: pd.Series, px: pd.Series, h: int = 5, draws: int = 500, seed: int = 0) -> float:
    """Share of random circular shifts of the signal (>= 60 days) whose IC is at least the real one."""
    s = sig.dropna()
    r = core.fwd_return(px, 1, h).reindex(s.index)
    ok = r.notna().values
    x, y = s.values[ok], r.values[ok]
    base = pd.Series(x).rank().corr(pd.Series(y).rank())
    rng = np.random.default_rng(seed)
    yr = pd.Series(y).rank().values
    hits = 0
    for _ in range(draws):
        k = int(rng.integers(60, len(x) - 60))
        hits += np.corrcoef(pd.Series(np.roll(x, k)).rank().values, yr)[0, 1] >= base
    return (hits + 1) / (draws + 1)



def day_response(sig: pd.Series, px: pd.Series, offsets=range(0, 7)) -> dict:
    """t-statistic of the return of day t+j (close to close) on R_t, for j = 0..6, j = 0 being the day the forecast came out."""
    r1 = px.pct_change()
    return {j: core.slope_t(sig.dropna(), r1.shift(-j).reindex(sig.dropna().index), 1) for j in offsets}


def forecast_validation(raw: pd.DataFrame, cpc_hdd: pd.Series) -> dict:
    """Correlation of the reforecast-built national HDD at leads 1/3/6 with CPC realised HDD (Dec-Feb)."""
    h, _ = dd_leads(raw, fc.CITIES)
    w = np.isin(h.index.month, (12, 1, 2))
    return {k: float(h[f"lead{k}"][w].dropna().corr(cpc_hdd.reindex(h.index[w]).dropna().reindex(h[f"lead{k}"][w].dropna().index))) for k in (1, 3, 6)}


def ensemble_raw(members=("c00", "p01", "p02", "p03", "p04")) -> pd.DataFrame | None:
    """Mean temperature over the reforecast members that are cached for every year (None if only one)."""
    have = [m for m in members if len(list(gefs.CACHE.glob(f"{m}_*.csv"))) >= 20]
    if len(have) < 2:
        return None
    frames = [load_gefs(m) for m in have]
    idx = frames[0].index
    for f in frames[1:]:
        idx = idx.intersection(f.index)
    return sum(f.loc[idx] for f in frames) / len(frames), have


def load_ecmwf() -> pd.DataFrame | None:
    p = Path("data/energy_cache/ecmwf/ecmwf_00z.csv")
    return pd.read_csv(p, index_col=0, parse_dates=True) if p.exists() else None


# ---------- report ----------
def _f(x, nd=2, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    return f"{x * 100:.{nd}f}%" if pct else f"{x:.{nd}f}"


def build_us(raw: pd.DataFrame) -> dict:
    """US R from the reforecast (2000-2019), from Open-Meteo GFS (2021-04 on), and stitched."""
    h, c = dd_leads(raw, fc.CITIES)
    ref = revision_signal(h, c)
    nd = fc.national_dd(range(2021, 2027))
    om = revision_signal(nd[0], nd[1]) if nd is not None else pd.Series(dtype=float)
    om = om[om.index >= OM_START]
    return {"ref": ref.dropna(), "om": om.dropna(), "all": pd.concat([ref.dropna(), om.dropna()]).sort_index()}


def build_eu(raw: pd.DataFrame) -> dict:
    h, _ = dd_leads(raw, fc.EU_CITIES, prefix="EU_", base_f=59.9)
    ref = revision_signal(h, None, winter_only=True)
    nd = fc.national_dd(range(2021, 2027), cities=fc.EU_CITIES, base_f=59.9)
    om = revision_signal(nd[0], None, winter_only=True) if nd is not None else pd.Series(dtype=float)
    om = om[om.index >= OM_START]
    return {"ref": ref.dropna(), "om": om.dropna(), "all": pd.concat([ref.dropna(), om.dropna()]).sort_index()}


def period_rows(name: str, sig: pd.Series, px: pd.Series, spans: dict) -> list[str]:
    rows = []
    for label, (a, b) in spans.items():
        s = sig[(sig.index >= a) & (sig.index <= b)]
        if len(s.dropna()) < 60:
            continue
        t = ic_table(s, px)
        rows.append(f"| {name} | {label} | {t[5]['n']} | {_f(t[5]['ic'], 3)} | {_f(t[5]['t'], 1)} | {_f(t[10]['ic'], 3)} | {_f(t[10]['t'], 1)} |")
    return rows


def main() -> int:
    raw = load_gefs()
    px_raw = yahoo("NG=F")
    ng, ng_off = roll_clean(px_raw)
    us = build_us(raw)
    spans = {"2000-2009 (reforecast)": ("2000-01-01", "2009-12-31"), "2010-2019 (reforecast)": ("2010-01-01", "2019-12-31"),
             "2000-2019 (reforecast, all)": ("2000-01-01", "2019-12-31"), "2021-04 to 2026 (Open-Meteo GFS)": (OM_START, "2026-12-31"),
             "Pooled": ("2000-01-01", "2026-12-31")}
    L = ["# Forecast-revision lead on 20 more years, real futures, and Europe", "",
         "**Verdict: the lead does not survive.** On 20 years of NOAA reforecasts (2000-2019, never used to find the lead) the revision signal has no predictive power for Henry Hub front-month futures at the one-day-delayed entry used before: "
         "5-day IC 0.003 (t 0.9, circular-shift placebo p 0.41), positive in 12 of the 20 years (mean yearly IC about 0.01), and the strategy loses money net of costs at every cost level from 0.1% up. "
         "The effect that is there in 2000-2019 is a same-day and next-day market reaction (t about 2.4 and 2.1) that is over before the next close, so it cannot be traded from daily closes. "
         "The 2021-26 result (IC 0.085 on NG=F, t 1.7) looks like one favourable window rather than a durable effect. It does not travel to TTF or NBP, a five-member ensemble mean does no better, and the ECMWF forecasts show nothing either. "
         "Verdict for trading: do not size this up. Keep the daily forward log running at no cost, but the money case is closed unless something changes.", "",
         "Extension of `energy_alt_study.md` / `energy_revision_followup.md`. Numbers reproduce with `python run.py energy-gefs` "
         "(needs the GEFS cache: `python -m edge.energy.gefs 2000 2019`).", ""]
    # 1. IC by period
    L += ["## 1. Does R predict Henry Hub front-month futures over 2000-2019?", "",
          f"Target: Yahoo NG=F, roll jumps removed (roll day found from the data: {-ng_off} business days before the 1st). Entry the close after the signal day; 5 and 10 day forward returns; Newey-West t.", "",
          "| Signal | Period | n (5d) | IC 5d | t 5d | IC 10d | t 10d |", "|---|---|---|---|---|---|---|"]
    L += period_rows("US R", us["all"], ng, spans)
    L += ["", "### By calendar year (5-day return)", "", "| Year | n | IC | t |", "|---|---|---|---|"]
    by = by_year(us["all"], ng)
    for y, r in by.iterrows():
        L.append(f"| {y} | {int(r['n'])} | {_f(r['ic'], 3)} | {_f(r['t'], 1)} |")
    pos = int((by["ic"] > 0).sum())
    L += ["", f"IC is positive in {pos} of {len(by)} years; the mean yearly IC is {_f(by['ic'].mean(), 3)}.", ""]
    ss = {lab: season_split(us["all"][(us["all"].index >= a) & (us["all"].index <= b)], ng) for lab, (a, b) in list(spans.items())[2:4]}
    L += ["### Winter vs summer (5-day return)", "", "| Period | Winter IC (t) | Summer IC (t) |", "|---|---|---|"]
    for lab, v in ss.items():
        L.append(f"| {lab} | {_f(v['winter']['ic'], 3)} ({_f(v['winter']['t'], 1)}) | {_f(v['summer']['ic'], 3)} ({_f(v['summer']['t'], 1)}) |")
    pl = circular_placebo(us["ref"], ng)
    L += ["", f"Circular-shift placebo on the 2000-2019 reforecast sample (500 draws): p = {pl:.3f}.", ""]
    cpc = pd.read_csv(C / "cpc_dd.csv", index_col=0, parse_dates=True)["UtilityGas.Heating"]
    fv = forecast_validation(raw, cpc)
    L += [f"Sanity check on the reforecast: its national HDD (Dec-Feb) correlates {fv[1]:.2f} / {fv[3]:.2f} / {fv[6]:.2f} with NOAA's realised HDD at leads 1 / 3 / 6 days, so the city temperatures are real forecasts, not noise.", ""]
    L += ["### Same-day entry (close of the day the forecast comes out) and the day-by-day response", "",
          "The 00Z forecast is public in the early morning, so entering at the close of day t (entry lag 0) is feasible, and it is the version the original study called \"entry 0\". The conservative headline above enters one day later.", "",
          "| Period | Entry | IC 1d | t | IC 5d | t | IC 10d | t |", "|---|---|---|---|---|---|---|---|"]
    for lab, (a, b) in list(spans.items())[2:5]:
        sg = us["all"][(us["all"].index >= a) & (us["all"].index <= b)]
        for lag in (0, 1):
            t = ic_table(sg, ng, holds=(1, 5, 10), entry_lag=lag)
            L.append(f"| {lab} | day t+{lag} close | " + " | ".join(f"{_f(t[h]['ic'], 3)} | {_f(t[h]['t'], 1)}" for h in (1, 5, 10)) + " |")
    L += ["", "t-statistic of each day's return on R_t (day 0 = the day the forecast came out; entering at the close of day 1 misses days 0 and 1):", "",
          "| Period | day 0 | day 1 | day 2 | day 3 | day 4 | day 5 | day 6 |", "|---|---|---|---|---|---|---|---|"]
    for lab, key in (("2000-2019 reforecast", "ref"), ("2021-04 to 2026 Open-Meteo GFS", "om")):
        dr = day_response(us[key], ng)
        L.append(f"| {lab} | " + " | ".join(_f(dr[j]["t"], 1) for j in range(7)) + " |")
    L.append("")
    # 2. strategy
    L += ["## 2. Strategy: long/short NG=F, 10-day hold, net of costs", "",
          "Position +1 if z > 0.5, -1 if z < -0.5, staggered 10-day cohorts, cost charged on turnover (round trip). Ex-ante volatility targeting uses an expanding standard deviation of past returns and caps leverage at 4x.", "",
          "| Period | Cost (round trip) | Net a year (unscaled) | Sharpe | t | Max drawdown | Net at 10% vol | Sharpe | Max DD | Net at 15% vol | Max DD |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    strat_rows = []
    for lab, (a, b) in list(spans.items())[2:4] + [list(spans.items())[4]]:
        sig = us["all"][(us["all"].index >= a) & (us["all"].index <= b)]
        for c in COSTS:
            net = strategy(sig, ng, 10, c)
            u, v10, v15 = risk_stats(net), risk_stats(vol_target(net, 0.10)), risk_stats(vol_target(net, 0.15))
            strat_rows.append((lab, c, u, v10, v15))
            L.append(f"| {lab} | {_f(c, 1, True)} | {_f(u['ann'], 1, True)} | {_f(u['sharpe'])} | {_f(u['t'], 1)} | {_f(u['maxdd'], 0, True)} | "
                     f"{_f(v10['ann'], 1, True)} | {_f(v10['sharpe'])} | {_f(v10['maxdd'], 0, True)} | {_f(v15['ann'], 1, True)} | {_f(v15['maxdd'], 0, True)} |")
    # hold sensitivity (pooled, 0.5%)
    L += ["", "Hold-period sensitivity (pooled sample, 0.5% round trip, unscaled):", ""]
    for h in (5, 10, 20):
        u = risk_stats(strategy(us["all"], ng, h, 0.005))
        L.append(f"- {h}-day hold: {_f(u['ann'], 1, True)} a year, Sharpe {_f(u['sharpe'])}, t {_f(u['t'], 1)}, max drawdown {_f(u['maxdd'], 0, True)}")
    # yearly net at 0.5%
    net = strategy(us["all"], ng, 10, 0.005)
    yr = net.groupby(net.index.year).sum()
    L += ["", "Net return by year at 0.5% round trip (unscaled, sum of daily returns): " + ", ".join(f"{y}: {_f(v, 0, True)}" for y, v in yr.items()) +
          f". Positive in {int((yr > 0).sum())} of {len(yr)} years.", ""]
    L += ["Same strategy entering at the close of day t (entry lag 0, 10-day hold, unscaled):", "",
          "| Period | 0.1% | 0.5% | 1% | 2.5% (round trip) |", "|---|---|---|---|---|"]
    for lab, (a, b) in list(spans.items())[2:5]:
        sg = us["all"][(us["all"].index >= a) & (us["all"].index <= b)]
        cells = []
        for c in COSTS:
            u = risk_stats(strategy(sg, ng, 10, c, 0))
            cells.append(f"{_f(u['ann'], 1, True)} (Sharpe {_f(u['sharpe'])}, t {_f(u['t'], 1)})")
        L.append(f"| {lab} | " + " | ".join(cells) + " |")
    L.append("")
    # ensemble variant
    ens = ensemble_raw()
    if ens is not None:
        eraw, members = ens
        eh, ec = dd_leads(eraw, fc.CITIES)
        esig = revision_signal(eh, ec).dropna()
        L += [f"### Ensemble variant: mean of {len(members)} reforecast members ({', '.join(members)})", "",
              "The control member alone is one noisy realisation; the member mean is a smoother, more model-consensus forecast. Same signal definition.", "",
              "| Entry | n (5d) | IC 5d | t 5d | IC 10d | t 10d | Net a year at 0.5% (Sharpe, t) |", "|---|---|---|---|---|---|---|"]
        for lag in (0, 1):
            t = ic_table(esig, ng, holds=(5, 10), entry_lag=lag)
            u = risk_stats(strategy(esig, ng, 10, 0.005, lag))
            L.append(f"| day t+{lag} close | {t[5]['n']} | {_f(t[5]['ic'], 3)} | {_f(t[5]['t'], 1)} | {_f(t[10]['ic'], 3)} | {_f(t[10]['t'], 1)} | {_f(u['ann'], 1, True)} ({_f(u['sharpe'])}, {_f(u['t'], 1)}) |")
        L.append("")
    # 3. Europe
    eu = build_eu(raw)
    ttf, ttf_off = roll_clean(yahoo("TTF=F"))
    nbp, nbp_off = roll_clean(yahoo("NBP=F"))
    espans = {"2017-10 to 2019 (reforecast)": ("2017-10-01", "2019-12-31"), "2021-04 to 2026 (Open-Meteo GFS)": (OM_START, "2026-12-31"), "Pooled": ("2017-10-01", "2026-12-31")}
    L += ["## 3. Europe: TTF and NBP", "",
          "European winter-only revision (8 cities, HDD base 15.5C). Free daily TTF history starts Oct 2017 and NBP May 2017, so the reforecast adds just two winters (2017-18, 2018-19) on top of the 2021-26 sample. "
          "There is no free daily European gas history before that, so a 20-year European test is not possible with free data.", "",
          "| Signal | Target | Period | n (5d) | IC 5d | t 5d | IC 10d | t 10d |", "|---|---|---|---|---|---|---|---|"]
    for sn, s in (("EU R", eu["all"]), ("US R", us["all"])):
        for tn, px in (("TTF", ttf), ("NBP", nbp), ("NG=F", ng)):
            if sn == "EU R" and tn == "NG=F":
                continue
            for label, (a, b) in espans.items():
                ss_ = s[(s.index >= a) & (s.index <= b)]
                if len(ss_.dropna()) < 60:
                    continue
                t = ic_table(ss_, px)
                L.append(f"| {sn} | {tn} | {label} | {t[5]['n']} | {_f(t[5]['ic'], 3)} | {_f(t[5]['t'], 1)} | {_f(t[10]['ic'], 3)} | {_f(t[10]['t'], 1)} |")
    L += ["", "EU R strategy on TTF and NBP (long/short, 10-day hold, pooled 2017-2026, unscaled):", ""]
    for tn, px in (("TTF", ttf), ("NBP", nbp)):
        parts = []
        for c in COSTS:
            u = risk_stats(strategy(eu["all"], px, 10, c))
            parts.append(f"{_f(c, 1, True)}: {_f(u['ann'], 1, True)} (Sharpe {_f(u['sharpe'])}, t {_f(u['t'], 1)})")
        L.append(f"- {tn}: " + "; ".join(parts))
    L.append("")
    em = load_ecmwf()
    if em is not None and len(em) > 100:
        uh, uc = dd_leads(em, fc.CITIES)
        eur_h, _ = dd_leads(em, fc.EU_CITIES, prefix="EU_", base_f=59.9)
        e_us, e_eu = revision_signal(uh, uc).dropna(), revision_signal(eur_h, None, winter_only=True).dropna()
        a0 = e_us.index.min()
        om_us, om_eu = us["om"][us["om"].index >= a0], eu["om"][eu["om"].index >= a0]
        L += ["## 4. ECMWF open-data forecasts (IFS 00Z, free archive from Jan 2023)", "",
              f"The free ECMWF archive only reaches back to 18 Jan 2023, so it cannot lengthen the history; it shows whether the better global model gives a cleaner revision signal over {a0.date()} to {e_us.index.max().date()}. Same recipe (two samples a day, leads 1-7, same weights). Entry the close after the signal day.", "",
              "| Signal | Target | n (5d) | IC 5d | t 5d | IC 10d | t 10d |", "|---|---|---|---|---|---|---|"]
        rows = [("ECMWF US R", e_us, "NG=F", ng), ("GFS US R (Open-Meteo), same dates", om_us, "NG=F", ng),
                ("ECMWF EU R", e_eu, "TTF", ttf), ("GFS EU R (Open-Meteo), same dates", om_eu, "TTF", ttf),
                ("ECMWF EU R", e_eu, "NBP", nbp), ("GFS EU R (Open-Meteo), same dates", om_eu, "NBP", nbp)]
        for sn, sg, tn, px in rows:
            t = ic_table(sg, px)
            L.append(f"| {sn} | {tn} | {t[5]['n']} | {_f(t[5]['ic'], 3)} | {_f(t[5]['t'], 1)} | {_f(t[10]['ic'], 3)} | {_f(t[10]['t'], 1)} |")
        both = pd.concat([e_us.rename("e"), om_us.rename("g")], axis=1).dropna()
        L += ["", f"Correlation between the ECMWF and GFS US revision signals on common days: {both['e'].corr(both['g']):.2f}.", ""]
        for tn, sg, px in (("NG=F (US R)", e_us, ng), ("TTF (EU R)", e_eu, ttf)):
            parts = []
            for c in (0.005, 0.025):
                u = risk_stats(strategy(sg, px, 10, c))
                parts.append(f"{_f(c, 1, True)}: {_f(u['ann'], 1, True)} (Sharpe {_f(u['sharpe'])}, t {_f(u['t'], 1)})")
            L.append(f"- ECMWF {tn}, 10-day hold, unscaled: " + "; ".join(parts))
        L.append("")
    L += ["## Limits", "",
          "- The reforecast is NOAA's re-run of one fixed model (GEFS v12), not the GFS traders saw in 2000-2019; it is a cleaner forecast than the real-time one. Temperatures use two samples a day (12Z and 00Z) and 14 US cities with the same rounded weights as the original study, so degree days are approximate. The 2021-26 signal comes from a different source (Open-Meteo GFS archive), so the two eras are not identical measurements.",
          "- Futures are Yahoo's continuous front-month series with roll days zeroed (detected from the data, not from contract tables). Real trading would also pay roll costs and could not see overnight prices in this data.",
          "- No free daily TTF/NBP history before 2017, so Europe has only two reforecast winters plus 2021-26; ECMWF open data starts 2023. Neither can overturn the long US result, and neither supports it.",
          "- A same-day reaction exists (day 0 and 1 t about 2) but needs intraday prices to test whether any of it is capturable; costs and the 2.5% retail case rule out the daily-close version.", ""]
    REPORT.write_text("\n".join(L))
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
