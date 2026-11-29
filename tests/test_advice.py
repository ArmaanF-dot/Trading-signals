import json
from datetime import date

from edge import advice


class Resp:
    def __init__(self, closes, status=200):
        self.closes, self.status_code = closes, status

    def json(self):
        return {"chart": {"result": [{"indicators": {"quote": [{"close": self.closes}]}}]}}


def rising(n=250, start=10.0, step=0.01):
    return [start * (1 + step) ** i for i in range(n)]


def test_price_stats_and_trend_signal_for_a_rising_stock():
    st = advice.price_stats(rising())
    assert st["above"] and st["r3m"] > 0.5 and st["sma_days"] == 200
    assert advice.trend_signal(st)["s"] == 1.0
    assert advice.price_stats([1.0] * 10) is None


def test_stance_caps_confidence_and_needs_agreeing_sources():
    assert advice.stance(0.8, 1, 0) == ("consider", "low")
    assert advice.stance(0.8, 2, 0) == ("consider", "medium")
    assert advice.stance(0.8, 2, 1) == ("consider", "low")
    assert advice.stance(-0.9, 3, 0) == ("avoid", "medium")
    assert advice.stance(0.1, 2, 0)[0] == "watch"


def test_build_links_signals_per_ticker(tmp_path):
    (tmp_path / "signals").mkdir()
    (tmp_path / "signals" / "jets.json").write_text(json.dumps({"flags": [{"ticker": "AAA", "kind": "omaha", "jet": "N1", "date": "2026-11-27"}]}))
    jobs = tmp_path / "data" / "jobs"; jobs.mkdir(parents=True)
    (jobs / "daily.csv").write_text("date,ticker,ats,token,status,open,added,removed\n"
                                    "2026-11-01,AAA,gh,a,ok,100,,\n2026-11-28,AAA,gh,a,ok,130,,\n")
    data = {"signals": {"watchlist": [{"ticker": "AAA", "issuer": "A Inc", "n_insiders": 3, "total_value": 2e6, "signal_date": "2026-11-25"}],
                        "avoid": [{"ticker": "BBB.L", "issuer": "B plc", "delta_pp": 1.0, "new_pct": 6.0, "since": "2026-11-01"}],
                        "most_shorted": [{"ticker": "BBB.L", "issuer": "B plc", "net_short_pct": 9.0}], "combo": []},
            "calendar": {"earnings": [{"symbol": "AAA", "date": "2026-12-02", "time": "After close"}]},
            "world_events": {"items": []}, "markets": {"us_reference": [{"symbol": "^VIX", "price": 15}]}}
    get = lambda url, **kw: Resp(rising() if "AAA" in url or "SPY" in url else [x for x in reversed(rising())])
    out = advice.build(data, date(2026, 11, 29), get=get, root=tmp_path)
    ideas = {i["symbol"]: i for i in out["ideas"]}
    a, b = ideas["AAA"], ideas["BBB.L"]
    assert set(a["ev"]) == {"insider", "jets", "hiring", "earnings", "trend"}
    assert a["ev"]["hiring"]["s"] > 0 and a["stance"] == "consider" and a["confidence"] == "low"  # earnings risk caps it
    assert b["stance"] == "avoid" and b["ev"]["shorts"]["s"] < 0 and b["ev"]["crowded"]["s"] < 0
    assert out["regime"]["tone"] == "risk-on" and len(out["blocks"]) == len(advice.BLOCKS)
    assert {s["id"] for s in out["sources"]} >= {"options", "orderflow"}
