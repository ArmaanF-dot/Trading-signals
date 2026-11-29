# Wikipedia attention before earnings (US, liquid stocks)

Liquid earnings events from the PEAD study: 45003. Companies with an English Wikipedia article via Wikidata CIK: 1105 of 2294 (31593 events). Events with a usable year-on-year signal: 27801; ranked into quintiles: 27693.

Signal yoy = log(views in the 28 days ending 3 days before the 8-K) minus log(same 28 days a year earlier). qoq = last 91 days versus the 91 before. Cells: mean excess return over SPY (winsorised 1-99%) and t-statistic of monthly averages. EAR is the close before the filing to the first close after, so capturing it means buying before the announcement; the 20d and 60d columns start at the PEAD study's entry two closes after the filing. Realistic cost is 0.4% round trip for these names; stress cost is the house 2.5%.

## year on year (pre-registered): In sample (2017 to 2021), 11629 ranked events

| quintile | n | EAR (through announcement) | 20d after entry | 60d after entry |
|---|---|---|---|---|
| Q1 | 2454 | -0.24% (t -0.1) | +0.29% (t -0.1) | +0.36% (t -0.2) |
| Q2 | 2246 | +0.29% (t 1.1) | +0.04% (t -0.1) | -0.32% (t -0.4) |
| Q3 | 2243 | +0.06% (t 2.0) | +0.07% (t -0.1) | -0.22% (t 0.4) |
| Q4 | 2299 | +0.15% (t 1.0) | -0.13% (t -1.1) | -0.02% (t 0.0) |
| Q5 | 2387 | +0.17% (t 0.0) | -0.00% (t -0.7) | -0.80% (t 0.1) |
| Q5 long, net of realistic cost | | -0.23% (t -0.9) | -0.40% (t -1.6) | -1.20% (t -0.3) |
| Q5 long, net of 2.5% | | -2.33% (t -5.9) | -2.50% (t -6.3) | -3.30% (t -2.2) |
| Q5 minus Q1, before costs (monthly) | | +0.01% (t 0.0) | -0.28% (t -0.6) | +0.03% (t 0.0) |

Signal rank corr with EAR +0.019, with |EAR| +0.041 (n 11737).

## year on year (pre-registered): Out of sample (2022 onward), 16064 ranked events

| quintile | n | EAR (through announcement) | 20d after entry | 60d after entry |
|---|---|---|---|---|
| Q1 | 3431 | -0.09% (t -0.7) | -0.43% (t -0.3) | -1.38% (t -2.3) |
| Q2 | 3317 | -0.05% (t -0.1) | -0.26% (t -0.3) | -1.52% (t -2.4) |
| Q3 | 3104 | +0.06% (t 0.2) | -0.22% (t -0.3) | -0.93% (t -2.1) |
| Q4 | 3075 | -0.04% (t -0.1) | -0.60% (t -1.4) | -1.82% (t -3.3) |
| Q5 | 3137 | +0.08% (t 0.3) | -0.58% (t -1.8) | -1.58% (t -3.0) |
| Q5 long, net of realistic cost | | -0.32% (t -1.0) | -0.98% (t -2.8) | -1.98% (t -3.6) |
| Q5 long, net of 2.5% | | -2.42% (t -7.8) | -3.08% (t -8.1) | -4.08% (t -6.4) |
| Q5 minus Q1, before costs (monthly) | | +0.24% (t 0.7) | -0.54% (t -1.2) | -0.94% (t -1.2) |

Signal rank corr with EAR -0.005, with |EAR| -0.036 (n 16064).

## quarter on quarter (secondary): In sample (2017 to 2021), 12263 ranked events

| quintile | n | EAR (through announcement) | 20d after entry | 60d after entry |
|---|---|---|---|---|
| Q1 | 2608 | -0.01% (t -1.2) | -0.47% (t -0.1) | -0.72% (t -0.3) |
| Q2 | 2191 | +0.02% (t 0.2) | +0.07% (t -0.8) | -0.04% (t 0.3) |
| Q3 | 2135 | -0.00% (t 0.7) | +0.13% (t 0.3) | +0.35% (t 0.7) |
| Q4 | 2502 | +0.06% (t 0.4) | +0.37% (t 0.0) | -0.26% (t -0.6) |
| Q5 | 2827 | +0.23% (t 1.0) | +0.14% (t -1.0) | -0.54% (t -0.9) |
| Q5 long, net of realistic cost | | -0.17% (t 0.3) | -0.26% (t -2.0) | -0.94% (t -1.4) |
| Q5 long, net of 2.5% | | -2.27% (t -3.6) | -2.36% (t -7.4) | -3.04% (t -4.0) |
| Q5 minus Q1, before costs (monthly) | | +0.92% (t 1.5) | -0.34% (t -0.8) | -0.36% (t -0.4) |

Signal rank corr with EAR +0.012, with |EAR| +0.019 (n 12380).

## quarter on quarter (secondary): Out of sample (2022 onward), 16611 ranked events

| quintile | n | EAR (through announcement) | 20d after entry | 60d after entry |
|---|---|---|---|---|
| Q1 | 3656 | +0.04% (t -1.3) | -0.29% (t -0.1) | -1.52% (t -1.5) |
| Q2 | 3218 | -0.04% (t -1.6) | -0.46% (t -1.6) | -2.29% (t -3.6) |
| Q3 | 2996 | +0.20% (t -0.3) | -0.41% (t -1.8) | -1.48% (t -2.5) |
| Q4 | 3164 | -0.03% (t 0.5) | -0.43% (t 0.1) | -0.98% (t -1.7) |
| Q5 | 3577 | -0.06% (t 1.1) | -0.53% (t -0.6) | -1.17% (t -3.6) |
| Q5 long, net of realistic cost | | -0.46% (t -0.3) | -0.93% (t -1.4) | -1.57% (t -4.3) |
| Q5 long, net of 2.5% | | -2.56% (t -7.7) | -3.03% (t -6.0) | -3.67% (t -7.8) |
| Q5 minus Q1, before costs (monthly) | | +0.62% (t 2.0) | -0.27% (t -0.6) | -1.20% (t -1.7) |

Signal rank corr with EAR -0.012, with |EAR| -0.030 (n 16611).

## Verdict

No edge: the top attention quintile does not beat SPY net of realistic costs with t above 2 out of sample at any horizon, so it fails the rule fixed in docs/attention_plan.md.

Sources dropped before testing (no free history deep enough): website traffic panels (SimilarWeb and similar are paid; Wikipedia is the stand-in), app store rank history (paid), shipping AIS (free US coastal positions exist but cannot be tied to a company's sales without paid data). Google Trends: see the section below if present.

Caveats: survivorship (today's SEC ticker list); Wikipedia renames split an article's history, which the 300-view floor only partly catches; company articles measure attention to the firm, not demand for its products; trades overlap in time, which monthly t-statistics only partly allow for. Not financial advice.
