import numpy as np
import pandas as pd

from edge import slowtilt as st


def test_pick_buffer_keeps_holdings_and_fills():
    s = pd.Series({f"T{i}": 100 - i for i in range(10)})
    held = ["T3", "T8"]
    w = st.pick(s, 3, 2.0, held)  # buffer rank 6: T3 stays (rank 4), T8 (rank 9) is dropped
    assert set(w.index) == {"T3", "T0", "T1"} and np.isclose(w.sum(), 1)
    w = st.pick(s, 3, 1.0, held)
    assert set(w.index) == {"T0", "T1", "T2"}


def test_run_turnover_only_at_rebalance_and_costs():
    months = pd.period_range("2015-01", periods=14, freq="M")
    tick = [f"T{i}" for i in range(6)]
    rets = pd.DataFrame(0.01, index=months, columns=tick)
    scores = {m: pd.Series(np.arange(6, 0, -1.0), index=tick) for m in months[:-1]}
    df = st.run(scores, rets, 2, 6, 1.0, [0.01, 0.02], 2)
    assert np.isclose(df["turnover"].iloc[0], 1.0)  # built from cash
    assert (df["turnover"].iloc[1:6] == 0).all()
    assert df["turnover"].iloc[6] < 1e-9  # same names, equal drift: nothing to trade
    assert np.isclose(df["net_0.01"].iloc[0], 0.01 - 0.005)
    assert np.isclose(df["gross"].iloc[2], 0.01)


def test_report_renders():
    rng = np.random.default_rng(0)
    months = pd.period_range("2012-01", periods=80, freq="M")
    tick = [f"T{i}" for i in range(400)]
    rets = pd.DataFrame(rng.normal(0.01, 0.05, (80, 400)), index=months, columns=tick)
    scores = {m: pd.Series(rng.normal(size=400), index=tick) for m in months[:-1]}
    costs = [0.005, 0.01, 0.02]
    res = {v: st.run(scores, rets, v[0], v[1], v[2], costs, 150) for v in st.VARIANTS}
    md = st.report({"us_large": (st.section("us_large", res, costs, "2018-07", ["x"]), st.verdict(res[(100, 12, 2.0)], costs))}, costs, "2018-07")
    assert "NO EDGE" in md and "top 100, every 12m, buffer 2x" in md
