# Weather and grid alt data vs US natural gas prices

Study run 29 Nov 2026. Question: do free weather, forecast-revision, storage and grid-data signals predict natural gas returns after realistic costs? Code: `edge/energy/`, tests `tests/test_energy.py`, numbers `reports/energy_alt_results.csv` and `reports/energy_alt_strategies.csv`.

## Verdict

**No tradeable edge for a UK retail account.** One signal looks real in the data: the day-over-day revision of the GFS 6-day-ahead degree-day forecast (R). Its rank IC with the next 5-day UNG return is 0.124 (Newey-West t 3.2, 899 days), and a circular-shift placebo gives p = 0.003. But it rests on only five heating seasons of archived forecasts (April 2021 on), the other six signals show nothing stable, and I ran 112 slope tests so about 6 would pass |t| >= 2 by chance (20 did). As a strategy (long or short UNG, 10-day hold, entry the close after the forecast changes) R earns 10.4% a year net at a 0.5% round-trip cost (Sharpe 0.57, strategy t 1.6) and -4.0% at 2.5%. The UK-accessible long-only version (NGAS.L, a 1x ETC) loses money. Worth a forward test, not worth money yet.

Everything else is a clear no: realised weather, 7-day forecast anomaly, storage surprise, storage vs 5-year average. The grid gas-burn residual (G) and wind (V) are not stable across years or the wrong sign.

## Data (all free)

| Series | Source | Span |
|---|---|---|
| Gas-weighted HDD, population-weighted CDD (CONUS, daily) | NOAA CPC degree-day files | 1997-2026 |
| Archived GFS forecasts, leads 1-7 days, 14 cities (weights are my rounded guesses) | Open-Meteo previous-runs API | Apr 2021-2026 |
| Weekly lower-48 working gas in storage | EIA | 2010-2026 |
| Hourly grid gas burn, wind, solar, demand by balancing authority | EIA-930 bulk files | Jul 2018-2026 |
| UNG (US ETF), NGAS.L (UK-listed WisdomTree natural gas ETC, USD), EIA front-month futures, Henry Hub spot | Yahoo, EIA, FRED | UNG 2007-, NGAS.L 2008-, futures to Apr 2024 |

## Method

- Every signal is dated by the day its information became public. Entry is the next close after that (storage, released Thursday 10:30 ET, is entered at the Thursday close; EIA-930 at +2 days; forecasts and weather at +1).
- Normals use only earlier years (10-year window, minimum 5). Standardisation uses expanding standard deviations of earlier values. The storage model is refitted every week on past weeks only.
- Predictive slope: forward h-day return regressed on the signal in standard deviations, Newey-West t with h lags. Robust to UNG's constant roll decay (it loses about 35% a year on average, so a symmetric long/short is judged by slope, not raw P&L).
- Strategy: long if z > 0.5, short if z < -0.5, staggered cohorts held 5/10/20 trading days, costs charged on turnover at 0.5%, 1% and 2.5% round trip. NGAS.L is long only because it cannot be shorted (3x short ETPs and spread bets exist but are not tested).
- `forecast` timing: Open-Meteo's `previous_dayN` value for a day is the forecast made about N days earlier, so a daily mean at lead N is only knowable at the end of the day N days before. Day-over-day revision R at date t sums lead-k(t+k) minus lead-(k+1)(t+k) for k = 1..6.

## Slope tests (return per 1 standard deviation of signal)

