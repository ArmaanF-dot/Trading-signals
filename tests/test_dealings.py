from edge.rns import dealings as d

FORM = """<html><body><p>1 Details of the person discharging managerial responsibilities / person closely associated
a) Name Jane Smith 2 Reason for the notification a) Position/status Chief Executive Officer b) Initial notification
/Amendment Initial notification 3 Details of the issuer a) Name Example plc b) LEI 2138005RN5XYLTF8G138 4 Details of the
transaction(s) a) Description of the financial instrument Ordinary shares Identification code GB00B8C3BL03
b) Nature of the transaction Purchase of ordinary shares c) Price(s) and volume(s) Price(s) Volume(s) £1.62 15,000
96.5p 5,000 d) Aggregated information - Aggregated volume - Price 20,000 £1.46 e) Date of the transaction 13 March 2019
f) Place of the transaction London Stock Exchange (XLON)
b) Nature of the transaction Grant of nil cost options under the LTIP c) Price(s) and volume(s) nil 40,000
e) Date of the transaction 13 March 2019 f) Place of the transaction Outside a trading venue</p></body></html>"""

ROW = """<table><tr><td>14 Mar 2019 05:11 PM</td><td><a href="https://x/source/RNS">RNS</a></td>
<td><a href="https://x/company/SGE"><img></a><a href="https://x/company/SGE">Sage Group (SGE)</a></td>
<td><a class="announcement-link" href="https://x/announcement/rns/sage/director-pdmr-shareholding/1">Director/PDMR
Shareholding</a></td></tr><tr><td>14 Mar 2019 08:25 AM</td><td>RNS</td><td><a href="https://x/company/SPI">Spire (SPI)</a></td>
<td><a class="announcement-link" href="https://x/announcement/rns/spire/directorate-change/2">Directorate Change</a></td></tr></table>"""


def test_form_is_read():
    buy, grant = d.parse_notice(FORM)
    assert buy["kind"] == "buy" and buy["shares"] == 20000 and buy["isin"] == "GB00B8C3BL03"
    assert buy["person"] == "Jane Smith" and buy["role"] == "Chief Executive Officer"
    assert grant["kind"] == "other" and grant["person"] == "Jane Smith"


def test_kinds():
    assert d.kind("Market purchase of shares") == "buy"
    assert d.kind("Purchase of shares under the Share Incentive Plan") == "other"
    assert d.kind("Acquisition of shares through the Dividend Reinvestment Plan") == "other"
    assert d.kind("Sale of shares to cover tax liabilities on vesting") == "other"
    assert d.kind("Sale of ordinary shares") == "sell"
    assert d.kind("Disposal of 100 shares and purchase of 100 shares") == "other"


def test_day_rows_keep_only_dealing_notices():
    rows = d.day_rows(ROW)
    assert [r["epic"] for r in rows] == ["SGE"] and rows[0]["when"].hour == 17


def test_months_are_a_fixed_shuffle():
    assert d.months() == d.months() and len(set(d.months())) == 125


def test_stated_price_and_fate():
    import pandas as pd
    from edge.rns import dealings_study as s
    assert s.stated("Price(s) Volume(s) £1.62 15,000") == 1.62 and abs(s.stated("16.4 pence 20,000") - 0.164) < 1e-9
    assert s.stated("320 150,000") != s.stated("320 150,000")  # no currency mark: not a number
    old = pd.Timestamp("2021-03-01")
    h = lambda *t: pd.DataFrame({"when": [old] * len(t), "headline": list(t)})
    assert s.fate(h("Appointment of Administrators", "Suspension")) == "failed"
    assert s.fate(h("Scheme of arrangement becomes effective", "Form 8.3")) == "taken over"
    assert s.fate(h("Cancellation of admission to AIM")) == "left the market"
    assert s.ticker("BT.A") == "BT-A.L" and s.ticker("HL.") == "HL.L"
