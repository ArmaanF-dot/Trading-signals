import numpy as np
import pandas as pd

from edge.settle import fetch, study, twoup


def test_rule_wording():
    assert fetch.rule_of("If the match ends in a walkover, this market will resolve to 50-50.") == "half"
    assert fetch.rule_of("both markets resolve to $0.50 per contract.") == "half"
    assert fetch.rule_of("a walkover: both markets resolve to a fair price.") == "fair"
    assert fetch.rule_of("resolve to the last fair market price") == "fair"
    assert fetch.rule_of("the market will remain open") == "other"


def test_price_at_uses_only_closed_buckets():
    h = [(0, 0.1), (1800, 0.2), (3600, 0.9)]
    assert fetch.price_at(h, 3600 + 7200, 2) == 0.2
    assert fetch.price_at(h, 100 * 3600, 2) is None


def test_sets_won():
    assert study.sets_won("7-6(10-8), 2-1") == (1, 0)
    assert study.sets_won("6-4, 5-7, 7-5") == (2, 1)
    assert study.sets_won("5-1") == (0, 0)


def test_both_sides_and_table():
    d = pd.DataFrame({"p2": [0.04, 0.04], "settled": [0.5, 0.0]})
    t = study.table(study.both_sides(d, "p2")).set_index("band")
    assert np.isclose(t.loc["0-5c", "profit_per_pound"], (0.5 / 0.04 - 2) / 2)
    assert np.isclose(t.loc["95-100c", "cancelled"], 0.5)


def test_hedge():
    # no retirements, no commission: equal odds break even; retirements only add
    assert np.isclose(study.hedge_ev(1, 0.5, 0, 0, 0, 0), 0)
    assert np.isclose(study.hedge_ev(1, 0.5, 0, 0.02, 0.02, 0.01), 0.02 * 1 + 0.01 * 1)
    assert study.breakeven(0.5, 0.02, 0.02, 0.015, 0.005) < study.breakeven(0.5, 0.02, 0, 0, 0)


def test_two_up():
    assert twoup.two_up(2, 0, 2, 2) == 1
    assert twoup.two_up(0, 0, 1, 1) == 0
    # two goals each, all in the second half: 2 of the 6 orders have either side two up, 1 of them this side
    assert np.isclose(twoup.two_up(0, 0, 2, 2), 1 / 6)
    assert twoup.next_tick(1.99) == 2.0 and twoup.next_tick(3.0) == 3.05
    x = pd.DataFrame({"back": [2.0], "lay": [2.0], "both": [0.0]})
    assert np.isclose(twoup.value(x, 0)[0], 0) and np.isclose(twoup.value(x, 0, 1)[0], 2)