| Signal | Target | 1d t | 5d t | 10d t | 20d t | 5d IC | n (5d) |
|---|---|---|---|---|---|---|---|
| Realised weather anomaly (trailing 7d) | UNG | 0.9 | -0.1 | -0.5 | -0.0 | 0.024 | 3,253 |
| Realised weather anomaly (trailing 7d) | NGAS.L | -1.0 | -1.2 | -1.1 | -1.2 | 0.038 | 3,185 |
| Realised weather anomaly (trailing 7d) | fut1 | 1.7 | 0.9 | -0.5 | -0.9 | 0.031 | 3,587 |
| Realised weather anomaly (trailing 7d) | HH spot | -1.4 | -1.9 | -2.7 | -2.4 | -0.053 | 3,436 |
| GFS forecast revision (day-over-day, 6d ahead) | UNG | 1.4 | 3.2 | 2.4 | 1.1 | 0.124 | 899 |
| GFS forecast revision (day-over-day, 6d ahead) | NGAS.L | 1.0 | 2.8 | 2.1 | 1.5 | 0.098 | 913 |
| GFS forecast revision (day-over-day, 6d ahead) | fut1 | 0.6 | 1.4 | 1.4 | 0.9 | 0.134 | 491 |
| GFS forecast revision (day-over-day, 6d ahead) | HH spot | 1.5 | 1.7 | 2.2 | 1.4 | 0.115 | 893 |
| GFS 7d forecast anomaly vs normal | UNG | -0.3 | -0.3 | -1.3 | 0.2 | -0.074 | 685 |
| GFS 7d forecast anomaly vs normal | NGAS.L | -0.6 | -0.3 | -0.9 | 0.2 | -0.073 | 698 |
| GFS 7d forecast anomaly vs normal | fut1 | -0.6 | 0.0 | -0.3 | 0.1 | 0.044 | 278 |
| GFS 7d forecast anomaly vs normal | HH spot | 0.6 | -0.4 | -3.0 | -2.4 | -0.226 | 680 |
| Weather-adjusted storage surprise | UNG | 1.0 | 0.2 | -0.6 | -1.9 | -0.017 | 410 |
| Weather-adjusted storage surprise | NGAS.L | 0.0 | 0.1 | -0.1 | -1.5 | -0.030 | 419 |
| Weather-adjusted storage surprise | fut1 | 0.5 | -0.5 | -0.6 | -1.5 | -0.032 | 282 |
| Weather-adjusted storage surprise | HH spot | -0.9 | 1.1 | 0.6 | -2.2 | 0.004 | 410 |
| Storage vs 5-year average | UNG | -1.9 | 0.2 | 0.2 | 0.3 | 0.013 | 606 |
| Storage vs 5-year average | NGAS.L | -1.3 | 0.4 | 0.5 | 0.6 | 0.033 | 618 |
| Storage vs 5-year average | fut1 | -2.0 | -0.7 | -0.6 | -0.4 | -0.006 | 476 |
| Storage vs 5-year average | HH spot | -1.0 | -1.5 | -1.6 | -1.2 | -0.029 | 609 |
| Grid gas-burn residual (EIA-930) | UNG | 1.5 | 1.6 | 1.9 | 2.0 | 0.071 | 1,769 |
| Grid gas-burn residual (EIA-930) | NGAS.L | 1.5 | 1.9 | 1.7 | 1.9 | 0.076 | 1,779 |
| Grid gas-burn residual (EIA-930) | fut1 | 1.4 | 1.3 | 1.4 | 1.2 | 0.071 | 1,103 |
| Grid gas-burn residual (EIA-930) | HH spot | 0.6 | 0.0 | -1.2 | 2.0 | 0.028 | 1,758 |
| Wind generation anomaly (EIA-930) | UNG | -0.8 | -1.3 | -2.2 | -2.2 | -0.054 | 1,645 |
| Wind generation anomaly (EIA-930) | NGAS.L | -0.6 | -0.8 | -1.9 | -1.9 | -0.034 | 1,654 |
| Wind generation anomaly (EIA-930) | fut1 | -0.9 | -2.1 | -2.1 | -2.1 | -0.102 | 978 |
| Wind generation anomaly (EIA-930) | HH spot | -0.6 | -1.1 | -2.1 | -2.4 | -0.053 | 1,635 |

112 tests, 20 with |t| >= 2 (5% false-positive rate would give about 6; the tests are strongly correlated across holds and targets, so the effective count is smaller). Spot (HH) is not tradeable; W on spot has t of about -2 to -2.7 at 5-20 days, which is spike mean reversion, absent in futures and UNG.

## What each result says

