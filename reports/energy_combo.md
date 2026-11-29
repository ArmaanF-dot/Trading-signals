# Combined energy model at futures-level costs

**Verdict: No edge: the combined model does not beat chance on the hold-out, even at futures-level costs.**

Every input from the earlier studies that might matter, combined into one weekly long/short call on natural gas (UNG) and crude oil (USO), decided at the Friday close and held a week. Inputs use only what was public by then. Two combinations, both fixed before the hold-out: an equal-weight sum with the signs economics predicts (no fitting), and a ridge regression fitted on the training years. Hold-out: gas 2024 onwards (trained Apr 2021-2023, the forecast archive starts in 2021), crude 2023 onwards (trained 2016-2022).

## Natural gas (UNG)

Training weeks: 144, hold-out weeks: 151.

| Model | Hold-out rank corr | Direction right | Gross a year (t) | Net, futures 0.05% (t) | Net, 0.5% | Net, UK retail 2.5% |
|---|---|---|---|---|---|---|
| Fixed signs, equal weight | 0.05 | 52% | 5.0% (0.1) | 4.5% (0.1) | -0.4% | -21.7% |
| Ridge, fitted on training | 0.04 | 52% | 7.9% (0.2) | 7.3% (0.2) | 2.3% | -19.7% |

Buy and hold over the same hold-out: -29.8% a year.

Each input alone (sign fixed in advance), rank correlation with next week's return:

| Input | Training | Hold-out | Ridge weight |
|---|---|---|---|
| Weather-forecast revision | 0.10 | 0.16 | 0.0029 |
| Gas storage surprise | 0.06 | -0.05 | -0.0052 |
| Gas storage vs 5-year avg | 0.13 | -0.06 | 0.0081 |
| Curve carry (front vs 12-month fund) | 0.16 | 0.01 | 0.0273 |
| 20-day trend | 0.12 | -0.04 | -0.0168 |

## Crude oil (USO)

Training weeks: 366, hold-out weeks: 202.

| Model | Hold-out rank corr | Direction right | Gross a year (t) | Net, futures 0.05% (t) | Net, 0.5% | Net, UK retail 2.5% |
|---|---|---|---|---|---|---|
| Fixed signs, equal weight | -0.07 | 46% | -25.1% (-1.3) | -25.9% (-1.4) | -33.6% | -67.5% |
| Ridge, fitted on training | -0.09 | 46% | -33.5% (-1.8) | -34.3% (-1.8) | -41.0% | -70.9% |

Buy and hold over the same hold-out: 19.9% a year.

Each input alone (sign fixed in advance), rank correlation with next week's return:

| Input | Training | Hold-out | Ridge weight |
|---|---|---|---|
| US crude stock surprise | 0.01 | -0.10 | -0.0047 |
| Cushing stock surprise | 0.02 | -0.11 | -0.0058 |
| Radar storage index change | 0.06 | 0.02 | -0.0017 |
| Curve carry (front vs 12-month fund) | 0.02 | -0.02 | 0.0076 |
| 20-day trend | 0.03 | -0.08 | -0.0006 |

## Reading it

- With about 150 hold-out weeks, a rank correlation needs to be above roughly 0.16 to stand out from noise, and a strategy t-stat above 2.
- Futures-level costs remove the cost problem: at 0.05% a round trip, weekly trading costs at most about 2.6% a year. Whatever is left is the signal itself.
- UK spread-bet costs (2.5% a round trip) cost far more than any of these signals can earn on a weekly trade; this only becomes possible with a futures account.

Data: EIA (crude, Cushing and gas storage), archived GFS forecasts (Open-Meteo), Sentinel-1 radar index (reports/oil_tank_global.md), UNG, UNL, USO, USL prices (Yahoo). Code: edge/energy_combo.py (`python run.py energy-combo`).
