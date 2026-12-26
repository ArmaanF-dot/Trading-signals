import pandas as pd

from edge.settle import twoup_log as t

ODDS = {"B365H": 2.0, "B365A": 3.5, "BFEH": 2.0, "BFED": 3.6, "BFEA": 4.4}


def frame(date, **extra):
    row = {"Div": "E0", "Date": date, "Time": "15:00", "HomeTeam": "Leeds", "AwayTeam": "Hull", **ODDS, **extra}
    row |= {k.replace("B365", "B365C").replace("BFE", "BFEC"): v for k, v in ODDS.items()}
    return t.clean(pd.DataFrame([row]))


def test_fixed_rules_pick_only_close_prices():
    p = t.picks(frame("27/12/2026"), "before", "x")
    assert list(p.side) == ["H"] and p.lay.iloc[0] == 2.02
    assert t.picks(frame("27/12/2026", B365H=1.9), "before", "x").empty


def test_no_pick_after_kickoff_and_settles_once():
    log = pd.DataFrame(columns=t.COLS)
    fx = frame("27/12/2026")
    assert t.update(log, fx, pd.DataFrame(), pd.Timestamp("2026-12-27 15:01")).empty
    res = frame("27/12/2026", FTHG=2, FTAG=2, HTHG=2, HTAG=0)
    none = res.iloc[:0]
    log = t.update(log, fx, none, pd.Timestamp("2026-12-27 10:00"))
    assert len(log) == 1 and log.profit.isna().all()
    log = t.update(log, fx, res, pd.Timestamp("2026-12-29 10:00"))
    assert sorted(log.stage) == ["before", "close"] and (log.profit > 1.9).all()
    assert len(t.update(log, fx, res, pd.Timestamp("2026-12-30 10:00"))) == 2
    assert "| 1 | 1 |" in t.summary(log, "2026-12-30")


def test_matches_seen_by_the_study_are_left_out():
    res = frame("26/12/2026", FTHG=1, FTAG=0, HTHG=0, HTAG=0)
    assert t.update(pd.DataFrame(columns=t.COLS), pd.DataFrame(), res, pd.Timestamp("2026-12-29")).empty


def test_season():
    assert t.season(pd.Timestamp("2026-12-27")) == "2627" and t.season(pd.Timestamp("2027-08-01")) == "2728"
