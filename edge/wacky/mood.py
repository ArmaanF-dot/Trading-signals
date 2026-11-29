"""Idea 1, "mood of the market": morning cloud over the exchange city + recent geomagnetic storm + moon phase.

Each part has a published (and disputed) paper behind it:
  cloud: Saunders 1993, Hirshleifer & Shumway 2003 (sunny mornings, higher returns)
  geomagnetic storms: Krivelyova & Robotti 2003 (lower returns in the days after storms)
  moon: Yuan, Zheng & Zhu 2006; Dichev & Janes 2003 (higher returns around new moons)
Composite (fixed in advance, equal weights, no fitting): M = -cloud_z - storm + moon, where
  cloud_z = causal cloud anomaly (clipped to +-2), storm = 1 if Ap >= 30 on any of the previous 6 days,
  moon = +1 within 3 days of a new moon, -1 within 3 days of a full moon.
Trade: long the index on days with M > 0, cash otherwise (and a long/short variant).
"""
import numpy as np
import pandas as pd

from edge.wacky import core

MARKETS = {  # index, cloud station, in-sample end
    "S&P 500 (New York cloud)": ("^GSPC", "nyc", "1999-12-31"),
    "FTSE 100 (London cloud)": ("^FTSE", "lon", "2004-12-31"),
}
COSTS = {"futures/spread bet ~0.05%": 0.0005, "retail 2.5% round trip": 0.0125}


def features(index_dates: pd.DatetimeIndex, station: str) -> pd.DataFrame:
    cl = pd.read_csv(core.C / "cloud_morning.csv", index_col=0, parse_dates=True)[station]
    if station == "lon":
        cl = core.clean_london(cl)
    cz = core.cloud_anomaly(cl).clip(-2, 2)
    g = pd.read_csv(core.C / "geomag.csv", index_col=0, parse_dates=True)["ap"]
    storm_day = (g >= 30).astype(float)
    storm = storm_day.shift(1).rolling(6, min_periods=1).max()  # any storm in the previous 6 calendar days
    f = pd.DataFrame(index=index_dates)
    f["cloud_z"] = cz.reindex(index_dates)
    f["storm"] = storm.reindex(index_dates).fillna(0)
    f["moon"] = core.moon_score(index_dates)
    f["M"] = -f["cloud_z"] - f["storm"] + f["moon"]
    return f


def run() -> dict:
    out = {"tables": [], "components": []}
    for label, (sym, st, split) in MARKETS.items():
        p = core.px(sym)
        r = p.pct_change()
        f = features(p.index, st).dropna(subset=["cloud_z"])
        r = r.reindex(f.index)
        for part in ("cloud_z", "storm", "moon", "M"):
            for per, msk in (("in-sample", f.index <= split), ("hold-out", f.index > split)):
                x, y = f.loc[msk, part], r[msk]
                good, bad = {"cloud_z": (x <= 0, x > 0), "storm": (x == 0, x > 0),
                             "moon": (x > 0, x < 0), "M": (x > 0, x <= 0)}[part]
                hi, lo = y[good], y[bad]
                diff = hi.mean() - lo.mean()
                se = np.sqrt(hi.var() / len(hi) + lo.var() / len(lo))
                out["components"].append({"market": label, "signal": part, "period": per,
                                          "good_minus_bad_bp_per_day": diff * 1e4, "t": diff / se,
                                          "n_good": len(hi), "n_bad": len(lo)})
        for per, msk in (("in-sample", f.index <= split), ("hold-out", f.index > split)):
            for cname, c in COSTS.items():
                for mode in ("long/cash", "long/short"):
                    pos = (f["M"] > 0).astype(float)
                    if mode == "long/short":
                        pos = np.sign(f["M"]).replace(0, 1).astype(float)
                    s = core.timing_stats(r[msk].fillna(0), pos[msk], c)
                    out["tables"].append({"market": label, "period": per, "cost": cname, "mode": mode, **s})
        # tradeable check: same-day morning cloud is only known after the open, so test SPY open-to-close
        if sym == "^GSPC":
            o, cl = core.px("SPY", "open"), core.px("SPY", "close")
            o2c = (cl / o - 1).reindex(f.index).dropna()
            ff = f.reindex(o2c.index)
            oos = o2c.index > split
            for cname, c in COSTS.items():
                pos = (ff["M"] > 0).astype(float)
                # long/cash intraday: every day in the market is a round trip
                strat = pos * o2c - pos * 2 * c
                out["tables"].append({"market": "SPY open-to-close (tradeable)", "period": "hold-out", "cost": cname,
                                      "mode": "intraday long/cash", "ann_ret": strat[oos].mean() * 252,
                                      "bh_ret": o2c[oos].mean() * 252, "ann_excess": (strat - o2c)[oos].mean() * 252,
                                      "t_excess": core.nw_t((strat - o2c)[oos], 5),
                                      "sharpe": strat[oos].mean() / strat[oos].std() * np.sqrt(252),
                                      "trades_per_yr": pos[oos].mean() * 252, "time_in": pos[oos].mean(),
                                      "days": int(oos.sum())})
            g, b = o2c[oos & (ff["M"] > 0)], o2c[oos & (ff["M"] <= 0)]
            out["intraday_spread"] = {"good_bp": g.mean() * 1e4, "bad_bp": b.mean() * 1e4,
                                      "t": (g.mean() - b.mean()) / np.sqrt(g.var() / len(g) + b.var() / len(b))}
    return out
