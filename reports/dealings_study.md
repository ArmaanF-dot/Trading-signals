# UK director buys: do shares beat the market after directors buy their own stock?

*Free data only: director dealing notices from Investegate's public archive, prices from Yahoo. Code in `edge/rns/dealings.py` and `edge/rns/dealings_study.py`.*

**Answer: a real but small bump that costs eat.** After a director buys, the shares beat similar companies by about 0.4% in a week and about 1% in three months. Trading costs are 1.3% to 5.5%, so nothing is left. The bump was smaller in 2022-26 than in 2016-21.

## The idea

Directors know their company best, so a director spending their own money on shares should be a good sign. This was the second-ranked idea in the project plan, and it could not be tested before for lack of free history.

## Data

- Every director/PDMR notice from July 2016 (when the standard EU notification form started) to November 2026: 89,795 notices, 173,771 transactions read from the form. In a hand-checked sample of 105 notices, about four in five used the form; free-text notices are missed.
- Each transaction is labelled from its "nature of the transaction" line. Awards, option exercises, share plans, dividend reinvestment, placings and tax sales are not buys. That leaves 33,727 open-market buys, which make 23,913 company-days of buying.
- 18,713 of those (1,155 companies) have Yahoo prices in pounds. Median value of a day's buying is about £25,000.

## Test

- Buy at the close on the day of the notice, or the next day if it came out after 16:00. A company counts once per 30 days.
- Compare with "placebo" notices: director notices that are not purchases, in the same quarter and the same liquidity band. They share the same kind of company and the same survivor problem. Also compared with the FTSE 250 tracker VMID.
- Liquidity bands by median daily turnover: micro (under £50,000), small (under £1m), liquid. Round-trip costs: 5%, 2.5% and 0.8% spread, plus 0.5% stamp duty.
- t-statistics use quarterly averages, 41 quarters.

| Signal | Events | 5 days | 20 days | 60 days (t) | 250 days (t) | 60 days after costs | 250 days after costs | 250 days after costs, against tracker |
|---|---|---|---|---|---|---|---|---|
| Any buy over £2k | 10,486 | +0.4% | +0.7% | +1.4% (2.8) | +1.7% (2.3) | -1.6% | -1.3% | +0.3% |
| Buy over £25k | 6,465 | +0.4% | +0.7% | +1.1% (2.3) | +0.9% (1.2) | -1.7% | -1.9% | -0.7% |
| Buy over £100k | 2,835 | +0.5% | +1.1% | +0.9% (0.9) | -0.5% (-0.9) | -1.8% | -3.3% | -2.3% |
| Chief executive or finance chief, over £10k | 2,399 | +0.8% | +1.3% | +2.0% (2.9) | +1.1% (0.6) | -1.1% | -2.0% | -0.4% |
| Two or more buyers or repeat buying | 4,478 | +0.6% | +0.9% | +1.8% (2.7) | +2.8% (2.7) | -1.1% | -0.2% | +0.8% |
| Buy over £25k after a 15% fall in a month | 890 | +1.1% | +2.9% | +6.3% (1.9) | +3.3% (-0.6) | +3.4% | +0.4% | -2.8% |
| Buy over £25k, micro band | 1,448 | +0.6% | +0.8% | +1.2% (0.9) | +1.6% (0.6) | -4.3% | -3.9% | +0.3% |
| Buy over £25k, small band | 2,227 | +0.4% | +0.6% | +1.1% (1.8) | +0.8% (0.3) | -1.9% | -2.2% | +0.2% |
| Buy over £25k, liquid band | 2,826 | +0.3% | +0.6% | +1.1% (1.8) | +0.6% (0.6) | -0.2% | -0.7% | -1.9% |

All columns except the last are against placebo notices. Returns are price returns, with dividends left out for both sides.

## Has it faded?

| Signal | 60 days, 2016-21 | 60 days, 2022-26 | 250 days after costs, 2016-21 | 250 days after costs, 2022-26 |
|---|---|---|---|---|
| Any buy over £2k | +1.8% | +1.0% | -0.1% | -2.6% |
| Buy over £25k | +1.6% | +0.7% | -1.2% | -2.7% |
| Buy over £100k | +1.3% | +0.5% | -3.8% | -2.7% |
| Chief executive or finance chief, over £10k | +2.8% | +1.4% | -0.2% | -3.8% |
| Two or more buyers or repeat buying | +2.7% | +1.1% | +1.7% | -2.1% |

Against the tracker, buys over £25,000 beat it over 60 days in 59% of quarters. In 2022-26 nothing beats placebo by more than about 1% before costs.

## Companies that vanished

Yahoo drops delisted shares, so 20% of buy events have no prices. One public company page per missing company shows what became of them:

| Share of all events | Director buys | Placebo notices |
|---|---|---|
| Taken over | 8.4% | 8.9% |
| Left the market, no offer seen | 4.6% | 2.3% |
| Went into administration or liquidation | 1.9% | 0.8% |
| Still reporting (renamed, relisted or priced abroad) | 3.8% | 2.0% |
| Unclear | 1.2% | 1.0% |

Director buys are more than twice as likely as placebo notices to be in a company that later failed or quietly delisted, and no more likely to be in one taken over. So the missing events would pull the buy results down, not up. A rough allowance (failures lose everything, quiet delistings lose half) takes about 2 points off the long-run numbers, which removes the 250-day gap entirely.

## What it means

- The first-week bump is statistically solid (t about 4 on 10,000 events) but is 0.4%, a fraction of the spread.
- Bigger buys, chief executive buys and several directors buying together do slightly better than the average buy, never by enough.
- The best-looking row, buys after a 15% fall, is thin: more than a quarter of its events sit in 2020, its t-statistic is under 2, and against the tracker it is +1.9% over 60 days before costs and -2.8% over a year after costs.
- In liquid shares, where costs are lowest, the gap after costs is about zero, not positive.
- Possible use: as a mild tie-breaker for a share already chosen for other reasons. Not a signal to trade alone.

## Limits

- Entry at the close misses any jump on the day of the notice; that jump cannot be caught by a daily process anyway.
- Share counts are read by pattern matching; a bare whole-number price can be counted as shares. Values use the notice's own price when it is close to the market price.
- Yahoo prices for small London shares have errors; one-day spikes are removed and returns capped at +400%.
- Not tested: combining with FCA short positions (named-fund data ended in July 2026), and intraday entry.
