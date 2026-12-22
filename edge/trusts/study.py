"""UK investment trusts: does buying after a wind-down is announced pay? Writes reports/trust_windup_study.md.

Data (all free): data/trusts/wayback.csv.gz (AIC page copies from the Internet Archive, including trusts that have since
gone), winddown_events.csv (date the board first proposed or confirmed a wind-down, read from the announcements),
winddown_ledger.csv (every payout: 'redeem' = that fraction of the holding bought back at that price, 'cash' and
'dividend' = paid per share held, 'final' = last payment, nothing left). Amounts are in pence, or dollars/euros for
trusts quoted in those. Entry is the first archive date after the announcement, usually a few weeks later."""
from pathlib import Path

import numpy as np
import pandas as pd

from edge.oddlot.fetch import bars

D = Path("data/trusts")
REPORT = Path("reports/trust_windup_study.md")
ANCHORS = ["SMT", "FCIT", "CTY", "PNL", "RCP", "HVPE", "TRIG", "UKW", "HICL", "BRWM", "PCT", "TEM", "CLDN", "LWDB", "GSF"]
COST = 0.03   # round trip: spread on a small trust plus 0.5% stamp duty
YEAR = 365


def panel() -> pd.DataFrame:
    """Archive history with the true pricing date: a copy's capture date can be weeks (once, a year) after its prices."""
    w = pd.read_csv(D / "wayback.csv.gz", parse_dates=["date"])
    vct = w["name"].fillna("").str.contains("VCT") | w["sector"].fillna("").str.contains("VCT")
    w = w[~w["epic"].isin(set(w[vct]["epic"])) & (w["price"] > 0) & (w["nav"] > 0)].copy()
    px = pd.DataFrame({n: bars(n + ".L") for n in ANCHORS}).ffill()
    true = {}
    for dt, g in w.groupby("date"):
        s = g[g["ccy"] == "GBX"].drop_duplicates("epic").set_index("epic")["price"].reindex(px.columns).dropna()
        x = px.loc[:dt + pd.Timedelta(days=3)].iloc[-900:]
        true[dt] = (x[s.index] / s - 1).abs().median(axis=1).idxmin()
    w["day"] = w["date"].map(true)
    return w.sort_values(["day", "date"]).drop_duplicates(["day", "epic"], keep="last").sort_values(["epic", "day"])


def value(led: pd.DataFrame, px: pd.Series, entry: pd.Timestamp, end: pd.Timestamp) -> float:
    """Worth at `end` of one share bought at `entry`: payouts held as cash plus what is left at the last known price."""
    held, cash = 1.0, 0.0
    for r in led[(led["date"] > entry) & (led["date"] <= end)].sort_values("date").itertuples():
        if r.kind == "redeem":
            cash += held * r.fraction * r.amount
            held *= 1 - r.fraction
        else:
            cash += held * r.amount
            if r.kind == "final":
                held = 0.0
    return cash + held * px[px.index <= end].iloc[-1]


def peers(by: dict, days: list, entry: pd.Timestamp, skip: set) -> float:
    """Average 12-month total return of all other trusts from about `entry` (last price for the ones that vanished)."""
    later = [x for x in days if YEAR <= (x - entry).days <= YEAR + 45]
    if not later:
        return np.nan
    x, out = later[0], []
    for e, g in by.items():
        if e in skip or entry not in g.index:
            continue
        if x in g.index and pd.notna(g["price_tr_1y"].get(x)):
            out.append(g.at[x, "price_tr_1y"] / 100)
        elif g.index[-1] < x:
            out.append(g["price"].iloc[-1] / g.at[entry, "price"] - 1)
    return float(np.clip(out, -1, 3).mean()) if out else np.nan