- **W, realised weather.** Cold weather predicts nothing for UNG or futures (all |t| < 1.8). Spot reverses after cold spells, which is not tradeable.
- **S, storage surprise.** My weather-model expectation has R-squared 0.95 against the weekly change, but its error is 22 Bcf, far larger than a genuine consensus miss. Analyst consensus is not free, so this is a weather-adjusted expectation, not a market surprise. A bigger-than-modelled injection (bearish) goes with a lower UNG on the release day only weakly (t -1.9), with nothing at 5-10 days and a borderline bearish drift at 20 days (t -1.5 to -2.2 across targets, 410 weeks). Too weak and too noisy to trade.
- **D, storage vs 5-year average.** No signal at any horizon (the market prices the level).
- **A, forecast anomaly vs normal.** Nothing, and a negative sign at 10 days: the market already knows if the next week is cold.
- **V, wind.** More wind should be bearish. The data show the opposite: higher wind was followed by higher gas returns (t about -2 on the sign-flipped signal at 10-20 days). I do not trust it; wind capacity grew through the sample while gas fell, so it is probably a trend artefact.
- **G, gas burn residual.** After weather, wind, solar and weekday, high gas-fired generation has a positive slope (t about 2 at 10-20 days, IC 0.11-0.15) but it comes from the summer only (winter t {_f(rb_g['season']['winter']['t'], 1)}, summer {_f(rb_g['season']['summer']['t'], 1)}), has a positive IC in {sum(v['ic'] > 0 for v in rb_g['year'].values())} of {len(rb_g['year'])} calendar years and its placebo p-value is 0.16. Long/short UNG on it makes 12-15% a year net at a 0.5% cost with strategy t of about 1. It is also contaminated by price (cheap gas burns more) and EIA's "adjusted" series is corrected after the fact. Not a result.

## The one lead: forecast revisions (R)

Robustness of R on UNG, 5-day forward return:

| Check | Result |
|---|---|
| Entry 0 day(s) after signal | slope 0.0066 per z, t 2.7, IC 0.077 |
| Entry 1 day(s) after signal | slope 0.0078 per z, t 3.2, IC 0.101 |
| Entry 2 day(s) after signal | slope 0.0067 per z, t 2.5, IC 0.094 |
| Entry 3 day(s) after signal | slope 0.0058 per z, t 2.1, IC 0.067 |
| Entry 5 day(s) after signal | slope 0.0011 per z, t 0.4, IC 0.011 |
| Winter only | t 3.1, IC 0.140, n 516 |
| Summer only | t 1.4, IC 0.136, n 383 |
| Calendar 2021 | t 2.5, IC 0.168, n 197 |
| Calendar 2022 | t 0.6, IC 0.055, n 251 |
| Calendar 2023 | t 1.2, IC 0.151, n 246 |
| Calendar 2024 | t 2.5, IC 0.157, n 239 |
| Calendar 2025 | t 0.6, IC 0.030, n 250 |
| Calendar 2026 | t 1.7, IC 0.077, n 222 |
| Day-t return (the market reacting as the forecast changes) | t 3.6 |
| Day t+1 / t+2 return | t 0.8 / 1.3 |
| Circular-shift placebo, 1,000 draws | p = 0.003 |

Reading: the market reacts the same day (t about 3.6 on day t). Days t+1 and t+2 on their own are not significant, so the 5-day return builds over several days; I have not separated how much of that is the market digesting this revision slowly and how much is later revisions that this one predicts (forecast revisions are autocorrelated). Either is tradeable in principle. The effect is gone with 5 days of delay. Positive IC in every calendar year but with t above 2 in only two of six, about 900 usable days, and effectively five winters.

### Strategy P&L (net, annualised)

