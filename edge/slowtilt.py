"""Slow long-only "profitable and cheap" tilt: one thesis, hundreds of stocks, low turnover.

Thesis: companies that are both profitable (quality: gross profit/assets and ROA) and cheap (value: book/market
and earnings/price) earn more than the average company. The signal is the average of the value and quality
rank scores from the multi-factor study (fundamentals used only from their SEC filing date).

Portfolio: long only, equal weight the top N names. The book is only touched every `rebalance` months, and then with a
buffer: a current holding stays unless it has fallen below rank `buffer` * N, and the gaps are filled from the best-ranked
names. Weights drift with returns between rebalances. Turnover is measured against the drifted weights.

Compared with: the equal-weight universe (rebalanced monthly, cost-free) and, for context, the same top-N rebuilt every month.
Costs: turnover x half the round trip, scenarios 0.5%, 1% and 2% (config.SLOW_COSTS).
"""
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import config
from edge import momentum as mo, multifactor as mf, quality_value as qv

REPORT = Path("reports/slowtilt_study.md")
MONTHLY_CSV = Path("reports/slowtilt_monthly.csv")
UNIVERSES = {"us_large": "US large caps (S&P 500 members)", "us_smid": "US small and mid caps ($300m-$10bn)"}
# (N, rebalance months, buffer multiple of N; 1.0 = no buffer)
VARIANTS = [(100, 1, 1.0), (100, 6, 1.0), (100, 6, 2.0), (100, 12, 2.0), (200, 6, 2.0), (200, 12, 2.0), (50, 12, 2.0)]


def thesis_scores(raw: pd.DataFrame) -> pd.Series:
    """Average of value and quality rank scores; needs both."""
    z = mf.factor_scores(raw, mf.FACTORS["us_large"], 4)
    return z[["value", "quality"]].mean(axis=1, skipna=False).dropna()


def pick(scores: pd.Series, n: int, buffer: float, held) -> pd.Series:
    """Top-n equal weights, keeping holdings still ranked within buffer*n."""
    ranked = scores.sort_values(ascending=False)
    rank = pd.Series(np.arange(1, len(ranked) + 1), index=ranked.index)
    keep = [t for t in held if t in rank.index and rank[t] <= buffer * n]
    keep = sorted(keep, key=lambda t: rank[t])[:n]
    fill = [t for t in ranked.index if t not in set(keep)][: n - len(keep)]
    names = keep + fill
    return pd.Series(1.0 / len(names), index=names)


def run(score_by_month: dict, rets: pd.DataFrame, n: int, every: int, buffer: float, costs: list, min_ranked: int) -> pd.DataFrame:
    months = [m for m in sorted(score_by_month) if m + 1 in rets.index]
    w, rows, since = pd.Series(dtype=float), [], every
    for m in months:
        s = score_by_month[m]
        if len(s) < max(min_ranked, 2 * n):
            continue
        turnover = 0.0
        if since >= every or w.empty:
            target = pick(s, n, buffer, list(w.index))
            turnover = float(target.sub(w, fill_value=0).abs().sum())
            w, since = target, 0
        r = rets.loc[m + 1].reindex(w.index).fillna(0.0)  # a name with no price counts as flat (delisting losses are missed)
        gross = float((w * r).sum())
        uni = rets.loc[m + 1].reindex(list(s.index)).dropna()
        row = {"month": str(m + 1), "formed": str(m), "gross": gross, "bench_ew": float(uni.mean()) if len(uni) else np.nan,
               "turnover": turnover, "holdings": len(w), "eligible": len(s)}
        for c in costs:
            row[f"net_{c:g}"] = gross - turnover * c / 2
        rows.append(row)
        w = w * (1 + r)
        w = w / w.sum()
        since += 1
    return pd.DataFrame(rows)


def label(v) -> str:
    return f"top {v[0]}, every {v[1]}m" + (f", buffer {v[2]:g}x" if v[2] > 1 else ", no buffer")


def verdict(df: pd.DataFrame, costs: list) -> str:
    real = f"net_{costs[1]:g}"
    x = df[real] - df["bench_ew"]
    t = mo.stats(x)["t"]
    g = (df["gross"] - df["bench_ew"]).mean() * 12
    txt = (f"{x.mean() * 12:+.1%} a year vs the equal-weight universe at {costs[1]:.0%} round trip (t {t:.2f}); "
           f"{g:+.1%} before costs")
    return ("EDGE: " if x.mean() > 0 and t >= 2 else "NO EDGE: ") + txt


def section(u: str, results: dict, costs: list, split: str, notes: list) -> list[str]:
    primary = (100, 12, 2.0)
    df = results[primary]
    lines = [f"## {UNIVERSES[u]}", "", f"**Verdict ({label(primary)}):** {verdict(df, costs)}.", "",
             f"{df['month'].iloc[0]} to {df['month'].iloc[-1]} ({len(df)} months); median {df['eligible'].median():.0f} ranked stocks a month.", "",
             "| variant | gross CAGR | excess before costs | " + " | ".join(f"excess net {c:.1%}" for c in costs) + " | t (net " + f"{costs[1]:.0%}) | turnover per year | excess net {costs[1]:.0%} since {split} |",
             "|---|---|---|" + "---|" * (len(costs) + 3)]
    for v, d in results.items():
        late = d[d["formed"] >= split]
        ex = lambda col, part=d: (part[col] - part["bench_ew"]).mean() * 12  # noqa: E731
        lines.append(f"| {label(v)} | {mo.stats(d['gross'])['ann']:+.1%} | {ex('gross'):+.1%} | "
                     + " | ".join(f"{ex(f'net_{c:g}'):+.1%}" for c in costs)
                     + f" | {mo.stats(d[f'net_{costs[1]:g}'] - d['bench_ew'])['t']:.2f} | {d['turnover'].sum() / len(d) * 12:.0%} | {ex(f'net_{costs[1]:g}', late):+.1%} |")
    lines += ["", "Primary variant, outright returns:", "", "| period | series | CAGR | Sharpe | max drawdown |", "|---|---|---|---|---|"]
    for name, part in (("all", df), (f"before {split}", df[df["formed"] < split]), (f"from {split}", df[df["formed"] >= split])):
        for col, nm in (("gross", "gross"), (f"net_{costs[1]:g}", f"net {costs[1]:.0%}"), ("bench_ew", "EW universe")):
            s = mo.stats(part[col])
            lines.append(f"| {name} | {nm} | {s['ann']:+.1%} | {s['sharpe']:.2f} | {s['maxdd']:.0%} |")
    return lines + ["", "Notes:", ""] + [f"- {x}" for x in notes] + [""]


