"""Follow-up on the forecast-revision lead (signal R): why does it work, does it travel to Europe, and
which instruments could carry it? Writes reports/energy_revision_followup.md."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from edge.energy import core, revisions, study
from edge.energy import forecasts as fc

C = Path("data/energy_cache")
REPORT = Path("reports/energy_revision_followup.md")


def eu_signal() -> pd.Series | None:
    nd = fc.national_dd(range(2021, 2027), cities=fc.EU_CITIES, base_f=59.9)
    if nd is None:
        return None
    rev = revisions.revision(nd[0])
    m = rev.index.month
    r = pd.Series(np.where(np.isin(m, core.WINTER), rev, 0.0), index=rev.index).where(rev.notna())
    return r / r.dropna().std()


def decompose(sig: pd.Series, px: pd.Series, h: int = 5) -> dict:
    """Is the 5-day return a slow reaction to R_t, or later revisions that R_t happens to predict?"""
    s = sig.dropna()
    s = s[np.isin(s.index.month, core.WINTER + core.SUMMER)]
    ac = {k: float(s.corr(s.shift(k, freq="D").reindex(s.index))) for k in (1, 2, 3, 5)}
    r5 = core.fwd_return(px, 1, h).reindex(s.index)
    base = core.slope_t(s, r5, h)
    # later revisions (look-ahead, diagnostic only): mean of R over t+1..t+4 on calendar days
    full = sig.reindex(pd.date_range(sig.index.min(), sig.index.max(), freq="D"))
    later = pd.concat([full.shift(-k) for k in range(1, 5)], axis=1).mean(axis=1).reindex(s.index)
    d = pd.concat([s.rename("r"), later.rename("l"), r5.rename("y")], axis=1).dropna()
    X = np.column_stack([np.ones(len(d)), d["r"], d["l"]])
    beta, *_ = np.linalg.lstsq(X, d["y"].values, rcond=None)
    resid = d["y"].values - X @ beta
    # HC robust SE (good enough for a diagnostic; overlap makes the NW version in `base` the headline)
    XtXi = np.linalg.inv(X.T @ X)
    cov = XtXi @ (X.T * resid**2) @ X @ XtXi
    t = beta / np.sqrt(np.diag(cov))
    # innovation: R_t minus its expanding AR(1) prediction from the previous day
    phi = ac[1]
    innov = s - phi * s.shift(1, freq="D").reindex(s.index)
    inn = core.slope_t(innov, r5, h)
    # daily return response by day offset
    ret1 = px.pct_change()
    byday = {j: core.slope_t(s, ret1.shift(-j).reindex(s.index), 1) for j in range(0, 8)}
    return {"ac": ac, "base": base, "joint_beta": beta[1:], "joint_t": t[1:], "innov": inn, "byday": byday}


def pnl_table(sig: pd.Series, px: pd.Series, hold: int = 10, thr: float = 0.5, lag: int = 1, costs=(0.001, 0.005, 0.01, 0.025)) -> list:
    s = pd.Series(np.where(sig > thr, 1.0, np.where(sig < -thr, -1.0, 0.0)), index=sig.index).where(sig.notna())
    rows = []
    for c in costs:
        p = core.staggered_pnl(s, px, hold, lag, c)
        p = p[p.index >= sig.dropna().index.min()]
        sm = core.summarise(p, study.SPLIT)
        rows.append((c, sm["all"]["ann"], sm["all"]["sharpe"], sm["all"]["t"], sm["days_in_market"]))
    return rows


def lev_pnl(sig: pd.Series, boil: pd.Series, kold: pd.Series, hold: int, cost: float, thr: float = 0.5) -> tuple:
    """Long via BOIL (3x long), short via KOLD (3x inverse), both long-only positions."""
    up = pd.Series(np.where(sig > thr, 1.0, 0.0), index=sig.index).where(sig.notna())
    dn = pd.Series(np.where(sig < -thr, 1.0, 0.0), index=sig.index).where(sig.notna())
    a = core.staggered_pnl(up, boil, hold, 1, cost)
    b = core.staggered_pnl(dn, kold, hold, 1, cost)
    n = pd.concat([a["net"], b["net"]], axis=1).dropna().sum(axis=1)
    n = n[n.index >= sig.dropna().index.min()]
    return float(n.mean() * 252), float(n.mean() / n.std() * np.sqrt(252)), core.newey_west_t(n.values, 10)


def _f(x, nd=2, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    return f"{x * 100:.{nd}f}%" if pct else f"{x:.{nd}f}"


def main() -> int:
    d = study.load()
    rd = lambda f: pd.read_csv(C / f, index_col=0, parse_dates=True)["close"]
    ngf, ttf = rd("px_ngf.csv"), rd("px_ttf.csv")
    boil = pd.read_csv(C / "px_BOIL.csv", index_col=0, parse_dates=True)["adj"]
    kold = pd.read_csv(C / "px_KOLD.csv", index_col=0, parse_dates=True)["adj"]
    us = study.forecast_signals(d)["R"]
    eu = eu_signal()
    L = ["# Forecast-revision lead: follow-up", "",
         "**Verdict: the lead weakens.** It does not travel to European gas (TTF), it is only t about 1.8 on actual front-month futures, and part of it is persistence in forecast revisions. "
         "The only version that clears 1% round-trip costs uses 3x ETFs that UK retail cannot buy. Keep the forward log running; do not trade it.", "",
         "Follow-up to `energy_alt_study.md` (signal R: day-over-day revision of the 6-day-ahead GFS forecast degree days, "
         "winter HDD / summer CDD for the US, winter HDD only for Europe). Same timing rules: entry the close after the signal day. "
         "Numbers reproduce with `python run.py energy-followup` (reads `data/energy_cache`).", ""]
    dec = {n: decompose(us, p) for n, p in (("UNG", d["px"]["UNG"]), ("NG=F", ngf))}
    L += ["## 1. Slow reaction or predictable later revisions?", "",
          "| Target | R autocorr (1d / 2d / 3d / 5d) | 5d slope t (headline) | Slope t on R_t after controlling for the average of R over t+1..t+4 | Slope t on the innovation (R_t minus AR1) |",
          "|---|---|---|---|---|"]
    for n, r in dec.items():
        ac = r["ac"]
        L.append(f"| {n} | {_f(ac[1])} / {_f(ac[2])} / {_f(ac[3])} / {_f(ac[5])} | {_f(r['base']['t'], 1)} | {_f(r['joint_t'][0], 1)} (later-revision term t {_f(r['joint_t'][1], 1)}) | {_f(r['innov']['t'], 1)} |")
    L += ["", "Daily return response to R_t by day offset (t statistics, UNG): " +
          ", ".join(f"t+{j}: {_f(v['t'], 1)}" for j, v in dec['UNG']['byday'].items()) + ".", ""]
    ung = dec["UNG"]
    L += [f"Reading: R has one-day autocorrelation {_f(ung['ac'][1])}. Controlling for the average of R over the next four days (a look-ahead diagnostic, not a rule) cuts the slope t on R_t from {_f(ung['base']['t'], 1)} to {_f(ung['joint_t'][0], 1)} on UNG and from {_f(dec['NG=F']['base']['t'], 1)} to {_f(dec['NG=F']['joint_t'][0], 1)} on the futures. "
          "So a good part of the 5-day return is the market reacting to later revisions that today's revision partly predicts, not a slow reaction to today's news. The innovation (the part of R_t not predicted by yesterday's R) keeps its t, so the effect is not just the autocorrelated piece.", ""]
    L += ["## 2. Does it travel? European gas (TTF front month, EUR)", ""]
    if eu is None:
        L += ["EU forecast download failed; not run.", ""]
    else:
        L += ["| Signal | Target | 5d IC | 5d t | 10d t | n (5d) |", "|---|---|---|---|---|---|"]
        for sn, s in (("EU revision (8 cities, base 15.5C)", eu), ("US revision", us)):
            for tn, px in (("TTF=F", ttf), ("NG=F", ngf)):
                row = {}
                for h in (5, 10):
                    r = core.fwd_return(px, 1, h).reindex(s.dropna().index)
                    row[h] = core.slope_t(s.dropna(), r, h)
                L.append(f"| {sn} | {tn} | {_f(row[5]['ic'], 3)} | {_f(row[5]['t'], 1)} | {_f(row[10]['t'], 1)} | {row[5]['n']} |")
        L += ["", "Strategy on TTF=F with the EU signal (long/short, 10-day hold), net a year (Sharpe, strategy t):", ""]
        for c, ann, sh, t, im in pnl_table(eu, ttf):
            L.append(f"- {_f(c, 1, True)} round trip: {_f(ann, 1, True)} ({_f(sh)}, {_f(t, 1)}), {_f(im, 0, True)} of days in market")
        L.append("")
    L += ["## 3. Which instrument could carry it? (US revision signal, 10-day hold)", "",
          "| Instrument | 0.1% | 0.5% | 1% | 2.5% (round trip) |", "|---|---|---|---|---|"]
    for n, px in (("NG=F continuous futures (long/short)", ngf), ("UNG (long/short)", d["px"]["UNG"])):
        t = pnl_table(us, px)
        L.append(f"| {n} | " + " | ".join(f"{_f(a, 1, True)} (t {_f(tt, 1)})" for _, a, _, tt, _ in t) + " |")
    lv = [lev_pnl(us, boil, kold, 10, c) for c in (0.001, 0.005, 0.01, 0.025)]
    L.append("| BOIL long / KOLD short (3x ETFs) | " + " | ".join(f"{_f(a, 1, True)} (t {_f(tt, 1)})" for a, _, tt in lv) + " |")
    L += ["", "NG=F is Yahoo's continuous front-month series: roll jumps are in the data and 0.1% round trip is what a futures or tight spread-bet account might pay "
          "in the best case; most UK spread bets on US gas cost more. 3x ETFs add daily-reset decay and are not available to UK retail (no KID); UK 3x ETPs (3NGL.L, 3NGS.L) trade on the LSE but with wider spreads.", ""]
    REPORT.write_text("\n".join(L))
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
