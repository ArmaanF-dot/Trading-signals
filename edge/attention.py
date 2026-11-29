"""Wikipedia attention before earnings: does it predict the surprise or the drift after it?

Free stand-in for paid web-traffic data: daily English Wikipedia pageviews (human traffic only,
Wikimedia REST API, July 2015 onward) for each company's article, matched through Wikidata's SEC
CIK property (P5531). Events and returns come from the PEAD study (reports/pead_events.csv.gz).

Signals, all known 3 days before the earnings 8-K is filed (pageviews publish with about a day's lag):
- yoy: log views over the 28 days ending 3 days before filing, minus the same 28 days a year earlier;
- qoq: log views over the 91 days ending 3 days before filing, minus the 91 days before that.

Targets: the earnings announcement return (EAR, close before the filing to the first close after,
minus SPY), which you can only capture by holding through the announcement; and the 20/60-day
excess returns after the PEAD study's post-announcement entry.

The rule was fixed before the run (docs/attention_plan.md): long the top yoy quintile, judged out of
sample (2022 onward), net of costs. Quintile breakpoints use the previous 91 days of events only.
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote

import numpy as np
import pandas as pd
import requests

import config
from edge import pead

UA = "trading-signals-research/1.0 (https://github.com/ArmaanF-dot/trading-signals)"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
CIK_QUERY = ("SELECT ?cik ?article WHERE { ?item wdt:P5531 ?cik . ?article schema:about ?item ; "
             "schema:isPartOf <https://en.wikipedia.org/> . }")
PV_URL = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
          "{title}/daily/20150701/{end}")
EVENTS = "reports/pead_events.csv.gz"
OUT_EVENTS = "reports/attention_events.csv.gz"
OUT_REPORT = "reports/attention_study.md"
CACHE = os.environ.get("ATTENTION_CACHE", "data/attention_cache")

LAG = 3            # days before the filing date that the window ends
SHORT, LONG = 28, 91
PAUSE = 3.5        # seconds between pageview requests (Wikimedia rate limits anonymous clients)
MIN_VIEWS = 300    # both windows need at least this many views (filters renamed or tiny articles)
OOS_START = config.PEAD_OOS_START
HORIZONS = ("ear", "excess_20d", "excess_60d")
SIGNALS = ("yoy", "qoq")


# --- mapping and download ---

def cik_articles(csv_text: str) -> pd.DataFrame:
    """Wikidata SPARQL CSV -> one English article title per 10-digit CIK (first listed wins)."""
    from io import StringIO
    df = pd.read_csv(StringIO(csv_text), dtype=str).dropna()
    df = df[df["cik"].str.fullmatch(r"\d{1,10}")]
    df["cik"] = df["cik"].str.zfill(10)
    df["title"] = df["article"].str.replace("https://en.wikipedia.org/wiki/", "", regex=False).map(unquote)
    return df.drop_duplicates("cik")[["cik", "title"]].reset_index(drop=True)


def parse_pageviews(js: dict) -> pd.Series:
    items = js.get("items", [])
    if not items:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([i["timestamp"][:8] for i in items], format="%Y%m%d")
    return pd.Series([float(i["views"]) for i in items], index=idx).sort_index()


def fetch_views(title: str, end: str, session=None) -> pd.Series:
    path = os.path.join(CACHE, quote(title, safe="") + ".csv")
    if os.path.exists(path):
        s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
        return s
    sess = session or requests
    url = PV_URL.format(title=quote(title.replace(" ", "_"), safe=""), end=end)
    pause = 5.0
    for _ in range(8):
        time.sleep(PAUSE)
        r = sess.get(url, headers={"User-Agent": UA}, timeout=60)
        if r.status_code == 404:
            s = pd.Series(dtype=float)
            break
        if r.status_code == 200:
            s = parse_pageviews(r.json())
            break
        time.sleep(float(r.headers.get("Retry-After", pause)))  # 429: Wikimedia rate limit
        pause *= 2
    else:
        return pd.Series(dtype=float)
    os.makedirs(CACHE, exist_ok=True)
    s.rename("views").to_csv(path)
    return s


# --- signals ---

def window_sum(views: pd.Series, end: pd.Timestamp, days: int) -> float:
    """Sum of daily views over `days` calendar days ending on `end` (inclusive); missing days are
    zero views in the API, so a short window means the article did not exist."""
    start = end - pd.Timedelta(days=days - 1)
    w = views.loc[start:end]
    if len(w) < days * 0.9:
        return np.nan
    return float(w.sum())


def signals_for(views: pd.Series, filed: pd.Timestamp) -> dict:
    end = filed - pd.Timedelta(days=LAG)
    now_s = window_sum(views, end, SHORT)
    ago_s = window_sum(views, end - pd.Timedelta(days=364), SHORT)
    now_l = window_sum(views, end, LONG)
    prev_l = window_sum(views, end - pd.Timedelta(days=LONG), LONG)
    out = {"views_28d": now_s}
    out["yoy"] = np.log(now_s / ago_s) if min(now_s, ago_s) >= MIN_VIEWS else np.nan
    out["qoq"] = np.log(now_l / prev_l) if min(now_l, prev_l) >= MIN_VIEWS else np.nan
    return out


def add_signal_quintiles(ev: pd.DataFrame, col: str, days: int = config.PEAD_BREAKPOINT_DAYS,
                         min_n: int = config.PEAD_MIN_BREAKPOINT_EVENTS) -> pd.Series:
    """Quintile 1-5 of `col` using breakpoints from events filed in the previous `days` only."""
    ev = ev.sort_values("filed")
    filed = ev["filed"].values
    vals = ev[col].values
    q = np.full(len(ev), np.nan)
    for i in range(len(ev)):
        if np.isnan(vals[i]):
            continue
        lo = np.searchsorted(filed, filed[i] - np.timedelta64(days, "D"), "left")
        hi = np.searchsorted(filed, filed[i], "left")
        past = vals[lo:hi]
        past = past[~np.isnan(past)]
        if len(past) < min_n:
            continue
        cuts = np.quantile(past, [0.2, 0.4, 0.6, 0.8])
        q[i] = 1 + np.searchsorted(cuts, vals[i], "right")
    return pd.Series(q, index=ev.index).reindex(ev.index)


# --- report ---

def cell(g: pd.DataFrame, col: str, cost: float = 0.0) -> str:
    v = g[col].dropna()
    if v.empty:
        return "n/a"
    lo, hi = v.quantile([0.01, 0.99])
    v = v.clip(lo, hi) - cost
    t, _ = pead.monthly_t(v, g.loc[v.index, "filed"].dt.to_period("M"))
    return f"{v.mean():+.2%} (t {t:.1f})"


def spread_t(g: pd.DataFrame, qcol: str, col: str) -> str:
    d = g.dropna(subset=[col, qcol]).copy()
    lo, hi = d[col].quantile([0.01, 0.99])
    d[col] = d[col].clip(lo, hi)
    d["m"] = d["filed"].dt.to_period("M")
    top = d[d[qcol] == 5].groupby("m")[col].mean()
    bot = d[d[qcol] == 1].groupby("m")[col].mean()
    s = (top - bot).dropna()
    if len(s) < 3:
        return "n/a"
    t = s.mean() / (s.std(ddof=1) / np.sqrt(len(s)))
    return f"{s.mean():+.2%} (t {t:.1f})"


def period_table(g: pd.DataFrame, sig: str) -> list[str]:
    q = f"q_{sig}"
    lines = ["| quintile | n | EAR (through announcement) | 20d after entry | 60d after entry |", "|---|---|---|---|---|"]
    for k in range(1, 6):
        gk = g[g[q] == k]
        lines.append(f"| Q{k} | {len(gk)} | " + " | ".join(cell(gk, h) for h in HORIZONS) + " |")
    top = g[g[q] == 5]
    lines.append("| Q5 long, net of realistic cost | | " + " | ".join(cell(top, h, cost=float(top["cost"].mean() if len(top) else 0)) for h in HORIZONS) + " |")
    lines.append("| Q5 long, net of 2.5% | | " + " | ".join(cell(top, h, cost=config.ROUND_TRIP_COST) for h in HORIZONS) + " |")
    lines.append("| Q5 minus Q1, before costs (monthly) | | " + " | ".join(spread_t(g, q, h) for h in HORIZONS) + " |")
    return lines


def corr_line(g: pd.DataFrame, sig: str) -> str:
    """Rank correlation of the signal with the EAR and with |EAR| (does attention flag big moves?)."""
    d = g.dropna(subset=[sig, "ear"])
    if len(d) < 30:
        return "n/a"
    c1 = d[sig].rank().corr(d["ear"].rank())
    c2 = d[sig].rank().corr(d["ear"].abs().rank())
    return f"rank corr with EAR {c1:+.3f}, with |EAR| {c2:+.3f} (n {len(d)})"


def verdict(oos: pd.DataFrame, ins: pd.DataFrame) -> str:
    top_o = oos[oos["q_yoy"] == 5]
    top_i = ins[ins["q_yoy"] == 5]
    res = []
    for h in HORIZONS:
        v = top_o[h].dropna()
        if v.empty:
            continue
        lo, hi = v.quantile([0.01, 0.99])
        net = v.clip(lo, hi) - top_o.loc[v.index, "cost"]
        t, _ = pead.monthly_t(net, top_o.loc[v.index, "filed"].dt.to_period("M"))
        vi = top_i[h].dropna()
        same_sign = (vi.mean() - top_i.loc[vi.index, "cost"].mean()) > 0 if len(vi) else False
        res.append((h, net.mean(), t, same_sign))
    wins = [r for r in res if r[1] > 0 and r[2] > 2 and r[3]]
    if wins:
        h, m, t, _ = wins[0]
        return f"Possible edge: top yoy quintile, {h}, {m:+.2%} net out of sample (t {t:.1f}), same sign in sample. Check the 2.5% line before trading."
    return ("No edge: the top attention quintile does not beat SPY net of realistic costs with t above 2 "
            "out of sample at any horizon, so it fails the rule fixed in docs/attention_plan.md.")


def report(ev: pd.DataFrame, info: dict) -> str:
    ev = ev.copy()
    ins = ev[ev["filed"] < OOS_START]
    oos = ev[ev["filed"] >= OOS_START]
    out = ["# Wikipedia attention before earnings (US, liquid stocks)", "",
           f"Liquid earnings events from the PEAD study: {info['events']}. Companies with an English Wikipedia article via Wikidata CIK: {info['mapped_cos']} of {info['cos']} ({info['mapped_events']} events). Events with a usable year-on-year signal: {ev['yoy'].notna().sum()}; ranked into quintiles: {ev['q_yoy'].notna().sum()}.", "",
           "Signal yoy = log(views in the 28 days ending 3 days before the 8-K) minus log(same 28 days a year earlier). qoq = last 91 days versus the 91 before. Cells: mean excess return over SPY (winsorised 1-99%) and t-statistic of monthly averages. EAR is the close before the filing to the first close after, so capturing it means buying before the announcement; the 20d and 60d columns start at the PEAD study's entry two closes after the filing. Realistic cost is 0.4% round trip for these names; stress cost is the house 2.5%.", ""]
    for sig in SIGNALS:
        name = "year on year (pre-registered)" if sig == "yoy" else "quarter on quarter (secondary)"
        for label, g in (("In sample (2017 to 2021)", ins), ("Out of sample (2022 onward)", oos)):
            out += [f"## {name}: {label}, {int(g[f'q_{sig}'].notna().sum())} ranked events", "", *period_table(g, sig), "",
                    f"Signal {corr_line(g, sig)}.", ""]
    out += ["## Verdict", "", verdict(oos, ins), "",
            "Sources dropped before testing (no free history deep enough): website traffic panels (SimilarWeb and similar are paid; Wikipedia is the stand-in), app store rank history (paid), shipping AIS (free US coastal positions exist but cannot be tied to a company's sales without paid data). Google Trends: see the section below if present.", "",
            "Caveats: survivorship (today's SEC ticker list); Wikipedia renames split an article's history, which the 300-view floor only partly catches; company articles measure attention to the firm, not demand for its products; trades overlap in time, which monthly t-statistics only partly allow for. Not financial advice.", ""]
    return "\n".join(out)


def build_events(ev: pd.DataFrame, mapping: pd.DataFrame, views: dict) -> pd.DataFrame:
    ev = ev.merge(mapping, on="cik", how="inner")
    rows = []
    for title, g in ev.groupby("title"):
        s = views.get(title)
        if s is None or s.empty:
            continue
        for i, r in g.iterrows():
            rows.append({"idx": i, **signals_for(s, r["filed"])})
    sig = pd.DataFrame(rows).set_index("idx")
    ev = ev.join(sig, how="inner")
    for s in SIGNALS:
        ev[f"q_{s}"] = add_signal_quintiles(ev, s)
    return ev.sort_values("filed").reset_index(drop=True)


def main() -> None:
    ev = pd.read_csv(EVENTS, dtype={"cik": str}, parse_dates=["filed"])
    ev = ev[ev["liquid"] == True].copy()  # noqa: E712
    ev["cik"] = ev["cik"].str.zfill(10)
    r = requests.get(WIKIDATA_SPARQL, params={"query": CIK_QUERY}, headers={"User-Agent": UA, "Accept": "text/csv"}, timeout=120)
    r.raise_for_status()
    mapping = cik_articles(r.text)
    mapping = mapping[mapping["cik"].isin(ev["cik"])]
    end = pd.Timestamp.today().strftime("%Y%m%d")
    titles = sorted(mapping["title"].unique())
    print(f"fetching pageviews for {len(titles)} articles")
    with requests.Session() as sess, ThreadPoolExecutor(1) as pool:
        views = dict(zip(titles, pool.map(lambda t: fetch_views(t, end, sess), titles)))
    info = {"events": len(ev), "cos": ev["cik"].nunique(), "mapped_cos": mapping["cik"].nunique(),
            "mapped_events": int(ev["cik"].isin(mapping["cik"]).sum())}
    out = build_events(ev, mapping, views)
    keep = ["cik", "ticker", "title", "filed", "views_28d", "yoy", "qoq", "q_yoy", "q_qoq", "ear", "excess_20d", "excess_60d", "cost"]
    out[keep].to_csv(OUT_EVENTS, index=False, float_format="%.6g")
    with open(OUT_REPORT, "w") as f:
        f.write(report(out, info))
    print(open(OUT_REPORT).read())
