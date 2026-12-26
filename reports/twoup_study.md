# Betting payout rules that differ between UK bookmakers and exchanges

*Free data: football-data.co.uk, with real bet365 and Betfair Exchange closing odds. Code in `edge/settle/twoup.py`, numbers in `reports/twoup_results.csv`.*

**Answer: one idea passes a first test.** bet365 pays a pre-match football win bet as soon as the team goes two goals up. Back at bet365, lay on an exchange, and if the team then fails to win, both bets win. This paid only when bet365's odds were at least 98% of the exchange lay odds.

## Football early payout: 15,666 matches, 18 European leagues, August 2024 to December 2026

- A team led by two and then failed to win on 1.8% of sides, about 1 bet in 54.
- Betting every match loses about 4% per £1. The price gap costs more than the windfall is worth.

| bet365 odds as a share of the lay odds | Bets | Usual cost per £1 | Profit per £1, 2% commission | Margin of error (1 s.e.) | Profit at the all-match hit rate |
|---|---|---|---|---|---|
| Any | 27,548 | -8.5% | -3.6% | 0.2% | -3.7% |
| 96% or more | 4,468 | -3.5% | +0.3% | 0.5% | +0.1% |
| 97% or more | 2,333 | -2.7% | +1.4% | 0.7% | +0.9% |
| 98% or more | 1,051 | -1.8% | +3.2% | 1.1% | +1.9% |
| 99% or more | 407 | -0.9% | +4.8% | 2.0% | +2.8% |

At 98% or more, all three seasons were positive (+3.1%, +4.0%, +2.0%). The last column swaps the group's own hit rate for the all-match one, so +1.9% is the safer figure. At 5% commission it falls to about +0.6%.

About 440 bets a year qualify. At £50 each that is roughly £400 a year before any account limits. Most bets lose about £1 and roughly one in 46 pays around £50 to £250, so a losing year is quite possible.

## Limits

- The files have no goal times. The chance of a two-goal lead is worked out from half-time and full-time scores. It gives 8.0% of two-goal leads not won, against 7.9% in an OLBG count of 2,280 matches.
- Lay odds are the recorded Betfair price plus one price step. The amount available at that price is unknown.
- The two prices may not be from the same moment, which would flatter the closest ones.
- Only odds of 5.0 or lower are counted. bet365 lists the competitions covered and I did not match that list to these 18 leagues.
- The 98% cut was chosen after seeing the results. It needs a forward test.
- Bookmakers can limit accounts that do this.

## Other rule quirks, not tested

| Idea | How it works | What is missing |
|---|---|---|
| Tennis retirements | See `settle_study.md`; worth 1% to 2% of stake | Real bet365 odds |
| Early payout in US sports | bet365 lists 20 points (NBA), 17 (NFL), 5 runs (MLB), 3 goals (NHL) | UK terms, and bet365 against exchange odds |
| Horse racing non-runners | Bookmakers use Rule 4 deductions; exchanges use a reduction factor | Matched bookmaker and exchange prices |
| Goalscorer bets | Bookmakers differ on refunds when a player does not start or comes on late | Each firm's rule and price history |
