"""Offline tests for the energy alt-data study (synthetic data only, no network)."""
import numpy as np
import pandas as pd

from edge.energy import core, forecasts, grid, revisions


def daily(start, end, f):
    idx = pd.date_range(start, end, freq="D")
    return pd.Series([f(d) for d in idx], index=idx, dtype=float)


def test_causal_normals_use_only_earlier_years():
    s = daily("2000-01-01", "2020-12-31", lambda d: float(d.year - 2000))
    n = core.causal_normals(s)
    assert n[:"2004-12-31"].isna().all()                      # needs 5 prior years
    assert abs(n["2010-06-15"] - np.mean(range(0, 10))) < 1e-9   # 2000..2009
    assert abs(n["2020-06-15"] - np.mean(range(10, 20))) < 1e-9  # only the previous 10 years
    s2 = s.copy()
    s2["2020-01-01":] += 100                                   # change the last year
    assert (core.causal_normals(s2)[:"2019-12-31"].dropna() == n[:"2019-12-31"].dropna()).all()


def test_weather_demand_anomaly_season_gate():
    idx = pd.date_range("1995-01-01", "2012-12-31", freq="D")
    hdd = pd.Series(10.0, index=idx)
    cdd = pd.Series(5.0, index=idx)
    hdd["2012-01-10"] = 30.0
    cdd["2012-07-10"] = 25.0
    a = core.weather_demand_anomaly(hdd, cdd)
    assert abs(a["2012-01-10"] - 20) < 1e-9
    assert abs(a["2012-07-10"] - 20) < 1e-9
    assert a["2012-04-10"] == 0.0                              # shoulder month is muted


def test_newey_west_and_slope():
    rng = np.random.default_rng(0)
    assert abs(core.newey_west_t(rng.normal(0, 1, 2000), 5)) < 3
    assert core.newey_west_t(rng.normal(1, 1, 2000), 5) > 10
    x = pd.Series(rng.normal(size=1500))
    y = 0.02 * x + rng.normal(0, 0.05, 1500) + 0.5               # big intercept (drift) must not matter
    r = core.slope_t(x, y, 5)
    assert abs(r["slope"] - 0.02) < 0.004 and r["t"] > 5 and r["ic"] > 0.1


def test_fwd_return_alignment():
    px = pd.Series([100.0, 101, 102, 103, 104, 105])
    r = core.fwd_return(px, entry_lag=1, h=2)
    assert abs(r[0] - (103 / 101 - 1)) < 1e-12 and np.isnan(r[4])


def test_staggered_pnl_entry_and_costs():
    idx = pd.date_range("2024-01-01", periods=10, freq="D")
    px = pd.Series([100, 100, 110, 121, 121, 121, 121, 121, 121, 121.0], index=idx)
    sig = pd.Series(0.0, index=idx)
    sig.iloc[1] = 1.0                      # known at close of day 1, enter close of day 2 (110), hold 1 day
    pnl = core.staggered_pnl(sig, px, h=1, entry_lag=1, cost_round_trip=0.0)
    assert abs(pnl["gross"].sum() - (121 / 110 - 1)) < 1e-12   # the jump on day 2 is NOT captured
    pnl_c = core.staggered_pnl(sig, px, h=1, entry_lag=1, cost_round_trip=0.02)
    assert abs(pnl_c["cost"].sum() - 0.02) < 1e-12              # one round trip in total
    lo = core.staggered_pnl(-sig, px, h=1, entry_lag=1, long_only=True)
    assert lo["gross"].abs().sum() == 0


def test_five_year_avg_and_release_date():
    idx = pd.date_range("2010-01-01", periods=400, freq="7D")
    st = pd.Series(np.arange(400, dtype=float), index=idx)
    f = core.five_year_avg(st)
    assert f.iloc[:156].isna().all()                            # needs 3 prior years
    assert abs(f.iloc[300] - np.mean([300 - 52 * k for k in range(1, 6)])) < 1e-9
    assert core.release_date(pd.Timestamp("2026-11-20")) == pd.Timestamp("2026-11-26")


def test_storage_expected_recovers_weather_model_without_lookahead():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2000-01-01", "2025-12-31", freq="D")
    doy = idx.dayofyear.values
    hdd = pd.Series(np.clip(25 - 22 * np.cos(2 * np.pi * (doy - 15) / 365) + rng.normal(0, 4, len(idx)), 0, None), index=idx)
    cdd = pd.Series(np.clip(-3 + 8 * np.cos(2 * np.pi * (doy - 200) / 365) + rng.normal(0, 2, len(idx)), 0, None), index=idx)
    fri = pd.date_range("2010-01-01", "2025-12-26", freq="7D")
    ww = core.weekly_weather(hdd, cdd, fri)
    chg = 150 - 1.2 * ww["hdd"] - 0.5 * ww["cdd"] + rng.normal(0, 3, len(fri))
    storage = chg.cumsum() + 2000
    ex = core.storage_expected(storage, hdd, cdd, min_weeks=200)
    d = ex.dropna()
    assert d["surprise"].std() < 8                                # near the injected noise, not the 100+ Bcf swings
    storage2 = storage.copy()
    storage2.iloc[-1] += 500                                      # perturb the final week only
    ex2 = core.storage_expected(storage2, hdd, cdd, min_weeks=200)
    assert np.allclose(ex["expected"].iloc[:-2].dropna(), ex2["expected"].iloc[:-2].dropna())