def events(w: pd.DataFrame) -> pd.DataFrame:
    ev = pd.read_csv(D / "winddown_events.csv", parse_dates=["announced"])
    led = pd.read_csv(D / "winddown_ledger.csv", parse_dates=["date"])
    by = {e: g.set_index("day") for e, g in w.groupby("epic")}
    days = sorted(w["day"].unique())
    last = days[-1]
    rows = []
    for r in ev.itertuples():
        g = by[r.epic]
        before, after = g[g.index <= r.announced], g[g.index > r.announced]
        entry = after.index[0]
        p0, lg = after["price"].iloc[0], led[led["epic"] == r.epic]
        full = (last - entry).days >= YEAR
        rows.append({"epic": r.epic, "name": g["name"].iloc[-1], "announced": r.announced, "entry": entry, "price": p0,
                     "disc_before": before["discount"].iloc[-1] if len(before) else np.nan, "disc_entry": after["discount"].iloc[0],
                     "ret12": value(lg, g["price"], entry, entry + pd.Timedelta(days=YEAR)) / p0 - 1 if full else np.nan,
                     "peer12": peers(by, days, entry, set(ev["epic"])) if full else np.nan,
                     "to_date": value(lg, g["price"], entry, pd.Timestamp("2100-01-01")) / p0 - 1,
                     "alive": g.index[-1] == last})
    return pd.DataFrame(rows).sort_values("announced")


def quintiles(w: pd.DataFrame) -> pd.DataFrame:
    by = {e: g.set_index("day") for e, g in w.groupby("epic")}
    days, rows = sorted(w["day"].unique()), []
    for s in days:
        later = [x for x in days if YEAR <= (x - s).days <= YEAR + 45]
        if not later:
            continue
        x = later[0]
        for r in w[w["day"] == s].itertuples():
            g = by[r.epic]
            if x in g.index and pd.notna(g.at[x, "price_tr_1y"]):
                rows.append((s, r.discount, g.at[x, "price_tr_1y"] / 100))
            elif g.index[-1] < x:
                rows.append((s, r.discount, g["price"].iloc[-1] / r.price - 1))
    q = pd.DataFrame(rows, columns=["day", "disc", "ret"]).dropna()
    q["ret"] = q["ret"].clip(-1, 3)
    q["q"] = q.groupby("day")["disc"].transform(lambda z: pd.qcut(z.rank(method="first"), 5, labels=False) + 1)
    return q.groupby(["day", "q"])["ret"].mean().unstack()


def mergers(w: pd.DataFrame) -> pd.DataFrame:
    """Trusts that vanished within 400 days of announcing a merger or reconstruction."""
    m = pd.read_csv(D / "merger_mentions.csv", parse_dates=["when"]).sort_values("when").groupby("epic").head(1)
    skip, rows = set(pd.read_csv(D / "winddown_events.csv")["epic"]), []
    end = w["day"].max()
    for r in m.itertuples():
        g = w[w["epic"] == r.epic].set_index("day")
        if r.epic in skip or g.empty or g.index[-1] == end or not 0 < (g.index[-1] - r.when).days < 400:
            continue
        b, a = g[g.index <= r.when], g[g.index > r.when]
        if len(b) and len(a):
            rows.append((r.epic, b["discount"].iloc[-1], a["discount"].iloc[0], a["price"].iloc[-1] / a["price"].iloc[0] - 1))
    return pd.DataFrame(rows, columns=["epic", "before", "entry", "ret"])


def tstat(x: pd.Series) -> float:
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))


