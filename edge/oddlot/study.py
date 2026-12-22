"""Odd-lot tender offers: study. Reads data/oddlot/offers.csv (python run.py oddlot-fetch) and writes
reports/oddlot_study.md. The trade: after a company files a tender offer that takes holders of fewer than 100 shares
in full, buy 99 shares at the next close if the lowest price the company can pay is above the market price, tender
them, and receive the offer price. Profit is in dollars per deal because the position is capped at 99 shares."""
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path("data/oddlot/offers.csv")
REPORT = Path("reports/oddlot_study.md")
SHARES = 99
COST = 6.0          # dollars per deal: broker commission on the buy plus currency conversion both ways for a UK account
MIN_SPREAD = 0.01   # only trade when the floor price is at least 1% above the entry close
MAX_OUTLAY = 15_000  # skip deals where 99 shares cost more than this


def load() -> pd.DataFrame:
    d = pd.read_csv(SRC, parse_dates=["filed", "entry_date", "expiry", "px_after_date"])
    d = d[~d["name"].str.contains(r"\bFUND\b|INCOME TRUST|IMPERIAL OIL", case=False)]  # closed-end funds; CAD-priced offer
    d["spread"] = d["lo"] / d["entry"] - 1
    ok = d["expiry"].notna() & (d["expiry"] > d["filed"]) & (d["expiry"] < d["filed"] + pd.Timedelta(days=120))
    d["days"] = np.where(ok, (d["expiry"] - d["entry_date"]).dt.days + 10, 40)
    d["terminated"] = d["terminated"].fillna(False).astype(bool)
    d["outlay"] = SHARES * d["entry"]
    return d


def locked(d: pd.DataFrame) -> pd.DataFrame:
    t = d[(d["spread"] >= MIN_SPREAD) & (d["outlay"] <= MAX_OUTLAY) & (d["px_after_date"] < pd.Timestamp.today().normalize())].copy()
    # base case: paid the confirmed final price, else the floor price; a terminated offer is sold in the market afterwards
    paid = t["final_px"].fillna(t["lo"])
    t["pay_base"] = np.where(t["terminated"], t["px_after"], paid)
    # cautious case: any deal whose final price could not be read from the last amendment is sold in the market instead
    t["pay_cautious"] = np.where(t["final_px"].notna() & ~t["terminated"], t["final_px"], t["px_after"])
    for k in ("base", "cautious"):
        t[f"usd_{k}"] = SHARES * (t[f"pay_{k}"] - t["entry"]) - COST
        t[f"ret_{k}"] = t[f"usd_{k}"] / t["outlay"]
    t["usd_hold"] = SHARES * (t["px_after"] - t["entry"]) - COST  # same purchase, not tendered (what a large holder's unaccepted shares did)
    return t


def line(t: pd.DataFrame, label: str) -> str:
    if t.empty:
        return f"| {label} | 0 | | | | | | |"
    yrs = max((t["filed"].max() - t["filed"].min()).days / 365.25, 1)
    ann = (t["ret_base"] * 365 / t["days"]).median()
    return (f"| {label} | {len(t)} | {len(t) / yrs:.1f} | ${t['outlay'].median():,.0f} | ${t['usd_base'].mean():,.0f} | "
            f"{(t['usd_base'] > 0).mean():.0%} | ${t['usd_cautious'].mean():,.0f} | {ann:.0%} |")


