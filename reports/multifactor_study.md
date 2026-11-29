# Composite multi-factor long/short portfolios

Question: does a blended factor score (momentum, short-term reversal, low volatility, value, quality) make money if you buy the top N and short the bottom N each month, on US large caps, US small/mid caps and UK stocks? Earlier single-factor studies on the S&P 500 (momentum, reversal, quality/value, ML ranking) found nothing after costs.

Rules: each month-end rank the universe on each factor, average the ranks (`ew`, nothing fitted) or weight them by each factor's trailing 36-month rank IC (`icw`, walk-forward). Long the top N, short the bottom N, equal weight, rebalanced monthly (hold 1) or as three overlapping monthly cohorts (hold 3). Long/short return = long leg minus short leg; long-only is the long leg against the equal-weight universe. Fundamentals are used only from their SEC filing date. Verdict rule: an edge needs the long/short return net of retail costs (2% round trip plus 2.5% a year to carry the short book through spread bets or borrow) to be positive with t >= 2.

## Summary

- **US large caps (S&P 500 members):** NO EDGE: long/short -3.6% a year (t -1.24) at low costs, -23.8% (t -8.29) at retail costs; long-only -11.2% a year vs the equal-weight universe at retail costs (t -8.59).
- **US small and mid caps ($300m-$10bn):** NO EDGE: long/short -6.9% a year (t -1.38) at low costs, -26.8% (t -5.37) at retail costs; long-only -13.9% a year vs the equal-weight universe at retail costs (t -7.81).
- **UK FTSE 350 (today's members, price factors only):** NO EDGE: long/short -7.3% a year (t -2.14) at low costs, -23.1% (t -6.77) at retail costs; long-only -10.7% a year vs the equal-weight universe at retail costs (t -6.50).

## US large caps (S&P 500 members)

**Verdict (equal-weight composite, top/bottom 100, monthly):** NO EDGE: long/short -3.6% a year (t -1.24) at low costs, -23.8% (t -8.29) at retail costs; long-only -11.2% a year vs the equal-weight universe at retail costs (t -8.59).

2010-07 to 2026-11 (197 months); median 367 ranked stocks a month. Cost scenarios (round trip, annual short carry): low 0.2% + 0.5%; retail_2 2.0% + 2.5%; retail_3 3.0% + 2.5%.

### Primary variant

| period | series | ann. mean | CAGR | Sharpe | max drawdown | t-stat |
|---|---|---|---|---|---|---|
| all | L/S gross | -1.0% | -1.7% | -0.09 | -44% | -0.36 |
| all | L/S net low | -3.6% | -4.2% | -0.31 | -58% | -1.24 |
| all | L/S net retail_2 | -23.8% | -22.0% | -2.04 | -98% | -8.29 |
| all | L/S net retail_3 | -34.0% | -29.7% | -2.91 | -100% | -11.79 |
| all | long leg gross | +13.8% | +13.5% | 0.97 | -24% | 3.94 |
| all | short leg gross | +14.8% | +13.8% | 0.77 | -30% | 3.14 |
| all | EW universe | +14.5% | +14.1% | 0.93 | -27% | 3.78 |
| all | long-only excess, retail 2% | -11.2% | -10.8% | -2.12 | -85% | -8.59 |
| before 2018-07 | L/S gross | -0.4% | -0.7% | -0.04 | -21% | -0.12 |
| before 2018-07 | L/S net low | -2.8% | -3.1% | -0.32 | -26% | -0.92 |
| before 2018-07 | L/S net retail_2 | -21.9% | -20.2% | -2.55 | -84% | -7.24 |
| before 2018-07 | L/S net retail_3 | -31.5% | -27.6% | -3.64 | -92% | -10.34 |
| before 2018-07 | long leg gross | +16.4% | +16.9% | 1.44 | -16% | 4.09 |
| before 2018-07 | short leg gross | +16.7% | +16.8% | 1.09 | -24% | 3.11 |
| before 2018-07 | EW universe | +16.2% | +16.6% | 1.31 | -19% | 3.72 |
| before 2018-07 | long-only excess, retail 2% | -9.7% | -9.4% | -2.38 | -55% | -6.78 |
| from 2018-07 | L/S gross | -1.7% | -2.6% | -0.12 | -44% | -0.35 |
| from 2018-07 | L/S net low | -4.3% | -5.2% | -0.31 | -53% | -0.89 |
| from 2018-07 | L/S net retail_2 | -25.7% | -23.7% | -1.83 | -90% | -5.29 |
| from 2018-07 | L/S net retail_3 | -36.4% | -31.6% | -2.60 | -96% | -7.51 |
| from 2018-07 | long leg gross | +11.2% | +10.3% | 0.68 | -24% | 1.98 |
| from 2018-07 | short leg gross | +12.9% | +11.0% | 0.58 | -30% | 1.67 |
| from 2018-07 | EW universe | +12.8% | +11.8% | 0.71 | -27% | 2.04 |
| from 2018-07 | long-only excess, retail 2% | -12.7% | -12.2% | -2.03 | -67% | -5.87 |

### Every variant

| composite | N | hold | L/S gross | L/S net low | L/S net retail 2% | t (retail) | long-only excess, retail 2% | t | monthly turnover (L+S) | L/S net retail since 2018-07 |
|---|---|---|---|---|---|---|---|---|---|---|
| ew | 50 | 1 | -1.4% | -4.4% | -29.4% | -8.02 | -14.7% | -9.42 | 212% | -31.4% |
| ew | 50 | 3 | -1.3% | -2.7% | -13.1% | -3.87 | -5.3% | -3.73 | 78% | -13.3% |
| ew | 100 | 1 | -1.0% | -3.6% | -23.8% | -8.29 | -11.2% | -8.59 | 169% | -25.7% |
| ew | 100 | 3 | -1.0% | -2.3% | -11.0% | -4.20 | -4.1% | -3.46 | 62% | -11.8% |
| icw | 50 | 1 | -5.8% | -8.7% | -32.8% | -10.28 | -14.8% | -9.01 | 204% | -28.6% |
| icw | 50 | 3 | -4.4% | -5.9% | -16.7% | -5.57 | -5.8% | -3.87 | 81% | -9.4% |
| icw | 100 | 1 | -5.2% | -7.6% | -27.0% | -10.99 | -12.3% | -9.96 | 161% | -24.5% |
| icw | 100 | 3 | -3.6% | -4.9% | -14.0% | -6.11 | -5.1% | -4.59 | 65% | -9.3% |

### Single factors (rank IC with next month's return)

| factor | mean monthly rank IC | t | mean IC since 2018-07 | t |
|---|---|---|---|---|
| mom | -0.000 | -0.02 | -0.002 | -0.09 |
| rev | +0.007 | 0.55 | +0.003 | 0.19 |
| lowvol | -0.001 | -0.05 | +0.003 | 0.10 |
| value | -0.000 | -0.01 | +0.004 | 0.20 |
| quality | +0.007 | 0.73 | +0.007 | 0.48 |

### Data notes

- 6031 US tickers requested, 6031 priced by Yahoo, 5874 companies with SEC XBRL facts.
- 973 bad stock-month returns dropped across the US panel.
- Stocks passing the filters per month: median 371, min 252.
- S&P 500 membership is point in time, but members without a current SEC CIK or Yahoo history are missing.

## US small and mid caps ($300m-$10bn)

**Verdict (equal-weight composite, top/bottom 100, monthly):** NO EDGE: long/short -6.9% a year (t -1.38) at low costs, -26.8% (t -5.37) at retail costs; long-only -13.9% a year vs the equal-weight universe at retail costs (t -7.81).

2010-09 to 2026-11 (195 months); median 1051 ranked stocks a month. Cost scenarios (round trip, annual short carry): low 0.6% + 1.5%; retail_2 2.0% + 2.5%; retail_3 3.0% + 2.5%.

### Primary variant

| period | series | ann. mean | CAGR | Sharpe | max drawdown | t-stat |
|---|---|---|---|---|---|---|
| all | L/S gross | +2.7% | +0.7% | 0.13 | -59% | 0.54 |
| all | L/S net low | -6.9% | -8.6% | -0.34 | -80% | -1.38 |
| all | L/S net retail_2 | -26.8% | -25.3% | -1.33 | -99% | -5.37 |
| all | L/S net retail_3 | -40.3% | -35.0% | -2.00 | -100% | -8.07 |
| all | long leg gross | +14.0% | +13.2% | 0.82 | -36% | 3.29 |
| all | short leg gross | +11.3% | +7.7% | 0.41 | -67% | 1.64 |
| all | EW universe | +13.7% | +12.5% | 0.71 | -33% | 2.87 |
| all | long-only excess, retail 2% | -13.9% | -13.2% | -1.94 | -90% | -7.81 |
| before 2018-07 | L/S gross | +1.3% | +0.4% | 0.09 | -20% | 0.27 |
| before 2018-07 | L/S net low | -7.9% | -8.4% | -0.59 | -50% | -1.65 |
| before 2018-07 | L/S net retail_2 | -26.7% | -24.4% | -1.98 | -89% | -5.58 |
| before 2018-07 | L/S net retail_3 | -39.5% | -33.7% | -2.92 | -96% | -8.22 |
| before 2018-07 | long leg gross | +15.4% | +15.6% | 1.16 | -20% | 3.27 |
| before 2018-07 | short leg gross | +14.1% | +12.7% | 0.68 | -33% | 1.91 |
| before 2018-07 | EW universe | +17.4% | +17.6% | 1.17 | -23% | 3.31 |
| before 2018-07 | long-only excess, retail 2% | -15.8% | -14.8% | -3.16 | -71% | -8.89 |
| from 2018-07 | L/S gross | +4.1% | +1.0% | 0.16 | -59% | 0.47 |
| from 2018-07 | L/S net low | -5.9% | -8.7% | -0.24 | -71% | -0.69 |
| from 2018-07 | L/S net retail_2 | -26.8% | -26.2% | -1.08 | -93% | -3.11 |
| from 2018-07 | L/S net retail_3 | -41.0% | -36.3% | -1.65 | -98% | -4.76 |
| from 2018-07 | long leg gross | +12.6% | +11.0% | 0.63 | -36% | 1.81 |
| from 2018-07 | short leg gross | +8.5% | +3.2% | 0.26 | -67% | 0.75 |
| from 2018-07 | EW universe | +10.2% | +7.8% | 0.45 | -33% | 1.29 |
| from 2018-07 | long-only excess, retail 2% | -12.0% | -11.7% | -1.38 | -65% | -3.98 |

### Every variant

| composite | N | hold | L/S gross | L/S net low | L/S net retail 2% | t (retail) | long-only excess, retail 2% | t | monthly turnover (L+S) | L/S net retail since 2018-07 |
|---|---|---|---|---|---|---|---|---|---|---|
| ew | 50 | 1 | +4.9% | -5.9% | -28.6% | -5.18 | -16.2% | -8.02 | 258% | -24.5% |
| ew | 50 | 3 | +4.0% | -0.9% | -9.8% | -1.88 | -7.1% | -3.88 | 94% | -5.8% |
| ew | 100 | 1 | +2.7% | -6.9% | -26.8% | -5.37 | -13.9% | -7.81 | 225% | -26.8% |
| ew | 100 | 3 | +2.2% | -2.3% | -10.2% | -2.23 | -5.7% | -3.55 | 83% | -8.6% |
| ew | 200 | 1 | +3.9% | -4.2% | -20.6% | -4.99 | -11.0% | -7.03 | 183% | -20.5% |
| ew | 200 | 3 | +2.3% | -1.7% | -8.4% | -2.16 | -4.2% | -2.91 | 68% | -7.3% |
| icw | 50 | 1 | +2.2% | -8.2% | -29.8% | -5.18 | -16.7% | -7.39 | 245% | -19.8% |
| icw | 50 | 3 | +1.1% | -3.7% | -12.5% | -2.43 | -7.4% | -3.85 | 93% | -8.3% |
| icw | 100 | 1 | +2.2% | -7.1% | -26.4% | -5.41 | -13.6% | -7.32 | 217% | -16.9% |
| icw | 100 | 3 | +1.1% | -3.4% | -11.3% | -2.47 | -5.4% | -3.28 | 83% | -6.2% |
| icw | 200 | 1 | +2.0% | -5.9% | -21.9% | -5.47 | -10.6% | -7.24 | 178% | -15.5% |
| icw | 200 | 3 | +0.5% | -3.5% | -10.3% | -2.71 | -4.4% | -3.27 | 69% | -6.5% |

### Single factors (rank IC with next month's return)

| factor | mean monthly rank IC | t | mean IC since 2018-07 | t |
|---|---|---|---|---|
| mom | +0.011 | 1.18 | +0.011 | 0.82 |
| rev | +0.011 | 1.37 | +0.002 | 0.22 |
| lowvol | +0.020 | 1.54 | +0.035 | 1.96 |
| value | +0.015 | 1.57 | +0.033 | 2.17 |
| quality | +0.025 | 3.18 | +0.041 | 3.72 |

### Data notes

- 6031 US tickers requested, 6031 priced by Yahoo, 5874 companies with SEC XBRL facts.
- 973 bad stock-month returns dropped across the US panel.
- Stocks passing the filters per month: median 1092, min 33.
- The candidate list is today's NYSE/Nasdaq companies (one ticker per CIK), so small caps that delisted between 2010 and 2026 are missing. This is the biggest weakness of the small-cap test.

## UK FTSE 350 (today's members, price factors only)

**Verdict (equal-weight composite, top/bottom 50, monthly):** NO EDGE: long/short -7.3% a year (t -2.14) at low costs, -23.1% (t -6.77) at retail costs; long-only -10.7% a year vs the equal-weight universe at retail costs (t -6.50).

2005-02 to 2026-09 (218 months); median 182 ranked stocks a month. Cost scenarios (round trip, annual short carry): low 0.8% + 1.0%; retail_2 2.0% + 2.5%; retail_3 3.0% + 2.5%.

### Primary variant

| period | series | ann. mean | CAGR | Sharpe | max drawdown | t-stat |
|---|---|---|---|---|---|---|
| all | L/S gross | +3.2% | +2.0% | 0.22 | -49% | 0.92 |
| all | L/S net low | -7.3% | -8.2% | -0.50 | -81% | -2.14 |
| all | L/S net retail_2 | -23.1% | -21.7% | -1.59 | -99% | -6.77 |
| all | L/S net retail_3 | -34.9% | -30.7% | -2.41 | -100% | -10.28 |
| all | long leg gross | +10.2% | +9.7% | 0.73 | -38% | 3.13 |
| all | short leg gross | +7.1% | +4.9% | 0.33 | -53% | 1.40 |
| all | EW universe | +8.8% | +7.8% | 0.55 | -47% | 2.33 |
| all | long-only excess, retail 2% | -10.7% | -10.4% | -1.52 | -86% | -6.50 |
| before 2018-07 | L/S gross | +3.0% | +1.7% | 0.20 | -49% | 0.66 |
| before 2018-07 | L/S net low | -6.7% | -7.8% | -0.44 | -66% | -1.47 |
| before 2018-07 | L/S net retail_2 | -21.4% | -20.5% | -1.40 | -92% | -4.72 |
| before 2018-07 | L/S net retail_3 | -32.3% | -28.9% | -2.13 | -98% | -7.17 |
| before 2018-07 | long leg gross | +14.5% | +14.4% | 1.05 | -38% | 3.53 |
| before 2018-07 | short leg gross | +11.5% | +9.5% | 0.51 | -53% | 1.72 |
| before 2018-07 | EW universe | +12.0% | +11.1% | 0.72 | -47% | 2.42 |
| before 2018-07 | long-only excess, retail 2% | -8.7% | -8.6% | -1.19 | -63% | -4.02 |
| from 2018-07 | L/S gross | +3.4% | +2.6% | 0.26 | -17% | 0.68 |
| from 2018-07 | L/S net low | -8.3% | -8.8% | -0.63 | -48% | -1.64 |
| from 2018-07 | L/S net retail_2 | -25.9% | -23.7% | -1.95 | -84% | -5.11 |
| from 2018-07 | L/S net retail_3 | -39.3% | -33.6% | -2.96 | -94% | -7.75 |
| from 2018-07 | long leg gross | +3.2% | +2.2% | 0.23 | -26% | 0.59 |
| from 2018-07 | short leg gross | -0.3% | -2.2% | -0.01 | -43% | -0.04 |
| from 2018-07 | EW universe | +3.6% | +2.5% | 0.24 | -26% | 0.62 |
| from 2018-07 | long-only excess, retail 2% | -14.2% | -13.5% | -2.14 | -63% | -5.60 |

### Every variant

| composite | N | hold | L/S gross | L/S net low | L/S net retail 2% | t (retail) | long-only excess, retail 2% | t | monthly turnover (L+S) | L/S net retail since 2018-07 |
|---|---|---|---|---|---|---|---|---|---|---|
| ew | 25 | 1 | +5.3% | -8.0% | -28.1% | -6.81 | -14.8% | -7.27 | 258% | -30.6% |
| ew | 25 | 3 | +0.1% | -6.3% | -15.8% | -3.90 | -7.0% | -3.75 | 111% | -17.2% |
| ew | 50 | 1 | +3.2% | -7.3% | -23.1% | -6.77 | -10.7% | -6.50 | 198% | -25.9% |
| ew | 50 | 3 | -0.5% | -5.7% | -13.4% | -4.11 | -5.4% | -3.47 | 86% | -14.8% |
| icw | 25 | 1 | +5.6% | -8.1% | -28.6% | -5.46 | -14.1% | -6.12 | 264% | -30.8% |
| icw | 25 | 3 | +0.3% | -6.3% | -16.2% | -3.21 | -7.1% | -3.47 | 117% | -16.0% |
| icw | 50 | 1 | +3.2% | -7.8% | -24.1% | -6.14 | -11.2% | -5.91 | 207% | -30.0% |
| icw | 50 | 3 | +0.6% | -4.8% | -13.1% | -3.52 | -5.3% | -3.13 | 93% | -14.9% |

### Single factors (rank IC with next month's return)

| factor | mean monthly rank IC | t | mean IC since 2018-07 | t |
|---|---|---|---|---|
| mom | +0.031 | 2.43 | +0.020 | 1.00 |
| rev | +0.027 | 2.61 | +0.023 | 1.52 |
| lowvol | -0.014 | -1.10 | -0.004 | -0.22 |

### Data notes

- 280 of today's FTSE 350 after dropping investment trusts; 280 priced by Yahoo.
- Membership is today's, so every stock in the test survived to November 2026 and was big enough to be in the index now. This flatters the long leg and momentum in particular, and treat UK numbers as an upper bound.
- Liquidity filter: median monthly turnover over 3 months >= £10m.
- 257 bad stock-month returns dropped.

## Biases common to all universes

- Survivorship: prices come from Yahoo, which has no history for most delisted companies, and the US company list is today's SEC ticker file. Stocks that went bust or were taken over are missing. Bankruptcies would mostly have sat in the short leg (weak momentum, high volatility, low quality), so the short leg misses some of its best trades; takeovers of cheap small companies would have helped the long leg. The UK list is today's FTSE 350, which is worse: every stock in it survived.
- Held names with no next-month price are dropped and the book reweighted, so delisting returns are missed.
- Stock-month returns above +200% are dropped as bad data (recycled tickers).
- Equal weighting in small caps tilts towards the least liquid names; the dollar-volume filter limits this but does not remove it.

Monthly series of the primary variants: `reports/multifactor_monthly.csv`.