def main() -> None:
    w = panel()
    e, q, m = events(w), quintiles(w), mergers(w)
    e.to_csv(D / "winddown_results.csv", index=False)
    d = e.dropna(subset=["ret12", "peer12"]).copy()
    d["ex"] = d["ret12"] - COST - d["peer12"]
    rng = np.random.default_rng(0)
    boot = np.percentile([rng.choice(d["ex"], len(d)).mean() for _ in range(5000)], [2.5, 97.5])
    trim = d.sort_values("ex").iloc[2:]
    lost = e["to_date"] < -0.25
    pct = lambda v: "0%" if abs(v) < 0.005 else f"{v:+.0%}"
    spread = w[(w["bid"] > 0) & (w["ask"] > 0) & w["epic"].isin(e["epic"])]
    L = ["# UK investment trust wind-downs: does buying the discount pay?", "",
         "*Free data only: AIC price and asset-value pages from the Internet Archive, announcements from Investegate. Code in `edge/trusts/`.*", "",
         "**Answer: no.** Buying after a wind-down was announced earned about "
         f"{pct(d['ret12'].mean())} over the next 12 months, against {pct(d['peer12'].mean())} for other trusts.", "",
         "## The idea", "",
         "Many UK trusts trade below the value of what they own. When a board decides to sell everything and hand back the cash, "
         "that gap should close, so buying after the announcement looks like buying a pound for 75p.", "",
         "## Wind-downs", "",
         f"- {len(e)} trusts whose board proposed or confirmed a wind-down from October 2022 to June 2026, including ones that have since gone.",
         "- Buy at the first archived price after the announcement (up to three months later, usually a few weeks).",
         "- Every capital return found in the announcements is counted, with the ordinary dividends that could be read.",
         f"- Costs: {COST:.0%} for the round trip (spread and stamp duty). The median quoted spread on these trusts was {(spread['ask'] / spread['bid'] - 1).median():.1%}.", "",
         "| | Trusts | 12-month return | Other trusts | Difference after costs | Median difference | Beat other trusts |", "|---|---|---|---|---|---|---|"]
    for lab, x in (("All with 12 months of data", d), ("Discount under 30% at entry", d[d["disc_entry"] > -30]),
                   ("Discount of 30% or more", d[d["disc_entry"] <= -30]), ("Leaving out the two worst", trim)):
        L.append(f"| {lab} | {len(x)} | {pct(x['ret12'].mean())} | {pct(x['peer12'].mean())} | {pct(x['ex'].mean())} | {pct(x['ex'].median())} | {(x['ex'] > 0).mean():.0%} |")
    L += ["", f"The difference after costs has a t-statistic of {tstat(d['ex']):.1f} and a 95% range of {pct(boot[0])} to {pct(boot[1])} from resampling. "
          "Many of these trusts overlap in time, so the true uncertainty is wider.", "",
          f"Why it fails: the stated asset value is often wrong. {int(lost.sum())} of the {len(e)} have lost more than a quarter of the purchase price to date "
          f"({', '.join(e[lost]['epic'])}), mostly holders of renewable energy, digital infrastructure, venture or loan assets that sold for much less than "
          "their book value or could not be sold. Trusts with easily sold assets started from small discounts, so there was little to gain.", "",
          "| Trust | Announced | Bought | Discount before | Discount at entry | 12 months | Other trusts | To date |", "|---|---|---|---|---|---|---|---|"]
    for r in e.itertuples():
        f = lambda v: "" if pd.isna(v) else pct(v)
        L.append(f"| {r.name} ({r.epic}) | {r.announced.date()} | {r.entry.date()} | {r.disc_before:.0f}% | {r.disc_entry:.0f}% | {f(r.ret12)} | {f(r.peer12)} | {f(r.to_date)} |")
    L += ["", "## Mergers and reconstructions", "",
          f"{len(m)} trusts that disappeared within 400 days of announcing a merger. The median discount was {-m['before'].median():.0f}% before and "
          f"{-m['entry'].median():.0f}% at the first price afterwards. The mean price change from there to the last price was {m['ret'].mean():+.1%}, before costs and dividends. Nothing left to earn.", "",
          "## Simply buying the cheapest trusts", "",
          "Every trust sorted into fifths by discount on each archive date, then 12-month total return.", "",
          "| Fifth | 1 (biggest discount) | 2 | 3 | 4 | 5 (smallest) |", "|---|---|---|---|---|---|",
          "| Mean return | " + " | ".join(f"{q[i].mean():.1%}" for i in range(1, 6)) + " |", "",
          f"The cheapest fifth beat the dearest by {(q[1] - q[5]).mean():+.1%} a year before costs, on {(q[1] > q[5]).mean():.0%} of dates. The windows overlap heavily. No usable edge.", "",
          "## Limits", "",
          "- Prices come from about 66 dates, so entry and exit are approximate. Buying within hours or days of an announcement is not tested.",
          "- Trusts with no Investegate page are missing. Home REIT and Asian Energy Impact Trust are left out because their shares were suspended or had no later price; both were bad outcomes, so including them would not help.",
          "- Some SWEF, NBMI and INOV redemption sizes are worked out from share counts, Residential Secure Income's payout in LIVE shares is valued at the market price at the time, and a few ordinary dividends are missing. "
          "That could understate the wind-down return by a few points, not by the size of the gap.",
          "- Other trusts' returns include dividends while they traded, and use the last price for the ones that vanished.",
          "- Holdings that are still being wound down are valued at the latest price.", ""]
    REPORT.write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