def main() -> None:
    d = load()
    t = locked(d)
    dutch = d[(d["kind"] == "dutch") & d["final_px"].notna() & ~d["terminated"]]
    yr = t.groupby(t["filed"].dt.year).agg(deals=("usd_base", "size"), usd=("usd_base", "sum"), cautious=("usd_cautious", "sum"))
    recent = t[t["filed"] >= "2016-01-01"]
    L = ["# Odd-lot tender offers", "",
         "*Free data only: SEC EDGAR filings and Yahoo daily closes. Code in `edge/oddlot/`.*", "",
         "## The idea", "",
         "When a company buys back its own shares through a tender offer it usually pays above the market price. If "
         "too many shares are offered, large holders are scaled back, so the gap does not close. Many offers accept "
         "holders of fewer than 100 shares in full. A 99-share position therefore gets the whole offer price. The "
         "profit is capped at a few hundred dollars a deal, which is why funds leave it alone.", "",
         "## What was tested", "",
         f"- {len(d)} issuer tender offers (form SC TO-I) from 2001 to 2026 that give odd lots priority, by companies "
         "that still have a ticker, with a readable price and a Yahoo price history.",
         f"- Rule: buy {SHARES} shares at the first close after the filing if the lowest price the company can pay is "
         f"at least {MIN_SPREAD:.0%} above that close, then tender. {len(t)} offers qualify.",
         f"- Costs: ${COST:.0f} a deal (commission and currency conversion for a UK account). No spread cost is "
         "added because entry is at the close.",
         "- Base case pays the final price in the last amendment, or the floor price where that could not be read. "
         "The cautious case sells in the market after expiry whenever the final price could not be read, and whenever "
         "the amendment mentions a termination.", "",
         "## Result", "",
         "| Period | Deals | Per year | Median outlay | Mean profit, base | Won | Mean profit, cautious | Median annualised, base |",
         "|---|---|---|---|---|---|---|---|",
         line(t, "2001 to 2026"), line(t[t["filed"] < "2016-01-01"], "2001 to 2015"), line(recent, "2016 to 2026"), "",
         f"Total base-case profit over the whole period is ${t['usd_base'].sum():,.0f} (cautious ${t['usd_cautious'].sum():,.0f}). "
         f"Buying the same shares and not tendering made ${t['usd_hold'].sum():,.0f}, so the gain comes from the tender, not from the stocks rising.", "",
         f"Final price confirmed from the last amendment in {t['final_px'].notna().mean():.0%} of the qualifying deals; "
         f"{int(t['terminated'].sum())} flagged as possibly terminated; larger holders were scaled back in {t['prorated'].fillna(False).astype(bool).mean():.0%}.", "",
         "### By year", "", "| Year | Deals | Profit, base | Profit, cautious |", "|---|---|---|---|"]
    L += [f"| {y} | {int(r.deals)} | ${r.usd:,.0f} | ${r.cautious:,.0f} |" for y, r in yr.iterrows()]
    L += ["", "### Dutch auctions", "",
          f"In a Dutch auction the company sets a price range and pays one clearing price. Across {len(dutch)} auctions with a "
          f"confirmed final price, that price was on average {(dutch['final_px'] / dutch['entry'] - 1).mean():+.1%} against the "
          f"entry close (median {(dutch['final_px'] / dutch['entry'] - 1).median():+.1%}), and above the entry close in "
          f"{(dutch['final_px'] > dutch['entry']).mean():.0%} of them. An odd-lot holder who tenders at the lowest price is "
          "paid that clearing price. These figures leave out auctions whose final price could not be read, so treat them as a lead, not a result.", "",
          "### Every qualifying deal", "",
          "| Filed | Ticker | Type | Floor | Entry | Gap | Final read | Price after | Profit, base |", "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {r.filed.date()} | {r.ticker} | {r.kind} | {r.lo:.2f} | {r.entry:.2f} | {r.spread:.1%} | "
          f"{'' if pd.isna(r.final_px) else f'{r.final_px:.2f}'} | {r.px_after:.2f} | ${r.usd_base:,.0f} |" for r in t.itertuples()]
    L += ["", "## Limits", "",
          "- Only companies with a ticker today are included, so offers by firms that later delisted are missing.",
          "- Prices and outcomes are read from filings by pattern matching. The base case assumes an offer completed unless the "
          "last amendment says otherwise. Check each live deal by hand before trading it.",
          "- Entry is the close after the filing. Many offers are announced by press release a few days before the filing, and some gap had already closed by then.",
          "- The broker has to pass the odd-lot election through. Some set their own earlier deadline or charge a corporate-action fee.",
          "- Some offers exclude holders who bought after the announcement from odd-lot priority only if they hold through a nominee in a way that splits a larger position; a single 99-share holding is the standard case.",
          "- US tender proceeds above cost are a capital gain for a UK holder, but a few offers are treated as dividends for withholding. Read the tax section of each offer.", ""]
    REPORT.write_text("\n".join(L))
    print("\n".join(L[:36]))


if __name__ == "__main__":
    main()
