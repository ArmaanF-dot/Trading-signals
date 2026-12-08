# Forecast-revision lead on 20 more years, real futures, and Europe

**Verdict: the lead does not survive.** On 20 years of NOAA reforecasts (2000-2019, never used to find the lead) the revision signal has no predictive power for Henry Hub front-month futures at the one-day-delayed entry used before: 5-day IC 0.003 (t 0.9, circular-shift placebo p 0.41), positive in 12 of the 20 years (mean yearly IC about 0.01), and the strategy loses money net of costs at every cost level from 0.1% up. The effect that is there in 2000-2019 is a same-day and next-day market reaction (t about 2.4 and 2.1) that is over before the next close, so it cannot be traded from daily closes. The 2021-26 result (IC 0.085 on NG=F, t 1.7) looks like one favourable window rather than a durable effect. It does not travel to TTF or NBP, a five-member ensemble mean does no better, and the ECMWF forecasts show nothing either. Verdict for trading: do not size this up. Keep the daily forward log running at no cost, but the money case is closed unless something changes.

Extension of `energy_alt_study.md` / `energy_revision_followup.md`. Numbers reproduce with `python run.py energy-gefs` (needs the GEFS cache: `python -m edge.energy.gefs 2000 2019`).

## 1. Does R predict Henry Hub front-month futures over 2000-2019?

Target: Yahoo NG=F, roll jumps removed (roll day found from the data: 2 business days before the 1st). Entry the close after the signal day; 5 and 10 day forward returns; Newey-West t.

| Signal | Period | n (5d) | IC 5d | t 5d | IC 10d | t 10d |
|---|---|---|---|---|---|---|
| US R | 2000-2009 (reforecast) | 2339 | -0.006 | 0.2 | 0.005 | -0.1 |
| US R | 2010-2019 (reforecast) | 2514 | 0.014 | 1.1 | -0.001 | -1.2 |
| US R | 2000-2019 (reforecast, all) | 4853 | 0.003 | 0.9 | 0.002 | -0.7 |
| US R | 2021-04 to 2026 (Open-Meteo GFS) | 1326 | 0.085 | 1.7 | 0.055 | 0.8 |
| US R | Pooled | 6179 | 0.025 | 1.8 | 0.017 | 0.2 |

### By calendar year (5-day return)

| Year | n | IC | t |
|---|---|---|---|
| 2000 | 84 | 0.033 | 0.4 |
| 2001 | 247 | -0.058 | -0.7 |
| 2002 | 251 | 0.075 | 1.4 |
| 2003 | 250 | 0.099 | 1.3 |
| 2004 | 249 | -0.006 | -0.7 |
| 2005 | 251 | -0.053 | -1.2 |
| 2006 | 250 | 0.029 | 0.9 |
| 2007 | 252 | 0.002 | 0.3 |
| 2008 | 253 | -0.150 | -2.2 |
| 2009 | 252 | 0.021 | 0.9 |
| 2010 | 252 | 0.011 | -0.3 |
| 2011 | 252 | 0.120 | 0.8 |
| 2012 | 250 | 0.104 | 1.3 |
| 2013 | 252 | -0.053 | -1.2 |
| 2014 | 252 | 0.090 | 2.2 |
| 2015 | 252 | -0.114 | -1.6 |
| 2016 | 250 | -0.001 | 0.4 |
| 2017 | 251 | 0.003 | 0.3 |
| 2018 | 251 | -0.012 | -0.4 |
| 2019 | 252 | -0.014 | 1.1 |
| 2021 | 113 | 0.182 | 3.0 |
| 2022 | 251 | 0.059 | 0.3 |
| 2023 | 247 | 0.116 | 1.3 |
| 2024 | 239 | 0.113 | 1.8 |
| 2025 | 252 | 0.075 | 1.0 |
| 2026 | 224 | 0.016 | -0.2 |

IC is positive in 17 of 26 years; the mean yearly IC is 0.026.

### Winter vs summer (5-day return)

| Period | Winter IC (t) | Summer IC (t) |
|---|---|---|
| 2000-2019 (reforecast, all) | 0.008 (0.8) | -0.011 (-0.0) |
| 2021-04 to 2026 (Open-Meteo GFS) | 0.119 (1.4) | 0.098 (1.1) |

Circular-shift placebo on the 2000-2019 reforecast sample (500 draws): p = 0.409.

