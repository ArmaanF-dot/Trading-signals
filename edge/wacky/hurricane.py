"""Idea 3, "storm season": Atlantic hurricanes (NOAA HURDAT2) combined with El Nino / La Nina (CPC ONI).

Hypothesis: hurricanes that threaten or hit the US mean rebuilding spend (Home Depot, Lowe's) and claims
(P&C insurers), so DIY-retail minus insurers should rise after them; and La Nina springs (weaker wind shear)
mean busier seasons, so the same spread should do better over Jun-Nov in La Nina years.

Events (causal, from best-track data only):
  threat   = first 6-hourly fix where a storm is a hurricane inside the box lat 23-36N, lon 98-74W
  landfall = first US hurricane landfall (HURDAT2 'L' record, wind >= 64 kt, US coast filter)
Entry = first close after the event date. Spread = mean(HD, LOW) - mean(available of TRV, PGR, ALL, CB, HIG).
Season trade: on 15 June, if the latest published ONI (MAM) <= 0 (neutral/La Nina) hold the spread to 30 Nov.
"""
import numpy as np
import pandas as pd

from edge.wacky import core

DIY = ["HD", "LOW"]
INS = ["TRV", "PGR", "ALL", "CB", "HIG"]
SPLIT = "2005-12-31"
START = "1982-01-01"
COSTS = {"futures-level 0.05%": 0.0005, "retail 2.5% round trip": 0.0125}


def spread_index() -> pd.Series:
    a = pd.DataFrame({t: core.px(t).pct_change() for t in DIY}).mean(axis=1)
    b = pd.DataFrame({t: core.px(t).pct_change() for t in INS}).mean(axis=1, skipna=True)
    s = (a - b).loc[START:].dropna()
    return (1 + s).cumprod()


def events() -> pd.DataFrame:
    h = pd.read_csv(core.C / "hurdat_1970.csv", dtype={"date": str, "time": str})
    h["dt"] = pd.to_datetime(h["date"])
    L = h[(h["rec"] == "L") & (h["wind"] >= 64) & (h["lat"] >= 24.4) & (h["lat"] < 45) & (h["lon"] > -98)
          & (h["lon"] < -67) & ((h["lon"] < -79.8) | (h["lat"] > 27.5)) & ((h["lon"] > -97.3) | (h["lat"] > 25.95))]
    land = L.groupby("sid").first().reset_index()[["sid", "name", "dt", "wind"]].assign(kind="landfall")
    T = h[(h["status"] == "HU") & h["lat"].between(23, 36) & h["lon"].between(-98, -74)]
    threat = T.groupby("sid").first().reset_index()[["sid", "name", "dt", "wind"]].assign(kind="threat")
    e = pd.concat([land, threat])
    return e[e["dt"] >= START].sort_values("dt").reset_index(drop=True)


def oni_mam() -> pd.Series:
    o = pd.read_csv(core.C / "oni.csv")
    return o[o["seas"] == "MAM"].set_index("year")["anom"]


def run() -> dict:
    s = spread_index()
    d = s.index
    e = events()
    e["entry"] = [d[i] if (i := d.searchsorted(t + pd.Timedelta(days=1))) < len(d) else pd.NaT for t in e["dt"]]
    e = e.dropna(subset=["entry"])
    oni = oni_mam()
    e["oni"] = e["dt"].dt.year.map(oni)
    rows = []
    for h in (5, 20, 60):
        e[f"r{h}"] = core.fwd_ret(s, h).reindex(e["entry"].values).values
    # unconditional mean of the spread over random h-day windows, for reference
    base = {h: core.fwd_ret(s, h).mean() for h in (5, 20, 60)}
    for kind in ("threat", "landfall"):
        for filt in ("all", "ONI<=0 years"):
            for per, lo, hi in (("in-sample", START, SPLIT), ("hold-out", SPLIT, "2100")):
                g = e[(e["kind"] == kind) & (e["dt"] > lo) & (e["dt"] <= hi)]
                if filt != "all":
                    g = g[g["oni"] <= 0]
                for h in (5, 20, 60):
                    x = g[f"r{h}"].dropna() - base[h]
                    rows.append({"event": kind, "filter": filt, "period": per, "horizon_d": h, "n": len(x),
                                 "mean_excess_pct": x.mean() * 100, "t": x.mean() / (x.std() / np.sqrt(len(x))) if len(x) > 2 else np.nan,
                                 "hit_rate": (x > 0).mean(),
                                 "net_0.05%_pct": (x.mean() - 4 * 0.0005) * 100, "net_2.5%_pct": (x.mean() - 2 * 0.025) * 100})
    # season trade
    seas = []
    for y in range(1982, d[-1].year + 1):
        a, b = pd.Timestamp(f"{y}-06-15"), pd.Timestamp(f"{y}-11-30")
        if b > d[-1]:
            break
        ia, ib = d.searchsorted(a), d.searchsorted(b, side="right") - 1
        n_land = int(((e["kind"] == "landfall") & (e["dt"].dt.year == y)).sum())
        seas.append({"year": y, "oni_mam": oni.get(y, np.nan), "spread_ret": s.iloc[ib] / s.iloc[ia] - 1,
                     "us_hurricane_landfalls": n_land})
    seas = pd.DataFrame(seas)
    srows = []
    for per, m in (("in-sample", seas["year"] <= 2005), ("hold-out", seas["year"] > 2005)):
        g = seas[m]
        on, off = g[g["oni_mam"] <= 0], g[g["oni_mam"] > 0]
        diff = on["spread_ret"].mean() - off["spread_ret"].mean()
        srows.append({"period": per, "years_on": len(on), "years_off": len(off),
                      "spread_ret_on_pct": on["spread_ret"].mean() * 100, "spread_ret_off_pct": off["spread_ret"].mean() * 100,
                      "diff_pct": diff * 100,
                      "t": diff / np.sqrt(on["spread_ret"].var() / len(on) + off["spread_ret"].var() / len(off)),
                      "landfalls_on": on["us_hurricane_landfalls"].mean(), "landfalls_off": off["us_hurricane_landfalls"].mean(),
                      "corr_landfalls_spread": g["us_hurricane_landfalls"].corr(g["spread_ret"])})
    return {"events": rows, "season": srows, "n_landfall": int((e["kind"] == "landfall").sum()),
            "n_threat": int((e["kind"] == "threat").sum()), "season_table": seas}
