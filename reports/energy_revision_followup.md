# Forecast-revision lead: follow-up

**Verdict: the lead weakens.** It does not travel to European gas (TTF), it is only t about 1.8 on actual front-month futures, and part of it is persistence in forecast revisions. The only version that clears 1% round-trip costs uses 3x ETFs that UK retail cannot buy. Keep the forward log running; do not trade it.

Follow-up to `energy_alt_study.md` (signal R: day-over-day revision of the 6-day-ahead GFS forecast degree days, winter HDD / summer CDD for the US, winter HDD only for Europe). Same timing rules: entry the close after the signal day. Numbers reproduce with `python run.py energy-followup` (reads `data/energy_cache`).

## 1. Slow reaction or predictable later revisions?

| Target | R autocorr (1d / 2d / 3d / 5d) | 5d slope t (headline) | Slope t on R_t after controlling for the average of R over t+1..t+4 | Slope t on the innovation (R_t minus AR1) |
|---|---|---|---|---|
| UNG | 0.23 / 0.11 / 0.14 / 0.14 | 3.2 | 1.9 (later-revision term t 4.2) | 3.2 |
| NG=F | 0.23 / 0.11 / 0.14 / 0.14 | 1.8 | 0.3 (later-revision term t 3.6) | 1.7 |

Daily return response to R_t by day offset (t statistics, UNG): t+0: 3.6, t+1: 0.8, t+2: 1.4, t+3: 0.5, t+4: 1.7, t+5: 2.2, t+6: 1.7, t+7: 0.3.

Reading: R has one-day autocorrelation 0.23. Controlling for the average of R over the next four days (a look-ahead diagnostic, not a rule) cuts the slope t on R_t from 3.2 to 1.9 on UNG and from 1.8 to 0.3 on the futures. So a good part of the 5-day return is the market reacting to later revisions that today's revision partly predicts, not a slow reaction to today's news. The innovation (the part of R_t not predicted by yesterday's R) keeps its t, so the effect is not just the autocorrelated piece.

## 2. Does it travel? European gas (TTF front month, EUR)

| Signal | Target | 5d IC | 5d t | 10d t | n (5d) |
|---|---|---|---|---|---|
| EU revision (8 cities, base 15.5C) | TTF=F | -0.032 | -0.5 | -0.2 | 1407 |
| EU revision (8 cities, base 15.5C) | NG=F | -0.007 | -1.2 | -1.5 | 1408 |
| US revision | TTF=F | -0.015 | -0.9 | 0.3 | 1407 |
| US revision | NG=F | 0.089 | 1.7 | 1.3 | 1408 |

Strategy on TTF=F with the EU signal (long/short, 10-day hold), net a year (Sharpe, strategy t):

- 0.1% round trip: -3.4% (-0.21, -0.5), 35% of days in market
- 0.5% round trip: -5.1% (-0.32, -0.7), 35% of days in market
- 1.0% round trip: -7.3% (-0.46, -1.1), 35% of days in market
- 2.5% round trip: -13.8% (-0.86, -2.0), 35% of days in market

## 3. Which instrument could carry it? (US revision signal, 10-day hold)

| Instrument | 0.1% | 0.5% | 1% | 2.5% (round trip) |
|---|---|---|---|---|
| NG=F continuous futures (long/short) | 12.5% (t 1.6) | 9.7% (t 1.3) | 6.1% (t 0.8) | -4.6% (t -0.6) |
| UNG (long/short) | 13.2% (t 2.1) | 10.4% (t 1.6) | 6.8% (t 1.1) | -4.0% (t -0.6) |
| BOIL long / KOLD short (3x ETFs) | 23.0% (t 1.9) | 20.1% (t 1.7) | 16.5% (t 1.4) | 5.7% (t 0.5) |

NG=F is Yahoo's continuous front-month series: roll jumps are in the data and 0.1% round trip is what a futures or tight spread-bet account might pay in the best case; most UK spread bets on US gas cost more. 3x ETFs add daily-reset decay and are not available to UK retail (no KID); UK 3x ETPs (3NGL.L, 3NGS.L) trade on the LSE but with wider spreads.