Sanity check on the reforecast: its national HDD (Dec-Feb) correlates 0.95 / 0.94 / 0.87 with NOAA's realised HDD at leads 1 / 3 / 6 days, so the city temperatures are real forecasts, not noise.

### Same-day entry (close of the day the forecast comes out) and the day-by-day response

The 00Z forecast is public in the early morning, so entering at the close of day t (entry lag 0) is feasible, and it is the version the original study called "entry 0". The conservative headline above enters one day later.

| Period | Entry | IC 1d | t | IC 5d | t | IC 10d | t |
|---|---|---|---|---|---|---|---|
| 2000-2019 (reforecast, all) | day t+0 close | 0.023 | 2.1 | 0.020 | 1.5 | 0.007 | 0.0 |
| 2000-2019 (reforecast, all) | day t+1 close | 0.005 | 0.2 | 0.003 | 0.9 | 0.002 | -0.7 |
| 2021-04 to 2026 (Open-Meteo GFS) | day t+0 close | 0.030 | 1.8 | 0.067 | 2.6 | 0.057 | 1.2 |
| 2021-04 to 2026 (Open-Meteo GFS) | day t+1 close | 0.029 | 1.6 | 0.085 | 1.7 | 0.055 | 0.8 |
| Pooled | day t+0 close | 0.023 | 2.7 | 0.032 | 2.8 | 0.021 | 1.0 |
| Pooled | day t+1 close | 0.011 | 1.1 | 0.025 | 1.8 | 0.017 | 0.2 |

t-statistic of each day's return on R_t (day 0 = the day the forecast came out; entering at the close of day 1 misses days 0 and 1):

| Period | day 0 | day 1 | day 2 | day 3 | day 4 | day 5 | day 6 |
|---|---|---|---|---|---|---|---|
| 2000-2019 reforecast | 2.4 | 2.1 | 0.2 | 1.2 | -0.9 | 0.4 | 0.6 |
| 2021-04 to 2026 Open-Meteo GFS | 3.1 | 1.9 | 1.5 | -0.1 | 1.6 | 1.2 | -0.0 |

## 2. Strategy: long/short NG=F, 10-day hold, net of costs

Position +1 if z > 0.5, -1 if z < -0.5, staggered 10-day cohorts, cost charged on turnover (round trip). Ex-ante volatility targeting uses an expanding standard deviation of past returns and caps leverage at 4x.

| Period | Cost (round trip) | Net a year (unscaled) | Sharpe | t | Max drawdown | Net at 10% vol | Sharpe | Max DD | Net at 15% vol | Max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| 2000-2019 (reforecast, all) | 0.1% | -1.2% | -0.13 | -0.6 | -37% | -1.8% | -0.20 | -40% | -2.8% | -55% |
| 2000-2019 (reforecast, all) | 0.5% | -3.9% | -0.43 | -1.9 | -61% | -4.6% | -0.49 | -61% | -6.9% | -77% |
| 2000-2019 (reforecast, all) | 1.0% | -7.4% | -0.79 | -3.5 | -79% | -8.1% | -0.86 | -79% | -12.1% | -91% |
| 2000-2019 (reforecast, all) | 2.5% | -17.6% | -1.88 | -8.1 | -97% | -18.4% | -1.96 | -97% | -27.6% | -99% |
| 2021-04 to 2026 (Open-Meteo GFS) | 0.1% | 9.0% | 0.41 | 1.3 | -27% | 5.2% | 0.41 | -13% | 7.8% | -20% |
| 2021-04 to 2026 (Open-Meteo GFS) | 0.5% | 6.2% | 0.28 | 0.9 | -29% | 3.7% | 0.29 | -14% | 5.6% | -22% |
| 2021-04 to 2026 (Open-Meteo GFS) | 1.0% | 2.8% | 0.13 | 0.4 | -34% | 1.8% | 0.15 | -17% | 2.7% | -25% |
| 2021-04 to 2026 (Open-Meteo GFS) | 2.5% | -7.6% | -0.34 | -1.1 | -50% | -3.8% | -0.30 | -24% | -5.7% | -35% |
| Pooled | 0.1% | 0.9% | 0.07 | 0.4 | -37% | 0.6% | 0.05 | -40% | 1.0% | -55% |
| Pooled | 0.5% | -1.7% | -0.13 | -0.8 | -61% | -2.0% | -0.16 | -62% | -2.9% | -78% |
| Pooled | 1.0% | -4.9% | -0.38 | -2.3 | -81% | -5.2% | -0.42 | -81% | -7.8% | -92% |
| Pooled | 2.5% | -14.5% | -1.13 | -6.7 | -98% | -14.8% | -1.19 | -98% | -22.2% | -100% |

