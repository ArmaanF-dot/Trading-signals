"""Composite multi-factor long/short backtest: buy the top N stocks on a blended score, short the bottom N.

Each month-end every stock in a universe gets five factor scores, each a cross-sectional rank (higher = better):

- mom: 12-1 month return (skip the latest month)          - rev: minus last month's return (short-term reversal)
- lowvol: minus the volatility of the last 24 monthly returns
- value: average rank of book/market and earnings/price  - quality: average rank of gross profit/assets and ROA
(value and quality come from SEC XBRL figures already filed by that date, exactly as in the quality/value study).

Composites:
- "ew": the plain average of the available factor ranks. Nothing is fitted, the factors and their signs come
  from the literature (all published well before 2010), so every month of the test is out of sample.
- "icw": walk-forward weights, each factor weighted by its average rank IC over the previous 36 months
  (negative averages get zero weight). Only ICs already realised at formation are used.

Portfolios, rebalanced monthly (or held 3 months with overlapping cohorts): long the top N equal weight,
short the bottom N equal weight. Long/short return = long leg - short leg (self-financing, so it is compared
with zero). Long-only = the long leg compared with the equal-weight universe.

Universes:
- us_large: point-in-time S&P 500 members (the momentum/quality studies' list).
- us_smid: NYSE/Nasdaq stocks that were not S&P 500 members that month, $300m-$10bn market cap at formation,
  raw price >= $3, median monthly dollar volume over 3 months >= $20m.
- uk: today's FTSE 350 minus investment trusts (a November 2026 snapshot), price factors only (no free UK
  fundamentals). Survivorship bias here is heavy and stated in the report.

Costs: turnover x half the round trip on each leg, plus an annual charge on the short book (stock borrow, or
spread-bet financing for a UK retail account). Three scenarios per universe, see config.MF_COSTS.
"""
import io
import json
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import config
from edge import momentum as mo, quality_value as qv

REPORT = Path("reports/multifactor_study.md")
MONTHLY_CSV = Path("reports/multifactor_monthly.csv")
UK_LIST = Path("data/ftse350_constituents.csv")
UK_EXCLUDE_SECTORS = {"Investment Trusts", "Equity Investment Instruments"}

FACTORS = {"us_large": ["mom", "rev", "lowvol", "value", "quality"],
           "us_smid": ["mom", "rev", "lowvol", "value", "quality"],
           "uk": ["mom", "rev", "lowvol"]}
MIN_FACTORS = {"us_large": 4, "us_smid": 4, "uk": 3}
SIZES = {"us_large": [50, 100], "us_smid": [50, 100, 200], "uk": [25, 50]}
PRIMARY_N = {"us_large": 100, "us_smid": 100, "uk": 50}
HOLDS = [1, 3]
NAMES = {"us_large": "US large caps (S&P 500 members)", "us_smid": "US small and mid caps ($300m-$10bn)",
         "uk": "UK FTSE 350 (today's members, price factors only)"}


# ---------- prices ----------

def parse_chart(js: dict) -> tuple[pd.Series, pd.Series, pd.Series, list]:
    """Yahoo monthly chart JSON -> (adjusted close, split-adjusted close, volume, splits), months as periods."""
    adj, close, splits = qv.parse_chart(js)
    res = js["chart"]["result"][0]
    idx = pd.to_datetime(res["timestamp"], unit="s").normalize()
    vol = pd.Series(res["indicators"]["quote"][0].get("volume") or [np.nan] * len(idx), index=idx, dtype=float).dropna()
    vol.index = vol.index.to_period("M")
    vol = vol[~vol.index.duplicated(keep="last")]
    return adj, close, vol, splits