| Signal | Instrument | Hold | Cost (round trip) | Net a year | Sharpe | NW t | After 2022 | Time in market |
|---|---|---|---|---|---|---|---|---|
| R | UNG | 5d | 0.5% | 10.3% | 0.45 | 1.4 | 9.7% | 54% |
| R | UNG | 5d | 1.0% | 3.7% | 0.16 | 0.5 | 2.9% | 54% |
| R | UNG | 5d | 2.5% | -16.1% | -0.70 | -2.1 | -17.3% | 54% |
| R | UNG | 10d | 0.5% | 10.4% | 0.57 | 1.6 | 9.8% | 61% |
| R | UNG | 10d | 1.0% | 6.8% | 0.37 | 1.1 | 6.1% | 61% |
| R | UNG | 10d | 2.5% | -4.0% | -0.22 | -0.6 | -5.0% | 61% |
| R | UNG | 20d | 0.5% | 4.8% | 0.30 | 0.8 | 4.2% | 71% |
| R | UNG | 20d | 1.0% | 2.9% | 0.18 | 0.5 | 2.2% | 71% |
| R | UNG | 20d | 2.5% | -2.7% | -0.17 | -0.5 | -3.6% | 71% |
| R | NGAS.L (long only) | 5d | 0.5% | -3.9% | -0.19 | -0.5 | -5.9% | 52% |
| R | NGAS.L (long only) | 5d | 1.0% | -7.2% | -0.35 | -0.9 | -9.4% | 52% |
| R | NGAS.L (long only) | 5d | 2.5% | -17.3% | -0.84 | -2.1 | -19.7% | 52% |
| R | NGAS.L (long only) | 10d | 0.5% | -1.2% | -0.06 | -0.2 | -3.4% | 67% |
| R | NGAS.L (long only) | 10d | 1.0% | -2.9% | -0.16 | -0.4 | -5.2% | 67% |
| R | NGAS.L (long only) | 10d | 2.5% | -8.2% | -0.44 | -1.1 | -10.6% | 67% |
| R | NGAS.L (long only) | 20d | 0.5% | -2.2% | -0.13 | -0.3 | -3.9% | 78% |
| R | NGAS.L (long only) | 20d | 1.0% | -3.1% | -0.18 | -0.4 | -4.9% | 78% |
| R | NGAS.L (long only) | 20d | 2.5% | -5.9% | -0.34 | -0.8 | -7.9% | 78% |
| G | UNG | 5d | 0.5% | 13.9% | 0.35 | 1.0 | 5.2% | 80% |
| G | UNG | 5d | 1.0% | 7.4% | 0.19 | 0.5 | -1.8% | 80% |
| G | UNG | 5d | 2.5% | -11.8% | -0.30 | -0.8 | -22.7% | 80% |
| G | UNG | 10d | 0.5% | 12.4% | 0.34 | 1.0 | 3.3% | 90% |
| G | UNG | 10d | 1.0% | 8.9% | 0.25 | 0.7 | -0.3% | 90% |
| G | UNG | 10d | 2.5% | -1.4% | -0.04 | -0.1 | -11.1% | 90% |
| G | UNG | 20d | 0.5% | 14.5% | 0.46 | 1.3 | 13.3% | 95% |
| G | UNG | 20d | 1.0% | 12.6% | 0.40 | 1.1 | 11.5% | 95% |
| G | UNG | 20d | 2.5% | 7.0% | 0.22 | 0.6 | 5.8% | 95% |
| G | NGAS.L (long only) | 5d | 0.5% | 2.3% | 0.09 | 0.2 | 3.8% | 40% |
| G | NGAS.L (long only) | 5d | 1.0% | -0.8% | -0.03 | -0.1 | 0.2% | 40% |
| G | NGAS.L (long only) | 5d | 2.5% | -10.1% | -0.40 | -1.1 | -10.7% | 40% |
| G | NGAS.L (long only) | 10d | 0.5% | -0.6% | -0.03 | -0.1 | -0.4% | 52% |
| G | NGAS.L (long only) | 10d | 1.0% | -2.2% | -0.09 | -0.3 | -2.2% | 52% |
| G | NGAS.L (long only) | 10d | 2.5% | -6.9% | -0.29 | -0.9 | -7.6% | 52% |
| G | NGAS.L (long only) | 20d | 0.5% | 0.2% | 0.01 | 0.0 | 3.4% | 64% |
| G | NGAS.L (long only) | 20d | 1.0% | -0.7% | -0.03 | -0.1 | 2.4% | 64% |
| G | NGAS.L (long only) | 20d | 2.5% | -3.2% | -0.15 | -0.4 | -0.5% | 64% |

UNG shorts need a US broker (UK retail cannot buy UNG: no KID) or a spread bet; real borrow and spread-bet financing would cost a few percent a year on top. The after-2022 column is not out-of-sample in the strict sense, since R has no fitted parameters and starts in 2021.

## Caveats

- Five years of forecast archive is not enough to separate a real effect from a lucky run of winters. The GFS archive cannot be extended backwards (Open-Meteo starts April 2021).
- City weights and the 14-city sample are rough; CPC gas-weighted degree days are used for realised weather and normals.
- UNG tracks front-month futures with roll decay, and futures and ETF prices are for different clocks (ETF closes 4pm ET, forecasts update through the day).
- EIA-930 'adjusted' columns were corrected after the fact; history is cleaner than what was knowable on the day.
- The storage 'surprise' is not the analyst consensus and cannot test the real release-day edge.
- Revisions to EIA storage (reclassifications) are ignored.

## Next steps

1. Forward log R daily from today (store each day's GFS snapshot, compute the revision, track UNG) and re-check after two winters. If it holds, the only retail route is a US-gas spread bet or 3x ETPs, where costs still need to come in under about 1% round trip.
2. Paid data would change the answer: analyst storage consensus, ECMWF ensemble revisions with a long archive, pipeline flow nominations. None are free.
