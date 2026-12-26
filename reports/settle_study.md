# Does a 50/50 payout on cancelled tennis matches make longshots worth buying?

*Free public data only: Polymarket and Kalshi. Code in `edge/settle/`. Numbers in `reports/settle_results.csv` and `reports/settle_hedge.csv`.*

**Answer: no.** The 50/50 rule was real in places, but cheap players almost never have their match cancelled, and they were overpriced anyway. The UK version is a small mismatch between bet365 and the betting exchanges on injury retirements. It is only worth having when bet365's price is already within about 1% of the exchange.

## What the rules say (checked 26 December 2026)

| Venue | Match never starts | Player retires hurt mid-match |
|---|---|---|
| Kalshi, main tour and Challenger | Last fair price, set by Kalshi | Official winner is paid |
| Kalshi, ITF (minor league) | 50c each side | Official winner is paid |
| Polymarket, until mid-December 2026 | 50/50 | Player who advances is paid |
| Polymarket, matches listed since | Last fair market price | Official winner is paid |
| Betfair Exchange, Smarkets | Stakes back (see limits) | Void unless one set is complete, then the player going through is paid |
| bet365 (Retirement Guarantee) | Stakes back (see limits) | Your player retires: stake back. Opponent retires: paid as a winner |

A 2c player whose match is cancelled at 50c does return 25 times the stake. A "last fair price" or a refund returns roughly what you paid, so there is nothing to win.

## Test 1: buying longshots under the 50/50 rule

**Polymarket.** Of 56,492 tennis matches under the 50/50 rule since October 2025, 1,411 (2.5%) paid 50/50. About 18,900 from late September to December have usable prices two hours before the start. Buying every player in a price band and holding:

| Price two hours before | Bets | Paid 50/50 | Won | Profit per £1 | t |
|---|---|---|---|---|---|
| 5c or less | 593 | 0.7% | 1.7% | -38% | -2.0 |
| 5c to 10c | 1,895 | 1.5% | 5.9% | -12% | -1.6 |
| 10c to 20c | 3,124 | 1.2% | 14.6% | -1% | -0.2 |
| 20c to 35c | 5,585 | 1.5% | 27.2% | 0% | -0.2 |
| 35c to 50c | 7,726 | 4.1% | 42.0% | 0% | 0.0 |

Players at 5c or less cost 3.5c on average and paid back 1.9c. The 50/50 rule supplied only 0.3c of that. Cancellations cluster in evenly priced matches, where 50c is no gift. Prices twelve hours and half an hour before give the same answer.

**Kalshi ITF, at the price actually on offer.** Of 47,975 settled matches since April 2026, 776 (1.6%) paid 50c. I priced every cancelled match and a random 720 of the rest from Kalshi's hourly quotes about three hours before play, with fees:

- Players offered at 10c or less paid 50c only 0.6% of the time and won 1.7% of the time.
- They cost 7.5c with fees and paid back 2.0c. That average rests on only 85 sampled bets, so the size of the loss is rough, but the 0.6% uses every cancelled match.
- The gap between buying and selling prices was typically 5c, more than the whole price of a 2c player.

To break even on a 2c player from cancellations alone, one match in 25 (4%) would have to be cancelled. The real rate for players that cheap is well under 1%.

## Test 2: the UK version

Back a player at bet365 before the match and lay the same player on an exchange. Normal results cancel out. Retirements do not, and always in your favour:

- Your player retires after a full set: bet365 refunds you and the lay wins.
- The opponent retires before a set is complete: bet365 pays you and the lay is void.

In 13,433 finished tour and Challenger matches, 3.3% ended in a retirement: 2.6% after a full set and 0.7% before one. Worked through at 2% exchange commission:

| Your player's chance | Profit per £1 if bet365's odds equal the lay odds | Break-even: bet365's odds as a share of the lay odds | Profit per £1 if bet365 is 3% shorter |
|---|---|---|---|
| Under 20% | +0.1% | 99.9% | -2.8% |
| 20% to 50% | +1.1% | 98.9% | -1.8% |
| 50% to 80% | +1.2% | 98.8% | -1.7% |
| Over 80% | +1.1% | 98.9% | -1.9% |

Without the retirement mismatch, bet365 would need to be 0.3% to 1.8% *better* than the lay price, so the rule is worth a real 1% to 2%. At 5% commission the advantage is nearly gone. bet365's margin on women's matches averaged about 6.5% in a published study, which puts it roughly 3% short on each player, so a typical match loses about 2%.

That makes it a filter, not a strategy: when a bet365 price is already within 1% of the exchange, tennis is a better place to use it than a sport without this rule.

## Limits

- Test 2 uses measured retirement rates and Polymarket prices as the fair price. It has not been run on real bet365 and Betfair prices. The usual free source, tennis-data.co.uk, refuses connections from this machine.
- Retirement rates include Challenger matches, which the bet365 guarantee does not cover.
- The bet365 margin is from a paper on 2019-20 WTA matches (arXiv 2306.01740), not today's prices.
- Polymarket prices are half-hour trade prices, not offers, so a real buyer would do slightly worse.
- Polymarket start times are the actual start for many matches, so some "two hours before" prices fall after a late withdrawal was known. That changes little: the answer is the same twelve hours before.
- Walkover refunds at bet365, Betfair and Smarkets come from general guides, not from each firm's own wording.
- bet365 can limit accounts that regularly take top prices. easyBet Predictions, a UK-licensed yes/no product, does not show its cancellation rule on the pages I could read.
