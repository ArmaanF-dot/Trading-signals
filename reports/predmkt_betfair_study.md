# Does Polymarket lead Betfair on football?

*Free data only: Polymarket's public price API and football-data.co.uk result files with Betfair Exchange odds. Code in `edge/predmkt/`.*

**Answer: no usable lead that free data can show.** The two markets sit within about 0.8 percentage points of each other. At kick-off Betfair is at least as accurate, and backing Polymarket's view on Betfair loses. An apparent lead earlier in the week is mostly a thin early Betfair book correcting itself, and what is left is too small and too rare to cover commission.

## The idea

Polymarket and Kalshi are barred to UK retail, but their prices are public. If they move first, their prices could tell you what to back on Betfair before Betfair catches up.

## Data

- 1,649 matches in 17 European leagues, 26 September to 21 December 2026, paired between Polymarket match markets and Betfair odds by date and team names. 1,332 have every price needed.
- Polymarket keeps half-hour prices for only about 90 days, which sets the window. Older matches have 12-hour prices only.
- Betfair is seen at two points per match: a pre-match snapshot (Friday afternoon for weekend games, Tuesday afternoon for midweek games; the exact time is not published) and the close at kick-off. Free intraday Betfair history needs a Betfair account login.
- Kalshi was not tested: its football coverage is thin and the same two-point limit on Betfair applies.

## Results

| Question | Result |
|---|---|
| How far apart are they at the snapshot? | 0.8 points on average (Polymarket at 15:00 on snapshot day) |
| How far apart at kick-off? | 0.8 points |
| Does the snapshot gap predict Betfair's move to the close? | Yes on paper: Betfair closes 96% of the gap (range 89% to 103%) |
| Does Polymarket move towards Betfair instead? | No: 2% (range -5% to 8%) |
| Same test with the bookmaker average in place of Polymarket | Betfair "closes" 82% of that gap too |
| Same test, only where the Betfair snapshot was a tight book | 65% (range 27% to 104%), on gaps averaging 0.4 points |
| Matches with a tight Betfair book and a gap of 2 points or more | 9 sides in three months |
| Back the Polymarket-favoured side at snapshot odds, gap of 2 points or more, 2% commission | +6% per £1 on 114 bets, t 0.5: noise |
| Back the Polymarket-favoured side at closing odds, gap of 2 points or more, 2% commission | -15% per £1 on 136 bets, t -1.5 |
| Forecast error (Brier score, lower is better) | Betfair close 0.576, Polymarket close 0.577, Polymarket at snapshot 0.580, Betfair snapshot 0.584 |

## Why the "lead" is not what it looks like

- The Betfair snapshot is often a thin early market. Its three prices sum to 103.9% on average and up to 273%, against 100.8% at the close. A noisy quote corrects itself by kick-off, so any sensible reference, including a plain bookmaker average, appears to predict the correction.
- A third of matches had a thin snapshot (103% or more). They hold 94 of the 114 large gaps.
- The snapshot time is unknown. The gap is smallest when Polymarket is read at about 09:00 on snapshot day, which suggests the snapshot is taken in the morning, so a 15:00 Polymarket price may simply be later news.
- Polymarket read two days before the snapshot still "predicts" 67% of the move from Betfair snapshot to close. A lead cannot run backwards in time, so much of this is the snapshot's own noise.
- Where the Betfair book was tight, the gap averages 0.4 points. Betfair commission of 2% to 5% of winnings is worth 1 to 2.5 points at even odds.

## What it means

- At kick-off there is nothing to take: Betfair is the sharper price.
- Earlier in the week a small real lead cannot be ruled out, and cannot be shown with two Betfair prices per match.
- A proper test needs minute-by-minute Betfair history (free "Basic" files from Betfair's historical data service, behind an account login) set against Polymarket's half-hour prices, which must be saved within 90 days. Given gaps of under a point, it is unlikely to beat commission, so I have not set up a collector.

## Limits

- Three months, one sport. Politics and other events were not tested because there is no free Betfair history for them at all.
- Polymarket prices are last trades in half-hour buckets, not quotes; Betfair odds are back prices.
- Team names are matched by similarity; the lowest-scoring pairs were checked by eye and were right.