Hold-period sensitivity (pooled sample, 0.5% round trip, unscaled):

- 5-day hold: -1.2% a year, Sharpe -0.07, t -0.4, max drawdown -65%
- 10-day hold: -1.7% a year, Sharpe -0.13, t -0.8, max drawdown -61%
- 20-day hold: -1.4% a year, Sharpe -0.13, t -0.8, max drawdown -51%

Net return by year at 0.5% round trip (unscaled, sum of daily returns): 2000: 5%, 2001: -7%, 2002: -17%, 2003: 17%, 2004: -5%, 2005: -8%, 2006: 6%, 2007: -7%, 2008: -12%, 2009: 5%, 2010: -15%, 2011: 7%, 2012: -4%, 2013: -5%, 2014: 15%, 2015: -28%, 2016: -13%, 2017: 1%, 2018: -8%, 2019: -5%, 2020: -0%, 2021: 5%, 2022: 5%, 2023: 5%, 2024: 27%, 2025: -4%, 2026: -4%. Positive in 11 of 27 years.

Same strategy entering at the close of day t (entry lag 0, 10-day hold, unscaled):

| Period | 0.1% | 0.5% | 1% | 2.5% (round trip) |
|---|---|---|---|---|
| 2000-2019 (reforecast, all) | -0.8% (Sharpe -0.08, t -0.4) | -3.5% (Sharpe -0.38, t -1.7) | -6.9% (Sharpe -0.76, t -3.4) | -17.1% (Sharpe -1.86, t -8.1) |
| 2021-04 to 2026 (Open-Meteo GFS) | 11.5% (Sharpe 0.53, t 1.6) | 8.7% (Sharpe 0.40, t 1.2) | 5.3% (Sharpe 0.24, t 0.7) | -5.1% (Sharpe -0.23, t -0.7) |
| Pooled | 1.8% (Sharpe 0.14, t 0.8) | -0.8% (Sharpe -0.07, t -0.4) | -4.0% (Sharpe -0.32, t -1.9) | -13.7% (Sharpe -1.09, t -6.3) |

### Ensemble variant: mean of 5 reforecast members (c00, p01, p02, p03, p04)

The control member alone is one noisy realisation; the member mean is a smoother, more model-consensus forecast. Same signal definition.

| Entry | n (5d) | IC 5d | t 5d | IC 10d | t 10d | Net a year at 0.5% (Sharpe, t) |
|---|---|---|---|---|---|---|
| day t+0 close | 4852 | 0.015 | 1.3 | 0.003 | 0.6 | -3.7% (-0.39, -1.7) |
| day t+1 close | 4852 | 0.007 | 1.5 | -0.006 | -0.3 | -4.9% (-0.52, -2.4) |

## 3. Europe: TTF and NBP

European winter-only revision (8 cities, HDD base 15.5C). Free daily TTF history starts Oct 2017 and NBP May 2017, so the reforecast adds just two winters (2017-18, 2018-19) on top of the 2021-26 sample. There is no free daily European gas history before that, so a 20-year European test is not possible with free data.

| Signal | Target | Period | n (5d) | IC 5d | t 5d | IC 10d | t 10d |
|---|---|---|---|---|---|---|---|
| EU R | TTF | 2017-10 to 2019 (reforecast) | 551 | 0.057 | 0.8 | 0.038 | 0.0 |
| EU R | TTF | 2021-04 to 2026 (Open-Meteo GFS) | 1218 | -0.011 | 0.4 | 0.022 | 0.7 |
| EU R | TTF | Pooled | 1769 | 0.009 | 0.5 | 0.027 | 0.6 |
| EU R | NBP | 2017-10 to 2019 (reforecast) | 459 | 0.004 | -0.7 | 0.043 | -0.3 |
| EU R | NBP | 2021-04 to 2026 (Open-Meteo GFS) | 1217 | -0.016 | 0.5 | 0.017 | 0.7 |
| EU R | NBP | Pooled | 1676 | -0.010 | 0.3 | 0.024 | 0.6 |
| US R | TTF | 2017-10 to 2019 (reforecast) | 551 | -0.011 | -0.1 | -0.019 | 0.2 |
| US R | TTF | 2021-04 to 2026 (Open-Meteo GFS) | 1325 | -0.007 | -0.9 | -0.009 | 0.4 |
| US R | TTF | Pooled | 1876 | -0.005 | -0.8 | -0.009 | 0.6 |
| US R | NBP | 2017-10 to 2019 (reforecast) | 459 | 0.045 | 2.1 | 0.022 | 1.2 |
| US R | NBP | 2021-04 to 2026 (Open-Meteo GFS) | 1324 | -0.017 | -0.9 | -0.028 | -0.1 |
| US R | NBP | Pooled | 1783 | -0.003 | -0.6 | -0.015 | 0.2 |
| US R | NG=F | 2017-10 to 2019 (reforecast) | 566 | -0.014 | 0.3 | -0.012 | -0.6 |
| US R | NG=F | 2021-04 to 2026 (Open-Meteo GFS) | 1326 | 0.085 | 1.7 | 0.055 | 0.8 |
| US R | NG=F | Pooled | 1892 | 0.066 | 1.7 | 0.041 | 0.7 |