def fetch_prices(symbols: dict, workers: int = 3, retry_pause: float = 90.0, passes: int = 3, get_json=None) -> dict:
    """{key: yahoo symbol} -> {"adj", "close", "volume": month x key DataFrames, "splits": {key: [...]}}."""
    url = config.YAHOO_MONTHLY_MAX_URL + "&events=split"

    def default_get(sym):
        for attempt in range(4):
            try:
                r = requests.get(url.format(symbol=sym), headers={"User-Agent": config.YAHOO_USER_AGENT}, timeout=20)
                if r.status_code in (429, 500, 502, 503):
                    time.sleep(2 ** attempt)
                    continue
                return r.json() if r.status_code == 200 else None
            except (requests.RequestException, ValueError):
                return None
        return None
    get_json = get_json or default_get

    def one(k):
        js = get_json(symbols[k])
        try:
            return k, parse_chart(js) if js else None
        except (KeyError, IndexError, TypeError, ValueError):
            return k, None

    todo, got = sorted(symbols), {}
    for attempt in range(passes):
        with ThreadPoolExecutor(workers) as ex:
            for k, v in ex.map(one, todo):
                if v is not None and not v[0].empty:
                    got[k] = v
        todo = [k for k in todo if k not in got]
        print(f"multifactor: price pass {attempt + 1}: {len(got)} priced, {len(todo)} empty")
        if not todo or attempt == passes - 1:
            break
        time.sleep(retry_pause)
    frame = lambda i: pd.DataFrame({k: v[i] for k, v in got.items()}).sort_index()  # noqa: E731
    return {"adj": frame(0), "close": frame(1), "volume": frame(2), "splits": {k: v[3] for k, v in got.items()}}


# ---------- fundamentals ----------

def load_facts_zip(path, ciks) -> dict:
    """{cik: qv.Facts} for the wanted CIKs from SEC's bulk companyfacts.zip."""
    want, out = set(ciks), {}
    with zipfile.ZipFile(path) as z:
        names = {n[3:13]: n for n in z.namelist() if n.startswith("CIK") and n.endswith(".json")}
        for i, c in enumerate(sorted(want & set(names))):
            try:
                out[c] = qv.Facts(qv.tidy_facts(json.loads(z.read(names[c]))))
            except Exception as exc:  # malformed company file: skip it
                print(f"multifactor: bad facts for {c}: {exc}")
            if i % 500 == 0:
                print(f"multifactor: facts {i}/{len(want)}")
    return out


def fundamentals_at(facts: "qv.Facts", d: np.datetime64, close: float, splits: list) -> dict:
    """bm, ep, gpa, roa, mcap for one company as known at d (NaN where missing or stale)."""
    out = qv.signals_at(facts, d, close, splits)
    out["roa"] = np.nan
    ni, e = facts.latest("net_income", d, config.QV_MAX_ANNUAL_AGE_DAYS)
    if e is not None:
        assets, _ = facts.latest("assets", d, config.QV_MAX_ANNUAL_AGE_DAYS, end=e)
        if assets > 0:
            out["roa"] = ni / assets
    return out


# ---------- factor scores ----------

def rank_z(s: pd.Series) -> pd.Series:
    """Cross-sectional rank mapped to (-0.5, 0.5); NaN stays NaN."""
    ok = s.dropna()
    if ok.empty:
        return s * np.nan
    return ((ok.rank() - 0.5) / len(ok) - 0.5).reindex(s.index)


def price_features(rets: pd.DataFrame) -> dict:
    """{name: month x ticker} known at each month-end, higher = better."""
    return {"mom": mo.signal(rets),
            "rev": -rets,
            "lowvol": -rets.rolling(24, min_periods=18).std()}