def test_revision_alignment():
    idx = pd.date_range("2024-01-01", periods=40, freq="D")
    base = pd.Series(np.linspace(10, 30, 40), index=idx)
    bias = {k: 0.3 * k for k in range(1, 8)}                     # lead k forecasts run k*0.3 too warm... (+ = more HDD)
    dd = pd.DataFrame({f"lead{k}": base + bias[k] for k in range(1, 8)})
    rev = revisions.revision(dd, 6)
    expect = sum(bias[k] - bias[k + 1] for k in range(1, 7))     # -0.3 * 6
    assert abs(rev.dropna().iloc[0] - expect) < 1e-9
    assert rev.isna().iloc[-6:].all()                             # last days lack future targets
    tot = revisions.forecast_total(dd, 7)
    t = idx[3]
    assert abs(tot[t] - sum(base[t + pd.Timedelta(days=k)] + bias[k] for k in range(1, 8))) < 1e-9


def test_calibrated_anomaly_is_causal():
    rng = np.random.default_rng(2)
    idx = pd.date_range("2021-04-01", "2024-12-31", freq="D")
    actual = pd.Series(15 + 10 * np.sin(np.arange(len(idx)) / 58) + rng.normal(0, 2, len(idx)), index=idx)
    model = actual * 0.9 + 1 + rng.normal(0, 1, len(idx))
    tot = pd.concat([model.shift(-k) for k in range(1, 8)], axis=1).sum(axis=1, min_count=7)
    normals = pd.Series(15.0, index=idx)
    a1 = revisions.calibrated_anomaly(tot, actual, normals)
    actual2 = actual.copy()
    actual2.iloc[-30:] += 50                                     # the future must not leak into earlier signals
    a2 = revisions.calibrated_anomaly(tot, actual2, normals)
    cut = idx[-45]
    assert np.allclose(a1[:cut].dropna(), a2[:cut].dropna())
    assert a1.notna().sum() > 300


def test_forecast_helpers():
    h = pd.date_range("2024-01-01", periods=48, freq="h")
    dm = forecasts.daily_means(h, np.r_[np.full(24, 10.0), np.full(10, 20.0), np.full(14, np.nan)])
    assert dm.iloc[0] == 10.0 and np.isnan(dm.iloc[1])           # fewer than 20 valid hours -> NaN
    hd, cd = forecasts.hdd_cdd(pd.Series([0.0, 30.0]))           # 32F and 86F
    assert abs(hd.iloc[0] - 33) < 1e-9 and hd.iloc[1] == 0 and abs(cd.iloc[1] - 21) < 1e-9
    out = forecasts.weighted_sum({"a": pd.Series([1.0]), "b": pd.Series([3.0])}, {"a": 1, "b": 3})
    assert abs(out.iloc[0] - 2.5) < 1e-9


def test_grid_aggregate_chunk_sums_wind_split():
    df = pd.DataFrame({"Data Date": ["01/01/2025"] * 2 + ["01/02/2025"],
                       "Demand (MW) (Adjusted)": [1000, 2000, 500],
                       "Net Generation (MW) from Natural Gas (Adjusted)": [400, 600, 100],
                       "Net Generation (MW) from Wind without Integrated Battery Storage (Adjusted)": [10, 20, 5],
                       "Net Generation (MW) from Wind with Integrated Battery Storage (Adjusted)": [1, 2, np.nan]})
    out = grid.aggregate_chunk(df)
    assert abs(out.loc["2025-01-01", "gas"] - 1.0) < 1e-9        # GWh
    assert abs(out.loc["2025-01-01", "wind"] - 0.033) < 1e-9     # both wind series summed
    assert abs(out.loc["2025-01-02", "demand"] - 0.5) < 1e-9


def test_daily_revision_matches_study_definition():
    from edge.energy import daily
    calls = []

    def fake(lat, lon):          # warm day-1 forecast: each city's temp for day d is 10C + 0.1*d, shifted 2C colder on issue day 2
        calls.append(1)
        base = pd.Timestamp("2026-01-02")
        idx = pd.date_range(base, periods=12, freq="D")
        return pd.Series(10.0 - 0.0 * np.arange(12) + (-2.0 if fake.cold else 0.0), index=idx)
    fake.cold = False
    r1 = daily.snapshot(pd.Timestamp("2026-01-01"), fetch=fake)
    fake.cold = True
    r2 = daily.snapshot(pd.Timestamp("2026-01-02"), fetch=fake)
    assert len(calls) == 2 * len(forecasts.CITIES) and r1["h1"] > 0
    snaps = pd.DataFrame([r1, r2])
    rev = daily.revision_from_snapshots(snaps)
    # the second snapshot's targets are Jan 3..10, the first's Jan 2..9; temperatures are flat so the HDD gap
    # is the 2C colder shift (3.6F) summed over the six overlapping days
    assert abs(rev["rev_hdd"].iloc[1] - 6 * 3.6) < 1e-6 and np.isnan(rev["rev_hdd"].iloc[0])
    assert rev["rev_gated"].iloc[1] == rev["rev_hdd"].iloc[1]    # January -> heating season


def test_followup_pnl_helpers_run():
    from edge.energy import followup
    rng = np.random.default_rng(3)
    idx = pd.date_range("2022-01-01", periods=600, freq="D")
    px = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 600))), index=idx)
    sig = pd.Series(rng.normal(size=600), index=idx)
    rows = followup.pnl_table(sig, px)
    assert len(rows) == 4 and rows[0][1] > rows[-1][1]            # higher cost, lower return
    ann, sh, t = followup.lev_pnl(sig, px, px, 5, 0.001)
    assert np.isfinite(ann)
    dec = followup.decompose(sig.where(np.isin(sig.index.month, [1, 2, 6, 7, 11, 12]), np.nan).fillna(0), px)
    assert set(dec["ac"]) == {1, 2, 3, 5}
