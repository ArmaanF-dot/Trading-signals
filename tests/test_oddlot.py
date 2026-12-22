import pandas as pd

from edge.oddlot import study
from edge.oddlot.fetch import terms

ODD = "Odd lots will be purchased first, with priority over other holders. An odd lot holder owns fewer than 100 shares. "


def test_terms_dutch_range_and_expiry():
    t = terms(ODD + "at a price per share of not less than $28.00 and not more than $32.00 in cash. "
              "The offer will expire at 12:00 midnight, New York City time, on May 27, 2022.")
    assert t["odd_lot"] and t["kind"] == "dutch" and (t["lo"], t["hi"]) == (28.0, 32.0)
    assert t["expiry"] == pd.Timestamp("2022-05-27")


def test_terms_fixed_price_and_no_priority():
    t = terms(ODD + "to purchase shares at a price of $7.50 per share.")
    assert t["kind"] == "fixed" and t["lo"] == 7.5
    assert not terms("There is no special treatment. at a price of $7.50 per share")["odd_lot"]


def test_locked_profit(tmp_path, monkeypatch):
    row = dict(ticker="X", name="X CORP", filed="2020-01-02", kind="fixed", lo=10.0, hi=10.0, expiry="2020-02-03",
               final_px=10.0, prorated=True, terminated=False, entry_date="2020-01-03", pre=9.0, entry=9.0,
               px_after=8.0, px_after_date="2020-02-13")
    p = tmp_path / "offers.csv"
    pd.DataFrame([row, {**row, "ticker": "Y", "entry": 10.5}]).to_csv(p, index=False)
    monkeypatch.setattr(study, "SRC", p)
    t = study.locked(study.load())
    assert list(t["ticker"]) == ["X"]
    assert t["usd_base"].iloc[0] == 99 * 1.0 - study.COST
    assert t["usd_hold"].iloc[0] == 99 * -1.0 - study.COST