def factor_scores(raw: pd.DataFrame, factors: list, min_factors: int) -> pd.DataFrame:
    """raw has columns mom, rev, lowvol (and bm, ep, gpa, roa for US). Returns rank scores per factor plus
    the equal-weight composite `ew`; rows with fewer than min_factors scores are dropped."""
    z = pd.DataFrame(index=raw.index)
    for f in ("mom", "rev", "lowvol"):
        z[f] = rank_z(raw[f])
    if "value" in factors:
        z["value"] = pd.concat([rank_z(raw["bm"]), rank_z(raw["ep"])], axis=1).mean(axis=1)
        z["quality"] = pd.concat([rank_z(raw["gpa"]), rank_z(raw["roa"])], axis=1).mean(axis=1)
    z = z[factors]
    z = z[z.notna().sum(axis=1) >= min_factors]
    for f in factors:  # re-rank on the final universe so every factor has the same spread
        z[f] = rank_z(z[f])
    z["ew"] = z[factors].mean(axis=1)
    return z


def rank_ic(score: pd.Series, nxt: pd.Series) -> float:
    both = pd.concat([score, nxt], axis=1).dropna()
    if len(both) < 20:
        return np.nan
    return float(both.iloc[:, 0].rank().corr(both.iloc[:, 1].rank()))


def add_ic_weighted(scores: dict, rets: pd.DataFrame, factors: list, lookback: int) -> pd.DataFrame:
    """Adds `icw` to every month's frame in place; returns the month x factor table of realised rank ICs.
    The IC of formation k is known at the end of k+1, so month m uses formations up to m-1."""
    months = sorted(scores)
    ic = pd.DataFrame(index=pd.PeriodIndex(months, freq="M"), columns=factors, dtype=float)
    for m in months:
        if m + 1 in rets.index:
            for f in factors:
                ic.at[m, f] = rank_ic(scores[m][f], rets.loc[m + 1])
    for m in months:
        past = ic[(ic.index < m) & (ic.index >= m - lookback)]
        w = past.mean().clip(lower=0).fillna(0) if len(past) >= 12 else pd.Series(1.0, index=factors)
        if w.sum() <= 0:
            w = pd.Series(1.0, index=factors)
        z = scores[m][factors]
        wz = z.mul(w, axis=1).sum(axis=1) / z.notna().mul(w, axis=1).sum(axis=1).replace(0, np.nan)
        scores[m]["icw"] = wz
    return ic


# ---------- portfolios ----------

def legs(scores: dict, col: str, n: int, rets: pd.DataFrame, min_ranked: int) -> tuple[dict, dict, dict, dict]:
    """Top-N and bottom-N equal weights per month, plus sizes and the ranked universe."""
    top, bottom, sizes, uni = {}, {}, {}, {}
    for m, df in scores.items():
        if m + 1 not in rets.index:
            continue
        s = df[col].dropna()
        sizes[m], uni[m] = (len(s), len(df)), list(s.index)
        if len(s) < max(min_ranked, 2 * n):
            continue
        s = s.sort_values(ascending=False)
        top[m] = pd.Series(1.0 / n, index=s.index[:n])
        bottom[m] = pd.Series(1.0 / n, index=s.index[-n:])
    return top, bottom, sizes, uni


def run_long_short(top, bottom, sizes, uni, rets, hold: int, scenarios: dict) -> pd.DataFrame:
    """Monthly rows: long, short, bench_ew, ls_gross, turnovers, and ls_net_<k> / lo_net_<k> per cost scenario."""
    lg = mo.run_picks(top, sizes, rets, uni, hold, [])
    sh = mo.run_picks(bottom, sizes, rets, uni, hold, [])
    if lg.empty or sh.empty:
        return pd.DataFrame()
    df = lg[["month", "formed", "gross", "bench_ew", "turnover", "holdings", "eligible"]].rename(
        columns={"gross": "long", "turnover": "turn_long"}).merge(
        sh[["month", "gross", "turnover"]].rename(columns={"gross": "short", "turnover": "turn_short"}), on="month")
    df["ls_gross"] = df["long"] - df["short"]
    for k, (rt, carry) in scenarios.items():
        df[f"ls_net_{k}"] = df["ls_gross"] - (df["turn_long"] + df["turn_short"]) * rt / 2 - carry / 12
        df[f"lo_net_{k}"] = df["long"] - df["turn_long"] * rt / 2
    return df


# ---------- report ----------

