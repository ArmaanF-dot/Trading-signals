# Slow long-only quality + value tilt

Question: can one simple thesis (profitable and cheap companies), spread over 100-200 stocks and traded rarely, beat the average stock after realistic retail costs? The monthly multi-factor long/short lost money mostly through trading costs (170-260% turnover a month), so this version holds for 6-12 months and uses a rank buffer to avoid pointless swaps.

Rule: long-only, equal weight the top N by the average of the value (book/market, earnings/price) and quality (gross profit/assets, ROA) ranks, rebuilt every 6 or 12 months; between rebuilds a holding is kept while it stays inside the top buffer x N. Benchmark: equal weight over every ranked stock, rebalanced monthly and cost-free. Costs per scenario: 0.5%, 1.0%, 2.0% round trip on turnover measured against drifted weights. Verdict rule: positive excess at 1% round trip with t >= 2.

## Summary

- **US large caps (S&P 500 members):** NO EDGE: +0.1% a year vs the equal-weight universe at 1% round trip (t 0.11); +0.4% before costs
- **US small and mid caps ($300m-$10bn):** NO EDGE: -2.0% a year vs the equal-weight universe at 1% round trip (t -1.33); -1.5% before costs

## US large caps (S&P 500 members)

**Verdict (top 100, every 12m, buffer 2x):** NO EDGE: +0.1% a year vs the equal-weight universe at 1% round trip (t 0.11); +0.4% before costs.

2010-07 to 2026-11 (197 months); median 344 ranked stocks a month.

| variant | gross CAGR | excess before costs | excess net 0.5% | excess net 1.0% | excess net 2.0% | t (net 1%) | turnover per year | excess net 1% since 2018-07 |
|---|---|---|---|---|---|---|---|---|
| top 100, every 1m, no buffer | +14.0% | -0.0% | -0.7% | -1.3% | -2.7% | -1.39 | 262% | -1.3% |
| top 100, every 6m, no buffer | +14.2% | +0.1% | -0.2% | -0.5% | -1.2% | -0.56 | 130% | -0.7% |
| top 100, every 6m, buffer 2x | +14.0% | -0.1% | -0.3% | -0.5% | -0.8% | -0.53 | 70% | -0.7% |
| top 100, every 12m, buffer 2x | +14.7% | +0.4% | +0.3% | +0.1% | -0.2% | 0.11 | 58% | -0.3% |
| top 200, every 6m, buffer 2x | +13.0% | +0.3% | +0.2% | +0.0% | -0.2% | 0.04 | 57% | +0.0% |
| top 200, every 12m, buffer 2x | +13.6% | +0.9% | +0.8% | +0.6% | +0.4% | 0.51 | 49% | +0.6% |
| top 50, every 12m, buffer 2x | +15.2% | +1.1% | +0.9% | +0.7% | +0.3% | 0.50 | 79% | +0.2% |

Primary variant, outright returns:

| period | series | CAGR | Sharpe | max drawdown |
|---|---|---|---|---|
| all | gross | +14.7% | 0.96 | -31% |
| all | net 1% | +14.4% | 0.94 | -31% |
| all | EW universe | +14.3% | 0.93 | -27% |
| before 2018-07 | gross | +17.8% | 1.51 | -14% |
| before 2018-07 | net 1% | +17.4% | 1.49 | -14% |
| before 2018-07 | EW universe | +16.7% | 1.31 | -19% |
| from 2018-07 | gross | +11.8% | 0.68 | -31% |
| from 2018-07 | net 1% | +11.5% | 0.67 | -31% |
| from 2018-07 | EW universe | +11.9% | 0.71 | -27% |

Notes:

- 6031 US tickers priced; 974 bad stock-month returns dropped.
- Stocks with both value and quality scores per month: median 344.

## US small and mid caps ($300m-$10bn)

**Verdict (top 100, every 12m, buffer 2x):** NO EDGE: -2.0% a year vs the equal-weight universe at 1% round trip (t -1.33); -1.5% before costs.

2011-03 to 2026-11 (189 months); median 1013 ranked stocks a month.

| variant | gross CAGR | excess before costs | excess net 0.5% | excess net 1.0% | excess net 2.0% | t (net 1%) | turnover per year | excess net 1% since 2018-07 |
|---|---|---|---|---|---|---|---|---|
| top 100, every 1m, no buffer | +12.0% | +1.3% | +0.3% | -0.6% | -2.6% | -0.38 | 387% | +0.1% |
| top 100, every 6m, no buffer | +10.4% | -0.3% | -0.7% | -1.2% | -2.1% | -0.79 | 182% | -0.7% |
| top 100, every 6m, buffer 2x | +9.7% | -1.0% | -1.3% | -1.6% | -2.2% | -1.14 | 126% | -0.7% |
| top 100, every 12m, buffer 2x | +9.3% | -1.5% | -1.7% | -2.0% | -2.4% | -1.33 | 91% | -0.6% |
| top 200, every 6m, buffer 2x | +10.9% | -0.3% | -0.6% | -0.8% | -1.3% | -0.61 | 99% | -0.4% |
| top 200, every 12m, buffer 2x | +10.7% | -0.6% | -0.8% | -0.9% | -1.3% | -0.71 | 73% | -0.2% |
| top 50, every 12m, buffer 2x | +8.9% | -1.8% | -2.1% | -2.4% | -2.9% | -1.28 | 110% | -0.1% |

Primary variant, outright returns:

| period | series | CAGR | Sharpe | max drawdown |
|---|---|---|---|---|
| all | gross | +9.3% | 0.57 | -39% |
| all | net 1% | +8.8% | 0.54 | -39% |
| all | EW universe | +10.9% | 0.64 | -33% |
| before 2018-07 | gross | +11.2% | 0.82 | -21% |
| before 2018-07 | net 1% | +10.7% | 0.79 | -21% |
| before 2018-07 | EW universe | +14.5% | 1.01 | -23% |
| from 2018-07 | gross | +7.7% | 0.45 | -39% |
| from 2018-07 | net 1% | +7.2% | 0.43 | -39% |
| from 2018-07 | EW universe | +7.8% | 0.44 | -33% |

Notes:

- 6031 US tickers priced; 974 bad stock-month returns dropped.
- Stocks with both value and quality scores per month: median 1006.

## Biases

- Survivorship: the stock lists are today's tickers, and Yahoo has no history for most delisted companies. Cheap, low-quality small caps are the ones that go bust or are delisted, so removing them flatters a value tilt. Treat the small-cap numbers as an upper bound.
- A holding with no next-month price is treated as flat, so delisting losses are missed.
- Variants are shown side by side without picking a winner in sample; the verdict uses the pre-declared primary variant (top 100, 12 months, 2x buffer).

Monthly series of the primary variants: `reports/slowtilt_monthly.csv`.
