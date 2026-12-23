"""Does Polymarket lead Betfair on football matches? Uses data/predmkt (edge/predmkt/fetch.py).

Betfair is seen at two points only: the pre-match snapshot (Friday afternoon for weekend games, Tuesday afternoon for
midweek games; the exact minute is not published) and the close at kick-off. Polymarket is read at the same two points
from half-hour prices. Tests: (1) does the gap between the two at the snapshot predict where Betfair closes, (2) does
backing the Polymarket-favoured side on Betfair at snapshot odds pay after commission, (3) at the close, does
Polymarket know anything about results that Betfair does not."""
from pathlib import Path

import numpy as np
import pandas as pd

from edge.predmkt.fetch import OUT

SIDES = "HDA"
COMMISSION = (0.02, 0.05)
SNAP_HOURS = (-33, -9, 3, 9, 15, 21)  # assumed UK hour of the snapshot on its day; 15 is the base, negatives are earlier days


def snapshot_time(kickoff: pd.Timestamp, hour: int) -> pd.Timestamp:
    """Friday for games from Friday to Monday, Tuesday for games from Tuesday to Thursday, at `hour` UK time (UTC used;
    one hour out in summer, inside the uncertainty)."""
    back = {4: 0, 5: 1, 6: 2, 0: 3, 1: 0, 2: 1, 3: 2}[kickoff.dayofweek]
    return kickoff.normalize() - pd.Timedelta(days=back) + pd.Timedelta(hours=hour)


def probs(odds: list[float]) -> np.ndarray:
    p = 1 / np.array(odds, dtype=float)
    return p / p.sum()


def build() -> pd.DataFrame:
    """One row per match and side: Betfair and Polymarket probabilities at the snapshot and the close, result."""
    m = pd.read_csv(OUT / "matches.csv", parse_dates=["kickoff"])
    px = pd.read_csv(OUT / "poly_prices.csv.gz")
    px["t"] = pd.to_datetime(px["ts"], unit="s")
    by = {k: g.sort_values("t") for k, g in px.groupby(["slug", "side"])}
    rows = []
    for r in m.dropna(subset=["BFEH", "BFED", "BFEA", "BFECH", "BFECD", "BFECA", "FTR"]).itertuples():
        pre, close = probs([r.BFEH, r.BFED, r.BFEA]), probs([r.BFECH, r.BFECD, r.BFECA])
        poly = {}
        times = {f"s{h}": snapshot_time(r.kickoff, h) for h in SNAP_HOURS} | {"close": r.kickoff - pd.Timedelta(minutes=30)}
        for name, t in times.items():
            if t >= r.kickoff:
                break
            v = []
            for s in SIDES:
                g = by.get((r.slug, s))
                g = g[(g["t"] <= t) & (g["t"] >= t - pd.Timedelta(hours=12))] if g is not None else []
                if len(g):
                    v.append(g["price"].iloc[-1])
            if len(v) == 3 and 0.9 < sum(v) < 1.1:
                poly[name] = np.array(v) / sum(v)
        if "close" not in poly or "s15" not in poly:
            continue
        for i, s in enumerate(SIDES):
            rows.append({"slug": r.slug, "div": r.div, "kickoff": r.kickoff, "side": s, "won": int(r.FTR == s),
                         "book_pre": 1 / r.BFEH + 1 / r.BFED + 1 / r.BFEA,
                         "avg_pre": probs([r.AvgH, r.AvgD, r.AvgA])[i] if pd.notna(getattr(r, "AvgH", np.nan)) else np.nan,
                         "volume": r.volume, "bf_pre_odds": [r.BFEH, r.BFED, r.BFEA][i],
                         "bf_close_odds": [r.BFECH, r.BFECD, r.BFECA][i], "bf_pre": pre[i], "bf_close": close[i],
                         "poly_close": poly["close"][i], **{f"poly_{k}": v[i] for k, v in poly.items() if k != "close"}})
    return pd.DataFrame(rows)


