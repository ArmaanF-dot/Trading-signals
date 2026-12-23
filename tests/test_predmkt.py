import numpy as np
import pandas as pd

from edge.predmkt import fetch, study


def test_names_match_across_sources():
    assert fetch.score("Liverpool FC", "Liverpool") > 0.9 and fetch.score("Leeds United FC", "Leeds") > 0.9
    assert fetch.score("Paris Saint-Germain FC", "Paris SG") >= 0.6
    assert fetch.score("Arsenal FC", "Chelsea") < 0.6
    assert fetch.MATCH_SLUG.match("epl-liv-lee-2026-12-12") and not fetch.MATCH_SLUG.match("epl-liv-lee-2026-12-12-exact-score")


def test_snapshot_day():
    sat, wed, mon = pd.Timestamp("2026-12-12 15:00"), pd.Timestamp("2026-12-16 19:45"), pd.Timestamp("2026-12-14 20:00")
    assert study.snapshot_time(sat, 15) == pd.Timestamp("2026-12-11 15:00")
    assert study.snapshot_time(wed, 15) == pd.Timestamp("2026-12-15 15:00")
    assert study.snapshot_time(mon, 15) == pd.Timestamp("2026-12-11 15:00")


def test_probs_and_bets():
    p = study.probs([2.0, 4.0, 4.0])
    assert abs(p.sum() - 1) < 1e-12 and abs(p[0] - 0.5) < 1e-12
    d = pd.DataFrame({"slug": [f"m{i}" for i in range(30)], "gap": [0.03] * 30, "o": [2.0] * 30, "won": [1, 0] * 15})
    r = study.bets(d, "gap", "o", 0.02, 0.05)
    assert r["bets"] == 30 and np.isclose(r["profit_per_pound"], (0.95 - 1) / 2)
