"""Runs the weather / storage / grid alt-data study for US natural gas and writes reports/energy_alt_study.md.

Signals (all pre-specified, none tuned on returns):
  W  realised gas-weighted weather anomaly, trailing 7 days (HDD in Nov-Mar, CDD in Jun-Aug)
  R  day-over-day revision of the 6-day-ahead forecast degree days (archived GFS, 2021-04 on)
  A  7-day-ahead forecast anomaly vs causal normals (same GFS data)
  S  weather-adjusted storage surprise (mechanical model, NOT analyst consensus)
  D  storage level vs its 5-year average
  G  grid gas-burn residual after weather and wind (EIA-930, 2018-07 on)
  V  wind generation anomaly (EIA-930)
Targets: UNG (US ETF, long/short), NGAS.L (UK-listed 1x ETC, long only), EIA front-month futures (to 2024-04).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from edge.energy import core, revisions
from edge.energy import forecasts as fc

C = Path("data/energy_cache")
REPORT = Path("reports/energy_alt_study.md")
RESULTS = Path("reports/energy_alt_results.csv")
SPLIT = "2022-01-01"
COSTS = (0.005, 0.01, 0.025)
HOLDS = (1, 5, 10, 20)


def load() -> dict:
    rd = lambda f, **k: pd.read_csv(C / f, index_col=0, parse_dates=True, **k)
    dd = rd("cpc_dd.csv")
    px = {s: rd(f"px_{s}.csv")["adj"] for s in ("UNG", "NGAS_L", "3NGL_L", "3NGS_L")}
    return {"hdd": dd["UtilityGas.Heating"], "cdd": dd["Population.Cooling"], "px": px,
            "fut": rd("eia_fut1.csv").iloc[:, 0], "hh": rd("hh_spot.csv").iloc[:, 0],
            "storage": rd("eia_storage.csv").iloc[:, 0], "grid": rd("eia930_daily.csv")}


def season_gate(idx) -> np.ndarray:
    return np.isin(idx.month, core.WINTER + core.SUMMER)


def slope_rows(name, sig, targets, entry_lag, holds=HOLDS, seasonal_only=False):
    rows = []
    for tname, px in targets.items():
        for h in holds:
            r = core.fwd_return(px, entry_lag, h).reindex(sig.index)
            s = sig
            if seasonal_only:
                s = sig[season_gate(sig.index)]
            res = core.slope_t(s, r, max(h, 5))
            rows.append({"signal": name, "target": tname, "hold_d": h, "n": res["n"],
                         "ic": res["ic"], "slope_per_z": res["slope"], "t": res["t"]})
    return rows


def strategy_rows(name, sig, targets, entry_lag, holds=(5, 10, 20), thr=0.5):
    """Long when z > thr, short when z < -thr (UNG), long-only for the UK ETC. Net of three cost levels."""
    rows = []
    s = pd.Series(np.where(sig > thr, 1.0, np.where(sig < -thr, -1.0, 0.0)), index=sig.index).where(sig.notna())
    for tname, px in targets.items():
        long_only = tname.startswith("NGAS")
        for h in holds:
            for cost in COSTS:
                for dem in (False, True):
                    if dem and cost != COSTS[0]:
                        continue
                    pnl = core.staggered_pnl(s, px, h, entry_lag, cost, long_only=long_only, demean_instrument=dem)
                    pnl = pnl[pnl.index >= sig.dropna().index.min()]
                    sm = core.summarise(pnl, SPLIT)
                    rows.append({"signal": name, "target": tname, "hold_d": h, "cost_rt": cost,
                                 "demeaned_instrument": dem, "long_only": long_only,
                                 "ann_net": sm["all"]["ann"], "sharpe": sm["all"]["sharpe"], "t": sm["all"]["t"],
                                 "gross_ann": sm["gross_ann"], "cost_ann": sm["cost_ann"],
                                 "oos_ann": sm["oos"]["ann"], "oos_t": sm["oos"]["t"], "in_market": sm["days_in_market"]})
    return rows


def build_signals(d: dict) -> dict:
    hdd, cdd = d["hdd"], d["cdd"]
    sig = {}
    anom = core.weather_demand_anomaly(hdd, cdd)
    sig["W"] = core.expanding_z(anom.rolling(7).sum())
    # storage
    st = d["storage"]
    ex = core.storage_expected(st, hdd, cdd, min_weeks=200)
    sz = core.expanding_z(ex["surprise"].dropna(), min_periods=100)
    sz.index = [core.release_date(x) for x in sz.index]
    sig["S"] = sz
    dev = (st - core.five_year_avg(st)) / core.five_year_avg(st) * 100
    dz = core.expanding_z(dev.dropna(), min_periods=100)
    dz.index = [core.release_date(x) for x in dz.index]
    sig["D"] = -dz          # storage above normal is bearish
    d["storage_model"] = ex
    return sig


def forecast_signals(d: dict) -> dict:
    out = {}
    nd = fc.national_dd(range(2021, 2027))
    if nd is None:
        return out
    fh, fcd = nd
    hdd, cdd = d["hdd"], d["cdd"]
    gate_w = lambda idx: np.isin(idx.month, core.WINTER)
    gate_s = lambda idx: np.isin(idx.month, core.SUMMER)
    rev_h, rev_c = revisions.revision(fh), revisions.revision(fcd)
    r = pd.Series(0.0, index=rev_h.index)
    r[gate_w(r.index)] = rev_h[gate_w(r.index)]
    r[gate_s(r.index)] = rev_c[gate_s(r.index)]
    r[rev_h.isna()] = np.nan
    out["R"] = r / r.dropna().std()
    # A: forecast anomaly vs causal normals (calibrated to CPC scale)
    tot_h, tot_c = revisions.forecast_total(fh.assign(lead1=fh["lead1"]), 7), revisions.forecast_total(fcd, 7)
    an_h = revisions.calibrated_anomaly(tot_h, hdd, core.causal_normals(hdd))
    an_c = revisions.calibrated_anomaly(tot_c, cdd, core.causal_normals(cdd))
    a = pd.Series(0.0, index=an_h.index)
    a[gate_w(a.index)] = an_h[gate_w(a.index)]
    a[gate_s(a.index)] = an_c[gate_s(a.index)]
    a[an_h.isna()] = np.nan
    out["A"] = core.expanding_z(a, min_periods=120)
    d["fc_hdd"] = fh
    return out


def grid_signals(d: dict) -> dict:
    g = d["grid"].copy()
    hdd, cdd = d["hdd"].reindex(g.index), d["cdd"].reindex(g.index)
    g["hdd"], g["cdd"] = hdd, cdd
    out = {}
    # V: wind generation anomaly vs causal same-season normal (more wind = bearish)
    w = g["wind"].where(g["wind"] > 0)
    wa = w - core.causal_normals(w, years_back=3, min_years=2, half_window=15)
    out["V"] = -core.expanding_z(wa.rolling(3).mean(), min_periods=120)
    # G: gas burn residual after weather, wind and day-of-week, rolling 730-day fit (past only)
    X = pd.DataFrame({"const": 1.0, "hdd": g["hdd"], "cdd": g["cdd"], "cdd2": g["cdd"] ** 2, "wind": g["wind"],
                      "solar": g["solar"], "t": np.arange(len(g)) / 365.0}, index=g.index)
    dow = pd.get_dummies(g.index.dayofweek, prefix="d", drop_first=True, dtype=float)
    dow.index = g.index
    X = pd.concat([X, dow], axis=1)
    y = g["gas"]
    res = pd.Series(np.nan, index=g.index)
    ok = pd.concat([X, y], axis=1).dropna().index
    pos = {dte: i for i, dte in enumerate(g.index)}
    for dte in ok[365:]:
        i = pos[dte]
        tr = ok[(ok >= g.index[max(0, i - 730)]) & (ok < dte)]
        if len(tr) < 300:
            continue
        beta, *_ = np.linalg.lstsq(X.loc[tr].values, y.loc[tr].values, rcond=None)
        res[dte] = y.loc[dte] - X.loc[dte].values @ beta
    out["G"] = core.expanding_z(res.rolling(5).mean(), min_periods=120)
    d["gas_burn_resid"] = res
    return out


def contemporaneous_check(d: dict, sig: pd.Series) -> dict:
    """How much of the release-day move the surprise explains: UNG return Wed close -> Thu close vs z."""
    px = d["px"]["UNG"]
    r = (px / px.shift(1) - 1)
    s = sig.reindex(r.index).dropna()
    rr = r.reindex(s.index)
    return core.slope_t(s, rr, 1)


def run(skip_fc=False, skip_grid=False) -> pd.DataFrame:
    d = load()
    targets = {"UNG": d["px"]["UNG"], "NGAS.L": d["px"]["NGAS_L"], "fut1": d["fut"], "HH spot": d["hh"]}
    sig = build_signals(d)
    if not skip_fc:
        sig.update(forecast_signals(d))
    if not skip_grid:
        sig.update(grid_signals(d))
    rows, srows = [], []
    lag = {"W": 1, "R": 1, "A": 1, "S": 0, "D": 0, "G": 2, "V": 2}
    for k, s in sig.items():
        s = s.dropna()
        rows += slope_rows(k, s, targets, lag[k], seasonal_only=k in ("W", "R", "A"))
        srows += strategy_rows(k, s, {t: p for t, p in targets.items() if t in ("UNG", "NGAS.L")}, lag[k])
    d["contemp_S"] = contemporaneous_check(d, sig["S"])
    out = pd.DataFrame(rows)
    sp = pd.DataFrame(srows)
    out.to_csv(RESULTS, index=False)
    sp.to_csv(RESULTS.with_name("energy_alt_strategies.csv"), index=False)
    d["sig"], d["slopes"], d["strats"] = sig, out, sp
    return d


def _f(x, nd=2, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    return f"{x * 100:.{nd}f}%" if pct else f"{x:.{nd}f}"


def write_report(d: dict, rb_r: dict, rb_g: dict) -> None:
    sl, st = d["slopes"], d["strats"]
    names = {"W": "Realised weather anomaly (trailing 7d)", "R": "GFS forecast revision (day-over-day, 6d ahead)",
             "A": "GFS 7d forecast anomaly vs normal", "S": "Weather-adjusted storage surprise",
             "D": "Storage vs 5-year average", "G": "Grid gas-burn residual (EIA-930)", "V": "Wind generation anomaly (EIA-930)"}
    n_tests = len(sl)
    sig_rows = sl[sl.t.abs() >= 2].shape[0]
    L = ["# Weather and grid alt data vs US natural gas prices", "",
         "Study run 29 Nov 2026. Question: do free weather, forecast-revision, storage and grid-data signals predict "
         "natural gas returns after realistic costs? Code: `edge/energy/`, tests `tests/test_energy.py`, "
         "numbers `reports/energy_alt_results.csv` and `reports/energy_alt_strategies.csv`.", "",
         "## Verdict", ""]
    r5 = sl[(sl.signal == "R") & (sl.target == "UNG") & (sl.hold_d == 5)].iloc[0]
    sr = st[(st.signal == "R") & (st.target == "UNG") & (st.hold_d == 10)]
    sr05 = sr[(sr.cost_rt == 0.005) & (~sr.demeaned_instrument)].iloc[0]
    sr25 = sr[(sr.cost_rt == 0.025) & (~sr.demeaned_instrument)].iloc[0]
    L += [f"**No tradeable edge for a UK retail account.** One signal looks real in the data: the day-over-day revision "
          f"of the GFS 6-day-ahead degree-day forecast (R). Its rank IC with the next 5-day UNG return is {_f(r5.ic, 3)} "
          f"(Newey-West t {_f(r5.t, 1)}, {int(r5.n):,} days), and a circular-shift placebo gives p = {_f(rb_r['placebo_p'], 3)}. "
          f"But it rests on only five heating seasons of archived forecasts (April 2021 on), the other six signals show nothing "
          f"stable, and I ran {n_tests} slope tests so about {n_tests * 0.05:.0f} would pass |t| >= 2 by chance "
          f"({sig_rows} did). As a strategy (long or short UNG, 10-day hold, entry the close after the forecast changes) R earns "
          f"{_f(sr05.ann_net, 1, True)} a year net at a 0.5% round-trip cost (Sharpe {_f(sr05.sharpe)}, strategy t {_f(sr05.t, 1)}) and "
          f"{_f(sr25.ann_net, 1, True)} at 2.5%. The UK-accessible long-only version (NGAS.L, a 1x ETC) loses money. "
          "Worth a forward test, not worth money yet.", "",
          "Everything else is a clear no: realised weather, 7-day forecast anomaly, storage surprise, storage vs 5-year "
          "average. The grid gas-burn residual (G) and wind (V) are not stable across years or the wrong sign.", "",
          "## Data (all free)", "",
          "| Series | Source | Span |", "|---|---|---|",
          "| Gas-weighted HDD, population-weighted CDD (CONUS, daily) | NOAA CPC degree-day files | 1997-2026 |",
          "| Archived GFS forecasts, leads 1-7 days, 14 cities (weights are my rounded guesses) | Open-Meteo previous-runs API | Apr 2021-2026 |",
          "| Weekly lower-48 working gas in storage | EIA | 2010-2026 |",
          "| Hourly grid gas burn, wind, solar, demand by balancing authority | EIA-930 bulk files | Jul 2018-2026 |",
          "| UNG (US ETF), NGAS.L (UK-listed WisdomTree natural gas ETC, USD), EIA front-month futures, Henry Hub spot | Yahoo, EIA, FRED | UNG 2007-, NGAS.L 2008-, futures to Apr 2024 |", "",
          "## Method", "",
          "- Every signal is dated by the day its information became public. Entry is the next close after that (storage, released Thursday 10:30 ET, is entered at the Thursday close; EIA-930 at +2 days; forecasts and weather at +1).",
          "- Normals use only earlier years (10-year window, minimum 5). Standardisation uses expanding standard deviations of earlier values. The storage model is refitted every week on past weeks only.",
          "- Predictive slope: forward h-day return regressed on the signal in standard deviations, Newey-West t with h lags. Robust to UNG's constant roll decay (it loses about 35% a year on average, so a symmetric long/short is judged by slope, not raw P&L).",
          "- Strategy: long if z > 0.5, short if z < -0.5, staggered cohorts held 5/10/20 trading days, costs charged on turnover at 0.5%, 1% and 2.5% round trip. NGAS.L is long only because it cannot be shorted (3x short ETPs and spread bets exist but are not tested).",
          "- `forecast` timing: Open-Meteo's `previous_dayN` value for a day is the forecast made about N days earlier, so a daily mean at lead N is only knowable at the end of the day N days before. Day-over-day revision R at date t sums lead-k(t+k) minus lead-(k+1)(t+k) for k = 1..6.", "",
          "## Slope tests (return per 1 standard deviation of signal)", "",
          "| Signal | Target | 1d t | 5d t | 10d t | 20d t | 5d IC | n (5d) |", "|---|---|---|---|---|---|---|---|"]
    for k in ["W", "R", "A", "S", "D", "G", "V"]:
        for t in ["UNG", "NGAS.L", "fut1", "HH spot"]:
            g = sl[(sl.signal == k) & (sl.target == t)].set_index("hold_d")
            if g.empty:
                continue
            L.append(f"| {names[k]} | {t} | {_f(g.t[1], 1)} | {_f(g.t[5], 1)} | {_f(g.t[10], 1)} | {_f(g.t[20], 1)} | {_f(g.ic[5], 3)} | {int(g.n[5]):,} |")
    L += ["", f"{n_tests} tests, {sig_rows} with |t| >= 2 (5% false-positive rate would give about {n_tests * 0.05:.0f}; the tests are strongly correlated across holds and targets, so the effective count is smaller). Spot (HH) is not tradeable; W on spot has t of about -2 to -2.7 at 5-20 days, which is spike mean reversion, absent in futures and UNG.", "",
          "## What each result says", "",
          f"- **W, realised weather.** Cold weather predicts nothing for UNG or futures (all |t| < 1.8). Spot reverses after cold spells, which is not tradeable.",
          f"- **S, storage surprise.** My weather-model expectation has R-squared {_f(float(np.corrcoef(*d['storage_model'].dropna()[['expected','actual']].values.T)[0,1] ** 2), 2)} against the weekly change, but its error is "
          f"{_f(float(d['storage_model']['surprise'].dropna().std()), 0)} Bcf, far larger than a genuine consensus miss. Analyst consensus is not free, so this is a weather-adjusted expectation, not a market surprise. A bigger-than-modelled injection (bearish) goes with a lower UNG on the release day only weakly (t {_f(d['contemp_S']['t'], 1)}), with nothing at 5-10 days and a borderline bearish drift at 20 days (t -1.5 to -2.2 across targets, 410 weeks). Too weak and too noisy to trade.",
          "- **D, storage vs 5-year average.** No signal at any horizon (the market prices the level).",
          "- **A, forecast anomaly vs normal.** Nothing, and a negative sign at 10 days: the market already knows if the next week is cold.",
          "- **V, wind.** More wind should be bearish. The data show the opposite: higher wind was followed by higher gas returns (t about -2 on the sign-flipped signal at 10-20 days). I do not trust it; wind capacity grew through the sample while gas fell, so it is probably a trend artefact.",
          "- **G, gas burn residual.** After weather, wind, solar and weekday, high gas-fired generation has a positive slope (t about 2 at 10-20 days, IC 0.11-0.15) but it comes from the summer only (winter t {_f(rb_g['season']['winter']['t'], 1)}, summer {_f(rb_g['season']['summer']['t'], 1)}), has a positive IC in {sum(v['ic'] > 0 for v in rb_g['year'].values())} of {len(rb_g['year'])} calendar years and its placebo p-value is "
          f"{_f(rb_g['placebo_p'], 2)}. Long/short UNG on it makes 12-15% a year net at a 0.5% cost with strategy t of about 1. It is also contaminated by price (cheap gas burns more) and EIA's \"adjusted\" series is corrected after the fact. Not a result.", "",
          "## The one lead: forecast revisions (R)", "",
          "Robustness of R on UNG, 5-day forward return:", "", "| Check | Result |", "|---|---|"]
    for lag, v in rb_r["entry_lag"].items():
        L.append(f"| Entry {lag} day(s) after signal | slope {_f(v['slope'], 4)} per z, t {_f(v['t'], 1)}, IC {_f(v['ic'], 3)} |")
    for k, v in rb_r["season"].items():
        L.append(f"| {k.capitalize()} only | t {_f(v['t'], 1)}, IC {_f(v['ic'], 3)}, n {v['n']} |")
    for y, v in rb_r["year"].items():
        L.append(f"| Calendar {y} | t {_f(v['t'], 1)}, IC {_f(v['ic'], 3)}, n {v['n']} |")
    c = rb_r["contemporaneous"]
    L += [f"| Day-t return (the market reacting as the forecast changes) | t {_f(c['ret_day_t']['t'], 1)} |",
          f"| Day t+1 / t+2 return | t {_f(c['ret_day_t_plus_1']['t'], 1)} / {_f(c['ret_day_t_plus_2']['t'], 1)} |",
          f"| Circular-shift placebo, 1,000 draws | p = {_f(rb_r['placebo_p'], 3)} |", "",
          "Reading: the market reacts the same day (t about 3.6 on day t). Days t+1 and t+2 on their own are not significant, so the 5-day return builds over several days; I have not separated how much of that is the market digesting this revision slowly and how much is later revisions that this one predicts (forecast revisions are autocorrelated). Either is tradeable in principle. The effect is gone with 5 days of delay. Positive IC in every calendar year but with t above 2 in only two of six, about 900 usable days, and effectively five winters.", "",
          "### Strategy P&L (net, annualised)", "",
          "| Signal | Instrument | Hold | Cost (round trip) | Net a year | Sharpe | NW t | After 2022 | Time in market |", "|---|---|---|---|---|---|---|---|---|"]
    for k in ["R", "G"]:
        for t in ["UNG", "NGAS.L"]:
            for h in (5, 10, 20):
                for cost in COSTS:
                    q = st[(st.signal == k) & (st.target == t) & (st.hold_d == h) & (st.cost_rt == cost) & (~st.demeaned_instrument)]
                    if q.empty:
                        continue
                    q = q.iloc[0]
                    L.append(f"| {k} | {t}{' (long only)' if q.long_only else ''} | {h}d | {_f(cost, 1, True)} | {_f(q.ann_net, 1, True)} | {_f(q.sharpe)} | {_f(q.t, 1)} | {_f(q.oos_ann, 1, True)} | {_f(q.in_market, 0, True)} |")
    L += ["", "UNG shorts need a US broker (UK retail cannot buy UNG: no KID) or a spread bet; real borrow and spread-bet financing would cost a few percent a year on top. "
          "The after-2022 column is not out-of-sample in the strict sense, since R has no fitted parameters and starts in 2021.", "",
          "## Caveats", "",
          "- Five years of forecast archive is not enough to separate a real effect from a lucky run of winters. The GFS archive cannot be extended backwards (Open-Meteo starts April 2021).",
          "- City weights and the 14-city sample are rough; CPC gas-weighted degree days are used for realised weather and normals.",
          "- UNG tracks front-month futures with roll decay, and futures and ETF prices are for different clocks (ETF closes 4pm ET, forecasts update through the day).",
          "- EIA-930 'adjusted' columns were corrected after the fact; history is cleaner than what was knowable on the day.",
          "- The storage 'surprise' is not the analyst consensus and cannot test the real release-day edge.",
          "- Revisions to EIA storage (reclassifications) are ignored.", "",
          "## Next steps", "",
          "1. Forward log R daily from today (store each day's GFS snapshot, compute the revision, track UNG) and re-check after two winters. If it holds, the only retail route is a US-gas spread bet or 3x ETPs, where costs still need to come in under about 1% round trip.",
          "2. Paid data would change the answer: analyst storage consensus, ECMWF ensemble revisions with a long archive, pipeline flow nominations. None are free.", ""]
    REPORT.write_text("\n".join(L))


def robustness(d: dict, name: str = "R", h: int = 5, target: str = "UNG") -> dict:
    """Stress tests of one signal: entry delay, season, calendar year, and a circular-shift placebo.

    The placebo shifts the signal by a random 60+ days (wrapping round the sample) and recomputes the
    slope t-stat 1,000 times. The share of placebo |t| at least as large as the real one is an empirical p-value
    that respects the signal's own autocorrelation and the returns' fat tails."""
    s = d["sig"][name].dropna()
    px = d["px"][target]
    out = {"entry_lag": {}, "season": {}, "year": {}}
    for lag in (0, 1, 2, 3, 5):
        r = core.fwd_return(px, lag, h).reindex(s.index)
        out["entry_lag"][lag] = core.slope_t(s, r, h)
    r = core.fwd_return(px, 1, h).reindex(s.index)
    gate_w, gate_s = np.isin(s.index.month, core.WINTER), np.isin(s.index.month, core.SUMMER)
    out["season"]["winter"] = core.slope_t(s[gate_w], r[gate_w], h)
    out["season"]["summer"] = core.slope_t(s[gate_s], r[gate_s], h)
    for y in sorted(set(s.index.year)):
        m = s.index.year == y
        out["year"][y] = core.slope_t(s[m], r[m], h)
    # same-day / day-before returns: how much had the market already moved when the signal was knowable?
    ret1 = px.pct_change()
    out["contemporaneous"] = {
        "ret_day_t": core.slope_t(s, ret1.reindex(s.index), 1),
        "ret_day_t_plus_1": core.slope_t(s, ret1.shift(-1).reindex(s.index), 1),
        "ret_day_t_plus_2": core.slope_t(s, ret1.shift(-2).reindex(s.index), 1)}
    rng = np.random.default_rng(7)
    valid = s.index
    real_t = abs(core.slope_t(s, r, h)["t"])
    vals = s.values
    n = len(vals)
    ts = []
    for _ in range(1000):
        k = int(rng.integers(60, n - 60))
        sh = pd.Series(np.roll(vals, k), index=valid)
        ts.append(abs(core.slope_t(sh, r, h)["t"]))
    out["placebo_p"] = float(np.mean(np.array(ts) >= real_t))
    return out


def main() -> int:
    d = run()
    write_report(d, robustness(d, "R", 5), robustness(d, "G", 10))
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