def slope(d: pd.DataFrame, x: str, y: str, n_boot: int = 500) -> tuple[float, float, float]:
    """OLS slope of y on x with a 95% range from resampling whole matches."""
    def fit(a):
        xv, yv = a[x].values, a[y].values
        return float(np.cov(xv, yv)[0, 1] / np.var(xv, ddof=1))
    groups = [g for _, g in d.groupby("slug")]
    rng = np.random.default_rng(3)
    boots = [fit(pd.concat([groups[i] for i in rng.integers(0, len(groups), len(groups))])) for _ in range(n_boot)]
    return fit(d), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def bets(d: pd.DataFrame, gap: str, odds: str, cut: float, c: float) -> dict:
    """Back on Betfair every side that Polymarket rates at least `cut` higher; profit per £1 after commission."""
    b = d[d[gap] >= cut]
    if len(b) < 20:
        return {"bets": len(b)}
    pnl = np.where(b["won"] == 1, (b[odds] - 1) * (1 - c), -1.0)
    per_match = pd.Series(pnl, index=b["slug"].values).groupby(level=0).sum()
    return {"bets": len(b), "profit_per_pound": pnl.mean(), "t": pnl.mean() / (pnl.std(ddof=1) / np.sqrt(len(pnl))),
            "matches": len(per_match), "won": float((b["won"] == 1).mean()), "expected": float((1 / b[odds]).mean())}


def main() -> None:
    d = build()
    d.to_csv(OUT / "panel.csv", index=False)
    n = d["slug"].nunique()
    print(f"{n} matches, {d['div'].nunique()} leagues, {d['kickoff'].min().date()} to {d['kickoff'].max().date()}")
    out = []
    for h in SNAP_HOURS:
        k = f"poly_s{h}"
        s = d.dropna(subset=[k]).copy()
        s["gap"], s["bf_move"], s["poly_move"] = s[k] - s["bf_pre"], s["bf_close"] - s["bf_pre"], s["poly_close"] - s[k]
        a, lo, hi = slope(s, "gap", "bf_move")
        b, lo2, hi2 = slope(s.assign(neg=-s["gap"]), "neg", "poly_move")
        out.append({"snapshot_hour": h, "matches": s["slug"].nunique(), "mean_abs_gap": s["gap"].abs().mean(),
                    "betfair_follows": a, "bf_lo": lo, "bf_hi": hi, "polymarket_follows": b, "pm_lo": lo2, "pm_hi": hi2})
        if h != 15:
            continue
        for cut in (0.02, 0.03, 0.05):
            for c in COMMISSION:
                out.append({"snapshot_hour": h, "test": f"back at snapshot odds, gap >= {cut:.0%}, commission {c:.0%}",
                            **bets(s, "gap", "bf_pre_odds", cut, c)})
        # the snapshot's own noise: a thin early Betfair book (prices summing well over 100%) corrects itself by the close
        for label, lo, hi in (("tight Betfair book (under 101%)", 0, 1.01), ("middling (101-103%)", 1.01, 1.03), ("thin (103% or more)", 1.03, 9)):
            g = s[(s["book_pre"] >= lo) & (s["book_pre"] < hi)]
            a, lo_, hi_ = slope(g, "gap", "bf_move", 200)
            out.append({"test": f"snapshot gap -> Betfair move, {label}", "matches": g["slug"].nunique(), "mean_abs_gap": g["gap"].abs().mean(),
                        "betfair_follows": a, "bf_lo": lo_, "bf_hi": hi_, "bets": int((g["gap"] >= 0.02).sum())})
        g = s.dropna(subset=["avg_pre"]).assign(avg_gap=lambda x: x["avg_pre"] - x["bf_pre"])
        a, lo_, hi_ = slope(g, "avg_gap", "bf_move", 200)
        out.append({"test": "bookmaker average instead of Polymarket -> Betfair move", "matches": g["slug"].nunique(),
                    "mean_abs_gap": g["avg_gap"].abs().mean(), "betfair_follows": a, "bf_lo": lo_, "bf_hi": hi_})
    d["gap_close"] = d["poly_close"] - d["bf_close"]
    for cut in (0.02, 0.03, 0.05):
        for c in COMMISSION:
            out.append({"test": f"back at closing odds, gap >= {cut:.0%}, commission {c:.0%}", **bets(d, "gap_close", "bf_close_odds", cut, c)})
    brier = {k: float(((d[k] - d["won"]) ** 2).groupby(d["slug"]).sum().mean()) for k in ("bf_pre", "bf_close", "poly_s15", "poly_close")}
    out.append({"test": "Brier score per match (lower is better)", **brier, "mean_abs_gap": d["gap_close"].abs().mean()})
    res = pd.DataFrame(out)
    res.to_csv(OUT / "results.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 30, "display.float_format", "{:.4f}".format)
    print(res.dropna(axis=1, how="all").to_string(index=False))


if __name__ == "__main__":
    main()