def _ann(x: pd.Series) -> float:
    return float(x.mean() * 12)


def verdict(df: pd.DataFrame, scenarios: dict) -> str:
    """Edge = long/short net of retail costs (2% round trip + short carry) positive with t >= 2."""
    out = []
    for k in ("low", "retail_2"):
        s = mo.stats(df[f"ls_net_{k}"])
        out.append((k, _ann(df[f"ls_net_{k}"]), s["t"]))
    lo = df["lo_net_retail_2"] - df["bench_ew"]
    lo_t = mo.stats(lo)["t"]
    edge = out[1][1] > 0 and out[1][2] >= 2
    txt = (f"long/short {out[0][1]:+.1%} a year (t {out[0][2]:.2f}) at low costs, {out[1][1]:+.1%} (t {out[1][2]:.2f}) at retail "
           f"costs; long-only {_ann(lo):+.1%} a year vs the equal-weight universe at retail costs (t {lo_t:.2f})")
    return ("EDGE: " if edge else "NO EDGE: ") + txt


def variant_table(results: dict, split: str) -> list[str]:
    lines = ["| composite | N | hold | L/S gross | L/S net low | L/S net retail 2% | t (retail) | long-only excess, retail 2% | t | monthly turnover (L+S) | L/S net retail since " + split + " |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for (col, n, h), df in results.items():
        if df.empty:
            continue
        lo = df["lo_net_retail_2"] - df["bench_ew"]
        late = df[df["formed"] >= split]["ls_net_retail_2"]
        lines.append(f"| {col} | {n} | {h} | {_ann(df['ls_gross']):+.1%} | {_ann(df['ls_net_low']):+.1%} | "
                     f"{_ann(df['ls_net_retail_2']):+.1%} | {mo.stats(df['ls_net_retail_2'])['t']:.2f} | {_ann(lo):+.1%} | "
                     f"{mo.stats(lo)['t']:.2f} | {(df['turn_long'] + df['turn_short']).mean():.0%} | {_ann(late):+.1%} |")
    return lines


def primary_table(df: pd.DataFrame, scenarios: dict, split: str) -> list[str]:
    lines = ["| period | series | ann. mean | CAGR | Sharpe | max drawdown | t-stat |", "|---|---|---|---|---|---|---|"]
    for label, part in (("all", df), (f"before {split}", df[df["formed"] < split]), (f"from {split}", df[df["formed"] >= split])):
        cols = [("L/S gross", part["ls_gross"])] + [(f"L/S net {k}", part[f"ls_net_{k}"]) for k in scenarios] + \
               [("long leg gross", part["long"]), ("short leg gross", part["short"]), ("EW universe", part["bench_ew"]),
                ("long-only excess, retail 2%", part["lo_net_retail_2"] - part["bench_ew"])]
        for name, s in cols:
            st = mo.stats(s)
            lines.append(f"| {label} | {name} | {_ann(s):+.1%} | {st['ann']:+.1%} | {st['sharpe']:.2f} | {st['maxdd']:.0%} | {st['t']:.2f} |")
    return lines


def ic_table(ic: pd.DataFrame, split: str) -> list[str]:
    lines = ["| factor | mean monthly rank IC | t | mean IC since " + split + " | t |", "|---|---|---|---|---|"]
    for f in ic.columns:
        a, b = ic[f].dropna(), ic[f][ic.index >= pd.Period(split, "M")].dropna()
        ta = a.mean() / (a.std() / np.sqrt(len(a))) if len(a) > 2 else np.nan
        tb = b.mean() / (b.std() / np.sqrt(len(b))) if len(b) > 2 else np.nan
        lines.append(f"| {f} | {a.mean():+.3f} | {ta:.2f} | {b.mean():+.3f} | {tb:.2f} |")
    return lines


def universe_section(u: str, results: dict, ic: pd.DataFrame, info: dict, split: str) -> list[str]:
    key = ("ew", PRIMARY_N[u], 1)
    df = results.get(key, pd.DataFrame())
    sc = config.MF_COSTS[u]
    lines = [f"## {NAMES[u]}", ""]
    if df.empty:
        return lines + ["Not enough data to run this universe.", ""]
    lines += [f"**Verdict (equal-weight composite, top/bottom {PRIMARY_N[u]}, monthly):** {verdict(df, sc)}.", "",
              f"{df['month'].iloc[0]} to {df['month'].iloc[-1]} ({len(df)} months); median {df['eligible'].median():.0f} ranked stocks a month. "
              "Cost scenarios (round trip, annual short carry): " + "; ".join(f"{k} {v[0]:.1%} + {v[1]:.1%}" for k, v in sc.items()) + ".", "",
              "### Primary variant", ""] + primary_table(df, sc, split)
    lines += ["", "### Every variant", ""] + variant_table(results, split)
    lines += ["", "### Single factors (rank IC with next month's return)", ""] + ic_table(ic, split)
    lines += ["", "### Data notes", ""] + [f"- {x}" for x in info.get("notes", [])] + [""]
    return lines


def report(sections: dict, split: str) -> str:
    head = ["# Composite multi-factor long/short portfolios", "",
            "Question: does a blended factor score (momentum, short-term reversal, low volatility, value, quality) make money if you "
            "buy the top N and short the bottom N each month, on US large caps, US small/mid caps and UK stocks? Earlier single-factor "
            "studies on the S&P 500 (momentum, reversal, quality/value, ML ranking) found nothing after costs.", "",
            "Rules: each month-end rank the universe on each factor, average the ranks (`ew`, nothing fitted) or weight them by each "
            "factor's trailing 36-month rank IC (`icw`, walk-forward). Long the top N, short the bottom N, equal weight, rebalanced "
            "monthly (hold 1) or as three overlapping monthly cohorts (hold 3). Long/short return = long leg minus short leg; long-only "
            "is the long leg against the equal-weight universe. Fundamentals are used only from their SEC filing date. "
            "Verdict rule: an edge needs the long/short return net of retail costs (2% round trip plus 2.5% a year to carry the short "
            "book through spread bets or borrow) to be positive with t >= 2.", "",
            "## Summary", ""]
    for u, (sec, verdict_line) in sections.items():
        head.append(f"- **{NAMES[u]}:** {verdict_line}")
    body = []
    for sec, _ in sections.values():
        body += sec
    body += ["## Biases common to all universes", "",
             "- Survivorship: prices come from Yahoo, which has no history for most delisted companies, and the US company list is "
             "today's SEC ticker file. Stocks that went bust or were taken over are missing. Bankruptcies would mostly have sat in the "
             "short leg (weak momentum, high volatility, low quality), so the short leg misses some of its best trades; takeovers of cheap "
             "small companies would have helped the long leg. The UK list is today's FTSE 350, which is worse: every stock in it survived.",
             "- Held names with no next-month price are dropped and the book reweighted, so delisting returns are missed.",
             f"- Stock-month returns above +{config.MOMENTUM_MAX_MONTHLY_RET:.0%} are dropped as bad data (recycled tickers).",
             "- Equal weighting in small caps tilts towards the least liquid names; the dollar-volume filter limits this but does not remove it.",
             "", f"Monthly series of the primary variants: `{MONTHLY_CSV}`."]
    return "\n".join(head + [""] + body) + "\n"


# ---------- universes ----------

def run_universe(u: str, raw_by_month: dict, rets: pd.DataFrame, split: str) -> tuple[dict, pd.DataFrame]:
    factors = FACTORS[u]
    scores = {m: factor_scores(raw, factors, MIN_FACTORS[u]) for m, raw in raw_by_month.items()}
    scores = {m: s for m, s in scores.items() if len(s)}
    ic = add_ic_weighted(scores, rets, factors, config.MF_IC_LOOKBACK)
    results = {}
    for col in ("ew", "icw"):
        for n in SIZES[u]:
            top, bottom, sizes, uni = legs(scores, col, n, rets, config.MF_MIN_RANKED if u != "uk" else 100)
            for h in HOLDS:
                results[(col, n, h)] = run_long_short(top, bottom, sizes, uni, rets, h, config.MF_COSTS[u])
    return results, ic


def median_dollar_volume(close: pd.DataFrame, volume: pd.DataFrame) -> pd.DataFrame:
    dv = (close * volume.reindex_like(close))
    return dv.rolling(3, min_periods=2).median()


def us_raw_panels(prices_: dict, facts: dict, cik_of: dict, members: dict, months, smid_set: set) -> tuple[dict, dict]:
    """{month: raw factor inputs} for us_large and us_smid."""
    adj, close, splits = prices_["adj"], prices_["close"], prices_["splits"]
    rets, _ = mo.clean_returns(adj)
    pf = price_features(rets)
    dv = median_dollar_volume(close, prices_["volume"])
    lo, hi = config.MF_SMID_MCAP
    large, smid = {}, {}
    for m in months:
        if m not in close.index:
            continue
        d = np.datetime64(m.to_timestamp(how="end").normalize())
        mem = members.get(m, frozenset())
        row = close.loc[m].dropna()
        rows, seen = {}, set()
        for t, p in row.items():
            c = cik_of.get(t)
            if c is None or c not in facts or c in seen:
                continue
            in_sp = t in mem
            if not in_sp and t not in smid_set:
                continue
            if float(p) * qv.split_factor(splits.get(t, []), pd.Timestamp(d)) < config.MF_MIN_PRICE_US:
                continue  # raw (unsplit) price at formation
            if not in_sp and not dv.at[m, t] >= config.MF_MIN_DOLLAR_VOLUME_US:
                continue
            f = fundamentals_at(facts[c], d, float(p), splits.get(t, []))
            if pd.isna(f["mcap"]) or (not in_sp and not lo <= f["mcap"] <= hi):
                continue
            seen.add(c)
            f.update({k: pf[k].at[m, t] for k in pf})
            f["sp"] = in_sp
            rows[t] = f
        df = pd.DataFrame.from_dict(rows, orient="index")
        if df.empty:
            continue
        large[m] = df[df["sp"]]
        smid[m] = df[~df["sp"]]
    return large, smid


def uk_raw_panels(prices_: dict, months) -> dict:
    adj, close = prices_["adj"], prices_["close"]
    rets, _ = mo.clean_returns(adj)
    pf = price_features(rets)
    gbp = median_dollar_volume(close / 100, prices_["volume"])  # .L quotes are in pence
    out = {}
    for m in months:
        if m not in close.index:
            continue
        ok = [t for t in close.columns if pd.notna(close.at[m, t]) and gbp.at[m, t] >= config.MF_MIN_GBP_VOLUME_UK]
        if ok:
            out[m] = pd.DataFrame({k: pf[k].loc[m, ok] for k in pf})
    return out


def uk_symbols(text: str) -> dict:
    df = pd.read_csv(io.StringIO(text))
    df = df[~df["sector"].isin(UK_EXCLUDE_SECTORS)]
    return {t: t.strip().rstrip(".").replace(".", "-") + ".L" for t in df["ticker"].astype(str)}


def download(url: str, dest: Path) -> None:
    headers = {"User-Agent": config.sec_user_agent()}
    with requests.get(url, headers=headers, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)


def main() -> None:
    split = str(pd.Period(config.MF_SPLIT, "M"))
    first_us, first_uk = pd.Period(config.MF_FIRST_FORMATION_US, "M"), pd.Period(config.MF_FIRST_FORMATION_UK, "M")
    sections, monthly = {}, []

    # --- UK first (small and quick) ---
    uk_sym = uk_symbols(UK_LIST.read_text())
    print(f"multifactor: UK {len(uk_sym)} stocks; fetching prices")
    uk_px = fetch_prices(uk_sym)
    uk_months = [m for m in uk_px["close"].index if m >= first_uk]
    uk_raw = uk_raw_panels(uk_px, uk_months)
    uk_rets, uk_bad = mo.clean_returns(uk_px["adj"])
    res, ic = run_universe("uk", uk_raw, uk_rets, split)
    info = {"notes": [f"{len(uk_sym)} of today's FTSE 350 after dropping investment trusts; {uk_px['adj'].shape[1]} priced by Yahoo.",
                      "Membership is today's, so every stock in the test survived to November 2026 and was big enough to be in the index now. "
                      "This flatters the long leg and momentum in particular, and treat UK numbers as an upper bound.",
                      f"Liquidity filter: median monthly turnover over 3 months >= £{config.MF_MIN_GBP_VOLUME_UK / 1e6:.0f}m.",
                      f"{uk_bad} bad stock-month returns dropped."]}
    sections["uk"] = (universe_section("uk", res, ic, info, split), _summary(res, "uk"))
    monthly.append(_tag(res, "uk"))

    # --- US ---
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
    print(f"multifactor: US {len(tickers)} tickers ({len(sp_tickers & set(cik_all))} S&P members with a CIK); fetching prices")
    us_px = fetch_prices({t: t.replace(".", "-") for t in tickers}, workers=4)
    with tempfile.TemporaryDirectory() as tmp:
        zp = Path(tmp) / "companyfacts.zip"
        print("multifactor: downloading SEC companyfacts.zip")
        download(config.SEC_COMPANYFACTS_ZIP_URL, zp)
        facts = load_facts_zip(zp, {cik_of[t] for t in us_px["adj"].columns if t in cik_of})
    us_months = [m for m in us_px["close"].index if m >= first_us]
    members = mo.members_at_month_ends(membership, pd.PeriodIndex(us_months))
    large_raw, smid_raw = us_raw_panels(us_px, facts, cik_of, members, us_months, smid_set)
    us_rets, us_bad = mo.clean_returns(us_px["adj"])
    common = [f"{len(tickers)} US tickers requested, {us_px['adj'].shape[1]} priced by Yahoo, {len(facts)} companies with SEC XBRL facts.",
              f"{us_bad} bad stock-month returns dropped across the US panel."]
    for u, raw in (("us_large", large_raw), ("us_smid", smid_raw)):
        res, ic = run_universe(u, raw, us_rets, split)
        sizes = [len(v) for v in raw.values()]
        notes = common + [f"Stocks passing the filters per month: median {np.median(sizes):.0f}, min {min(sizes) if sizes else 0}."]
        if u == "us_large":
            notes.append("S&P 500 membership is point in time, but members without a current SEC CIK or Yahoo history are missing.")
        else:
            notes.append("The candidate list is today's NYSE/Nasdaq companies (one ticker per CIK), so small caps that delisted "
                         "between 2010 and 2026 are missing. This is the biggest weakness of the small-cap test.")
        sections[u] = (universe_section(u, res, ic, {"notes": notes}, split), _summary(res, u))
        monthly.append(_tag(res, u))

    order = {k: sections[k] for k in ("us_large", "us_smid", "uk") if k in sections}
    REPORT.parent.mkdir(exist_ok=True)
    pd.concat([m for m in monthly if not m.empty], ignore_index=True).to_csv(MONTHLY_CSV, index=False)
    md = report(order, split)
    REPORT.write_text(md)
    print(md)


def _summary(results: dict, u: str) -> str:
    df = results.get(("ew", PRIMARY_N[u], 1), pd.DataFrame())
    return "not enough data" if df.empty else verdict(df, config.MF_COSTS[u]) + "."


def _tag(results: dict, u: str) -> pd.DataFrame:
    df = results.get(("ew", PRIMARY_N[u], 1), pd.DataFrame())
    return df.assign(universe=u) if not df.empty else df
