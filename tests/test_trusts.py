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
