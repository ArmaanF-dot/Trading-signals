import io
import json
from datetime import datetime, timezone
from pathlib import Path

from edge.eventfeeds import collect, exposure, feeds

FX = Path(__file__).parent / "fixtures" / "events"
NOW = datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc)


class Resp:
    def __init__(self, body):
        self.content = body if isinstance(body, bytes) else body.encode()
        self.text = self.content.decode("utf-8-sig")

    def json(self):
        return json.loads(self.text)


OFAC_CSV = ('36,"AEROCARIBBEAN AIRLINES",-0- ,"CUBA",-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- \r\n'
            '173,"ANGLO-CARIBBEAN CO., LTD.",-0- ,"CUBA",-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- \r\n'
            '9001,"NEW SHIPPING CO","vessel","RUSSIA-EO14024",-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- \r\n')

UK_XML = """<?xml version="1.0" encoding="utf-8"?><Designations>
<Designation><DateDesignated>20/11/2026</DateDesignated><UniqueID>RUS9999</UniqueID><Names>
<Name><Name6>Old Alias</Name6><NameType>Alias</NameType></Name><Name><Name6>Acme Shipping</Name6><NameType>Primary Name</NameType></Name></Names>
<RegimeName>The Russia (Sanctions) (EU Exit) Regulations 2019</RegimeName><IndividualEntityShip>Entity</IndividualEntityShip></Designation>
<Designation><DateDesignated>29/06/2012</DateDesignated><UniqueID>AFG0001</UniqueID><Names><Name><Name6>Ancient</Name6><NameType>Primary Name</NameType></Name></Names>
<RegimeName>The Afghanistan (Sanctions) (EU Exit) Regulations 2020</RegimeName><IndividualEntityShip>Entity</IndividualEntityShip></Designation>
</Designations>"""


def fake_get(url, headers=None):
    if "usgs" in url:
        return Resp((FX / "usgs.json").read_text())
    if "weather.gov" in url:
        return Resp((FX / "nws.json").read_text())
    if "eonet" in url:
        return Resp((FX / "eonet.json").read_text())
    if "gdelt" in url:
        return Resp((FX / "gdelt.json").read_text())
    if "treasury.gov" in url:
        return Resp(OFAC_CSV)
    if "sanctionslist" in url:
        return Resp(UK_XML)
    raise AssertionError(url)


def test_haversine_and_zone_matching():
    assert exposure.haversine_km(0, 0, 0, 1) == __import__("pytest").approx(111.2, abs=0.5)
    t, z = exposure.tickers_for_point("quake", 24.6, 121.1)
    assert "TSM" in t and z == ["Taiwan chip fabs"]
    assert exposure.tickers_for_point("quake", 0, 0) == ([], [])
    assert exposure.tickers_for_point("fire", 24.6, 121.1) == ([], [])  # fires do not apply to the chip zones
    assert exposure.tickers_for_point("quake", None, None) == ([], [])


def test_nws_and_text_exposure():
    assert exposure.tickers_for_nws("Hurricane Warning", {"TX", "FL"})[0] == ["ALL", "PGR", "XOM", "VLO", "MPC", "PSX"]
    assert exposure.tickers_for_nws("High Wind Warning", {"TX"}) == ([], [])
    assert exposure.tickers_for_text("TSMC and Nvidia hit by quake") == ["TSM", "NVDA"]
    assert exposure.tickers_for_text("bpm of Applesauce") == []  # word boundaries


def test_usgs_keeps_big_quakes_and_exposed_small_ones():
    rows = feeds.usgs(fake_get)
    assert any(r["id"] == "usgs:test1" and "TSM" in r["tickers"] for r in rows)
    assert all(float(r["magnitude"]) >= 5.5 or r["zones"] for r in rows)
    assert set(rows[0]) == set(feeds.COLUMNS)


def test_nws_skips_unlinked_non_extreme_alerts():
    rows = feeds.nws(fake_get)
    # fixture holds a New Mexico wind warning and an Alaska winter storm: neither is exposed nor Extreme
    assert rows == []


def test_eonet_fire_point():
    rows = feeds.eonet(fake_get, now=datetime(2026, 11, 22, tzinfo=timezone.utc))
    assert feeds.eonet(fake_get, now=datetime(2027, 6, 1, tzinfo=timezone.utc)) == []  # stale and unexposed
    assert rows and all(r["source"] == "eonet" and r["kind"] in ("fire", "storm") for r in rows)
    assert rows[0]["magnitude"].endswith("acres")


def test_firms_needs_a_key_and_counts_detections():
    assert feeds.firms(None, fake_get) == []
    lines = ["latitude,longitude,confidence"] + ["37.5,-121.5,n"] * 25 + ["37.5,-121.5,l"] * 10
    seen = []

    def get(url, headers=None):
        seen.append(url)
        return Resp("\n".join(lines))
    rows = feeds.firms("KEY", get, today="2026-11-29")
    names = {r["region"] for r in rows}
    assert "California utilities" in names and "Taiwan chip fabs" not in names
    assert all("KEY" in u for u in seen)
    cali = next(r for r in rows if r["region"] == "California utilities")
    assert cali["magnitude"] == 25 and "PCG" in cali["tickers"]


def test_gdelt_dedupes_and_survives_a_failing_query():
    calls = []

    def get(url, headers=None):
        calls.append(url)
        if len(calls) == 2:
            raise ValueError("not json")
        return fake_get(url)
    rows = feeds.gdelt(get, sleep=lambda s: None)
    assert len(calls) == len(feeds.GDELT_QUERIES)
    assert len(rows) == len({r["id"] for r in rows}) > 0
    assert rows[0]["ts"].startswith("2026-11-07")


def test_ofac_baseline_then_new():
    assert feeds.parse_ofac(OFAC_CSV)["9001"] == {"name": "NEW SHIPPING CO", "type": "vessel", "program": "RUSSIA-EO14024"}
    rows, ids = feeds.ofac_new(fake_get, None)
    assert rows == [] and ids == {"36", "173", "9001"}
    rows, _ = feeds.ofac_new(fake_get, {"36", "173"}, NOW)
    assert [r["id"] for r in rows] == ["ofac:9001"]


def test_ofsi_only_recent_designations():
    rows = feeds.ofsi(fake_get, today=NOW)
    assert [r["id"] for r in rows] == ["ofsi:RUS9999"]
    assert "Acme Shipping" in rows[0]["title"] and "Russia" in rows[0]["title"]


def test_collect_end_to_end_is_idempotent(tmp_path):
    kw = dict(get=fake_get, env={}, sleep=lambda s: None, events_csv=tmp_path / "e.csv", ofac_ids=tmp_path / "o.txt",
              summary=tmp_path / "s.json", now=NOW)
    first = collect.run(**kw)
    assert (tmp_path / "o.txt").read_text().split() == ["36", "173", "9001"]  # baseline written, nothing flagged as new
    assert "ofac" not in first["counts"]
    n = len(first["items"])
    assert n > 0 and json.loads((tmp_path / "s.json").read_text())["items"][0]["tickers"] is not None
    second = collect.run(**kw)
    assert len(second["items"]) == n  # no duplicates on a rerun
    # a new OFAC entry appears on the next run
    (tmp_path / "o.txt").write_text("36\n173\n")
    third = collect.run(**kw)
    assert third["counts"]["ofac"] == 1
    taiwan = [i for i in third["items"] if i["id"] == "usgs:test1"]
    assert taiwan and taiwan[0]["tickers"] == ["TSM", "UMC"]