def report(sections: dict, costs: list, split: str) -> str:
    head = ["# Slow long-only quality + value tilt", "",
            "Question: can one simple thesis (profitable and cheap companies), spread over 100-200 stocks and traded rarely, beat "
            "the average stock after realistic retail costs? The monthly multi-factor long/short lost money mostly through trading costs "
            "(170-260% turnover a month), so this version holds for 6-12 months and uses a rank buffer to avoid pointless swaps.", "",
            "Rule: long-only, equal weight the top N by the average of the value (book/market, earnings/price) and quality (gross profit/assets, ROA) "
            "ranks, rebuilt every 6 or 12 months; between rebuilds a holding is kept while it stays inside the top buffer x N. "
            f"Benchmark: equal weight over every ranked stock, rebalanced monthly and cost-free. Costs per scenario: {', '.join(f'{c:.1%}' for c in costs)} round trip "
            "on turnover measured against drifted weights. Verdict rule: positive excess at 1% round trip with t >= 2.", "", "## Summary", ""]
    body = []
    for u, (lines, v) in sections.items():
        head.append(f"- **{UNIVERSES[u]}:** {v}")
        body += lines
    body += ["## Biases", "",
             "- Survivorship: the stock lists are today's tickers, and Yahoo has no history for most delisted companies. Cheap, low-quality "
             "small caps are the ones that go bust or are delisted, so removing them flatters a value tilt. Treat the small-cap numbers as an upper bound.",
             "- A holding with no next-month price is treated as flat, so delisting losses are missed.",
             "- Variants are shown side by side without picking a winner in sample; the verdict uses the pre-declared primary variant (top 100, 12 months, 2x buffer).",
             f"", f"Monthly series of the primary variants: `{MONTHLY_CSV}`."]
    return "\n".join(head + [""] + body) + "\n"


def main() -> None:
    costs, split = config.SLOW_COSTS, str(pd.Period(config.MF_SPLIT, "M"))
    first_us = pd.Period(config.MF_FIRST_FORMATION_US, "M")
    membership = mo.load_membership(requests.get(config.SP500_MEMBERSHIP_URL, timeout=60).text)
    start = membership.index[membership.index <= first_us.to_timestamp()].max()
    membership = membership[membership.index >= start].map(lambda s: frozenset(qv.norm_ticker(t) for t in s))
    sp_tickers = set().union(*membership.tolist())
    tj = qv.sec_json(config.SEC_TICKERS_EXCHANGE_URL)
    cik_all = qv.ticker_to_cik(tj)
    ex = pd.DataFrame(tj["data"], columns=tj["fields"])
    ex = ex[ex["exchange"].isin(["NYSE", "Nasdaq"])].drop_duplicates("cik")
    smid_set = {qv.norm_ticker(t) for t in ex["ticker"]}
    tickers = sorted((sp_tickers & set(cik_all)) | smid_set)
    cik_of = {t: cik_all[t] for t in tickers if t in cik_all}
    print(f"slowtilt: {len(tickers)} US tickers; fetching prices")
    px = mf.fetch_prices({t: t.replace(".", "-") for t in tickers}, workers=4)
    with tempfile.TemporaryDirectory() as tmp:
        zp = Path(tmp) / "companyfacts.zip"
        mf.download(config.SEC_COMPANYFACTS_ZIP_URL, zp)
        facts = mf.load_facts_zip(zp, {cik_of[t] for t in px["adj"].columns if t in cik_of})
    months = [m for m in px["close"].index if m >= first_us]
    members = mo.members_at_month_ends(membership, pd.PeriodIndex(months))
    large_raw, smid_raw = mf.us_raw_panels(px, facts, cik_of, members, months, smid_set)
    rets, bad = mo.clean_returns(px["adj"])
    sections, monthly = {}, []
    for u, raw in (("us_large", large_raw), ("us_smid", smid_raw)):
        scores = {m: thesis_scores(r) for m, r in raw.items() if len(r)}
        scores = {m: s for m, s in scores.items() if len(s)}
        results = {v: run(scores, rets, v[0], v[1], v[2], costs, config.MF_MIN_RANKED) for v in VARIANTS}
        notes = [f"{px['adj'].shape[1]} US tickers priced; {bad} bad stock-month returns dropped.",
                 f"Stocks with both value and quality scores per month: median {np.median([len(s) for s in scores.values()]):.0f}."]
        sections[u] = (section(u, results, costs, split, notes), verdict(results[(100, 12, 2.0)], costs))
        monthly.append(results[(100, 12, 2.0)].assign(universe=u))
    REPORT.parent.mkdir(exist_ok=True)
    pd.concat(monthly, ignore_index=True).to_csv(MONTHLY_CSV, index=False)
    md = report(sections, costs, split)
    REPORT.write_text(md)
    print(md)
