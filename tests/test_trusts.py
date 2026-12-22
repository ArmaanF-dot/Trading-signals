import json

from edge.trusts.collect import parse


def test_parse_embedded_data():
    data = {"aic": {"basic": [
        {"EPICCode": "AAA", "Name": "Alpha Trust", "ISIN": "GB1", "SectorName": "Global", "ClosingPrice": 90, "NAVFAIRCUM": 100.0,
         "DiscFairCum": -10.0, "Bid": 89, "Ask": 91, "MarketCap": 50.5, "WindupProv": "The company has entered a managed wind-down."},
        {"EPICCode": "BBB", "Name": "Beta Trust", "ISIN": "GB2", "ClosingPrice": "101", "NAVFAIRCUM": 100.0, "DiscFairCum": 1.0,
         "WindupProv": "A continuation vote is held every five years; if it fails the company may be wound up."}]}}
    page = f'<html><script type="application/json" data-drupal-selector="x">{json.dumps(data)}</script></html>'
    d = parse(page).set_index("epic")
    assert len(d) == 2 and d.loc["AAA", "discount"] == -10.0 and d.loc["BBB", "price"] == 101
    assert d.loc["AAA", "exiting"] and not d.loc["BBB", "exiting"]
    assert parse("<html>nothing</html>").empty


def test_backfill_saves_and_resumes(tmp_path, monkeypatch):
    from edge.trusts import collect
    rows = [{"EPICCode": f"T{i}", "Name": f"T{i}", "ISIN": f"GB{i}", "ClosingPrice": 90, "NAVFAIRCUM": 100.0, "DiscFairCum": -10.0}
            for i in range(60)]
    page = f'<script type="application/json">{json.dumps({"basic": rows})}</script>'
    calls = []

    class R:
        status_code, text = 200, page

        def raise_for_status(self):
            pass

        def json(self):
            return [["timestamp", "original"], ["20240102000000", "u"], ["20240110000000", "u"]]

    monkeypatch.setattr(collect, "OUT", tmp_path)
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    monkeypatch.setattr(collect.requests, "get", lambda url, **k: calls.append(url) or R())
    collect.backfill()
    assert len(calls) == 3 and (tmp_path / "wayback.csv.gz").exists()
    collect.backfill()
    assert len(calls) == 4  # only the index is fetched again


def test_rns_rows():
    from edge.trusts import rns
    row = '<tr><td>04 Mar 2025</td><td>03:15 PM</td><td>RNS</td><td><a href="https://x/announcement/rns/a--hot/b/1">{}</a></td></tr>'
    d = rns.parse("<table>" + row.format("Proposed Managed Wind-Down &amp; Circular") + row.format("Net Asset Value(s)") + "</table>")
    assert list(d["headline"]) == ["Proposed Managed Wind-Down & Circular", "Net Asset Value(s)"]
    assert str(d["when"][0]) == "2025-03-04 15:15:00" and d["url"][0].endswith("/1")
    assert list(d["headline"].str.contains(rns.ROUTINE)) == [False, True]


def test_value_counts_redemptions_and_cash():
    import pandas as pd

    from edge.trusts.study import value
    t = pd.Timestamp
    led = pd.DataFrame([("2024-01-01", "cash", 1, 50.0), ("2024-02-01", "redeem", .5, 100.0), ("2024-03-01", "cash", 1, 10.0), ("2024-06-01", "final", 1, 20.0)],
                       columns=["date", "kind", "fraction", "amount"]).assign(date=lambda x: pd.to_datetime(x["date"]))
    px = pd.Series([80.0, 60.0], index=[t("2024-01-15"), t("2024-04-01")])
    assert value(led, px, t("2024-01-15"), t("2024-04-02")) == 50 + 5 + 30  # the January payout came before entry
    assert value(led, px, t("2024-01-15"), t("2025-01-01")) == 50 + 5 + 10