EU R strategy on TTF and NBP (long/short, 10-day hold, pooled 2017-2026, unscaled):

- TTF: 0.1%: -1.2% (Sharpe -0.13, t -0.4); 0.5%: -2.5% (Sharpe -0.26, t -0.9); 1.0%: -4.2% (Sharpe -0.43, t -1.5); 2.5%: -9.2% (Sharpe -0.94, t -3.2)
- NBP: 0.1%: -0.3% (Sharpe -0.03, t -0.1); 0.5%: -1.6% (Sharpe -0.15, t -0.5); 1.0%: -3.2% (Sharpe -0.30, t -1.1); 2.5%: -8.0% (Sharpe -0.76, t -2.6)

## 4. ECMWF open-data forecasts (IFS 00Z, free archive from Jan 2023)

The free ECMWF archive only reaches back to 18 Jan 2023, so it cannot lengthen the history; it shows whether the better global model gives a cleaner revision signal over 2023-03-20 to 2026-12-06. Same recipe (two samples a day, leads 1-7, same weights). Entry the close after the signal day.

| Signal | Target | n (5d) | IC 5d | t 5d | IC 10d | t 10d |
|---|---|---|---|---|---|---|
| ECMWF US R | NG=F | 930 | 0.017 | 0.3 | 0.027 | 0.7 |
| GFS US R (Open-Meteo), same dates | NG=F | 910 | 0.085 | 1.3 | 0.058 | 1.0 |
| ECMWF EU R | TTF | 928 | 0.000 | -0.9 | -0.005 | -0.7 |
| GFS EU R (Open-Meteo), same dates | TTF | 909 | 0.022 | -0.3 | 0.058 | 0.5 |
| ECMWF EU R | NBP | 927 | -0.005 | -0.9 | -0.005 | -0.6 |
| GFS EU R (Open-Meteo), same dates | NBP | 908 | 0.008 | -0.5 | 0.050 | 0.4 |

Correlation between the ECMWF and GFS US revision signals on common days: 0.16.

- ECMWF NG=F (US R), 10-day hold, unscaled: 0.5%: 2.0% (Sharpe 0.16, t 0.2); 2.5%: -10.5% (Sharpe -0.83, t -1.3)
- ECMWF TTF (EU R), 10-day hold, unscaled: 0.5%: -5.6% (Sharpe -0.55, t -1.1); 2.5%: -12.5% (Sharpe -1.23, t -2.4)

## Limits

- The reforecast is NOAA's re-run of one fixed model (GEFS v12), not the GFS traders saw in 2000-2019; it is a cleaner forecast than the real-time one. Temperatures use two samples a day (12Z and 00Z) and 14 US cities with the same rounded weights as the original study, so degree days are approximate. The 2021-26 signal comes from a different source (Open-Meteo GFS archive), so the two eras are not identical measurements.
- Futures are Yahoo's continuous front-month series with roll days zeroed (detected from the data, not from contract tables). Real trading would also pay roll costs and could not see overnight prices in this data.
- No free daily TTF/NBP history before 2017, so Europe has only two reforecast winters plus 2021-26; ECMWF open data starts 2023. Neither can overturn the long US result, and neither supports it.
- A same-day reaction exists (day 0 and 1 t about 2) but needs intraday prices to test whether any of it is capturable; costs and the 2.5% retail case rule out the daily-close version.
